"""A button box (firmware/button-box) como equipamento.

O botão MODO dela troca quem recebe os botões, o jogo ou o OnTrack. Aqui chega só o que é do OnTrack; o que cada
botão faz está no ontrack/box_control.py. As teclas da tela também são dela: aqui é só para editar.
"""

import json
import time
from dataclasses import replace
from functools import partial

from PySide6.QtCore import QObject, QTimer, Signal

from .. import box_keys
from ..board import CONNECTED
from ..box_keys import ScreenKey
from . import BOX
from .demo_link import PressingLink
from .ontrack_device import EDIT_HOLD_S, OnTrackDevice, param

_param = partial(param, BOX)

# Faixas e padrões do PROTOCOLO.md
ENCMS = _param("encms", "Duração do toque do encoder", "Se o jogo perde cliques do encoder, aumente.", 10, 200, 50, " ms")
DEBOUNCE = _param("debounce", "Filtro de trepidação", "Se um aperto conta duas vezes, aumente.", 1, 30, 5, " ms")
BACK = replace(_param("back", "Voltar sozinha para o jogo", "Quanto tempo sem mexer até os botões voltarem para o jogo e a tela para as "
                      "teclas. O MODO volta na hora.", 0, 60, 10), fmt=lambda v, _: f"{v} s" if v else "Nunca")
BRIGHT = _param("bright", "Luz da tela", "Depois de 5 minutos sem uso, ela fica mais fraca sozinha.", 10, 100, 80, "%")

PARAMS = {p.cmd: p for p in (ENCMS, DEBOUNCE, BACK, BRIGHT)}

DEMO_INFO = {"fw": "1.3.0", "model": "box", "name": "OnTrack Box", "buttons": 18, "encoders": 2, "screen": 1, "keys": box_keys.COUNT,
             "scenes": len(box_keys.SCENE_KEYS), "boot": 1}
DEMO_PRESSES = (1, 0, 2, 0, 3, 0, 4, 0, 13, 0, 16, 0, 16, 0, 15, 0, 5, 6, 0, 7, 8, 0, 14, 0, 18, 0, 17, 0, 9, 0, 10, 0, 11, 0, 12, 0)


def plain_buttons(total: int, encoders: int) -> int:
    """Quantos são botões de apertar. Depois deles vêm o clique de cada encoder e os dois giros de cada um."""
    return max(0, total - 3 * encoders)


def button_names(total: int, encoders: int) -> list[str]:
    names = [f"Botão {i + 1}" for i in range(plain_buttons(total, encoders))]
    names += [f"Encoder {i + 1}, clique" for i in range(encoders)]
    return names + [f"Encoder {i + 1}, {side}" for i in range(encoders) for side in ("anti-horário", "horário")]


class DemoBox(PressingLink):
    """A simulada também tem as teclas da tela."""

    def show(self, key: str, line: str):
        message = json.loads(line)
        if "key" in message:
            self.message.emit(message)
        elif {"get": "keys"} == message or "keys" in message:
            for i, k in enumerate(box_keys.DEFAULTS):
                self.message.emit(json.loads(box_keys.line(i, k)))


class BoxDevice(OnTrackDevice):
    PARAMS = PARAMS
    HERE_MS = 5000                        # ela esquece em 12 s: se o OnTrack travar, os botões voltam para o jogo

    # O que foi usado no modo OnTrack
    pushed = Signal(int)                  # número do botão, a partir do 1
    clicked = Signal(int)                 # número do encoder, a partir do 1
    turned = Signal(int, bool)            # número do encoder, e se foi para a direita
    tapped = Signal(str)                  # onde tocaram na tela (PROTOCOLO.md)
    mode_changed = Signal(bool)           # alguém apertou MODO, ou ela voltou sozinha
    key_changed = Signal(int)             # a posição de uma tecla da tela

    def __init__(self, parent: QObject | None = None, link=None, update_link=None):
        super().__init__(BOX, partial(DemoBox, DEMO_INFO, {cmd: p.default for cmd, p in PARAMS.items()}, DEMO_PRESSES),
                         parent, link, update_link)
        self.commanding = False           # os botões estão com o OnTrack
        self._own = 0
        self.keys: dict[int, ScreenKey] = {}      # as que já chegaram dela
        self._keys_asked = False
        self._keys_edited: dict[int, float] = {}
        self._here_timer = QTimer(self, interval=self.HERE_MS, timeout=lambda: self._link.here(True))
        self.state_changed.connect(self._on_state)

    def close(self):
        if self._link:
            self._link.here(False)
        super().close()

    @property
    def buttons(self) -> list[str]:
        return button_names(self.info.get("buttons", 0), self.info.get("encoders", 0))

    @property
    def screen(self) -> bool:
        return bool(self.info.get("screen"))

    @property
    def has_keys(self) -> bool:
        return self.info.get("keys") == box_keys.COUNT

    @property
    def has_scene_keys(self) -> bool:
        """As teclas dela podem trocar a tela da transmissão."""
        return self.info.get("scenes") == len(box_keys.SCENE_KEYS)

    def show(self, key: str, line: str):
        """Manda um pedaço do que a tela mostra (box_screen.py)."""
        if self.state == CONNECTED:
            self._link.show(key, line)

    def set_key(self, index: int, key: ScreenKey):
        """Muda uma tecla da tela. A placa grava sozinha e responde com a tecla como ficou."""
        if self.state == CONNECTED and index in self.keys and self.keys[index] != key:
            self.keys[index] = key
            self._keys_edited[index] = time.monotonic()
            self.show(f"key{index}", box_keys.line(index, key))
            self.key_changed.emit(index)

    def reset_keys(self):
        self._keys_edited.clear()
        self.show("keys", '{"keys":"default"}')

    def _on_message(self, message: dict):
        super()._on_message(message)
        if self.has_keys and not self._keys_asked:
            self._keys_asked = True
            self._link.show("keys", '{"get":"keys"}')
        if isinstance(message.get("tap"), str) and self.state == CONNECTED:
            self.tapped.emit(message["tap"])
        if found := box_keys.read(message.get("key")):
            index, key = found
            held = time.monotonic() - self._keys_edited.get(index, -EDIT_HOLD_S) < EDIT_HOLD_S       # ainda sendo editada
            if not held and self.keys.get(index) != key:
                self.keys[index] = key
                self.key_changed.emit(index)

    def _on_state(self, state: str):
        if state == CONNECTED:
            self._link.here(True)
            self._here_timer.start()
        else:
            self._here_timer.stop()

    def _forget(self):
        super()._forget()
        self._own, self.commanding = 0, False
        self._keys_asked = False
        self._keys_edited.clear()
        self.keys.clear()

    def _read_state(self, state: dict):
        super()._read_state(state)
        if isinstance(state.get("mode"), int) and bool(state["mode"]) != self.commanding:
            self.commanding = bool(state["mode"])
            self.mode_changed.emit(self.commanding)
        if isinstance(state.get("own"), int):
            new, self._own = state["own"] & ~self._own, state["own"]
            for i in range(new.bit_length()):
                if new >> i & 1:
                    self._use(i)

    def _use(self, i: int):
        encoders = self.info.get("encoders", 0)
        buttons = plain_buttons(self.info.get("buttons", 0), encoders)
        if i < buttons:
            self.pushed.emit(i + 1)
        elif i < buttons + encoders:
            self.clicked.emit(i - buttons + 1)
        else:
            encoder, right = divmod(i - buttons - encoders, 2)
            self.turned.emit(encoder + 1, bool(right))
