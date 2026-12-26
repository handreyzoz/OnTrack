"""Tela do iFlag: o brilho e a espera, a posição da imagem no painel e o firmware."""

from PySide6.QtCore import QPointF, QRectF, QSettings, Qt
from PySide6.QtGui import QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..devices import iflag
from ..devices.iflag import IFlagDevice
from . import theme
from .leds_page import LedsPage, TestButton
from .ontrack_view import OnTrackView
from .pages import Page
from .theme import qc
from .widgets import SettingCard, card, label

# O F do teste, igual ao do firmware/iflag/src/leds.cpp: uma linha por byte, com o ponto da esquerda no bit mais alto
LETTER = (0x7E, 0x60, 0x60, 0x7C, 0x60, 0x60, 0x60, 0x00)
SIDE = len(LETTER)


class LetterPicture(QWidget):
    """O painel com o F de pé, como ele tem que aparecer no teste."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(200, 200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height(), 300) - 2
        p.translate((self.width() - side) / 2, (self.height() - side) / 2)
        p.setPen(QPen(qc(theme.BORDER_HI), 1.5))
        p.setBrush(qc(theme.BG))
        p.drawRoundedRect(QRectF(0, 0, side, side), side * 0.07, side * 0.07)
        cell = side / (SIDE + 0.8)
        p.translate(cell * 0.4, cell * 0.4)
        p.setPen(Qt.PenStyle.NoPen)
        for y, row in enumerate(LETTER):
            for x in range(SIDE):
                c = QPointF((x + 0.5) * cell, (y + 0.5) * cell)
                if row << x & 0x80:
                    halo = QRadialGradient(c, cell * 0.75)
                    halo.setColorAt(0.3, qc(theme.GREEN, 120))
                    halo.setColorAt(1, qc(theme.GREEN, 0))
                    p.setBrush(halo)
                    p.drawEllipse(c, cell * 0.75, cell * 0.75)
                    p.setBrush(qc(theme.GREEN))
                else:
                    p.setBrush(qc(theme.INPUT))
                p.drawEllipse(c, cell * 0.32, cell * 0.32)


class PositionPage(Page):
    title = "Posição"
    subtitle = "Só mexa aqui se a imagem não ficar de pé. No SimHub, deixe a rotação em zero."

    def __init__(self, device: IFlagDevice):
        super().__init__()
        row = QHBoxLayout()
        row.setSpacing(14)
        expected = card()
        lay = QVBoxLayout(expected)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(label("Como tem que ficar", "cardTitle"))
        lay.addWidget(label("Clique em Testar e olhe o painel de frente. Os pontos acendem um por um, e depois aparece um F verde: ele "
                            "tem que estar igual a este.", "cardHelp", wrap=True))
        lay.addWidget(LetterPicture(), 1)
        self.test_btn = TestButton(device)
        lay.addWidget(self.test_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        row.addWidget(expected, 1)
        settings = QVBoxLayout()
        settings.setSpacing(14)
        for p in (iflag.ROT, iflag.FLIP, iflag.ZIGZAG):
            settings.addWidget(SettingCard(p, device))
        settings.addStretch()
        row.addLayout(settings, 1)
        self.body.addLayout(row)
        self.body.addStretch()


class IFlagView(OnTrackView):
    def __init__(self, device: IFlagDevice, prefs: QSettings):
        leds = LedsPage(device, "Painel", "Acende ponto por ponto, mostra um F verde e pisca vermelho 1 vez, verde 2 e azul 3.",
                        "Em espera (sem o SimHub)", "Usada na cor fixa.")
        super().__init__(device, prefs, "iflag_page", "Ligue o seu iFlag", "Ligue o cabo USB dele. Ele é encontrado sozinho.",
                         [("LEDs", "leds", leds), ("Posição", "panel", PositionPage(device))])
