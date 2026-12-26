"""O firmware do aro OnTrack: o arquivo e como ele é gravado pelo USB.

Segue a seção "Atualização" do firmware/aro-usb/PROTOCOLO.md. O aro só troca o começo do firmware no
fim, com o resto já conferido: se o cabo soltar no meio, ele volta para o modo de atualização.
"""

import os
import struct
import threading
import time
import zlib
from dataclasses import dataclass

from PySide6.QtCore import QObject

from . import RIM_UPDATE, hid_link

# O mesmo arquivo que vai dentro da aba do SimHub: firmware/aro-usb/simhub/firmware/aro.bin, feito pelo pio run
BUNDLED_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "assets", "aro-firmware.bin")

HEADER_AT, CRC_AT, HEADER_END = 0x1C, 0x20, 0x2C      # cabeçalho no src/image.h do firmware
MAGIC = b"OTA1"

REPORT_ID, REPORT_SIZE, DATA_SIZE = 1, 64, 56
CMD_START, CMD_DATA, CMD_FINISH, CMD_RUN = 2, 3, 4, 5
OK, OUT_OF_ORDER = 0, 2
REFUSED = {1: "o firmware não cabe no aro", 3: "o aro não reconheceu o firmware", 4: "a memória do aro não gravou"}
ANSWER_S = 2.0
RESTARTING = 100         # percentual que quer dizer: gravado e conferido, o aro está reiniciando


@dataclass(frozen=True)
class Firmware:
    image: bytes
    version: str


def parse(data: bytes) -> Firmware | None:
    """Confere o arquivo do mesmo jeito que o aro vai conferir. None se não for um firmware inteiro dele."""
    if len(data) <= HEADER_END or len(data) % 4:
        return None
    size, crc, magic, version = struct.unpack_from("<II4sI", data, HEADER_AT)
    if magic != MAGIC or size != len(data) or crc != zlib.crc32(data[:CRC_AT] + data[CRC_AT + 4:]):
        return None
    return Firmware(bytes(data), f"{version >> 16}.{version >> 8 & 255}.{version & 255}")


def read(path: str) -> Firmware | None:
    try:
        with open(path, "rb") as f:
            return parse(f.read(1 << 20))
    except OSError:
        return None


class Refused(Exception):
    """O aro respondeu que não. Tentar de novo com o mesmo arquivo não adianta."""


def _ask(channel, command: int, body: bytes = b"") -> tuple[int, int]:
    """Manda um comando e devolve a resposta: o resultado e a próxima posição esperada."""
    if channel.write((bytes([REPORT_ID, command]) + body).ljust(REPORT_SIZE, b"\0")) < 0:
        raise OSError("o aro saiu do USB")
    end = time.monotonic() + ANSWER_S
    while (left := end - time.monotonic()) > 0:
        answer = bytes(channel.read(REPORT_SIZE, max(1, int(left * 1000))))
        if len(answer) >= 21 and answer[1] == command:
            return answer[2], struct.unpack_from("<I", answer, 5)[0]
    raise OSError("o aro parou de responder")


def _check(status: int):
    if status != OK:
        raise Refused(REFUSED.get(status, f"o aro recusou (código {status})"))


def send(channel, image: bytes, tell, stop: threading.Event):
    """Grava o firmware num aro que está no modo de atualização. `tell` recebe o percentual."""
    _check(_ask(channel, CMD_START, struct.pack("<I", len(image)))[0])
    at, shown = 0, -1
    while at < len(image):
        if stop.is_set():
            return
        part = image[at:at + DATA_SIZE]
        status, following = _ask(channel, CMD_DATA, struct.pack("<IB", at, len(part)) + part)
        if status == OUT_OF_ORDER and following == at:
            raise OSError("o aro perdeu o começo da gravação")      # reiniciou no meio: começa de novo
        if status != OUT_OF_ORDER:                                  # fora de ordem: continua de onde ele disser
            _check(status)
        at = following
        percent = min(RESTARTING - 1, at * RESTARTING // len(image))
        if percent != shown:
            shown = percent
            tell(percent)
    _check(_ask(channel, CMD_FINISH)[0])
    try:
        _check(_ask(channel, CMD_RUN)[0])
    except OSError:
        pass             # já está gravado; o aro pode ter reiniciado antes de a resposta chegar
    tell(RESTARTING)


class UpdateLink(hid_link.HidLink):
    """Espera o aro aparecer no modo de atualização e grava. Se a conexão cair no meio, começa de novo.

    Mensagens: o percentual, até RESTARTING, ou um Refused. Depois da última, quem criou chama stop().
    """

    def __init__(self, firmware: Firmware, parent: QObject | None = None, opener=None):
        super().__init__(parent, opener or (lambda: hid_link.open_channel(
            RIM_UPDATE.vid, RIM_UPDATE.pid, lambda info: True)))
        self._image = firmware.image

    def _talk(self, channel, tell, stop: threading.Event):
        try:
            send(channel, self._image, tell, stop)
        except Refused as e:
            tell(e)
        stop.wait()
