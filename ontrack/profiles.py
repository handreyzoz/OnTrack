"""Perfis salvos no PC (um por jogo, por exemplo)."""

from dataclasses import dataclass, field
from datetime import datetime
import json
import os

from . import settings
from .board import CONNECTED, Board
from .devices import rim

VERSION = 1
PROFILE = "perfil:"      # a função de um botão da button box que usa um perfil: isto e o nome dele


@dataclass
class Profile:
    name: str
    values: dict[str, int] = field(default_factory=dict)
    updated: str = ""
    rim: dict[str, int] = field(default_factory=dict)      # ajustes do aro OnTrack, pelo nome que ele usa

    def to_json(self) -> dict:
        return {"name": self.name, "values": self.values, "aro": self.rim, "updated": self.updated}

    @staticmethod
    def from_json(d: dict) -> "Profile":
        values = {}
        for k, v in (d.get("values") or {}).items():
            if k in settings.BY_KEY:
                try:
                    values[k] = int(v)
                except (TypeError, ValueError):
                    pass
        return Profile(str(d.get("name") or "Sem nome"), values, str(d.get("updated") or ""), _rim_values(d.get("aro")))


def _rim_values(d) -> dict[str, int]:
    """Só os ajustes do aro que entram em perfil, dentro da faixa de cada um."""
    out = {}
    for cmd, v in (d.items() if isinstance(d, dict) else ()):
        p = rim.PARAMS.get(cmd)
        if p and p.in_profile:
            try:
                out[cmd] = max(p.min, min(p.max, int(v)))
            except (TypeError, ValueError):
                pass
    return out


def _rotations(cars) -> dict[str, int]:
    p = settings.DEGREES
    return {car: v for car, v in cars.items() if type(v) is int and p.min <= v <= p.max} if isinstance(cars, dict) else {}


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class ProfileStore:
    def __init__(self, path: str):
        self.path = path
        self.profiles: list[Profile] = []
        self.active: str | None = None
        self.games: dict[str, str] = {}          # Game.key: nome do perfil que entra quando o jogo abre
        self.cars: dict[str, dict[str, int]] = {}        # Game.key: a rotação de cada carro
        self.buttons: dict[str, str] = {}        # número do botão da button box: a função dele (box_control.py)
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        self.profiles = [Profile.from_json(p) for p in data.get("profiles", []) if isinstance(p, dict)]
        self.active = data.get("active")
        games = data.get("games")
        self.games = {k: v for k, v in games.items() if self.get(v)} if isinstance(games, dict) else {}
        cars = data.get("cars")
        self.cars = {k: _rotations(v) for k, v in cars.items()} if isinstance(cars, dict) else {}
        buttons = data.get("buttons")
        self.buttons = {k: v for k, v in buttons.items() if isinstance(v, str)} if isinstance(buttons, dict) else {}

    def save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": VERSION, "active": self.active, "games": self.games, "cars": self.cars,
                       "buttons": self.buttons,
                       "profiles": [p.to_json() for p in self.profiles]}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def get(self, name: str) -> Profile | None:
        return next((p for p in self.profiles if p.name == name), None)

    def unique_name(self, base: str) -> str:
        name, n = base, 2
        while self.get(name):
            name = f"{base} ({n})"
            n += 1
        return name

    def put(self, name: str, values: dict[str, int], rim_values: dict[str, int] | None = None) -> Profile:
        """Cria ou sobrescreve um perfil. O que vier vazio é de um equipamento desligado: fica o que
        o perfil já tinha dele."""
        p = self.get(name)
        if not p:
            p = Profile(name)
            self.profiles.append(p)
        if values:
            p.values = {k: int(v) for k, v in values.items() if k in settings.BY_KEY and settings.BY_KEY[k].in_profile}
        if rim_values:
            p.rim = _rim_values(rim_values)
        p.updated = now()
        self.save()
        return p

    def capture(self, name: str, board: Board, rim_device: rim.RimDevice) -> Profile:
        """Guarda no perfil os ajustes de agora. Equipamento desligado não tem nenhum."""
        return self.put(name, board.values if board.state == CONNECTED else {},
                        rim_device.profile_values() if rim_device.state == CONNECTED else {})

    def apply(self, name: str, board: Board, rim_device: rim.RimDevice):
        """O contrário do capture: manda o perfil para o que estiver ligado."""
        p = self.get(name)
        if board.state == CONNECTED and p.values:
            board.apply(p.values)
        rim_device.apply(p.rim)
        self.set_active(name)

    def for_game(self, key: str) -> Profile | None:
        return self.get(self.games.get(key, ""))

    def set_game(self, key: str, name: str | None):
        """O perfil que entra quando o jogo abre. None: nenhum."""
        self.games.pop(key, None)
        if name:
            self.games[key] = name
        self.save()

    def set_button(self, number: int, action: str):
        self.buttons[str(number)] = action
        self.save()

    def set_car(self, key: str, car: str, rotation: int | None):
        """A rotação de um carro neste jogo. None: esquece."""
        cars = self.cars.setdefault(key, {})
        cars.pop(car, None)                      # o que mudou por último fica no fim
        if rotation:
            cars[car] = rotation
        self.save()

    def rename(self, old: str, new: str) -> bool:
        p = self.get(old)
        if not p or (new != old and self.get(new)):
            return False
        p.name = new
        if self.active == old:
            self.active = new
        self.games = {k: new if v == old else v for k, v in self.games.items()}
        self.buttons = {k: PROFILE + new if v == PROFILE + old else v for k, v in self.buttons.items()}
        self.save()
        return True

    def delete(self, name: str):
        self.profiles = [p for p in self.profiles if p.name != name]
        if self.active == name:
            self.active = None
        self.games = {k: v for k, v in self.games.items() if v != name}
        self.buttons = {k: "" if v == PROFILE + name else v for k, v in self.buttons.items()}
        self.save()

    def set_active(self, name: str | None):
        self.active = name
        self.save()

    def export_file(self, names: list[str], path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": VERSION, "profiles": [p.to_json() for p in self.profiles if p.name in names]},
                      f, ensure_ascii=False, indent=2)

    def import_file(self, path: str) -> list[str]:
        """Importa perfis deste app ou do configurador oficial do OpenFFBoard."""
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        incoming = parse_official(data) if is_official(data) else \
            [Profile.from_json(p) for p in data.get("profiles", []) if isinstance(p, dict)]
        added = []
        for p in incoming:
            if not p.values and not p.rim:
                continue
            p.name = self.unique_name(p.name)
            p.updated = p.updated or now()
            self.profiles.append(p)
            added.append(p.name)
        if added:
            self.save()
        return added


def is_official(data: dict) -> bool:
    """profiles.json do OpenFFBoard-configurator: {"release":2, "profiles":[{"name","data":[...]}]}"""
    profiles = data.get("profiles")
    return isinstance(profiles, list) and any(isinstance(p, dict) and "data" in p for p in profiles)


def parse_official(data: dict) -> list[Profile]:
    out = []
    for p in data.get("profiles", []):
        if not isinstance(p, dict) or p.get("name") in ("None", "Flash profile"):
            continue
        values = {}
        for item in p.get("data") or []:
            try:
                key = f"{item['cls']}.{int(item.get('instance', 0))}.{item['cmd']}"
                if key in settings.BY_KEY:
                    values[key] = int(str(item["value"]).split(":")[0])
            except (KeyError, TypeError, ValueError):
                continue
        out.append(Profile(str(p.get("name")), values))
    return out
