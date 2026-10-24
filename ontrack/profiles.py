"""Perfis salvos no PC (um por jogo, por exemplo)."""

from dataclasses import dataclass, field
from datetime import datetime
import json
import os

from . import settings

VERSION = 1


@dataclass
class Profile:
    name: str
    values: dict[str, int] = field(default_factory=dict)
    updated: str = ""

    def to_json(self) -> dict:
        return {"name": self.name, "values": self.values, "updated": self.updated}

    @staticmethod
    def from_json(d: dict) -> "Profile":
        values = {}
        for k, v in (d.get("values") or {}).items():
            if k in settings.BY_KEY:
                try:
                    values[k] = int(v)
                except (TypeError, ValueError):
                    pass
        return Profile(str(d.get("name") or "Sem nome"), values, str(d.get("updated") or ""))


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class ProfileStore:
    def __init__(self, path: str):
        self.path = path
        self.profiles: list[Profile] = []
        self.active: str | None = None
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        self.profiles = [Profile.from_json(p) for p in data.get("profiles", []) if isinstance(p, dict)]
        self.active = data.get("active")

    def save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": VERSION, "active": self.active,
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

    def put(self, name: str, values: dict[str, int]) -> Profile:
        """Cria ou sobrescreve um perfil com os valores dados."""
        values = {k: int(v) for k, v in values.items() if k in settings.BY_KEY and settings.BY_KEY[k].in_profile}
        p = self.get(name)
        if p:
            p.values, p.updated = values, now()
        else:
            p = Profile(name, values, now())
            self.profiles.append(p)
        self.save()
        return p

    def rename(self, old: str, new: str) -> bool:
        p = self.get(old)
        if not p or (new != old and self.get(new)):
            return False
        p.name = new
        if self.active == old:
            self.active = new
        self.save()
        return True

    def delete(self, name: str):
        self.profiles = [p for p in self.profiles if p.name != name]
        if self.active == name:
            self.active = None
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
            if not p.values:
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
