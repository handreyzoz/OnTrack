"""Os LEDs do aro e do iFlag desenhados na tela. As cores vêm como vão para eles: vermelho, verde e azul de cada LED."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme
from .theme import qc


class LedPicture(QWidget):
    """Uma grade de LEDs. Sem cores, todos apagados."""

    def __init__(self, columns: int, rows: int, largest: int):
        super().__init__()
        self.columns, self.rows, self.largest = columns, rows, largest       # largest: a maior largura do desenho
        self.colors: bytes | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_colors(self, colors: bytes | None):
        if colors != self.colors:
            self.colors = colors
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cell = min((min(self.width(), self.largest) - 2) / (self.columns + 0.8), (self.height() - 2) / (self.rows + 0.8))
        w, h = cell * (self.columns + 0.8), cell * (self.rows + 0.8)
        p.translate((self.width() - w) / 2, (self.height() - h) / 2)
        p.setPen(QPen(qc(theme.BORDER_HI), 1.5))
        p.setBrush(qc(theme.BG))
        p.drawRoundedRect(QRectF(0, 0, w, h), cell * 0.6, cell * 0.6)
        p.translate(cell * 0.4, cell * 0.4)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(self.columns * self.rows):
            c = QPointF((i % self.columns + 0.5) * cell, (i // self.columns + 0.5) * cell)
            rgb = self.colors[3 * i:3 * i + 3] if self.colors else b""
            if any(rgb):
                color, edge = QColor(*rgb, 120), QColor(*rgb, 0)
                halo = QRadialGradient(c, cell * 0.75)
                halo.setColorAt(0.3, color)
                halo.setColorAt(1, edge)
                p.setBrush(halo)
                p.drawEllipse(c, cell * 0.75, cell * 0.75)
                p.setBrush(QColor(*rgb))
            else:
                p.setBrush(qc(theme.INPUT))
            p.drawEllipse(c, cell * 0.32, cell * 0.32)
