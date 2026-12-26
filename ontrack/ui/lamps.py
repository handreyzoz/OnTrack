"""Botões na tela: cada um é uma luz com o número, que acende quando ele é apertado no equipamento."""

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from . import theme
from .theme import qc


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


def draw_lamp(p: QPainter, c: QPointF, r: float, number: int, level: float, spread: float = 2):
    """spread: até onde vai o brilho, em raios. Perto da borda do widget, menor, para não sair cortado."""
    if level:
        halo = QRadialGradient(c, r * spread)
        halo.setColorAt(0.8 / spread, qc(theme.ACCENT_HI, round(150 * level)))
        halo.setColorAt(1, qc(theme.ACCENT_HI, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, r * spread, r * spread)
    off, on = QColor(theme.INPUT), QColor(theme.ACCENT_HI)
    p.setBrush(QColor.fromRgbF(*(a + (b - a) * level for a, b in zip(off.getRgbF()[:3], on.getRgbF()[:3]))))
    p.setPen(QPen(qc("#FFFFFF" if level > 0.5 else theme.MUTED), r * 0.09))
    p.drawEllipse(c, r, r)
    f = QFont(p.font())
    f.setPixelSize(max(1, round(r * (1.08 if number < 100 else 0.85))))
    f.setBold(True)
    p.setFont(f)
    p.setPen(qc("#FFFFFF" if level else theme.TEXT))
    p.drawText(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, str(number))


class LampList(QWidget):
    """Número e nome de cada botão, um por linha."""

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
            draw_lamp(p, QPointF(self.R + 3, y), self.R, i + 1, level, 1.27)
            p.setFont(base)
            p.setPen(qc(theme.TEXT if level else theme.MUTED))
            p.drawText(QRectF(2 * self.R + 16, y - self.ROW / 2, self.width(), self.ROW),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)


class LampGrid(QWidget):
    """Só os números, em quantas colunas couberem."""

    CELL, R = 46, 16

    def __init__(self, glow: ButtonGlow):
        super().__init__()
        self.glow = glow
        self.setMinimumWidth(5 * self.CELL)
        glow.changed.connect(self._fit)

    def _columns(self) -> int:
        return max(1, self.width() // self.CELL)

    def _fit(self):
        self.setMinimumHeight(-(-len(self.glow.levels) // self._columns()) * self.CELL)
        self.update()

    def resizeEvent(self, e):
        self._fit()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        columns = self._columns()
        for i, level in enumerate(self.glow.levels):
            row, col = divmod(i, columns)
            draw_lamp(p, QPointF((col + 0.5) * self.CELL, (row + 0.5) * self.CELL), self.R, i + 1, level, 1.43)
