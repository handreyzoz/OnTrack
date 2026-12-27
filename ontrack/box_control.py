"""O modo OnTrack da button box: com o jogo aberto, os botões dela mudam os ajustes, e o aviso por cima do jogo mostra o que mudou.

O encoder 1 escolhe o ajuste e o encoder 2 muda o valor. Cada um dos outros botões tem uma função, escolhida na tela dela.
"""

import time

from PySide6.QtCore import QObject, Signal

from . import settings
from .board import CONNECTED, Board
from .broadcast.scenes import SCREENS
from .devices import iflag, rim
from .devices.box import BoxDevice
from .devices.iflag import IFlagDevice
from .devices.rim import RimDevice
from .lights import Lights
from .profiles import PROFILE, ProfileStore
from .rotation import Notice, Rotation
from .settings import Param

TUNE, SCENE, LIGHTS, NOTHING = "ajuste:", "tela:", "luzes", ""   # as funções de um botão, além do PROFILE. São gravadas: não mude
DEFAULTS = {1: TUNE + "forca", 2: TUNE + "rotacao", 3: TUNE + "efeitos", 4: TUNE + "perfil", 5: TUNE + "brilho_aro",
            6: TUNE + "brilho_iflag", **{7 + i: SCENE + s.key for i, s in enumerate(SCREENS)}, 12: LIGHTS}
HOLD_S = 0.3             # girando rápido, a base ainda confirma um valor antigo: por este tempo, vale o último escolhido


def percents(p: Param, unit: float, step: int = 1) -> list[int]:
    """Os valores do ajuste de `step` em `step` por cento. `unit`: quanto vale 1%."""
    values = (round(n * unit) for n in range(0, 101, step))
    return [v for v in values if p.min <= v <= p.max]


class Tune:
    """Um ajuste que os encoders e a tela mudam."""

    repeats = True               # na tela, segurar o dedo continua mudando

    def __init__(self, key: str, name: str, param: Param, device: Board | RimDevice | IFlagDevice, off: str, steps: list[int]):
        """`off`: o que dizer com o equipamento desligado."""
        self.key, self.name, self.param, self.device, self.off, self.steps = key, name, param, device, off, steps
        self._chosen: int | None = None
        self._chosen_at = 0.0

    @property
    def value(self) -> int | None:
        if self.device.state != CONNECTED:
            return None
        if self._chosen is not None and time.monotonic() - self._chosen_at < HOLD_S:
            return self._chosen
        return self.device.values.get(self.param.key)

    @property
    def ends(self) -> tuple[int, int]:
        return self.steps[0], self.steps[-1]

    @property
    def level(self) -> float | None:
        """Onde o valor está entre o menor e o maior, de 0 a 1."""
        if self.value is None:
            return None
        low, high = self.ends
        return min(1.0, max(0.0, (self.value - low) / max(1, high - low)))

    def forget(self):
        """Outra coisa mudou o ajuste, como um perfil."""
        self._chosen = None

    def text(self, value: int) -> str:
        return self.param.text(value, {})

    @property
    def now(self) -> str:
        return self.off if self.value is None else self.text(self.value)

    def turn(self, up: bool) -> Notice | None:
        now = self.value
        if now is None:
            return Notice(self.name, self.off)
        ahead = [s for s in self.steps if (s > now if up else s < now)]
        if not ahead:
            return Notice(self.name, self.text(now), note="É o máximo" if up else "É o mínimo")
        new = ahead[0] if up else ahead[-1]
        self.device.set_value(self.param.key, new)
        self._chosen, self._chosen_at = new, time.monotonic()
        return Notice(self.name, self.text(new), self.text(now))

    def click(self) -> Notice | None:
        return Notice(self.name, self.now)


class RotationTune(Tune):
    """A rotação anda pela lista da aba Atalhos, e é o Rotation que mostra o aviso."""

    repeats = False

    def __init__(self, rotation: Rotation):
        super().__init__("rotacao", "Rotação", settings.DEGREES, rotation.board, "Base desconectada", [])
        self.rotation = rotation

    @property
    def ends(self) -> tuple[int, int]:
        return self.rotation.steps[0], self.rotation.steps[-1]

    def turn(self, up: bool) -> Notice | None:
        self.rotation.step(up)
        return None


class ProfileTune:
    """Girar só escolhe: trocar a força a cada clique, no meio da pista, seria perigoso. Quem usa é o clique."""

    key, name, repeats, level = "perfil", "Perfil", False, None

    def __init__(self, store: ProfileStore, use):
        self.store, self.use = store, use
        self.picked: str | None = None

    @property
    def now(self) -> str:
        return self.store.active or "nenhum"

    def turn(self, up: bool) -> Notice:
        names = [p.name for p in self.store.profiles]
        if not names:
            return Notice(self.name, "Nenhum salvo", note="Salve um na tela da base, em Perfis")
        at = self.picked if self.picked in names else self.store.active
        if at in names:
            self.picked = names[(names.index(at) + (1 if up else -1)) % len(names)]
        else:
            self.picked = names[0 if up else -1]
        return Notice(self.name, self.picked, note="Aperte o encoder 2 para usar")

    def forget(self):
        self.picked = None

    def click(self) -> Notice:
        return self.use(self.picked) if self.picked else Notice(self.name, self.now)


class BoxControl(QObject):
    notice = Signal(object)              # Notice
    applied = Signal(str)                # nome do perfil que um botão mandou usar
    scene_asked = Signal(str)            # a tela da transmissão que alguém quer no ar

    def __init__(self, box: BoxDevice, rotation: Rotation, rim_device: RimDevice, iflag_device: IFlagDevice, store: ProfileStore,
                 lights: Lights, parent: QObject | None = None):
        super().__init__(parent)
        board = rotation.board
        self.box, self.board, self.rim, self.store, self.lights = box, board, rim_device, store, lights
        self.rotation = rotation
        base_off = "Base desconectada"
        self.profile = ProfileTune(store, self.use_profile)
        self.tunes = [Tune("forca", "Força", settings.POWER, board, base_off, percents(settings.POWER, 327.67)),
                      RotationTune(rotation),
                      Tune("efeitos", "Efeitos", settings.FXRATIO, board, base_off, percents(settings.FXRATIO, 2.55)),
                      self.profile,
                      Tune("brilho_aro", "Brilho do aro", rim.BRIGHT, rim_device, "Aro desconectado", percents(rim.BRIGHT, 1, 5)),
                      Tune("brilho_iflag", "Brilho do iFlag", iflag.BRIGHT, iflag_device, "iFlag desconectado", percents(iflag.BRIGHT, 1, 5))]
        self.tune = self.tunes[0]        # o que o encoder 2 muda
        box.mode_changed.connect(self._on_mode)
        box.pushed.connect(self._on_button)
        box.clicked.connect(self._on_click)
        box.turned.connect(self._on_turn)

    # ---------- a função de cada botão ----------

    def action(self, number: int) -> str:
        return self.store.buttons.get(str(number), DEFAULTS.get(number, NOTHING))

    def choices(self) -> list[tuple[str, str]]:
        """As funções que um botão pode ter: o que é gravado e o que aparece na tela."""
        return [(NOTHING, "Nada"), *((TUNE + t.key, f"Ajustar: {t.name}") for t in self.tunes), (LIGHTS, "Apagar e acender as luzes"),
                *((SCENE + s.key, f"Transmissão: {s.name}") for s in SCREENS),
                *((PROFILE + p.name, f"Usar o perfil: {p.name}") for p in self.store.profiles)]

    # ---------- o que chega dela ----------

    def menu(self) -> Notice:
        return Notice("Modo OnTrack", self.tune.name, options=tuple(t.name for t in self.tunes), note=f"Agora: {self.tune.now}")

    def _on_mode(self, on: bool):
        self.profile.forget()
        self.notice.emit(self.menu() if on else Notice("Button box", "De volta ao jogo"))

    def _on_turn(self, encoder: int, right: bool):
        if encoder == 1:
            self.choose(self.tunes[(self.tunes.index(self.tune) + (1 if right else -1)) % len(self.tunes)])
        else:
            self.turn(right)

    def _on_click(self, encoder: int):
        if encoder == 1:
            self._tell(self.menu())
        else:
            self.click()

    def _on_button(self, number: int):
        action = self.action(number)
        if action == LIGHTS:
            self._tell(self._switch_lights())
        elif action.startswith(SCENE):
            self.scene_asked.emit(action.removeprefix(SCENE))
        elif action.startswith(PROFILE):
            self.use(action.removeprefix(PROFILE))
        elif tune := next((t for t in self.tunes if TUNE + t.key == action), None):
            self.choose(tune)
        else:
            self._tell(Notice("Modo OnTrack", f"Botão {number}", note="Sem função: escolha uma na tela da button box"))

    def _tell(self, notice: Notice | None):
        if notice:
            self.notice.emit(notice)

    # ---------- o que os botões e a tela pedem ----------

    def turn(self, up: bool):
        self._tell(self.tune.turn(up))

    def click(self):
        self._tell(self.tune.click())

    def use(self, name: str):
        self._tell(self.use_profile(name))

    def choose(self, tune: Tune | ProfileTune, tell: bool = True):
        """`tell`: com o aviso por cima do jogo."""
        self.tune = tune
        self.profile.forget()
        if tell:
            self._tell(self.menu())

    def use_profile(self, name: str) -> Notice:
        if not self.store.get(name):
            return Notice("Perfil", name, note="Este perfil não existe mais")
        if CONNECTED not in (self.board.state, self.rim.state):
            return Notice("Perfil", name, note="Ligue a base ou o aro para usar")
        self.store.apply(name, self.board, self.rim)
        for tune in self.tunes:
            tune.forget()
        self.applied.emit(name)
        return Notice("Perfil", name, note="Em uso")

    def _switch_lights(self) -> Notice:
        if not any(lamp.link for lamp in self.lights.lamps):     # sem jogo, com o SimHub ou sem os equipamentos
            status = next((lamp.status for lamp in self.lights.lamps if lamp.device.state == CONNECTED), "Aro e iFlag desconectados")
            return Notice("Luzes", "Nada para apagar", note=status)
        self.lights.set_dark(not self.lights.dark)
        return Notice("Luzes", "Apagadas" if self.lights.dark else "Acesas")
