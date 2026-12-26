"""Aba LEDs do aro e do iFlag: brilho, teste e o que aparece sem jogo."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QFrame, QHBoxLayout, QPushButton, QVBoxLayout

from ..board import CONNECTED
from ..devices.ontrack_device import OnTrackDevice
from ..settings import Param
from . import icons, theme
from .pages import Page, grid_of
from .widgets import SettingCard, card, label, section

SWATCHES = ("#FF0000", "#FF5000", "#FFB400", "#00FF00", "#00C8FF", "#0050FF", "#8C00FF", "#FF0078", "#FFFFFF")


class ColorCard(QFrame):
    """A cor das esperas que usam uma: na lista de animações, da segunda em diante."""

    def __init__(self, device: OnTrackDevice, help: str):
        super().__init__()
        self.setObjectName("card")
        self.device = device
        self.params = [device.PARAMS[c] for c in ("idler", "idleg", "idleb")]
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
        lay.addWidget(label(help, "cardHelp", wrap=True))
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
        return QColor(*(self.device.values.get(p.key, 0) for p in self.params))

    def _set(self, color: QColor):
        for p, value in zip(self.params, (color.red(), color.green(), color.blue())):
            self.device.set_value(p.key, value)

    def _pick(self):
        color = QColorDialog.getColor(self._color(), self, "Cor da espera")
        if color.isValid():
            self._set(color)

    def _refresh(self):
        d = self.device
        usable = d.state == CONNECTED and self.params[0].key in d.values and d.values.get(d.PARAMS["idle"].key, 0) >= 2
        for b in self.buttons:
            b.setEnabled(usable)
        shown = self._color().name() if usable else theme.INPUT
        self.current.setStyleSheet(f"background: {shown}; border: 1px solid {theme.BORDER_HI}; border-radius: 11px;")


class TestButton(QPushButton):
    """Começa o teste dos LEDs, e fica desligado enquanto ele dura."""

    def __init__(self, device: OnTrackDevice):
        super().__init__("  Testar")
        self.setIcon(icons.icon("play", theme.TEXT, 14))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._testing = QTimer(self, singleShot=True, interval=device.TEST_MS, timeout=lambda: self.setEnabled(True))
        self.clicked.connect(device.test_leds)
        device.test_started.connect(self._wait)

    def _wait(self):
        self.setEnabled(False)
        self._testing.start()


class LedsPage(Page):
    title = "LEDs"

    def __init__(self, device: OnTrackDevice, name: str, test_help: str, idle_name: str, color_help: str,
                 extras: tuple[Param, ...] = ()):
        """`name` e `idle_name`: os títulos das duas partes. `extras`: ajustes que só este equipamento tem na primeira."""
        super().__init__()
        self.subtitle = f"Vale na hora e fica gravado no {device.known.noun}. As cores durante o jogo são do SimHub."
        self.body.addWidget(section(name))
        test = card()
        tl = QHBoxLayout(test)
        tl.setContentsMargins(18, 14, 18, 14)
        tl.setSpacing(14)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addStretch()
        texts.addWidget(label("Testar LEDs", "cardTitle"))
        texts.addWidget(label(test_help, "cardHelp", wrap=True))
        texts.addStretch()
        tl.addLayout(texts, 1)
        self.test_btn = TestButton(device)
        tl.addWidget(self.test_btn)
        p = device.PARAMS
        cards = [SettingCard(x, device) for x in (p["bright"], *extras)]
        test.full_row = len(cards) % 2 == 0
        self.body.addLayout(grid_of([*cards, test]))

        self.body.addSpacing(10)
        self.body.addWidget(section(idle_name))
        self.simhub_lbl = label("O SimHub está mandando as cores agora: a espera aparece quando ele parar.", "muted", wrap=True)
        self.body.addWidget(self.simhub_lbl)
        self.simhub_lbl.hide()
        self.body.addLayout(grid_of([SettingCard(p["idle"], device), ColorCard(device, color_help), SettingCard(p["idlebr"], device)]))
        self.body.addStretch()
        device.simhub_changed.connect(self.simhub_lbl.setVisible)
