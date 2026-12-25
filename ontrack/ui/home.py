"""Início: um cartão por equipamento. E o botão de cada um na barra lateral."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout

from ..devices.device import BUSY, OFF, ON, Device
from . import formula_wheel, theme
from .pages import Page, grid_of
from .widgets import label, section

PHOTOS = {"base": formula_wheel.PHOTO_PATH, "aro": formula_wheel.RIM_PATH}     # Known.key -> foto do cartão
PHOTO_SIZE = QSize(190, 150)


class StatusDot(QLabel):
    """● ligado, ○ conhecido mas desligado."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(10, 10)
        self.set(OFF)

    def set(self, level: str):
        color = {ON: theme.GREEN, BUSY: theme.YELLOW}.get(level)
        self.setStyleSheet(f"background: {color}; border-radius: 5px;" if color else
                           f"border: 2px solid {theme.FAINT}; border-radius: 5px;")


class DeviceButton(QPushButton):
    """O equipamento na barra lateral: bolinha, nome e estado."""

    def __init__(self, device: Device):
        super().__init__()
        self.device = device
        self.setObjectName("device")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(50)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 10, 0)
        row.setSpacing(13)
        self.dot = StatusDot()
        row.addWidget(self.dot)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addStretch()
        self.name_lbl = label(device.known.name, "deviceName")
        self.status_lbl = label("", "deviceStatus")
        texts.addWidget(self.name_lbl)
        texts.addWidget(self.status_lbl)
        texts.addStretch()
        row.addLayout(texts, 1)
        for w in (self.dot, self.name_lbl, self.status_lbl):    # o clique é do botão
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        device.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        d = self.device
        self.dot.set(d.level)
        self.status_lbl.setText(d.status)
        self.setToolTip(d.detail)
        self.setAccessibleName(f"{d.known.name}, {d.status}")


class DeviceCard(QFrame):
    opened = Signal(str)             # Known.key

    def __init__(self, device: Device):
        super().__init__()
        self.device = device
        self.setObjectName("deviceCard")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 20, 20, 20)
        row.setSpacing(20)

        self.photo = label()
        self.photo.setFixedSize(PHOTO_SIZE)
        self.photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.photo)

        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(section(device.known.kind))
        col.addWidget(label(device.known.name, "deviceTitle"))
        col.addSpacing(4)
        state = QHBoxLayout()
        state.setSpacing(8)
        self.dot = StatusDot()
        state.addWidget(self.dot)
        self.status_lbl = label("", "cardTitle")
        state.addWidget(self.status_lbl, 1)
        col.addLayout(state)
        self.detail_lbl = label("", "faint", wrap=True)
        col.addWidget(self.detail_lbl)
        col.addStretch()
        self.open_btn = QPushButton("Abrir")
        self.open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_btn.clicked.connect(lambda: self.opened.emit(device.known.key))
        col.addWidget(self.open_btn, 0, Qt.AlignmentFlag.AlignLeft)
        row.addLayout(col, 1)

        self._load_photo()
        device.changed.connect(self.refresh)
        self.refresh()

    def _load_photo(self):
        pm = QPixmap(PHOTOS.get(self.device.known.key, ""))
        if pm.isNull():
            self.photo.hide()
            return
        dpr = 2.0                    # nítida também em tela com zoom do Windows
        pm = pm.scaled(PHOTO_SIZE * dpr, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(dpr)
        self.photo.setPixmap(pm)

    def refresh(self):
        self.dot.set(self.device.level)
        self.status_lbl.setText(self.device.status)
        self.detail_lbl.setText(self.device.detail)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.opened.emit(self.device.known.key)


class HomePage(Page):
    title = "Início"
    subtitle = "Os seus equipamentos. Clique em um para abrir."

    opened = Signal(str)

    def __init__(self, devices: list[Device]):
        super().__init__()
        self.cards = [DeviceCard(d) for d in devices]
        for c in self.cards:
            c.opened.connect(self.opened)
        self.body.addLayout(grid_of(self.cards))
        self.body.addStretch()
