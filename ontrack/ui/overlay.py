"""O aviso que aparece por cima de tudo, inclusive do jogo.

Ele não recebe clique nem teclado e nunca vira a janela ativa. Só não aparece se o jogo estiver em tela
cheia exclusiva: aí o Windows não deixa nenhuma janela por cima.
"""

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication, QPainter, QPen, QScreen
from PySide6.QtWidgets import QWidget

from ..rotation import Notice
from . import theme
from .theme import qc


def game_screen() -> QScreen:
    """O monitor da janela que está na frente."""
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.MonitorFromWindow.argtypes = wintypes.HWND, wintypes.DWORD
    user32.GetMonitorInfoW.argtypes = wintypes.HANDLE, ctypes.c_void_p

    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

    info = Info(size=ctypes.sizeof(Info))
    if user32.GetMonitorInfoW(user32.MonitorFromWindow(user32.GetForegroundWindow(), 2), ctypes.byref(info)):
        for screen in QGuiApplication.screens():       # o Qt só muda a escala do tamanho: o canto é o mesmo
            if screen.geometry().topLeft().toTuple() == (info.monitor.left, info.monitor.top):
                return screen
    return QGuiApplication.primaryScreen()


class Overlay(QWidget):
    SHOW_MS, WAIT_MS = 2000, 15000       # WAIT_MS: o máximo de um aviso que espera outro no lugar
    IN_MS, OUT_MS = 120, 260
    MIN_W, PAD, GAP, TITLE_H, VALUE_H, OPTION_H, NOTE_H = 150, 12, 5, 12, 28, 18, 14

    def __init__(self):
        # Sem pai: uma janela filha some junto quando a principal é minimizada
        f = Qt.WindowType
        super().__init__(None, f.Tool | f.FramelessWindowHint | f.WindowStaysOnTopHint | f.NoDropShadowWindowHint |
                         f.WindowTransparentForInput | f.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setWindowTitle("OnTrack, aviso")
        self.current: Notice | None = None
        self._scale = 1.0
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.finished.connect(lambda: self.windowOpacity() < 0.01 and self.hide())
        self._timer = QTimer(self, singleShot=True, timeout=lambda: self._fade(0.0, self.OUT_MS))

    def show_notice(self, notice: Notice):
        self.current = notice
        screen = game_screen()
        area = screen.geometry()
        self._scale = max(1.0, area.height() / 1200)
        size = self.content_size() * self._scale
        self.resize(size.toSize())
        self.move(round(area.center().x() - size.width() / 2), round(area.top() + area.height() * 0.07))
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self.raise_()                    # outra janela pode ter passado na frente
        self.update()
        self._fade(1.0, self.IN_MS)
        self._timer.start(self.WAIT_MS if notice.waiting else self.SHOW_MS)

    def _fade(self, to: float, ms: int):
        self._anim.stop()
        self._anim.setDuration(ms)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setStartValue(self.windowOpacity())
        self._anim.setEndValue(to)
        self._anim.start()

    # ---------- desenho ----------

    def _font(self, size: int, bold: bool = True) -> QFont:
        f = QFont(self.font())
        f.setPixelSize(size)
        f.setWeight(QFont.Weight.Bold if bold else QFont.Weight.DemiBold)
        return f

    def _pieces(self) -> list[tuple[str, QFont, str]]:
        """A linha do valor: o anterior, a seta e o novo."""
        n = self.current
        value = (n.value, self._font(24 if len(n.value) < 10 else 16), theme.TEXT)
        small = self._font(14, False)
        return [(n.before, small, theme.MUTED), ("→", small, theme.FAINT), value] if n.before else [value]

    def _option_widths(self) -> list[float]:
        m = QFontMetricsF(self._font(11))
        return [m.horizontalAdvance(o) + 12 for o in self.current.options]

    @staticmethod
    def _row(widths: list[float], gap: float) -> float:
        return sum(widths) + gap * (len(widths) - 1) if widths else 0.0

    def content_size(self) -> QSizeF:
        n = self.current
        value = self._row([QFontMetricsF(f).horizontalAdvance(t) for t, f, _ in self._pieces()], 7)
        note = QFontMetricsF(self._font(11, False)).horizontalAdvance(n.note)
        w = max(self.MIN_W, 2 * self.PAD + max(value, note, self._row(self._option_widths(), 4)))
        h = 2 * self.PAD + self.TITLE_H + self.GAP + self.VALUE_H
        return QSizeF(w, h + (self.GAP + self.OPTION_H if n.options else 0) + (self.GAP + self.NOTE_H if n.note else 0))

    def paintEvent(self, e):
        n = self.current
        if not n:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self._scale, self._scale)
        size = self.content_size()
        middle, left = Qt.AlignmentFlag.AlignCenter, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        p.setPen(QPen(qc(theme.BORDER_HI), 1))
        p.setBrush(qc(theme.BG, 238))
        p.drawRoundedRect(QRectF(QPointF(0.5, 0.5), size - QSizeF(1.5, 1.5)), 10, 10)

        y = float(self.PAD)
        title = self._font(10)
        title.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        text = n.title.upper()
        tw = QFontMetricsF(title).horizontalAdvance(text)
        x = (size.width() - tw - 8) / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qc(theme.ACCENT))
        p.drawRoundedRect(QRectF(x, y + 1.5, 3, self.TITLE_H - 3), 1.5, 1.5)
        p.setFont(title)
        p.setPen(qc(theme.MUTED))
        p.drawText(QRectF(x + 8, y, tw + 4, self.TITLE_H), left, text)
        y += self.TITLE_H + self.GAP

        pieces = self._pieces()
        widths = [QFontMetricsF(f).horizontalAdvance(t) for t, f, _ in pieces]
        x = (size.width() - self._row(widths, 7)) / 2
        for (text, font, color), w in zip(pieces, widths):
            p.setFont(font)
            p.setPen(qc(color))
            p.drawText(QRectF(x, y, w + 2, self.VALUE_H), left, text)
            x += w + 7
        y += self.VALUE_H

        if n.options:
            y += self.GAP
            widths = self._option_widths()
            x = (size.width() - self._row(widths, 4)) / 2
            p.setFont(self._font(11))
            for text, w in zip(n.options, widths):
                on = text == n.value
                r = QRectF(x, y, w, self.OPTION_H)
                p.setPen(QPen(qc(theme.ACCENT if on else theme.BORDER), 1))
                p.setBrush(qc(theme.ACCENT_DIM if on else theme.INPUT))
                p.drawRoundedRect(r, 5, 5)
                p.setPen(qc("#FFFFFF" if on else theme.MUTED))
                p.drawText(r, middle, text)
                x += w + 4
            y += self.OPTION_H
        if n.note:
            p.setFont(self._font(11, False))
            p.setPen(qc(theme.YELLOW if n.waiting else theme.MUTED))
            p.drawText(QRectF(0, y + self.GAP, size.width(), self.NOTE_H), middle, n.note)
