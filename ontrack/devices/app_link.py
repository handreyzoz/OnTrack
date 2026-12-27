"""Conversa com o aro, o iFlag e a button box pelo canal do OnTrack (firmware/aro-usb/PROTOCOLO.md).

É o mesmo canal que a aba do aro no SimHub usa: os dois podem ficar abertos juntos.
"""

import json
import threading
import time

from PySide6.QtCore import QObject

from . import OwnKnown, hid_link

APP_PAGE = 0xFF01        # página de uso do canal do OnTrack
REPORT_ID, REPORT_SIZE, CHUNK = 1, 64, 62
MAX_LINE = 1024

READ_MS = 20             # quanto cada leitura espera; é também o atraso máximo de um envio
SEND_PERIOD_S = 0.1      # arrastar um slider vira no máximo 10 mensagens por segundo
SILENCE_S = 7.0          # ele manda o estado a cada 5 s; passou disso, travou

HELLO = ('{"get":"info"}', '{"get":"config"}', '{"get":"state"}')


def open_channel(known: OwnKnown):
    """O canal do OnTrack no equipamento, ou None se ele não estiver no USB ou não abrir."""
    return hid_link.open_channel(known.vid, known.pid, lambda info: info["usage_page"] == APP_PAGE)


def report(text: str) -> bytes:
    """Uma linha num relatório. Tem que caber inteira: o firmware junta o que chega de todos os programas,
    e uma linha partida poderia se misturar com a da aba do SimHub."""
    data = text.encode() + b"\n"
    if len(data) > CHUNK:
        raise ValueError(f"mensagem grande demais: {text}")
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
                continue         # linha cortada: ele já estava mandando quando o canal abriu
            if isinstance(message, dict):
                out.append(message)
        return out


class AppLink(hid_link.HidLink):
    def __init__(self, parent: QObject | None, opener):
        super().__init__(parent, opener)
        self._lock = threading.Lock()
        self._sets: dict[str, int] = {}
        self._lines: list[str] = []
        self._shows: dict[str, str] = {}

    # ---------- na thread da tela ----------

    def set(self, key: str, value: int):
        """Muda um ajuste. Mudanças seguidas do mesmo ajuste viram uma só."""
        with self._lock:
            self._sets[key] = value

    def test_leds(self):
        with self._lock:
            self._lines.append('{"test":"leds"}')

    def hide(self, combos: list[int]):
        """Só o aro: as combinações de botões que ele não deve mostrar ao jogo."""
        line = json.dumps({"hide": combos}, separators=(",", ":"))
        with self._lock:
            self._lines = [text for text in self._lines if not text.startswith('{"hide"')] + [line]

    def here(self, on: bool):
        """Só a button box: o app está aberto e obedece aos botões dela, ou está fechando."""
        with self._lock:
            self._lines = [text for text in self._lines if not text.startswith('{"app"')] + ['{"app":%d}' % on]

    def show(self, key: str, line: str):
        """Só a button box: um pedaço da tela ou uma tecla dela. Se o anterior do mesmo `key` ainda não saiu, este vai no lugar."""
        with self._lock:
            self._shows.pop(key, None)
            self._shows[key] = line

    def request_update(self):
        """Ele grava os ajustes, sai do USB e volta no modo de atualização."""
        with self._lock:
            self._lines.append('{"update":1}')

    # ---------- na thread do equipamento ----------

    def _opened(self):
        with self._lock:
            self._sets.clear()
            self._shows.clear()
            self._lines[:] = HELLO

    def _talk(self, channel, tell, stop: threading.Event):
        reader = LineReader()
        heard = time.monotonic()
        sent = heard - SEND_PERIOD_S
        while not stop.is_set():
            now = time.monotonic()
            if now - sent >= SEND_PERIOD_S and self._send_pending(channel):
                sent = now
            self._send_shows(channel)      # sem esperar: a tela tem que acompanhar o dedo
            data = channel.read(REPORT_SIZE, READ_MS)
            if data:
                heard = now
                for message in reader.feed(bytes(data)):
                    tell(message)
            elif now - heard > SILENCE_S:
                raise OSError("parou de responder")
        self._send_pending(channel)        # o último ajuste, se o app fechou logo depois dele

    def _send_shows(self, channel):
        with self._lock:
            lines, self._shows = list(self._shows.values()), {}
        for line in lines:
            if channel.write(report(line)) < 0:
                raise OSError("não aceitou os dados")

    def _send_pending(self, channel) -> bool:
        with self._lock:
            lines = set_lines(self._sets) + self._lines      # os ajustes antes: um pedido pode reiniciar ele
            self._lines, self._sets = [], {}
        for line in lines:
            if channel.write(report(line)) < 0:
                raise OSError("não aceitou os dados")
        return bool(lines)
