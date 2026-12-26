"""Tela do aro OnTrack: os botões ao vivo, os LEDs e o firmware."""

from PySide6.QtCore import QPointF, QSettings
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..devices import rim
from ..devices.rim import RimDevice
from . import formula_wheel
from .lamps import ButtonGlow, LampList, draw_lamp
from .leds_page import LedsPage
from .ontrack_view import OnTrackView
from .pages import Page, grid_of
from .widgets import SettingCard, card, label, section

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


class ButtonsPage(Page):
    title = "Botões"
    subtitle = "Aperte um botão no aro: ele acende aqui. Os números são os mesmos do jogo."

    def __init__(self, device: RimDevice):
        super().__init__()
        self.device = device
        self.glow = ButtonGlow(self)
        top = QHBoxLayout()
        top.setSpacing(14)
        photo = card()
        pl = QVBoxLayout(photo)
        pl.setContentsMargins(18, 18, 18, 18)
        pl.addWidget(RimPicture(self.glow))
        top.addWidget(photo, 6)
        names = card()
        nl = QVBoxLayout(names)
        nl.setContentsMargins(18, 16, 18, 16)
        nl.setSpacing(10)
        nl.addWidget(label("Botões", "cardTitle"))
        self.list = LampList(self.glow)
        nl.addWidget(self.list)
        nl.addStretch()
        top.addWidget(names, 4)
        self.body.addLayout(top, 1)
        self.body.addWidget(section("Ajustes"))
        self.body.addLayout(grid_of([SettingCard(rim.ENCMS, device), SettingCard(rim.DEBOUNCE, device)]))

        device.info_changed.connect(self._on_info)
        device.pressed_changed.connect(self.glow.set_pressed)
        self._on_info()

    def _on_info(self):
        names = self.device.buttons
        self.glow.set_count(len(names))
        self.list.set_names(names)


class RimView(OnTrackView):
    def __init__(self, device: RimDevice, prefs: QSettings):
        leds = LedsPage(device, "Barra de LEDs", "Enche de branco da esquerda para a direita e pisca vermelho 1 vez, verde 2 e azul 3.",
                        "Em espera (sem jogo)", "Usada no cometa e na cor fixa.", extras=(rim.LEDREV,))
        super().__init__(device, prefs, "rim_page", "Ligue o seu aro", "Encaixe o aro na base ou ligue o cabo USB dele. Ele é encontrado sozinho.",
                         [("Botões", "buttons", ButtonsPage(device)), ("LEDs", "leds", leds)])
