"""Tela do aro OnTrack: os botões ao vivo, os LEDs e o firmware."""

from PySide6.QtCore import QPointF, QSettings
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..devices import rim
from ..devices.rim import RimDevice
from . import formula_wheel
from .buttons_page import ButtonsPage
from .lamps import ButtonGlow, draw_lamp
from .leds_page import LedsPage
from .ontrack_view import OnTrackView

# Onde fica cada botão na foto (1024 x 1024), na ordem dos números. Vale para a montagem do
# firmware/aro-usb/src/config.h: 2 borboletas, 4 botões e 2 encoders. É o mesmo desenho da aba do SimHub.
SPOTS = ((795, 472), (228, 472), (290, 324), (326, 289), (697, 289), (733, 324), (318, 675), (706, 675),
         (233, 675), (403, 675), (621, 675), (791, 675))
SPOT_R = 24


class RimPicture(QWidget):
    """A foto do aro, com cada botão acendendo no lugar dele."""

    def __init__(self, glow: ButtonGlow):
        super().__init__()
        self.glow = glow
        self.setMinimumSize(280, 280)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        glow.changed.connect(self.update)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        k = side / 1024
        p.translate((self.width() - side) / 2, (self.height() - side) / 2)
        if formula_wheel.photo(formula_wheel.RIM_PATH):
            p.drawPixmap(QPointF(0, 0), formula_wheel.photo_pixmap(formula_wheel.RIM_PATH, k, self.devicePixelRatioF()))
        if len(self.glow.levels) == len(SPOTS):     # outra montagem: a lista do lado mostra os botões
            for i, (x, y) in enumerate(SPOTS):
                draw_lamp(p, QPointF(x * k, y * k), SPOT_R * k, i + 1, self.glow.levels[i])


class RimView(OnTrackView):
    def __init__(self, device: RimDevice, prefs: QSettings):
        leds = LedsPage(device, "Barra de LEDs", "Enche de branco da esquerda para a direita e pisca vermelho 1 vez, verde 2 e azul 3.",
                        "Em espera (sem jogo)", extras=(rim.LEDREV,))
        buttons = ButtonsPage(device, "Aperte um botão no aro: ele acende aqui. Os números são os mesmos do jogo.", RimPicture,
                              (rim.ENCMS, rim.DEBOUNCE))
        super().__init__(device, prefs, "rim_page", "Ligue o seu aro", "Encaixe o aro na base ou ligue o cabo USB dele. Ele é encontrado sozinho.",
                         [("Botões", "buttons", buttons), ("LEDs", "leds", leds)])
