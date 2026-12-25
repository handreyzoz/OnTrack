"""Telas do aro OnTrack: os botões ao vivo e os LEDs."""

from PySide6.QtCore import QObject, QPointF, QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (QColorDialog, QFrame, QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from ..board import CONNECTED
from ..devices import rim
from ..devices.rim import RimDevice
from . import formula_wheel, icons, theme
from .device_view import DeviceView
from .pages import Page, grid_of
from .theme import qc
from .widgets import SettingCard, card, label, section

# Onde fica cada botão na foto (1024 x 1024), na ordem dos números. Vale para a montagem do
# firmware/aro-usb/src/config.h: 2 borboletas, 4 botões e 2 encoders. É o mesmo desenho da aba do SimHub.
SPOTS = ((795, 472), (228, 472), (290, 324), (326, 289), (697, 289), (733, 324), (318, 675), (706, 675),
         (233, 675), (403, 675), (621, 675), (791, 675))
SPOT_R = 24
SWATCHES = ("#FF0000", "#FF5000", "#FFB400", "#00FF00", "#00C8FF", "#0050FF", "#8C00FF", "#FF0078", "#FFFFFF")


class ButtonGlow(QObject):
    """O brilho de cada botão, de 0 a 1. Apaga devagar, para dar para ver um toque curto de encoder."""

    changed = Signal()
    FADE_MS, FRAME_MS = 350, 16

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.levels: list[float] = []
        self._pressed = 0
        self._timer = QTimer(self, interval=self.FRAME_MS, timeout=self._fade)

    def set_count(self, count: int):
        if count != len(self.levels):
            self.levels = [0.0] * count
            self.changed.emit()

    def set_pressed(self, pressed: int):
        self._pressed = pressed
        for i in range(len(self.levels)):
            if pressed >> i & 1:
                self.levels[i] = 1.0
        self._timer.start()
        self.changed.emit()

    def _fade(self):
        step = self.FRAME_MS / self.FADE_MS
        busy = False
        for i, level in enumerate(self.levels):
            if level and not self._pressed >> i & 1:
                self.levels[i] = max(0.0, level - step)
                busy = True
        if busy:
            self.changed.emit()
        else:
            self._timer.stop()


def _lamp(p: QPainter, c: QPointF, r: float, number: int, level: float):
    if level:
        halo = QRadialGradient(c, r * 2)
        halo.setColorAt(0.4, qc(theme.ACCENT_HI, round(150 * level)))
        halo.setColorAt(1, qc(theme.ACCENT_HI, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, r * 2, r * 2)
    off, on = QColor(theme.INPUT), QColor(theme.ACCENT_HI)
    p.setBrush(QColor.fromRgbF(*(a + (b - a) * level for a, b in zip(off.getRgbF()[:3], on.getRgbF()[:3]))))
    p.setPen(QPen(qc("#FFFFFF" if level > 0.5 else theme.MUTED), r * 0.09))
    p.drawEllipse(c, r, r)
    f = QFont(p.font())
    f.setPixelSize(max(1, round(r * 1.08)))
    f.setBold(True)
    p.setFont(f)
    p.setPen(qc("#FFFFFF" if level else theme.TEXT))
    p.drawText(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, str(number))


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
                _lamp(p, QPointF(x * k, y * k), SPOT_R * k, i + 1, self.glow.levels[i])


class LampList(QWidget):
    """Número e nome de cada botão, acendendo junto com a foto."""

    ROW, R = 30, 11

    def __init__(self, glow: ButtonGlow):
        super().__init__()
        self.glow = glow
        self.names: list[str] = []
        self.setMinimumWidth(210)
        glow.changed.connect(self.update)

    def set_names(self, names: list[str]):
        self.names = names
        self.setMinimumHeight(self.ROW * len(names))
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = QFont(self.font())
        base.setPixelSize(13)
        for i, (name, level) in enumerate(zip(self.names, self.glow.levels)):
            y = self.ROW * (i + 0.5)
            p.setFont(base)
            _lamp(p, QPointF(self.R + 3, y), self.R, i + 1, level)
            p.setFont(base)
            p.setPen(qc(theme.TEXT if level else theme.MUTED))
            p.drawText(QRectF(2 * self.R + 16, y - self.ROW / 2, self.width(), self.ROW),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)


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


class ColorCard(QFrame):
    """Cor do cometa e da cor fixa."""

    def __init__(self, device: RimDevice):
        super().__init__()
        self.setObjectName("card")
        self.device = device
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 14, 14)
        lay.setSpacing(4)
        head = QHBoxLayout()
        head.addWidget(label("Cor da espera", "cardTitle"))
        head.addStretch()
        self.current = label()
        self.current.setFixedSize(46, 22)
        head.addWidget(self.current)
        lay.addLayout(head)
        lay.addWidget(label("Usada no cometa e na cor fixa.", "cardHelp", wrap=True))
        lay.addSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.buttons: list[QPushButton] = []
        for color in SWATCHES:
            b = QPushButton()
            b.setFixedSize(26, 26)
            b.setToolTip(color)
            b.setAccessibleName(f"Cor {color}")
            b.setStyleSheet(f"QPushButton {{ background: {color}; border: 1px solid {theme.BORDER_HI}; border-radius: 13px; padding: 0; }}"
                            f"QPushButton:hover {{ border: 2px solid {theme.TEXT}; }}"
                            f"QPushButton:disabled {{ background: {theme.INPUT}; }}")
            b.clicked.connect(lambda _=False, c=color: self._set(QColor(c)))
            row.addWidget(b)
            self.buttons.append(b)
        row.addStretch()
        lay.addLayout(row)
        lay.addSpacing(4)
        other = QPushButton("Outra cor…")
        other.setObjectName("preset")
        other.clicked.connect(self._pick)
        lay.addWidget(other, 0, Qt.AlignmentFlag.AlignLeft)
        self.buttons.append(other)
        lay.addStretch()
        for b in self.buttons:
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        device.value_changed.connect(lambda *_: self._refresh())
        device.state_changed.connect(lambda _: self._refresh())
        self._refresh()

    def _color(self) -> QColor:
        return QColor(*(self.device.values.get(p.key, 0) for p in rim.COLOR))

    def _set(self, color: QColor):
        for p, value in zip(rim.COLOR, (color.red(), color.green(), color.blue())):
            self.device.set_value(p.key, value)

    def _pick(self):
        color = QColorDialog.getColor(self._color(), self, "Cor da espera")
        if color.isValid():
            self._set(color)

    def _refresh(self):
        d = self.device
        usable = d.state == CONNECTED and rim.COLOR[0].key in d.values and d.values.get(rim.IDLE.key, 0) >= 2
        for b in self.buttons:
            b.setEnabled(usable)
        shown = self._color().name() if usable else theme.INPUT
        self.current.setStyleSheet(f"background: {shown}; border: 1px solid {theme.BORDER_HI}; border-radius: 11px;")


class LedsPage(Page):
    title = "LEDs"
    subtitle = "Vale na hora e fica gravado no aro. As cores durante o jogo são do SimHub."

    def __init__(self, device: RimDevice):
        super().__init__()
        self.body.addWidget(section("Barra de LEDs"))
        test = card()
        tl = QHBoxLayout(test)
        tl.setContentsMargins(18, 14, 18, 14)
        tl.setSpacing(14)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(label("Testar LEDs", "cardTitle"))
        texts.addWidget(label("Enche de branco da esquerda para a direita e pisca vermelho 1 vez, verde 2 e azul 3.",
                              "cardHelp", wrap=True))
        tl.addLayout(texts, 1)
        self.test_btn = QPushButton("  Testar")
        self.test_btn.setIcon(icons.icon("play", theme.TEXT, 14))
        self.test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_btn.clicked.connect(self._test)
        tl.addWidget(self.test_btn)
        test.full_row = True
        self.body.addLayout(grid_of([SettingCard(rim.BRIGHT, device), SettingCard(rim.LEDREV, device), test]))

        self.body.addSpacing(10)
        self.body.addWidget(section("Em espera (sem jogo)"))
        self.simhub_lbl = label("O SimHub está mandando as cores agora: a espera aparece quando ele parar.", "muted", wrap=True)
        self.body.addWidget(self.simhub_lbl)
        self.simhub_lbl.hide()
        self.body.addLayout(grid_of([SettingCard(rim.IDLE, device), ColorCard(device), SettingCard(rim.IDLEBR, device)]))
        self.body.addStretch()

        self._device = device
        self._testing = QTimer(self, singleShot=True, interval=9000, timeout=lambda: self.test_btn.setEnabled(True))
        device.simhub_changed.connect(self.simhub_lbl.setVisible)

    def _test(self):
        self._device.test_leds()
        self.test_btn.setEnabled(False)      # o teste dura uns 9 s
        self._testing.start()


class RimOffline(QWidget):
    """Aparece enquanto o aro não responde."""

    def __init__(self, device: RimDevice):
        super().__init__()
        self.device = device
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 32, 32, 32)
        lay.setSpacing(10)
        lay.addStretch(1)
        art = label()
        art.setPixmap(icons.pixmap("usb", theme.ACCENT, 64, 1.4))
        self.title_lbl = label("", "pageTitle")
        self.text_lbl = label("", "pageSub", wrap=True)
        for w in (art, self.title_lbl, self.text_lbl):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(w)
        lay.addStretch(2)
        device.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        if self.device.present:
            self.title_lbl.setText("Conectando ao aro…")
            self.text_lbl.setText("Ele está no USB. Se demorar, tire e ponha o cabo.")
        else:
            self.title_lbl.setText("Ligue o seu aro")
            self.text_lbl.setText("Encaixe o aro na base ou ligue o cabo USB dele. Ele é encontrado sozinho.")


class RimView(DeviceView):
    def __init__(self, device: RimDevice, prefs: QSettings):
        super().__init__(prefs, "rim_page", RimOffline(device), [
            ("Botões", "buttons", ButtonsPage(device)),
            ("LEDs", "leds", LedsPage(device)),
        ])
        self.device = device
        self.firmware_lbl = label("", "faint")
        self.bar.addWidget(self.firmware_lbl)
        device.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        on = self.device.state == CONNECTED
        self.firmware_lbl.setText(self.device.detail if on else "")
        if on != self._ready:
            self.set_ready(on)
