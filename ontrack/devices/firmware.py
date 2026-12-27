"""O firmware do aro, do iFlag e da button box: o arquivo e como ele é gravado pelo USB.

Segue a seção "Atualização" do firmware/aro-usb/PROTOCOLO.md. O começo do firmware só é trocado no
fim, com o resto já conferido: se o cabo soltar no meio, o equipamento volta para o modo de atualização.
"""

import os
import struct
import threading
import time
import zlib
from dataclasses import dataclass

from PySide6.QtCore import QObject

from . import OwnKnown, hid_link

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "assets")

HEADER_AT, CRC_AT, HEADER_END = 0x1C, 0x20, 0x2C      # cabeçalho no src/image.h do firmware

REPORT_ID, REPORT_SIZE, DATA_SIZE = 1, 64, 56
CMD_START, CMD_DATA, CMD_FINISH, CMD_RUN = 2, 3, 4, 5
OK, OUT_OF_ORDER = 0, 2
ANSWER_S = 4.0           # a button box apaga a memória em blocos grandes: até 2 s sem responder
RESTARTING = 100         # percentual que quer dizer: gravado e conferido, está reiniciando


@dataclass(frozen=True)
class Firmware:
    image: bytes
    version: str


def bundled_path(known: OwnKnown) -> str:
    """O que vem com o OnTrack, feito pelo `pio run`: o aro.bin da aba do SimHub ou o firmware.bin do iFlag."""
    return os.path.join(ASSETS, f"{known.key}-firmware.bin")


def parse(data: bytes, magic: bytes) -> Firmware | None:
    """Confere o arquivo do mesmo jeito que o equipamento vai conferir. None se não for um firmware inteiro dele."""
    if len(data) <= HEADER_END or len(data) % 4:
        return None
    size, crc, found, version = struct.unpack_from("<II4sI", data, HEADER_AT)
    if found != magic or size != len(data) or crc != zlib.crc32(data[:CRC_AT] + data[CRC_AT + 4:]):
        return None
    return Firmware(bytes(data), f"{version >> 16}.{version >> 8 & 255}.{version & 255}")


def read(path: str, magic: bytes) -> Firmware | None:
    try:
        with open(path, "rb") as f:
            return parse(f.read(1 << 20), magic)
    except OSError:
        return None


class Refused(Exception):
    """Ele respondeu que não. Tentar de novo com o mesmo arquivo não adianta."""

    def __init__(self, status: int):
        super().__init__(f"código {status}")
        self.status = status


def _ask(channel, command: int, body: bytes = b"") -> tuple[int, int]:
    """Manda um comando e devolve a resposta: o resultado e a próxima posição esperada."""
    if channel.write((bytes([REPORT_ID, command]) + body).ljust(REPORT_SIZE, b"\0")) < 0:
        raise OSError("saiu do USB")
    end = time.monotonic() + ANSWER_S
    while (left := end - time.monotonic()) > 0:
        answer = bytes(channel.read(REPORT_SIZE, max(1, int(left * 1000))))
        if len(answer) >= 21 and answer[1] == command:
            return answer[2], struct.unpack_from("<I", answer, 5)[0]
    raise OSError("parou de responder")


def _check(status: int):
    if status != OK:
        raise Refused(status)


def send(channel, image: bytes, tell, stop: threading.Event):
    """Grava o firmware num equipamento que está no modo de atualização. `tell` recebe o percentual."""
    _check(_ask(channel, CMD_START, struct.pack("<I", len(image)))[0])
    at, shown = 0, -1
    while at < len(image):
        if stop.is_set():
            return
        part = image[at:at + DATA_SIZE]
        status, following = _ask(channel, CMD_DATA, struct.pack("<IB", at, len(part)) + part)
        if status == OUT_OF_ORDER and following == at:
            raise OSError("perdeu o começo da gravação")      # reiniciou no meio: começa de novo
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
        pass             # já está gravado; ele pode ter reiniciado antes de a resposta chegar
    tell(RESTARTING)


class UpdateLink(hid_link.HidLink):
    """Espera o equipamento aparecer no modo de atualização e grava. Se a conexão cair no meio, começa de novo.

    Mensagens: o percentual, até RESTARTING, ou um Refused. Depois da última, quem criou chama stop().
    """

    def __init__(self, firmware: Firmware, parent: QObject | None, opener):
        super().__init__(parent, opener)
        self._image = firmware.image

    def _talk(self, channel, tell, stop: threading.Event):
        try:
            send(channel, self._image, tell, stop)
        except Refused as e:
            tell(e)
        stop.wait()
