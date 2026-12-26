"""A base OpenFFBoard como equipamento: acha a porta, conecta sozinha e diz o estado.

A conversa com a placa continua toda no ontrack/board.py.
"""

from PySide6.QtCore import QObject, QSettings, QTimer, Signal

from ..board import CONNECTED, CONNECTING, DISCONNECTED, Board, list_ports
from ..demo import DemoTransport
from . import BASE
from .device import BUSY, OFF, ON, Device


class BaseDevice(Device):
    SCAN_MS = 1500

    ports_changed = Signal(list, str)     # portas de list_ports(), e a que está conectando ("" se nenhuma)

    def __init__(self, prefs: QSettings, parent: QObject | None = None, ports=None):
        super().__init__(BASE, parent)
        self.prefs = prefs
        self.board = Board(self)
        self._list_ports = ports or list_ports
        self._busy_port: str | None = None
        self._failed_ports: set[str] = set()
        self._timer = QTimer(self, interval=self.SCAN_MS, timeout=self.scan)
        self.board.state_changed.connect(self._on_state)

    def start(self):
        """Começa a procurar a base."""
        self._on_state(self.board.state)

    # ---------- conexão ----------

    def scan(self):
        if self.board.state != DISCONNECTED:
            return
        ports = self._list_ports()
        self.ports_changed.emit(ports, "")
        self._failed_ports &= {p[0] for p in ports}  # porta que sumiu e voltou pode ser tentada de novo
        official = [p[0] for p in ports if p[2] and p[0] not in self._failed_ports]
        last = self.prefs.value("port")
        if official:
            self.connect_port(last if last in official else official[0])

    def connect_port(self, name: str):
        if self.board.state != DISCONNECTED:  # trocou de porta no meio de uma tentativa
            self.disconnect_base()
        self._busy_port = name
        self.ports_changed.emit(self._list_ports(), name)
        self.board.connect_port(name)
        if self.board.state == DISCONNECTED:  # a porta nem abriu
            self._failed_ports.add(name)
            self._busy_port = None
            self.ports_changed.emit(self._list_ports(), "")

    def start_demo(self):
        self._busy_port = None
        self.board.connect_transport(DemoTransport(), demo=True)

    def disconnect_base(self):
        if self._busy_port:
            self._failed_ports.add(self._busy_port)  # não reconecta sozinho logo em seguida
        self.board.disconnect()

    def _on_state(self, state: str):
        if state == CONNECTED:
            self._timer.stop()
            if not self.board.demo:
                self.prefs.setValue("port", self._busy_port)
                self._failed_ports.discard(self._busy_port)
        elif state == DISCONNECTED:
            if self._busy_port:
                self._failed_ports.add(self._busy_port)
            self._busy_port = None
            self.ports_changed.emit(self._list_ports(), "")
            self._timer.start()
        self.changed.emit()

    # ---------- o que aparece na tela ----------

    @property
    def level(self) -> str:
        return {CONNECTED: ON, CONNECTING: BUSY}.get(self.board.state, OFF)

    @property
    def status(self) -> str:
        if self.board.state == CONNECTED:
            return "Demonstração" if self.board.demo else "Conectada"
        return "Conectando…" if self.board.state == CONNECTING else "Desconectada"

    @property
    def detail(self) -> str:
        if self.board.state == CONNECTED:
            if self.board.demo:
                return "Placa simulada"
            return f"{self._busy_port}  ·  firmware {self.board.info.get('swver', '?')}"
        if self.board.state == CONNECTING:
            return self._busy_port or ""
        return "Está no USB. Abra para conectar." if self.present else "Procurando no USB…"
