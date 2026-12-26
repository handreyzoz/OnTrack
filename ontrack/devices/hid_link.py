"""Conversa com um aparelho HID numa thread própria, porque o USB pode demorar. Os sinais chegam
sempre na thread da tela. Cada equipamento diz como abrir o canal e o que fazer com ele."""

import atexit
import threading
import weakref

import hid
from PySide6.QtCore import QObject, Qt, Signal

RETRY_S = 1.0

_opening = threading.Lock()      # a hidapi não aceita duas threads procurando aparelhos ao mesmo tempo

_running: "weakref.WeakSet[HidLink]" = weakref.WeakSet()


@atexit.register
def _stop_all():
    """A hidapi se desmonta na saída do programa: uma thread ainda nela derrubaria o processo. Como
    este registro vem depois do dela, roda antes."""
    for link in list(_running):
        link.stop()


def open_channel(vid: int, pid: int, wanted):
    """O primeiro canal HID do aparelho aceito por `wanted(info)`, ou None se não houver ou não abrir."""
    with _opening:
        for info in hid.enumerate(vid, pid):
            if wanted(info):
                channel = hid.device()
                try:
                    channel.open_path(info["path"])
                except OSError:
                    return None
                return channel
    return None


class HidLink(QObject):
    message = Signal(object)
    connection_changed = Signal(bool)

    _from_thread = Signal(int, bool, object)      # qual start(), se é mensagem, e ela ou a conexão

    def __init__(self, parent: QObject | None, opener):
        super().__init__(parent)
        self._opener = opener
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._run_id = 0
        self._from_thread.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    # ---------- na thread da tela ----------

    def start(self):
        if self._thread:
            return
        self._run_id += 1
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._run_id, self._stop), daemon=True, name="hid")
        self._thread.start()
        _running.add(self)

    def stop(self):
        """Fecha o canal e para."""
        if not self._thread:
            return
        self._stop.set()
        self._thread.join(2)
        self._thread = None
        _running.discard(self)
        self._run_id += 1        # o que a thread ainda deixou na fila não vale mais

    def _deliver(self, run_id: int, is_message: bool, what):
        if run_id == self._run_id:
            (self.message if is_message else self.connection_changed).emit(what)

    # ---------- na thread do aparelho ----------

    def _opened(self):
        """O canal acabou de abrir."""

    def _talk(self, channel, tell, stop: threading.Event):
        """Conversa até `stop`. `tell(mensagem)` manda para a tela; OSError quer dizer que o aparelho saiu."""
        raise NotImplementedError

    def _tell(self, run_id: int, is_message: bool, what):
        try:
            self._from_thread.emit(run_id, is_message, what)
        except RuntimeError:
            pass                 # o app já está fechando e a parte Qt deste objeto não existe mais

    def _run(self, run_id: int, stop: threading.Event):
        while not stop.is_set():
            channel = self._opener()
            if channel is None:
                stop.wait(RETRY_S)
                continue
            self._opened()
            self._tell(run_id, False, True)
            try:
                self._talk(channel, lambda what: self._tell(run_id, True, what), stop)
            except OSError:
                pass                       # saiu do USB, ou parou de responder
            finally:
                channel.close()
            self._tell(run_id, False, False)
            stop.wait(RETRY_S / 5)         # se abrir e falhar em seguida, não tenta sem parar
