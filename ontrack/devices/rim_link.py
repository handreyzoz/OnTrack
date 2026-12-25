"""Conversa com o aro pelo canal do OnTrack (firmware/aro-usb/PROTOCOLO.md).

Procura, lê e escreve numa thread própria, porque o USB pode demorar. Os sinais chegam sempre na
thread da tela. É o mesmo canal que a aba do SimHub usa: os dois podem ficar abertos juntos.
"""

import atexit
import json
import threading
import time
import weakref

import hid
from PySide6.QtCore import QObject, Qt, Signal

from . import RIM

APP_PAGE = 0xFF01        # página de uso do canal do OnTrack
REPORT_ID, REPORT_SIZE, CHUNK = 1, 64, 62
MAX_LINE = 1024

READ_MS = 20             # quanto cada leitura espera; é também o atraso máximo de um envio
RETRY_S = 1.0
SEND_PERIOD_S = 0.1      # arrastar um slider vira no máximo 10 mensagens por segundo
SILENCE_S = 7.0          # o aro manda o estado a cada 5 s; passou disso, ele travou

HELLO = ('{"get":"info"}', '{"get":"config"}', '{"get":"state"}')


_running: "weakref.WeakSet[RimLink]" = weakref.WeakSet()


@atexit.register
def _stop_all():
    """A hidapi se desmonta na saída do programa: uma thread ainda nela derrubaria o processo. Como
    este registro vem depois do dela, roda antes."""
    for link in list(_running):
        link.stop()


def open_channel():
    """O canal do OnTrack no aro, ou None se ele não estiver no USB ou não abrir."""
    for info in hid.enumerate(RIM.vid, RIM.pid):
        if info["usage_page"] == APP_PAGE:
            channel = hid.device()
            try:
                channel.open_path(info["path"])
            except OSError:
                return None
            return channel
    return None


def report(text: str) -> bytes:
    """Uma linha num relatório. Tem que caber inteira: o aro junta o que chega de todos os programas,
    e uma linha partida poderia se misturar com a da aba do SimHub."""
    data = text.encode() + b"\n"
    if len(data) > CHUNK:
        raise ValueError(f"mensagem grande demais para o aro: {text}")
    return (bytes([REPORT_ID, len(data)]) + data).ljust(REPORT_SIZE, b"\0")


def set_lines(values: dict[str, int]) -> list[str]:
    """Os ajustes em quantas mensagens `set` forem precisas para cada uma caber num relatório."""
    lines, group = [], {}
    for key, value in values.items():
        bigger = {**group, key: value}
        if group and len(_set(bigger)) + 1 > CHUNK:
            lines.append(_set(group))
            bigger = {key: value}
        group = bigger
    return lines + [_set(group)] if group else lines


def _set(values: dict[str, int]) -> str:
    return json.dumps({"set": values}, separators=(",", ":"))


class LineReader:
    """Junta os pedaços dos relatórios e devolve as mensagens inteiras."""

    def __init__(self):
        self._line = b""

    def feed(self, data: bytes) -> list[dict]:
        if len(data) < 2 or data[0] != REPORT_ID:
            return []
        *lines, self._line = (self._line + data[2:2 + data[1]]).split(b"\n")
        self._line = self._line[-MAX_LINE:]
        out = []
        for line in lines:
            try:
                message = json.loads(line)
            except ValueError:
                continue         # linha cortada: o aro já estava mandando quando o canal abriu
            if isinstance(message, dict):
                out.append(message)
        return out


class RimLink(QObject):
    message = Signal(dict)
    connection_changed = Signal(bool)

    _from_thread = Signal(int, object)      # qual start(), e uma mensagem (dict) ou a conexão (bool)

    def __init__(self, parent: QObject | None = None, opener=None):
        super().__init__(parent)
        self._opener = opener or open_channel
        self._lock = threading.Lock()
        self._sets: dict[str, int] = {}
        self._lines: list[str] = []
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
        self._thread = threading.Thread(target=self._run, args=(self._run_id, self._stop), daemon=True, name="aro")
        self._thread.start()
        _running.add(self)

    def stop(self):
        """Envia o que faltava, fecha o canal e para."""
        if not self._thread:
            return
        self._stop.set()
        self._thread.join(2)
        self._thread = None
        _running.discard(self)
        self._run_id += 1        # o que a thread ainda deixou na fila não vale mais

    def set(self, key: str, value: int):
        """Muda um ajuste. Mudanças seguidas do mesmo ajuste viram uma só."""
        with self._lock:
            self._sets[key] = value

    def test_leds(self):
        with self._lock:
            self._lines.append('{"test":"leds"}')

    def _deliver(self, run_id: int, what):
        if run_id != self._run_id:
            return
        if isinstance(what, dict):
            self.message.emit(what)
        else:
            self.connection_changed.emit(what)

    # ---------- na thread do aro ----------

    def _tell(self, run_id: int, what):
        try:
            self._from_thread.emit(run_id, what)
        except RuntimeError:
            pass                 # o app já está fechando e a parte Qt deste objeto não existe mais

    def _run(self, run_id: int, stop: threading.Event):
        while not stop.is_set():
            channel = self._opener()
            if channel is None:
                stop.wait(RETRY_S)
                continue
            with self._lock:
                self._sets.clear()
                self._lines[:] = HELLO
            self._tell(run_id, True)
            try:
                self._talk(channel, run_id, stop)
            except OSError:
                pass                       # saiu do USB, ou parou de responder
            finally:
                channel.close()
            self._tell(run_id, False)

    def _talk(self, channel, run_id: int, stop: threading.Event):
        reader = LineReader()
        heard = time.monotonic()
        sent = heard - SEND_PERIOD_S
        while not stop.is_set():
            now = time.monotonic()
            if now - sent >= SEND_PERIOD_S and self._send_pending(channel):
                sent = now
            data = channel.read(REPORT_SIZE, READ_MS)
            if data:
                heard = now
                for message in reader.feed(bytes(data)):
                    self._tell(run_id, message)
            elif now - heard > SILENCE_S:
                raise OSError("o aro parou de responder")
        self._send_pending(channel)        # o último ajuste, se o app fechou logo depois dele

    def _send_pending(self, channel) -> bool:
        with self._lock:
            lines = self._lines + set_lines(self._sets)
            self._lines, self._sets = [], {}
        for line in lines:
            if channel.write(report(line)) < 0:
                raise OSError("o aro não aceitou os dados")
        return bool(lines)
