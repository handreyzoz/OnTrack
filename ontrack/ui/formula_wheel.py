"""Volante estilo fórmula do painel, com tela e LEDs ao vivo.

O volante vem da foto volante.png (draw_photo): a tela da foto é coberta pela tela ao vivo e
os LEDs dela acendem com o torque. Se o arquivo faltar, cai no volante desenhado em código
(draw), em "unidades" (y para baixo) com o centro na origem: ~210 de largura, ~135 de altura,
tudo dentro de um círculo de raio EXTENT em qualquer rotação.
"""

import math
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPainterPathStroker, QPen, QPixmap, QRadialGradient, QTransform)

from . import theme
from .theme import qc

EXTENT = 108

# Volante em foto (pixels da própria imagem, 768 x 521, fundo transparente)
PHOTO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "volante.png")
PHOTO_CENTER = QPointF(384, 261)                    # meio do contorno: o volante gira em torno daqui
PHOTO_EXTENT = 395                                  # raio que cobre a imagem em qualquer rotação
PHOTO_SCREEN = QRectF(236.5, 36.5, 292.5, 175.5)    # tela
PHOTO_SCREEN_RADIUS = 2
PHOTO_TOP_LEDS = [QPointF(289.5 + 17.0 * i, 20.0) for i in range(12)]
PHOTO_SIDE_LEDS = [QPointF(x, 29.0 + 15.625 * i) for x in (214.5, 552.0) for i in range(5)]
PHOTO_LED_R = 6.2
TOP_LED_COLORS = [theme.GREEN] * 4 + [theme.YELLOW] * 4 + [theme.RED] * 3 + ["#5B86FF"]
SCREEN_UNITS_H = 49                             # altura da tela em que _screen foi desenhada

_photo: QImage | None = None
_photo_failed = False
_photo_cache: tuple | None = None               # ((escala, dpr), pixmap)


def photo() -> QImage | None:
    """A foto do volante, ou None se ela não existir ou não abrir."""
    global _photo, _photo_failed
    if _photo is None and not _photo_failed:
        im = QImage(PHOTO_PATH)
        if im.isNull():
            _photo_failed = True
        else:
            _photo = im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    return _photo


def _photo_pixmap(scale: float, dpr: float) -> QPixmap:
    """A foto já reduzida para esta escala, com filtro suave. Assim cada quadro só gira
    uma imagem pronta, e o painel redesenha 25 vezes por segundo."""
    global _photo_cache
    key = (round(scale, 4), dpr)
    if _photo_cache is None or _photo_cache[0] != key:
        im = photo()
        scaled = im.scaled(max(1, round(im.width() * scale * dpr)), max(1, round(im.height() * scale * dpr)),
                           Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pm = QPixmap.fromImage(scaled)
        pm.setDevicePixelRatio(dpr)
        _photo_cache = (key, pm)
    return _photo_cache[1]


def draw_photo(p: QPainter, scale: float, dpr: float, angle: float, torque: float, rng: int,
               active: bool = True, tele: dict | None = None):
    """Desenha o volante da foto centrado na origem do painter (já girado), em `scale` px por pixel da foto."""
    tele = tele or {}
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawPixmap(QPointF(-PHOTO_CENTER.x() * scale, -PHOTO_CENTER.y() * scale), _photo_pixmap(scale, dpr))
    p.scale(scale, scale)
    p.translate(-PHOTO_CENTER.x(), -PHOTO_CENTER.y())

    # LEDs de cima acendem com o torque; os das laterais, com a parada de emergência.
    # Apagados ficam escuros, por cima dos pontos brancos da foto.
    lit = round(min(1.0, abs(torque)) * len(PHOTO_TOP_LEDS)) if active else 0
    for i, (c, color) in enumerate(zip(PHOTO_TOP_LEDS, TOP_LED_COLORS)):
        _glow_dot(p, c, PHOTO_LED_R, color, i < lit)
    stopped = tele.get("estop") == 1
    for c in PHOTO_SIDE_LEDS:
        _glow_dot(p, c, PHOTO_LED_R, theme.RED, stopped)

    # tela: cobre a da foto com o mesmo conteúdo do volante desenhado em código
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qc("#05070A"))
    p.drawRoundedRect(PHOTO_SCREEN.adjusted(-0.5, -0.5, 0.5, 0.5), PHOTO_SCREEN_RADIUS, PHOTO_SCREEN_RADIUS)
    s = PHOTO_SCREEN.height() / SCREEN_UNITS_H
    p.translate(PHOTO_SCREEN.topLeft())
    p.scale(s, s)
    scr = QRectF(0, 0, PHOTO_SCREEN.width() / s, SCREEN_UNITS_H)
    if active:
        _screen(p, scr, angle, torque, rng, tele)
    else:
        _text(p, scr, "IGNITION OFF" if stopped else "SEM SINAL", 8.5, theme.TEXT if stopped else theme.FAINT)
    p.restore()

LEFT_BUTTONS = ["#FF5A62", "#FFC46B", "#7FDCFF", "#FF4D5E", "#E08CFF"]
RIGHT_BUTTONS = ["#5B86FF", "#5B86FF", "#EEF0FF", "#FFC46B", "#FF4D5E"]
BUTTON_SPOTS = [(-73, -53), (-61.5, -46.5), (-51, -38.5), (-48, -24), (-48, -10)]
ENCODERS = [((-27, 20), "#62D6FF"), ((28, 20), "#C77DFF"), ((-11.5, 37), "#FF4D5E"), ((13, 37), "#C5F59A")]
LEDS = 9
LED_COLORS = [theme.GREEN] * 3 + [theme.YELLOW] * 3 + [theme.RED] * 2 + ["#5B86FF"]

LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter

_carbon: QBrush | None = None


def carbon_brush() -> QBrush:
    """Trama de fibra de carbono (textura pequena repetida)."""
    global _carbon
    if _carbon is None:
        pm = QPixmap(16, 16)
        pm.fill(qc("#16191E"))
        p = QPainter(pm)
        for (x, y), light in (((0, 0), True), ((8, 8), True), ((8, 0), False), ((0, 8), False)):
            g = QLinearGradient(x, y, x + 8, y + 8) if light else QLinearGradient(x + 8, y, x, y + 8)
            g.setColorAt(0, qc("#2A2F37" if light else "#1D2128"))
            g.setColorAt(1, qc("#1A1D23" if light else "#131519"))
            p.fillRect(QRectF(x, y, 8, 8), g)
        p.end()
        _carbon = QBrush(pm)
        _carbon.setTransform(QTransform.fromScale(0.22, 0.22))
    return _carbon


def _rounded(path: QPainterPath, radius: float) -> QPainterPath:
    s = QPainterPathStroker()
    s.setWidth(radius * 2)
    s.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return path.united(s.createStroke(path)).simplified()


def _poly(*pts) -> QPainterPath:
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    path.closeSubpath()
    return path


def _body() -> QPainterPath:
    """Placa de carbono: topo em arco, laterais atrás das barras de botões e placa inferior."""
    path = QPainterPath(QPointF(-78, -52))
    path.quadTo(QPointF(0, -78), QPointF(78, -52))
    for pt in ((52, -34), (54, 20), (44, 30), (17, 54), (-17, 54), (-44, 30), (-54, 20), (-52, -34)):
        path.lineTo(QPointF(*pt))
    path.closeSubpath()
    return _rounded(path, 3)


def _grip() -> QPainterPath:
    path = QPainterPath(QPointF(-66, -50))
    path.cubicTo(QPointF(-100, -40), QPointF(-106, 34), QPointF(-80, 60))
    path.quadTo(QPointF(-75, 65), QPointF(-66, 63))
    return path


def _stroke(p: QPainter, path: QPainterPath, width: float, brush):
    if not isinstance(brush, QBrush):
        brush = QBrush(brush if isinstance(brush, QColor) else qc(brush))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(brush, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(path)


def _glow_dot(p: QPainter, c: QPointF, r: float, color: str, lit: bool = True):
    if lit:
        g = QRadialGradient(c, r * 2.3)
        g.setColorAt(0, qc(color, 110))
        g.setColorAt(1, qc(color, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, r * 2.3, r * 2.3)
        body = QRadialGradient(QPointF(c.x() - r * 0.25, c.y() - r * 0.3), r)
        body.setColorAt(0, QColor(color).lighter(160))
        body.setColorAt(0.55, qc(color))
        body.setColorAt(1, QColor(color).darker(130))
        p.setBrush(body)
    else:
        p.setBrush(qc("#3A404A"))
    p.setPen(QPen(qc("#08090B"), 0.7))
    p.drawEllipse(c, r, r)


def _text(p: QPainter, rect: QRectF, text: str, size: float, color: str, bold: bool = True,
          align=Qt.AlignmentFlag.AlignCenter, italic: bool = False):
    # Fontes só têm tamanho inteiro em pixels: desenha 10x maior numa escala 1/10 para não arredondar
    p.save()
    p.scale(0.1, 0.1)
    f = QFont(p.font())
    f.setPixelSize(max(1, round(size * 10)))
    f.setBold(bold)
    f.setItalic(italic)
    p.setFont(f)
    p.setPen(qc(color))
    p.drawText(QRectF(rect.x() * 10, rect.y() * 10, rect.width() * 10, rect.height() * 10), align, text)
    p.restore()


def draw(p: QPainter, angle: float, torque: float, rng: int, active: bool = True, tele: dict | None = None):
    """Desenha o volante na origem do painter já escalado em unidades."""
    tele = tele or {}

    # paddles de carbono atrás, vistos pelas janelas
    for mirror in (1, -1):
        m = QTransform.fromScale(mirror, 1)
        for shape in (_poly((-70, -22), (-50, -22), (-50, -6), (-72, -9)),
                      _poly((-74, 22), (-50, 20), (-50, 40), (-70, 44))):
            p.setPen(QPen(qc("#262B33"), 0.8))
            p.setBrush(carbon_brush())
            p.drawPath(m.map(_rounded(shape, 1.5)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("#000000", 90))
            p.drawPath(m.map(_rounded(shape, 1.5)))

    # barra inferior de carbono ligando as pegadas
    bottom = QPainterPath(QPointF(-74, 59))
    bottom.quadTo(QPointF(0, 49), QPointF(74, 59))
    _stroke(p, bottom, 10.5, "#2C323C")
    _stroke(p, bottom, 9, carbon_brush())

    # placa central
    body = _body()
    p.setPen(QPen(qc("#353C47"), 1.1))
    p.setBrush(carbon_brush())
    p.drawPath(body)

    # painel preto brilhante (LEDs + tela)
    gloss = QPainterPath(QPointF(-62, -55))
    gloss.quadTo(QPointF(0, -74), QPointF(62, -55))
    for pt in ((47, -40), (45, 8), (-45, 8), (-47, -40)):
        gloss.lineTo(QPointF(*pt))
    gloss.closeSubpath()
    gloss = _rounded(gloss, 2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qc("#06080A"))
    p.drawPath(gloss)
    shine = QLinearGradient(-50, -66, 20, -30)
    shine.setColorAt(0, qc("#FFFFFF", 34))
    shine.setColorAt(0.45, qc("#FFFFFF", 6))
    shine.setColorAt(1, qc("#FFFFFF", 0))
    p.setBrush(shine)
    p.drawPath(gloss)

    # recorte central da placa inferior
    notch = QPainterPath(QPointF(-15, 9))
    notch.lineTo(QPointF(15, 9))
    notch.quadTo(QPointF(13, 25), QPointF(0, 25))
    notch.quadTo(QPointF(-13, 25), QPointF(-15, 9))
    p.setPen(QPen(qc("#0B0D10"), 0.8))
    p.setBrush(qc("#14171C"))
    p.drawPath(notch)

    # LEDs de troca de marcha em arco: acendem com o torque
    lit = round(min(1.0, abs(torque)) * LEDS) if active else 0
    for i in range(LEDS):
        t = i / (LEDS - 1)
        _glow_dot(p, QPointF(-31 + 62 * t, -57.5 - 3.2 * math.sin(t * math.pi)), 2.3, LED_COLORS[i], i < lit)
    stopped = tele.get("estop") == 1
    for mirror in (1, -1):
        for x, y in ((-48, -55.5), (-43.5, -56.5), (-48, -51), (-43.5, -52)):
            _glow_dot(p, QPointF(x * mirror, y), 1.7, theme.RED, stopped)

    # tela
    scr = QRectF(-37, -46, 74, 49)
    p.setPen(QPen(qc("#1E232B"), 0.8))
    p.setBrush(qc("#020304"))
    p.drawRect(scr)
    if active:
        _screen(p, scr, angle, torque, rng, tele)
    else:
        _text(p, scr, "IGNITION OFF" if stopped else "SEM SINAL", 8.5, theme.TEXT if stopped else theme.FAINT)

    # pegadas de borracha
    grip = _grip()
    for mirror in (1, -1):
        g = QTransform.fromScale(mirror, 1).map(grip)
        shade = QLinearGradient(-104 * mirror, 0, -72 * mirror, 0)
        shade.setColorAt(0, qc("#363B44"))
        shade.setColorAt(0.25, qc("#1E2126"))
        shade.setColorAt(1, qc("#0D0F12"))
        _stroke(p, g, 20.5, "#474E5A")
        _stroke(p, g, 19, QBrush(shade))
        _stroke(p, QTransform.fromTranslate(-5.5 * mirror, 0).map(g), 1.2, qc("#FFFFFF", 30))
        # ombro onde a pegada encontra a barra de botões
        shoulder = QPainterPath(QPointF(-80 * mirror, -50))
        shoulder.lineTo(QPointF(-64 * mirror, -46))
        _stroke(p, shoulder, 13, QBrush(shade))

    # barras de botões (sobem em diagonal até os ombros)
    for mirror, colors in ((1, LEFT_BUTTONS), (-1, RIGHT_BUTTONS)):
        m = QTransform.fromScale(mirror, 1)
        bar = QPainterPath(QPointF(-74, -54))
        bar.lineTo(QPointF(-50, -38))
        bar.lineTo(QPointF(-48, 22))
        _stroke(p, m.map(bar), 14.5, "#3A414C")
        shade = QLinearGradient(-58 * mirror, 0, -40 * mirror, 0)
        shade.setColorAt(0, qc("#22262D"))
        shade.setColorAt(1, qc("#121418"))
        _stroke(p, m.map(bar), 13, QBrush(shade))
        for (x, y), color in zip(BUTTON_SPOTS, colors):
            _glow_dot(p, QPointF(x * mirror, y), 4.6, color, active)
        # botão quadrado, botão redondo e rotativo de polegar
        p.setPen(QPen(qc("#3A414C"), 0.7))
        p.setBrush(qc("#1A1D22"))
        p.drawRoundedRect(QRectF(-49 * mirror - 3.5, 0, 7, 7), 1.5, 1.5)
        p.setBrush(qc("#0E1013"))
        p.drawEllipse(QPointF(-48 * mirror, 14), 3.4, 3.4)
        knurl = QRectF(-58.5 * mirror - 2, -1, 4, 9)
        g = QLinearGradient(knurl.left(), 0, knurl.right(), 0)
        g.setColorAt(0, qc("#5A616D"))
        g.setColorAt(0.5, qc("#C9CED6"))
        g.setColorAt(1, qc("#4A505B"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(knurl, 1.2, 1.2)
        p.setPen(QPen(qc("#2A2E35"), 0.5))
        for k in range(1, 9):
            p.drawLine(QPointF(knurl.left(), knurl.top() + k), QPointF(knurl.right(), knurl.top() + k))

    # encoders com anel de LED
    for (x, y), color in ENCODERS:
        c = QPointF(x, y)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qc("#0A0B0D"), 4.6))
        p.drawEllipse(c, 10, 10)
        if active:
            p.setPen(QPen(qc(color, 60), 6.5))
            p.drawEllipse(c, 10, 10)
        p.setPen(QPen(qc(color if active else "#3A414D"), 2.6))
        p.drawEllipse(c, 10, 10)
        knob = QRadialGradient(QPointF(x - 2, y - 2.5), 8)
        knob.setColorAt(0, qc("#2C3139"))
        knob.setColorAt(1, qc("#0C0D10"))
        p.setPen(QPen(qc("#050607"), 0.7))
        p.setBrush(knob)
        p.drawEllipse(c, 7.2, 7.2)
        # aba do seletor
        tab = _rounded(_poly((x - 1.6, y - 3), (x + 1.6, y - 3), (x + 2.4, y + 7.5), (x - 2.4, y + 7.5)), 0.8)
        p.setBrush(qc("#07080A"))
        p.setPen(QPen(qc("#2C3139"), 0.6))
        p.drawPath(tab)
        if active:
            _text(p, QRectF(x - 3, y - 9.6, 6, 2.6), "0", 2.2, color)


def _box(p: QPainter, r: QRectF, color: str, filled: bool = False):
    p.setPen(Qt.PenStyle.NoPen if filled else QPen(qc(color), 0.55))
    p.setBrush(qc(color) if filled else Qt.BrushStyle.NoBrush)
    p.drawRect(r)


def _num(v, fmt: str) -> str:
    return fmt.format(v) if isinstance(v, (int, float)) else "—"


def _ffb(tele: dict) -> str:
    return {1: "ON", -1: "STOP"}.get(tele.get("ffb"), "IDLE")


def _screen(p: QPainter, scr: QRectF, angle: float, torque: float, rng: int, tele: dict):
    """Tela no estilo das telas de corrida, com os dados do volante."""
    x, y, w = scr.left() + 1.5, scr.top() + 1.5, scr.width() - 3
    half = (w - 2) / 2

    # linha de cima: duas caixas contornadas em ciano
    rows = (("RANGE", f"{rng}°", "FFB", _ffb(tele)),
            ("TEMP", _num(tele.get("temp"), "{:.0f}°C"), "VOLT", _num(tele.get("volts"), "{:.1f}")))
    for i, (l1, v1, l2, v2) in enumerate(rows):
        r = QRectF(x + i * (half + 2), y, half, 8)
        _box(p, r, "#42C8F5")
        _text(p, QRectF(r.x() + 1, r.y() + 0.3, r.width() / 2, 3), l1, 2.1, theme.TEXT, False, LEFT)
        _text(p, QRectF(r.x() + 1, r.y() + 3.4, r.width() / 2, 4.2), v1, 3.4, theme.TEXT, True, LEFT)
        _text(p, QRectF(r.center().x(), r.y() + 0.3, r.width() / 2 - 1, 3), l2, 2.1, theme.TEXT, False, RIGHT)
        _text(p, QRectF(r.center().x(), r.y() + 3.4, r.width() / 2 - 1, 4.2), v2, 3.4,
              "#42C8F5" if i else theme.TEXT, True, RIGHT)

    # meio: caixa com ângulo e corrente; ângulo grande à direita
    mid = QRectF(x, y + 10, half - 4, 15)
    _box(p, mid, "#C9CED6")
    p.setPen(QPen(qc("#C9CED6"), 0.4))
    p.drawLine(QPointF(mid.center().x(), mid.top()), QPointF(mid.center().x(), mid.bottom()))
    for j, (lab, val) in enumerate((("Ângulo", f"{angle:.0f}"), ("Amps", _num(tele.get("amps"), "{:.1f}")))):
        cx = mid.x() + j * mid.width() / 2
        _text(p, QRectF(cx, mid.y() + 1.5, mid.width() / 2, 3.5), lab, 2.3, theme.TEXT, True,
              Qt.AlignmentFlag.AlignCenter, True)
        _text(p, QRectF(cx, mid.y() + 5.5, mid.width() / 2, 7), val, 4.4, theme.TEXT)
    _text(p, QRectF(x + half - 2, y + 9, half + 2, 17), f"{angle:.0f}°", 10.5, theme.TEXT)

    # torque: faixa laranja e faixa azul
    row = y + 27
    _box(p, QRectF(x, row, half, 7.5), "#FF5A2E", True)
    _text(p, QRectF(x + 1.5, row, half, 7.5), "Torque", 3.4, "#FFFFFF", False, LEFT, True)
    _text(p, QRectF(x, row, half - 1.5, 7.5), f"{torque * 100:+.0f}%", 4.4, "#FFFFFF", True, RIGHT)
    blue = QRectF(x + half + 2, row, half, 7.5)
    _box(p, blue, "#3E7BFF", True)
    _text(p, QRectF(blue.x() + 1.5, row, half, 7.5), "FORÇA", 3.4, "#FFFFFF", False, LEFT)
    fill = blue.adjusted(14, 2.3, -1.5, -2.3)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qc("#1C3E8C"))
    p.drawRect(fill)
    p.setBrush(qc("#FFFFFF"))
    p.drawRect(QRectF(fill.x(), fill.y(), fill.width() * min(1.0, abs(torque)), fill.height()))

    # caixinhas coloridas de baixo
    cells = (("POS", f"{angle / (rng / 2) * 100:+.0f}", "#FFD23F"), ("TRQ", f"{abs(torque) * 100:.0f}", "#FF9F2E"),
             ("RNG", str(rng), "#FF4D5E"), ("FFB", "1" if tele.get("ffb") == 1 else "0", "#C77DFF"),
             ("HZ", str(tele.get("hidrate", 0)), "#42C8F5"), ("EST", str(tele.get("estop", 0)), "#3E7BFF"))
    bw = (w - 5 * 1.2) / 6
    for i, (lab, val, color) in enumerate(cells):
        bx = x + i * (bw + 1.2)
        _box(p, QRectF(bx, row + 9, bw, 2.6), color, True)
        _text(p, QRectF(bx, row + 9, bw, 2.6), lab, 1.9, "#101114")
        _box(p, QRectF(bx, row + 11.6, bw, 6.3), color)
        _text(p, QRectF(bx, row + 11.6, bw, 6.3), val, 3.2, theme.TEXT)
