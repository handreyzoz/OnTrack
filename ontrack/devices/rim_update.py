"""A atualização do firmware do aro, do clique até ele voltar com a versão nova."""

from PySide6.QtCore import QObject, QTimer, Signal

from ..board import CONNECTED
from ..updater import is_newer
from . import rim_firmware
from .rim_firmware import RESTARTING, Firmware, Refused, UpdateLink

IDLE, WRITING, RETURNING = "idle", "writing", "returning"


class RimUpdate(QObject):
    changed = Signal()

    QUIET_MS = 12000         # sem nenhum avanço na gravação
    RETURN_MS = 15000        # para o aro voltar depois de gravado
    MAX_DROPS = 3            # quedas da conexão numa mesma atualização

    def __init__(self, rim, link=UpdateLink):
        """`rim` é o RimDevice."""
        super().__init__(rim)
        self.rim = rim
        self._make_link = link
        self._link: UpdateLink | None = None
        self._firmware: Firmware | None = None
        self._drops = 0
        self._timer = QTimer(self, singleShot=True, timeout=self._on_timeout)
        self.bundled = rim_firmware.read(rim_firmware.BUNDLED_PATH)      # o que veio com o OnTrack
        self.waiting = False         # há um aro no USB, no modo de atualização, esperando um firmware
        self.phase = IDLE
        self.percent = 0
        self.result = ""             # como terminou a última
        self.failed = False
        rim.state_changed.connect(self._on_rim_state)

    # ---------- o que dá para fazer ----------

    @property
    def allowed(self) -> bool:
        """O aro ligado aceita um firmware pelo USB."""
        ready = self.rim.state == CONNECTED and not self.rim.demo and bool(self.rim.info.get("boot"))
        return self.phase == IDLE and (self.waiting or ready)

    @property
    def newer(self) -> bool:
        """O OnTrack tem um firmware mais novo que o do aro."""
        fw = self.rim.info.get("fw")
        return bool(self.bundled and fw) and not self.rim.demo and is_newer(self.bundled.version, fw)

    @property
    def offered(self) -> bool:
        return self.allowed and bool(self.bundled) and (self.waiting or self.newer)

    # ---------- passos ----------

    def set_waiting(self, on: bool):
        if on != self.waiting:
            self.waiting = on
            self._forget_success()
            self.changed.emit()

    def start(self, firmware: Firmware):
        if not self.allowed:
            return
        self._firmware, self._drops = firmware, 0
        self.phase, self.percent, self.result, self.failed = WRITING, 0, "", False
        if not self.waiting:
            self.rim.request_update()
        self.rim.hold(True)          # solta o canal normal, depois de mandar o pedido
        self._link = self._make_link(firmware, self)
        self._link.message.connect(self._on_message)
        self._link.connection_changed.connect(self._on_connection)
        self._link.start()
        self._timer.start(self.QUIET_MS)
        self.changed.emit()

    def close(self):
        self._timer.stop()
        self.phase = IDLE
        self._stop_link()

    def _stop_link(self):
        if self._link:
            old, self._link = self._link, None
            old.stop()
            old.deleteLater()

    def _on_message(self, what):
        if isinstance(what, Refused):
            self._fail(str(what))
            return
        self.percent = what
        if what < RESTARTING:
            self._timer.start(self.QUIET_MS)
        else:
            self._stop_link()
            self.phase = RETURNING
            self._timer.start(self.RETURN_MS)
            self.rim.hold(False)
        self.changed.emit()

    def _on_connection(self, connected: bool):
        if connected:
            return
        self._drops += 1
        if self._drops >= self.MAX_DROPS:
            self._fail("a conexão com o aro caiu várias vezes")

    def _forget_success(self):
        """O "Pronto" só vale enquanto o aro que foi atualizado continua ligado."""
        if self.phase == IDLE and not self.failed:
            self.result = ""

    def _on_rim_state(self, state: str):
        if state != CONNECTED:
            self._forget_success()
            return
        if self.phase != RETURNING:
            return
        self._timer.stop()
        fw = self.rim.info.get("fw", "?")
        self.failed = fw != self._firmware.version
        self.result = f"O aro voltou com o firmware {fw}, e não com o {self._firmware.version}." if self.failed else \
            f"Pronto: o aro está com o firmware {fw}."
        self.phase = IDLE
        self.changed.emit()

    def _on_timeout(self):
        if self.phase == RETURNING:
            self._end("O firmware foi gravado, mas o aro não voltou. Tire e ponha o cabo dele.")
        elif self.percent or self._drops:
            self._fail("o aro parou de responder")
        else:
            self._fail("o aro não entrou no modo de atualização")

    def _fail(self, why: str):
        self._end(f"Não deu: {why}. Tire e ponha o cabo do aro e tente de novo.")

    def _end(self, text: str):
        self._timer.stop()
        self._stop_link()
        self.phase, self.result, self.failed = IDLE, text, True
        self.rim.hold(False)
        self.changed.emit()
