"""Atalhos: um botão de aro ou uma tecla que faz algo no OnTrack com o jogo aberto."""

import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QSettings, Signal

from .devices.gamepad import GamepadDevice
from .devices.rim import RimDevice
from .hotkeys import Hotkeys, Key

ROTATION_UP, ROTATION_DOWN = "rotation_up", "rotation_down"      # nomes usados nas preferências: não mude
ACTIONS = (ROTATION_UP, ROTATION_DOWN)


@dataclass(frozen=True)
class Button:
    device: str                          # Known.key
    number: int                          # como o jogo vê: o primeiro é o 1


Trigger = Button | Key


def to_text(trigger: Trigger | None) -> str:
    if isinstance(trigger, Key):
        return f"tecla:{trigger.mods}:{trigger.code}"
    return f"{trigger.device}:{trigger.number}" if trigger else ""


def from_text(text: str) -> Trigger | None:
    source, *numbers = str(text or "").split(":")
    try:
        numbers = [int(n) for n in numbers]
        return Key(numbers[1], numbers[0]) if source == "tecla" else Button(source, numbers[0]) if source else None
    except (ValueError, IndexError):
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
        self._held: dict[str, int] = {}
        self._opened: dict[str, float] = {}
        self._hotkeys = hotkeys or Hotkeys(self)
        self._hotkeys.pressed.connect(self._on_trigger)
        rim.state_changed.connect(lambda _: self._forget(rim.known.key))
        rim.pressed_changed.connect(lambda pressed: rim.demo or self._on_buttons(rim.known.key, pressed, pressed))
        for g in gamepads:
            g.layout_changed.connect(lambda key=g.known.key: self._forget(key))
            g.state_read.connect(lambda state, touched, key=g.known.key: self._on_buttons(key, state.buttons, touched))
        self._listen()

    def close(self):
        self.cancel()
        self._hotkeys.close()

    # ---------- escolher ----------

    def capture(self, action: str):
        """O próximo botão ou tecla vira o atalho desta ação."""
        self.capturing = action
        self._listen()
        self.changed.emit()

    def cancel(self):
        if self.capturing:
            self.capturing = None
            self._listen()
            self.changed.emit()

    def bind(self, action: str, trigger: Trigger | None):
        for a in ACTIONS:
            if a == action or trigger and self.bindings[a] == trigger:       # um botão, uma ação
                self.bindings[a] = trigger if a == action else None
                self.prefs.setValue(f"shortcuts/{a}", to_text(self.bindings[a]))
        self.capturing = None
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
        if trigger.device == self.rim.known.key and trigger.number <= len(self.rim.buttons):
            return f"{self.rim.known.name}  ·  {self.rim.buttons[trigger.number - 1]}"
        names = {d.known.key: d.known.name for d in (self.rim, *self.gamepads)}
        return f"{names.get(trigger.device, trigger.device)}  ·  botão {trigger.number}"

    # ---------- ouvir ----------

    def _listen(self):
        triggers = {t for t in self.bindings.values() if t}
        self._hotkeys.set_keys({t for t in triggers if isinstance(t, Key)})
        used = {t.device for t in triggers if isinstance(t, Button)}
        for g in self.gamepads:          # o aro de outra marca só é lido se for preciso
            g.watch(bool(self.capturing) or g.known.key in used, "atalhos")

    def _forget(self, device: str):
        self._held[device] = 0
        self._opened[device] = time.monotonic()

    def _on_buttons(self, device: str, pressed: int, touched: int):
        """`touched` inclui os que foram soltos antes de dar tempo de ver."""
        new, self._held[device] = touched & ~self._held.get(device, 0), pressed
        if time.monotonic() - self._opened.get(device, 0.0) < self.SETTLE_S:
            return
        while new:
            number = new.bit_length()
            new &= ~(1 << number - 1)
            self._on_trigger(Button(device, number))

    def _on_trigger(self, trigger: Trigger):
        if self.capturing:
            self.bind(self.capturing, trigger)
            return
        for action, bound in self.bindings.items():
            if bound == trigger:
                self.fired.emit(action)
