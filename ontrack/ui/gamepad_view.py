"""Tela de um aro que é um controle de jogo comum: os botões e eixos ao vivo, sem ajuste nenhum."""

from PySide6.QtCore import QPointF, QRectF, QSettings, QSize, Qt
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ..devices.device import ON
from ..devices.gamepad import GamepadDevice
from ..devices.hid_report import State
from . import theme
from .device_view import DeviceView, Offline
from .lamps import ButtonGlow, LampGrid
from .pages import Page
from .photos import device_pixmap
from .theme import qc
from .widgets import card, label

ARROWS = "↑↗→↘↓↙←↖"


class Photo(QWidget):
    """A foto do equipamento, do tamanho que couber."""

    def __init__(self, key: str):
        super().__init__()
        self.key = key
        self._cache: tuple | None = None
        self.setMinimumSize(280, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, e):
        size, dpr = QSize(self.size()), self.devicePixelRatioF()
        if self._cache is None or self._cache[0] != (size, dpr):
            self._cache = ((size, dpr), device_pixmap(self.key, size, dpr))
        pm = self._cache[1]
        w, h = pm.deviceIndependentSize().toTuple()
        QPainter(self).drawPixmap(QPointF((self.width() - w) / 2, (self.height() - h) / 2), pm)


class AxisList(QWidget):
    """Uma barra por eixo e, se houver, o direcional."""

    ROW, NAME_W = 28, 86

    def __init__(self):
        super().__init__()
        self.names: list[str] = []
        self.has_hat = False
        self.state = State()

    def set_axes(self, names: list[str], has_hat: bool):
        self.names, self.has_hat, self.state = names, has_hat, State()
        self.setFixedHeight(self.ROW * (len(names) + has_hat))
        self.update()

    def set_state(self, state: State):
        if (state.axes, state.hat) != (self.state.axes, self.state.hat):
            self.state = state
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = QFont(self.font())
        f.setPixelSize(12)
        p.setFont(f)
        left = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        for i, name in enumerate(self.names):
            y = i * self.ROW
            value = self.state.axes[i] if i < len(self.state.axes) else 0.0
            p.setPen(qc(theme.MUTED))
            p.drawText(QRectF(0, y, self.NAME_W, self.ROW), left, f"Eixo {name}")
            p.drawText(QRectF(self.width() - 44, y, 44, self.ROW),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"{value * 100:.0f}%")
            bar = QRectF(self.NAME_W, y + self.ROW / 2 - 4, self.width() - self.NAME_W - 54, 8)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc(theme.INPUT))
            p.drawRoundedRect(bar, 4, 4)
            if value > 0:
                p.setBrush(qc(theme.CYAN))
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(8.0, bar.width() * value), 8), 4, 4)
        if self.has_hat:
            y = len(self.names) * self.ROW
            p.setPen(qc(theme.MUTED))
            p.drawText(QRectF(0, y, self.NAME_W, self.ROW), left, "Direcional")
            p.setPen(qc(theme.TEXT if self.state.hat is not None else theme.FAINT))
            p.drawText(QRectF(self.NAME_W, y, 60, self.ROW), left, "solto" if self.state.hat is None else ARROWS[self.state.hat])


class ButtonTestPage(Page):
    title = "Botões"
    subtitle = "Aperte um botão no aro: ele acende aqui. Os números são os mesmos do jogo."

    def __init__(self, device: GamepadDevice):
        super().__init__()
        self.device = device
        self.glow = ButtonGlow(self)
        self._held = 0
        top = QHBoxLayout()
        top.setSpacing(14)
        photo = card()
        pl = QVBoxLayout(photo)
        pl.setContentsMargins(18, 18, 18, 18)
        pl.addWidget(Photo(device.known.key))
        top.addWidget(photo, 1)

        box = card()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(18, 16, 18, 16)
        bl.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(label("Botões", "cardTitle"))
        head.addStretch()
        self.last_lbl = label("", "chip")
        head.addWidget(self.last_lbl)
        bl.addLayout(head)
        self.grid = LampGrid(self.glow)
        bl.addWidget(self.grid)
        self.note_lbl = label("", "muted", wrap=True)
        bl.addWidget(self.note_lbl)
        self.axes = AxisList()
        bl.addWidget(self.axes)
        bl.addStretch()
        top.addWidget(box, 1)
        self.body.addLayout(top, 1)
        self.body.addWidget(label("Só leitura: o OnTrack não grava nada neste aro nem mexe no firmware dele. "
                                  "Ele só é lido enquanto esta tela está aberta ou se um botão dele for atalho.", "faint", wrap=True))

        device.layout_changed.connect(self._on_layout)
        device.state_read.connect(self._on_state)
        self._on_layout()

    def _on_layout(self):
        layout = self.device.layout
        self._held = 0
        self.glow.set_count(layout.button_count if layout else 0)
        self.axes.set_axes([name for name, _ in layout.axes] if layout else [], bool(layout and layout.hat))
        self.last_lbl.setText(f"{len(layout.buttons)} botões" if layout else "")
        self.note_lbl.setText("Abrindo o aro…" if not layout else
                              "" if layout.buttons else "O aro não disse quais botões tem.")
        self.note_lbl.setVisible(bool(self.note_lbl.text()))

    def _on_state(self, state: State, touched: int):
        self.glow.set_pressed(touched)
        self.glow.set_pressed(state.buttons)
        self.axes.set_state(state)
        new = touched & ~self._held      # uma chave rotativa pode deixar um botão sempre apertado
        self._held = state.buttons
        if new:
            self.last_lbl.setText(f"Último: {new.bit_length()}")

    def showEvent(self, e):
        super().showEvent(e)
        self.device.watch(True)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.device.watch(False)


class GamepadView(DeviceView):
    def __init__(self, device: GamepadDevice, prefs: QSettings):
        offline = Offline(device, f"Ligue o {device.known.name}", "Ligue o cabo USB do aro. Ele é reconhecido sozinho.")
        super().__init__(prefs, f"{device.known.key}_page", offline, [("Botões", "buttons", ButtonTestPage(device))])
        self.device = device
        device.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        on = self.device.level == ON
        if on != self._ready:
            self.set_ready(on)
