"""A atualização do firmware do aro ou do iFlag, do clique até ele voltar com a versão nova."""

from PySide6.QtCore import QObject, QTimer, Signal

from ..board import CONNECTED
from ..updater import is_newer
from . import firmware, hid_link
from .firmware import RESTARTING, Firmware, Refused, UpdateLink

IDLE, WRITING, RETURNING = "idle", "writing", "returning"
REFUSED = {1: "o firmware não cabe no {}", 3: "o {} não reconheceu o firmware", 4: "a memória do {} não gravou"}


class FirmwareUpdate(QObject):
    changed = Signal()

    QUIET_MS = 12000         # sem nenhum avanço na gravação
    RETURN_MS = 15000        # para ele voltar depois de gravado
    MAX_DROPS = 3            # quedas da conexão numa mesma atualização

    def __init__(self, device, link=None):
        """`device` é o OnTrackDevice."""
        super().__init__(device)
        self.device = device
        self.noun = device.known.noun
        self._make_link = link or self._open_link
        self._link: UpdateLink | None = None
        self._firmware: Firmware | None = None
        self._drops = 0
        self._timer = QTimer(self, singleShot=True, timeout=self._on_timeout)
        self.bundled = firmware.read(firmware.bundled_path(device.known), device.known.magic)      # o que veio com o OnTrack
        self.waiting = False         # ele está no USB, no modo de atualização, esperando um firmware
        self.phase = IDLE
        self.percent = 0
        self.result = ""             # como terminou a última
        self.failed = False
        device.state_changed.connect(self._on_device_state)

    def _open_link(self, firmware: Firmware, parent: QObject) -> UpdateLink:
        updating = self.device.known.updating
        return UpdateLink(firmware, parent, lambda: hid_link.open_channel(updating.vid, updating.pid, lambda info: True))

    # ---------- o que dá para fazer ----------

    @property
    def allowed(self) -> bool:
        """O equipamento ligado aceita um firmware pelo USB."""
        d = self.device
        ready = d.state == CONNECTED and not d.demo and bool(d.info.get("boot"))
        return self.phase == IDLE and (self.waiting or ready)

    @property
    def newer(self) -> bool:
        """O OnTrack tem um firmware mais novo que o dele."""
        fw = self.device.info.get("fw")
        return bool(self.bundled and fw) and not self.device.demo and is_newer(self.bundled.version, fw)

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
            self.device.request_update()
        self.device.hold(True)          # solta o canal normal, depois de mandar o pedido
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
            self._fail(REFUSED.get(what.status, f"o {{}} recusou (código {what.status})").format(self.noun))
            return
        self.percent = what
        if what < RESTARTING:
            self._timer.start(self.QUIET_MS)
        else:
            self._stop_link()
            self.phase = RETURNING
            self._timer.start(self.RETURN_MS)
            self.device.hold(False)
        self.changed.emit()

    def _on_connection(self, connected: bool):
        if connected:
            return
        self._drops += 1
        if self._drops >= self.MAX_DROPS:
            self._fail(f"a conexão com o {self.noun} caiu várias vezes")

    def _forget_success(self):
        """O "Pronto" só vale enquanto o equipamento que foi atualizado continua ligado."""
        if self.phase == IDLE and not self.failed:
            self.result = ""

    def _on_device_state(self, state: str):
        if state != CONNECTED:
            self._forget_success()
            return
        if self.phase != RETURNING:
            return
        self._timer.stop()
        fw = self.device.info.get("fw", "?")
        self.failed = fw != self._firmware.version
        self.result = f"O {self.noun} voltou com o firmware {fw}, e não com o {self._firmware.version}." if self.failed else \
            f"Pronto: o {self.noun} está com o firmware {fw}."
        self.phase = IDLE
        self.changed.emit()

    def _on_timeout(self):
        if self.phase == RETURNING:
            self._end(f"O firmware foi gravado, mas o {self.noun} não voltou. Tire e ponha o cabo dele.")
        elif self.percent or self._drops:
            self._fail(f"o {self.noun} parou de responder")
        else:
            self._fail(f"o {self.noun} não entrou no modo de atualização")

    def _fail(self, why: str):
        self._end(f"Não deu: {why}. Tire e ponha o cabo do {self.noun} e tente de novo.")

    def _end(self, text: str):
        self._timer.stop()
        self._stop_link()
        self.phase, self.result, self.failed = IDLE, text, True
        self.device.hold(False)
        self.changed.emit()
