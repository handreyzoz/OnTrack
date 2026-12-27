"""Manda cores para os LEDs do aro e do iFlag, pelo mesmo canal e no mesmo formato do SimHub
(firmware/aro-usb/PROTOCOLO.md). O equipamento não sabe quem está mandando: só um programa pode por vez.
"""

import threading
import time

from PySide6.QtCore import QObject

from . import OwnKnown, hid_link

LED_PAGE = 0xFF00        # página de uso dos LEDs
REPORT_ID, REPORT_SIZE = 0x68, 64
PER_REPORT = 20          # cores que cabem num relatório
PART, DRAW, LEAVE = 0, 1, 3      # ainda falta um pedaço, desenhe, e não vou mandar mais
REPEAT_S = 2.0           # sem nada por 6 s, o equipamento acha que o programa fechou


def open_channel(known: OwnKnown):
    """O canal dos LEDs, ou None se o equipamento não estiver no USB ou não abrir."""
    return hid_link.open_channel(known.vid, known.pid, lambda info: info["usage_page"] == LED_PAGE)


def reports(colors: bytes | None) -> list[bytes]:
    """Um quadro (vermelho, verde e azul de cada LED) em relatórios. None: larga os LEDs."""
    if not colors:
        return [_report(0, LEAVE, b"")]
    size = 3 * PER_REPORT
    parts = [colors[i:i + size] for i in range(0, len(colors), size)]
    return [_report(i * PER_REPORT, DRAW if part is parts[-1] else PART, part) for i, part in enumerate(parts)]


def _report(first: int, what: int, colors: bytes) -> bytes:
    return (bytes([REPORT_ID, first, len(colors) // 3, what]) + colors).ljust(REPORT_SIZE, b"\0")


class LightLink(hid_link.HidLink):
    def __init__(self, parent: QObject | None, opener):
        super().__init__(parent, opener)
        self._wanted: bytes | None = None
        self._news = threading.Event()

    # ---------- na thread da tela ----------

    def show(self, colors: bytes | None):
        """O quadro de agora. Se a thread se atrasar, vale só o último. None: larga os LEDs."""
        if colors != self._wanted:
            self._wanted = colors
            self._news.set()

    def stop(self):
        """Larga os LEDs e fecha."""
        self._stop.set()
        self._news.set()
        super().stop()

    # ---------- na thread do equipamento ----------

    def _talk(self, channel, tell, stop: threading.Event):
        shown, sent = None, 0.0
        while True:
            self._news.clear()           # antes de olhar: o que chegar a partir daqui acorda a espera
            if stop.is_set():
                break
            wanted, now = self._wanted, time.monotonic()
            if wanted != shown or wanted and now - sent >= REPEAT_S:
                self._send(channel, wanted)
                shown, sent = wanted, now
            self._news.wait(REPEAT_S)
        if shown:
            self._send(channel, None)

    def _send(self, channel, colors: bytes | None):
        for data in reports(colors):
            if channel.write(data) < 0:
                raise OSError("não aceitou os dados")
