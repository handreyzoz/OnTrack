"""Tela de abertura: marca e versão à esquerda, arte com o volante à direita, status embaixo.

Aparece logo depois de criar a QApplication, antes de importar e montar a janela principal,
e fica um tempo mínimo na tela (main.py) para não piscar quando o app abre rápido.
"""

import math

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt
from PySide6.QtGui import (QBrush, QConicalGradient, QFont, QGuiApplication, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QWidget

from .. import __version__
from . import formula_wheel, icons, theme
from .theme import qc

W, H = 760, 440
ART = QRectF(372, 22, 366, 396)          # painel da arte, à direita
WHEEL_ANGLE = -14                        # volante levemente virado, como numa curva
DEMO_TELE = {"temp": 38.0, "volts": 24.0, "amps": 4.1, "ffb": 1, "hidrate": 1000, "estop": 0}


def _font(px: float, bold: bool = False, family: QFont | None = None) -> QFont:
    f = QFont(family or theme.app_font())
    f.setPixelSize(round(px))
    f.setBold(bold)
    return f


def _art(p: QPainter, dpr: float):
    p.save()
    clip = QPainterPath()
    clip.addRect(ART)
    p.setClipPath(clip)

    # fundo: brilho laranja embaixo e um pouco de ciano no alto
    p.fillRect(ART, qc("#0A0C10"))
    warm = QRadialGradient(QPointF(ART.center().x(), ART.bottom() - 40), ART.width() * 0.85)
    warm.setColorAt(0, qc("#5A1E08"))
    warm.setColorAt(0.45, qc("#2A1009"))
    warm.setColorAt(1, qc("#0A0C10", 0))
    p.fillRect(ART, warm)
    cool = QRadialGradient(QPointF(ART.right() - 30, ART.top() + 20), ART.width() * 0.6)
    cool.setColorAt(0, qc(theme.CYAN, 60))
    cool.setColorAt(1, qc(theme.CYAN, 0))
    p.fillRect(ART, cool)

    # riscos de velocidade na diagonal
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    for i, (off, color, alpha, width) in enumerate(((-120, theme.ACCENT, 70, 2.0), (-60, theme.ACCENT_HI, 40, 1.2),
                                                    (10, theme.CYAN, 45, 1.2), (80, theme.ACCENT, 55, 2.6),
                                                    (150, theme.YELLOW, 30, 1.0), (220, theme.ACCENT_HI, 45, 1.6))):
        p.setPen(QPen(qc(color, alpha), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        x0 = ART.left() + off
        p.drawLine(QPointF(x0, ART.bottom() + 10), QPointF(x0 + 300, ART.top() - 10))

    # grade de pontos discreta no canto de cima
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qc(theme.TEXT, 28))
    for gy in range(6):
        for gx in range(8):
            p.drawEllipse(QPointF(ART.left() + 22 + gx * 12, ART.top() + 22 + gy * 12), 1.1, 1.1)

    # arco de rotação, como o do painel, com a posição do volante
    c = QPointF(ART.center().x(), ART.center().y() + 6)
    R = 162
    arc = QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(qc(theme.INPUT), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(arc, -45 * 16, 270 * 16)
    frac = WHEEL_ANGLE / 450
    grad = QConicalGradient(c, 90)
    grad.setColorAt(0, qc(theme.ACCENT_HI))
    grad.setColorAt(0.5, qc("#FF3D2E"))
    grad.setColorAt(1, qc(theme.ACCENT_HI))
    p.setPen(QPen(QBrush(grad), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(arc, 90 * 16, int(-frac * 135 * 16))
    a = math.radians(90 - frac * 135)
    dot = QPointF(c.x() + math.cos(a) * R, c.y() - math.sin(a) * R)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qc(theme.ACCENT, 80))
    p.drawEllipse(dot, 10, 10)
    p.setBrush(qc(theme.TEXT))
    p.drawEllipse(dot, 4.5, 4.5)

    # sombra e volante (o mesmo desenho do painel: LEDs acesos e tela ao vivo)
    shadow = QRadialGradient(QPointF(c.x(), c.y() + 120), 150)
    shadow.setColorAt(0, qc("#000000", 150))
    shadow.setColorAt(1, qc("#000000", 0))
    p.setBrush(shadow)
    p.drawEllipse(QPointF(c.x(), c.y() + 120), 170, 40)
    if formula_wheel.photo():
        p.save()
        p.translate(c)
        p.rotate(WHEEL_ANGLE)
        formula_wheel.draw_photo(p, (R - 16) / formula_wheel.PHOTO_EXTENT, dpr,
                                 WHEEL_ANGLE, 0.72, 900, True, DEMO_TELE)
        p.restore()
    p.restore()

    # contorno fino da arte
    p.setPen(QPen(qc(theme.BORDER_HI), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(ART.adjusted(0.5, 0.5, -0.5, -0.5))


def build_pixmap(dpr: float) -> QPixmap:
    pm = QPixmap(round(W * dpr), round(H * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(qc(theme.BG))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    # faixa laranja fina no alto, como assinatura
    top = QLinearGradient(0, 0, W, 0)
    top.setColorAt(0, qc(theme.ACCENT))
    top.setColorAt(1, qc(theme.ACCENT, 0))
    p.fillRect(QRectF(0, 0, W, 3), top)

    # marca
    p.drawPixmap(QPointF(46, 52), icons.pixmap("wheel", theme.ACCENT, 34, 2.0, max(2.0, dpr)))
    p.setPen(qc(theme.TEXT))
    p.setFont(_font(44, True))
    p.drawText(QRectF(44, 92, 320, 56), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "OnTrack")
    p.setPen(qc(theme.MUTED))
    p.setFont(_font(16))
    p.drawText(QRectF(47, 148, 320, 24), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "para OpenFFBoard")

    # texto do meio
    p.setPen(qc(theme.TEXT))
    p.setFont(_font(13, True))
    p.drawText(QRectF(47, 236, 300, 20), Qt.AlignmentFlag.AlignLeft, "Configurador de force feedback")
    p.setPen(qc(theme.MUTED))
    p.setFont(_font(12.5))
    p.drawText(QRectF(47, 262, 290, 60), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
               f"Versão {__version__}\nVolantes Direct Drive com OpenFFBoard\ne driver TMC4671.")

    _art(p, dpr)

    # contorno da janela
    p.setPen(QPen(qc(theme.BORDER_HI), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(QRectF(0.5, 0.5, W - 1, H - 1))
    p.end()
    return pm


class Splash(QWidget):
    """Janela sem moldura, centrada na tela. Não usa QSplashScreen: no Windows o show() dele
    fica até 1 s esperando a janela aparecer, e nesse tempo não há nada na tela."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        screen = QGuiApplication.primaryScreen()
        self._pixmap = build_pixmap(screen.devicePixelRatio() if screen else 1.0)
        self._text = "Iniciando…"
        self._progress = 0.0
        self._anim: QPropertyAnimation | None = None
        self.setFixedSize(W, H)
        if screen:
            self.move(screen.availableGeometry().center() - self.rect().center())

    def status(self, text: str, progress: float):
        """Troca a linha de status e a barra de baixo, e redesenha na hora
        (o laço de eventos pode estar ocupado montando a janela)."""
        self._text, self._progress = text, max(0.0, min(1.0, progress))
        self.repaint()

    def paintEvent(self, e):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setPen(qc(theme.MUTED))
        p.setFont(_font(12.5))
        p.drawText(QRectF(47, 380, 300, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._text)
        # barra de progresso fina na base da janela
        p.fillRect(QRectF(1, H - 3, W - 2, 2), qc(theme.INPUT))
        p.fillRect(QRectF(1, H - 3, (W - 2) * self._progress, 2), qc(theme.ACCENT))

    def fade_into(self, win: QWidget):
        """Mostra a janela principal e apaga a tela de abertura por cima dela."""
        win.show()
        win.raise_()
        win.activateWindow()
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(260)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.finished.connect(self.close)
        self._anim.start()
