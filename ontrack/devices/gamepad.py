"""Aro de outra marca que é um controle de jogo comum: reconhece e mostra os botões.

Só leitura: o OnTrack nunca manda nada para ele. E só abre o aro enquanto alguém precisa dos botões (a
tela deles, ou um atalho); fora isso, apenas pergunta ao Windows se ele está no USB.
"""

import time

from PySide6.QtCore import QObject, Signal

from . import Known, hid_link, hid_report
from .device import Device
from .hid_report import DESKTOP, Layout, State

JOYSTICK, GAMEPAD = 0x04, 0x05           # usos da página DESKTOP
READ_MS = 20
FRAME_S = 1 / 60                         # um aro pode mandar 1000 relatórios por segundo; a tela, não


class GamepadLink(hid_link.HidLink):
    """Mensagens: o Layout, uma vez, e depois (State, botões que passaram apertados desde o último)."""

    def __init__(self, known: Known, parent: QObject | None = None, opener=None):
        super().__init__(parent, opener or (lambda: hid_link.open_channel(
            known.vid, known.pid, lambda d: d["usage_page"] == DESKTOP and d["usage"] in (JOYSTICK, GAMEPAD))))

    def _talk(self, channel, tell, stop):
        layout = hid_report.parse(bytes(channel.get_report_descriptor()))
        tell(layout)
        state, shown, touched = State(), None, 0
        last, sent = b"", 0.0
        while not stop.is_set():
            data = bytes(channel.read(256, READ_MS))
            if data and data != last:
                last = data
                state = hid_report.update(layout, state, data)
                touched |= state.buttons         # um toque mais curto que um quadro também aparece
            now = time.monotonic()
            if now - sent >= FRAME_S and ((state, touched) != shown):
                tell((state, touched))
                sent, touched = now, state.buttons
                shown = (state, touched)


class GamepadDevice(Device):
    layout_changed = Signal()
    state_read = Signal(object, object)   # State, botões que passaram apertados (int do Qt só vai até o 31)

    def __init__(self, known: Known, parent: QObject | None = None, link=GamepadLink):
        super().__init__(known, parent)
        self._make_link = link
        self._link: GamepadLink | None = None
        self._watchers: set[str] = set()
        self.layout: Layout | None = None      # None enquanto o aro não foi aberto

    def set_present(self, present: bool):
        super().set_present(present)
        self._choose_link()

    def watch(self, on: bool, who: str = "tela"):
        """`who` passou a precisar dos botões, ou deixou de precisar."""
        (self._watchers.add if on else self._watchers.discard)(who)
        self._choose_link()

    def close(self):
        self._watchers.clear()
        self._choose_link()

    def _choose_link(self):
        wanted = bool(self._watchers) and self.present
        if wanted == bool(self._link):
            return
        if wanted:
            self._link = self._make_link(self.known, self)
            self._link.message.connect(self._on_message)
            self._link.connection_changed.connect(self._on_connection)
            self._link.start()
        else:
            old, self._link = self._link, None
            old.stop()
            old.deleteLater()
            self._on_connection(False)

    def _on_connection(self, connected: bool):
        if self.layout:
            self.layout = None
            self.layout_changed.emit()

    def _on_message(self, message):
        if isinstance(message, Layout):
            self.layout = message
            self.layout_changed.emit()
        else:
            self.state_read.emit(*message)

    @property
    def detail(self) -> str:
        return "Só leitura: o OnTrack não muda nada nele" if self.present else "Procurando no USB…"
