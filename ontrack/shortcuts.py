"""Atalhos: botões de um aro ou uma tecla que fazem algo no OnTrack com o jogo aberto."""

import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QSettings, Signal

from .devices.gamepad import GamepadDevice
from .devices.rim import RimDevice
from .hotkeys import Hotkeys, Key

ROTATION_UP, ROTATION_DOWN = "rotation_up", "rotation_down"      # nomes usados nas preferências: não mude
ACTIONS = (ROTATION_UP, ROTATION_DOWN)


@dataclass(frozen=True)
class Buttons:
    """Um botão, ou mais de um do mesmo aro apertados juntos."""
    device: str                          # Known.key
    mask: int                            # bit 0 = botão 1, com os números que o jogo vê

    @staticmethod
    def of(device: str, *numbers: int) -> "Buttons":
        return Buttons(device, sum(1 << n - 1 for n in set(numbers)))

    @property
    def numbers(self) -> list[int]:
        return [n + 1 for n in range(self.mask.bit_length()) if self.mask >> n & 1]


Trigger = Buttons | Key


def to_text(trigger: Trigger | None) -> str:
    if isinstance(trigger, Key):
        return f"tecla:{trigger.mods}:{trigger.code}"
    return f"{trigger.device}:{'+'.join(map(str, trigger.numbers))}" if trigger else ""


def from_text(text: str) -> Trigger | None:
    source, _, rest = str(text or "").partition(":")
    try:
        if source == "tecla":
            mods, code = map(int, rest.split(":"))
            return Key(code, mods)
        return Buttons.of(source, *map(int, rest.split("+"))) if source else None
    except ValueError:
        return None


class Shortcuts(QObject):
    fired = Signal(str)                  # uma de ACTIONS
    changed = Signal()                   # mudou um atalho, ou a escolha de um
    SETTLE_S = 0.3                       # ao abrir um aro, o que já está apertado não é um toque

    def __init__(self, prefs: QSettings, rim: RimDevice, gamepads: list[GamepadDevice], parent: QObject | None = None,
                 hotkeys: Hotkeys | None = None):
        super().__init__(parent)
        self.prefs, self.rim, self.gamepads = prefs, rim, gamepads
        self.capturing: str | None = None        # a ação esperando um botão ou tecla
        self.bindings = {a: from_text(prefs.value(f"shortcuts/{a}", "")) for a in ACTIONS}
        self.chord: Buttons | None = None        # o que já foi apertado para ela
        self._held: dict[str, int] = {}
        self._muted: dict[str, int] = {}         # ainda apertados desde a escolha do atalho: não contam
        self._opened: dict[str, float] = {}
        self._hotkeys = hotkeys or Hotkeys(self)
        self._hotkeys.pressed.connect(self._on_key)
        rim.state_changed.connect(lambda _: self._forget(rim.known.key))
        rim.pressed_changed.connect(lambda pressed: rim.demo or self._on_buttons(rim.known.key, pressed, pressed))
        for g in gamepads:
            g.layout_changed.connect(lambda key=g.known.key: self._forget(key))
            g.state_read.connect(lambda state, touched, key=g.known.key: self._on_buttons(key, state.buttons, touched))
        self._listen()

    def close(self):
        self.cancel()
        self._hotkeys.close()
        self.rim.hide_from_game([])

    # ---------- escolher ----------

    def capture(self, action: str):
        """A próxima tecla vira o atalho desta ação, ou os botões apertados até soltar um deles."""
        self.capturing, self.chord = action, None
        self._listen()
        self.changed.emit()

    def cancel(self):
        if self.capturing:
            self.capturing = self.chord = None
            self._listen()
            self.changed.emit()

    def bind(self, action: str, trigger: Trigger | None):
        for a in ACTIONS:
            if a == action or trigger and self.bindings[a] == trigger:       # um botão, uma ação
                self.bindings[a] = trigger if a == action else None
                self.prefs.setValue(f"shortcuts/{a}", to_text(self.bindings[a]))
        self.capturing = self.chord = None
        self._listen()
        self.changed.emit()

    def refused(self, action: str) -> bool:
        """O Windows não entregou a tecla: outro programa já usa."""
        return self.bindings[action] in self._hotkeys.refused

    def name(self, trigger: Trigger | None) -> str:
        if isinstance(trigger, Key):
            return trigger.name
        if not trigger:
            return ""
        names = {d.known.key: d.known.name for d in (self.rim, *self.gamepads)}
        numbers, known = trigger.numbers, self.rim.buttons if trigger.device == self.rim.known.key else []
        if numbers[-1] <= len(known):
            buttons = " + ".join(known[n - 1] for n in numbers)
        else:
            buttons = ("botões " if len(numbers) > 1 else "botão ") + " + ".join(map(str, numbers))
        return f"{names.get(trigger.device, trigger.device)}  ·  {buttons}"

    # ---------- ouvir ----------

    def _listen(self):
        triggers = {t for t in self.bindings.values() if t}
        self._hotkeys.set_keys({t for t in triggers if isinstance(t, Key)})
        self.rim.hide_from_game([t.mask for t in triggers if isinstance(t, Buttons) and t.device == self.rim.known.key
                                 and len(t.numbers) > 1])
        used = {t.device for t in triggers if isinstance(t, Buttons)}
        for g in self.gamepads:          # o aro de outra marca só é lido se for preciso
            g.watch(bool(self.capturing) or g.known.key in used, "atalhos")

    def _forget(self, device: str):
        self._held[device] = self._muted[device] = 0
        if self.chord and self.chord.device == device:
            self.chord = None
        self._opened[device] = time.monotonic()

    def _on_buttons(self, device: str, pressed: int, touched: int):
        """`touched` inclui os que foram soltos antes de dar tempo de ver."""
        down = touched | pressed
        new, self._held[device] = down & ~self._held.get(device, 0), pressed
        muted = self._muted[device] = self._muted.get(device, 0) & pressed
        if time.monotonic() - self._opened.get(device, 0.0) < self.SETTLE_S:
            return
        if self.capturing:
            self._add_to_chord(device, new, pressed)
            return
        # Apertados juntos, em qualquer ordem. Quem segura um e gira o outro dispara a cada giro.
        hits = {a: b.mask for a, b in self.bindings.items() if isinstance(b, Buttons) and b.device == device
                and b.mask & new and b.mask & down == b.mask and not b.mask & muted}
        for action, mask in hits.items():
            if not any(mask != other and mask & other == mask for other in hits.values()):     # a combinação ganha do botão sozinho
                self.fired.emit(action)

    def _add_to_chord(self, device: str, new: int, pressed: int):
        """Junta o que for apertado. Soltar qualquer um deles fecha a escolha."""
        if new:
            before = self.chord.mask if self.chord and self.chord.device == device else 0
            self.chord = Buttons(device, before | new)
        if not self.chord or self.chord.device != device:
            return
        if self.chord.mask & ~pressed:
            self._muted[device] = pressed
            self.bind(self.capturing, self.chord)
        elif new:
            self.changed.emit()

    def _on_key(self, key: Key):
        if self.capturing:
            self.bind(self.capturing, key)
            return
        for action, bound in self.bindings.items():
            if bound == key:
                self.fired.emit(action)
