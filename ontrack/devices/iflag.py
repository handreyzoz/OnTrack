"""O iFlag (firmware/iflag) como equipamento: o painel de LEDs 8x8 com as bandeiras e marchas do SimHub.

As imagens são sempre do SimHub, que fala direto com ele. Aqui ficam os ajustes, o teste e o firmware.
"""

from functools import partial

from PySide6.QtCore import QObject

from ..settings import CHOICE, TOGGLE
from . import IFLAG
from .demo_link import DemoLink
from .ontrack_device import OnTrackDevice, param, since

_param = partial(param, IFLAG)

# Faixas e padrões do PROTOCOLO.md
BRIGHT = _param("bright", "Brilho máximo", "Vale para tudo, e o brilho do SimHub vale em cima deste. Uma bandeira que enche o "
                "painel fica mais fraca, para caber na energia do USB.", 0, 100, 30, "%")
IDLE = _param("idle", "Animação", "O que o painel mostra enquanto o SimHub não manda imagens.", 0, 13, 13, kind=CHOICE,
              choices=[("Apagado", 0), ("OnTrack", 13), ("Arco-íris", 1), ("Cor fixa", 2), ("Pista", 3), ("Chuva", 4), ("Ondas", 5),
                       ("Cobrinha", 6), ("Quadriculada", 7), ("Brasil", 8), ("Contagem", 9), ("Fogo", 10), ("Plasma", 11),
                       ("Coração", 12)], choice_if=since(("1.1.0", 3), ("1.2.0", 13)))
IDLEBR = _param("idlebr", "Brilho da espera", "Em % do brilho máximo.", 0, 100, 50, "%",
                enabled_if=lambda v: v.get(IDLE.key) != 0)
COLOR = tuple(_param(c, "Cor da espera", "", 0, 255, d) for c, d in (("idler", 0), ("idleg", 80), ("idleb", 255)))
ROT = _param("rot", "Girar", "Se o F aparece deitado ou de cabeça para baixo.", 0, 3, 0, kind=CHOICE,
             choices=[("Sem giro", 0), ("90°", 1), ("180°", 2), ("270°", 3)])
FLIP = _param("flip", "Espelhar", "Se o F aparece ao contrário, como num espelho.", 0, 1, 0, kind=TOGGLE)
ZIGZAG = _param("zigzag", "Linhas em zigue-zague", "Se o F aparece embaralhado: em alguns painéis, uma linha de LEDs vai e a "
                "seguinte volta.", 0, 1, 0, kind=TOGGLE)

DEMO_INFO = {"fw": "1.2.1", "model": "iflag", "name": "OnTrack iFlag", "leds": 64, "boot": 1}


class IFlagDevice(OnTrackDevice):
    PARAMS = {p.cmd: p for p in (BRIGHT, IDLE, IDLEBR, *COLOR, ROT, FLIP, ZIGZAG)}
    COLORED = range(2, 7)
    TEST_MS = 12500

    def __init__(self, parent: QObject | None = None, link=None, update_link=None):
        super().__init__(IFLAG, partial(DemoLink, DEMO_INFO, {cmd: p.default for cmd, p in self.PARAMS.items()}),
                         parent, link, update_link)
