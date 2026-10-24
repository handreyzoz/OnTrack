"""Volante estilo fórmula desenhado em vetor, com tela e LEDs ao vivo.

Coordenadas em "unidades": o volante tem ~208 de largura e cabe num círculo de raio EXTENT,
centrado na origem (y para baixo). Quem chama escala para o tamanho desejado.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath,
                           QPainterPathStroker, QPen, QPixmap, QRadialGradient, QTransform)

from . import theme
from .theme import qc

EXTENT = 116  # raio que contém o volante inteiro, em qualquer rotação

LEFT_BUTTONS = ["#FF4D5E", "#FFB547", "#5FD3F5", "#FF4D5E", "#D27BFF"]
RIGHT_BUTTONS = ["#4F7BFF", "#4F7BFF", "#E8ECFF", "#FFB547", "#FF4D5E"]
ENCODERS = [((-28, 25), "#5FD3F5"), ((28, 25), "#C77DFF"), ((-12, 45), "#FF4D5E"), ((12, 45), "#B9F27C")]
LEDS = 11

_carbon: QBrush | None = None


def carbon_brush() -> QBrush:
    """Trama de fibra de carbono (textura pequena repetida)."""
    global _carbon
    if _carbon is None:
        pm = QPixmap(16, 16)
        pm.fill(qc("#171A20"))
        p = QPainter(pm)
        for (x, y), light in (((0, 0), True), ((8, 8), True), ((8, 0), False), ((0, 8), False)):
            g = QLinearGradient(x, y, x + 8, y + 8) if light else QLinearGradient(x + 8, y, x, y + 8)
            g.setColorAt(0, qc("#262B33" if light else "#1C2027"))
            g.setColorAt(1, qc("#191C22" if light else "#14171C"))
            p.fillRect(QRectF(x, y, 8, 8), g)
        p.end()
        _carbon = QBrush(pm)
        _carbon.setTransform(QTransform.fromScale(0.28, 0.28))
    return _carbon


def _rounded(path: QPainterPath, radius: float) -> QPainterPath:
    s = QPainterPathStroker()
    s.setWidth(radius * 2)
    s.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return path.united(s.createStroke(path)).simplified()


def _body() -> QPainterPath:
    pts = [(-66, -70), (66, -70), (84, -48), (80, -8), (50, 8), (42, 56), (28, 63),
           (-28, 63), (-42, 56), (-50, 8), (-80, -8), (-84, -48)]
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    path.closeSubpath()
    return _rounded(path, 4)


def _grip() -> QPainterPath:
    path = QPainterPath(QPointF(-74, -56))
    path.cubicTo(QPointF(-106, -34), QPointF(-108, 38), QPointF(-86, 64))
    path.quadTo(QPointF(-80, 71), QPointF(-70, 68))
    return path


def _glow_dot(p: QPainter, c: QPointF, r: float, color: str, lit: bool = True):
    if lit:
        g = QRadialGradient(c, r * 2.4)
        g.setColorAt(0, qc(color, 120))
        g.setColorAt(1, qc(color, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, r * 2.4, r * 2.4)
        body = QRadialGradient(QPointF(c.x() - r * 0.3, c.y() - r * 0.3), r)
        body.setColorAt(0, QColor(color).lighter(150))
        body.setColorAt(1, qc(color))
        p.setBrush(body)
    else:
        p.setBrush(qc("#2A303A"))
    p.setPen(QPen(qc("#0B0D10"), 0.8))
    p.drawEllipse(c, r, r)


def _text(p: QPainter, rect: QRectF, text: str, size: float, color: str, bold: bool = True,
          align=Qt.AlignmentFlag.AlignCenter):
    # Fontes só têm tamanho inteiro em pixels: desenha 10x maior numa escala 1/10 para não arredondar
    p.save()
    p.scale(0.1, 0.1)
    f = QFont(p.font())
    f.setPixelSize(max(1, round(size * 10)))
    f.setBold(bold)
    p.setFont(f)
    p.setPen(qc(color))
    p.drawText(QRectF(rect.x() * 10, rect.y() * 10, rect.width() * 10, rect.height() * 10), align, text)
    p.restore()


def draw(p: QPainter, angle: float, torque: float, rng: int, active: bool = True):
    """Desenha o volante na origem do painter já escalado em unidades."""
    # pegadas (atrás da placa)
    grip = _grip()
    for mirror in (1, -1):
        g = QTransform.fromScale(mirror, 1).map(grip)
        shade = QLinearGradient(-110 * mirror, 0, -66 * mirror, 0)
        shade.setColorAt(0, qc("#4A515E"))
        shade.setColorAt(0.3, qc("#2E333C"))
        shade.setColorAt(1, qc("#1B1E24"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qc("#555D6B"), 24.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(g)
        p.setPen(QPen(QBrush(shade), 22, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(g)
        p.setPen(QPen(qc("#FFFFFF", 40), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawPath(QTransform.fromTranslate(-7.5 * mirror, 0).map(g))

    # placa central de carbono
    body = _body()
    p.setPen(QPen(qc("#363D49"), 1.4))
    p.setBrush(carbon_brush())
    p.drawPath(body)
    sheen = QLinearGradient(0, -70, 0, 63)
    sheen.setColorAt(0, qc("#FFFFFF", 16))
    sheen.setColorAt(0.5, qc("#FFFFFF", 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(sheen)
    p.drawPath(body)

    # barras laterais com botões
    for mirror, colors in ((1, LEFT_BUTTONS), (-1, RIGHT_BUTTONS)):
        bar = QPainterPath(QPointF(-80 * mirror, -54))
        bar.lineTo(QPointF(-70 * mirror, -40))
        bar.lineTo(QPointF(-68 * mirror, 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qc("#0C0E11"), 15, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(bar)
        p.setPen(QPen(qc("#2E3540"), 1))
        p.drawPath(QTransform.fromTranslate(-7.5 * mirror, 0).map(bar))
        spots = [(-80, -54), (-74.5, -46), (-69.8, -35), (-69, -21), (-68.3, -7)]
        for (x, y), color in zip(spots, colors):
            _glow_dot(p, QPointF(x * mirror, y), 4.6, color, active)
        # encoder de polegar
        c = QPointF(-66 * mirror, 18)
        p.setPen(QPen(qc("#3A414D"), 1))
        p.setBrush(qc("#14171C"))
        p.drawEllipse(c, 4.6, 4.6)
        p.setPen(QPen(qc("#5A6275"), 0.8))
        for k in range(8):
            a = k * math.pi / 4
            p.drawLine(c + QPointF(math.cos(a) * 2.2, math.sin(a) * 2.2), c + QPointF(math.cos(a) * 4, math.sin(a) * 4))

    # LEDs de troca de marcha: acendem com o torque
    lit = round(min(1.0, abs(torque)) * LEDS) if active else 0
    for i in range(LEDS):
        x = -35 + i * 7
        color = theme.GREEN if i < 4 else theme.YELLOW if i < 8 else theme.RED
        _glow_dot(p, QPointF(x, -60), 2.5, color, i < lit)
    for mirror in (1, -1):
        for x, y in ((-54, -61), (-49, -56), (-55, -53)):
            _glow_dot(p, QPointF(x * mirror, y), 1.9, theme.CYAN, False)

    # tela
    scr = QRectF(-42, -49, 84, 56)
    p.setPen(QPen(qc("#3A4252"), 1.2))
    p.setBrush(qc("#05070A"))
    p.drawRoundedRect(scr, 4, 4)
    if active:
        _screen(p, scr, angle, torque, rng)
    else:
        _text(p, scr, "SEM SINAL", 8, theme.FAINT)

    # encoders com anel de LED
    for (x, y), color in ENCODERS:
        c = QPointF(x, y)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if active:
            p.setPen(QPen(qc(color, 55), 6.5))
            p.drawEllipse(c, 9.5, 9.5)
        p.setPen(QPen(qc(color if active else "#3A414D"), 2.4))
        p.drawEllipse(c, 9.5, 9.5)
        knob = QRadialGradient(QPointF(x - 2, y - 2), 7)
        knob.setColorAt(0, qc("#353C47"))
        knob.setColorAt(1, qc("#121418"))
        p.setPen(QPen(qc("#0A0B0E"), 0.8))
        p.setBrush(knob)
        p.drawEllipse(c, 6.6, 6.6)
        p.setPen(QPen(qc("#8C95A8"), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(c + QPointF(0, -2), c + QPointF(0, -5.6))


def _screen(p: QPainter, scr: QRectF, angle: float, torque: float, rng: int):
    x0, y0 = scr.left() + 4, scr.top() + 4
    w = scr.width() - 8
    # faixa de cima
    top = QRectF(x0, y0, w, 9)
    p.setPen(QPen(qc(theme.CYAN), 0.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(top, 1.2, 1.2)
    _text(p, top.adjusted(2, 0, 0, 0), "ONTRACK", 4.2, theme.CYAN, True, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    _text(p, top.adjusted(0, 0, -2, 0), f"{rng}°", 4.2, theme.TEXT, True, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    # ângulo grande
    _text(p, QRectF(x0, y0 + 9, w, 6), "ÂNGULO", 3.6, theme.MUTED)
    _text(p, QRectF(x0, y0 + 13, w, 16), f"{angle:.0f}°", 13, theme.TEXT)
    # torque
    cell = QRectF(x0, y0 + 32, w / 2 - 1.5, 12)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qc(theme.ACCENT))
    p.drawRoundedRect(cell, 1.2, 1.2)
    _text(p, cell.adjusted(2, 0, 0, 0), "TRQ", 3.8, "#1A0E07", True, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    _text(p, cell.adjusted(0, 0, -2, 0), f"{torque * 100:+.0f}%", 5.6, "#1A0E07", True,
          Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    # barra de torque
    bar = QRectF(x0 + w / 2 + 1.5, y0 + 32, w / 2 - 1.5, 12)
    p.setPen(QPen(qc("#4F7BFF"), 0.7))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(bar, 1.2, 1.2)
    inner = bar.adjusted(2.5, 4.5, -2.5, -4.5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qc("#1B2230"))
    p.drawRect(inner)
    mid = inner.center().x()
    fw = inner.width() / 2 * max(-1.0, min(1.0, torque))
    p.setBrush(qc(theme.RED if abs(torque) > 0.95 else "#4F7BFF"))
    p.drawRect(QRectF(min(mid, mid + fw), inner.top(), abs(fw), inner.height()))
