"""O que gira no meio do Painel, junto com o real.

Com um aro ligado, é a foto dele: um que tem tela mostra o ângulo nela (draw_photo) e o aro OnTrack no
centro (draw_rim). Sem nenhum, é a foto do servo da base, em que só o flange gira (draw_base).
Se o arquivo faltar, cai no volante desenhado em código (draw), em "unidades" (y para baixo)
com o centro na origem: ~210 de largura, ~135 de altura, tudo dentro de um círculo de raio
EXTENT em qualquer rotação.
"""

import math
import os
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPainterPathStroker, QPen, QPixmap, QRadialGradient, QTransform)

from . import theme
from .theme import qc

EXTENT = 108
_HERE = os.path.dirname(os.path.abspath(__file__))


@dataclass(frozen=True)
class ScreenWheel:
    """A foto de um volante com tela, em pixels da própria imagem, que tem o fundo transparente."""
    path: str
    center: QPointF                                 # meio do contorno: o volante gira em torno daqui
    extent: float                                   # raio que cobre a imagem em qualquer rotação
    screen: QRectF
    top_leds: tuple[QPointF, ...] = ()              # acendem com o torque
    side_leds: tuple[QPointF, ...] = ()             # acendem na parada de emergência


F499 = ScreenWheel(os.path.join(_HERE, "volante.png"), QPointF(384, 261), 395, QRectF(236.5, 36.5, 292.5, 175.5),
                   tuple(QPointF(289.5 + 17.0 * i, 20.0) for i in range(12)),
                   tuple(QPointF(x, 29.0 + 15.625 * i) for x in (214.5, 552.0) for i in range(5)))
HYPR = ScreenWheel(os.path.join(_HERE, "assets", "hypr.png"), QPointF(256, 170), 264, QRectF(163, 57, 187, 104))
SCREEN_RADIUS = 2
LED_R = 6.2
TOP_LED_COLORS = [theme.GREEN] * 4 + [theme.YELLOW] * 4 + [theme.RED] * 3 + ["#5B86FF"]
SCREEN_UNITS_H = 49                             # altura da tela em que _screen foi desenhada

# O servo da base, em pixels da própria foto, 662 x 547
BASE_PATH = os.path.join(_HERE, "assets", "base.png")
BASE_CENTER = QPointF(331.3, 292)               # o centro do flange
BASE_EXTENT = 414
BASE_FLANGE_R = 153
BASE_CAP, BASE_CAP_R = QPointF(331, 300), 67    # a tampa do meio, um pouco abaixo por causa da perspectiva
BASE_RING = QRectF(136.5, 65, 390, 389)         # o anel prateado em volta do flange
BASE_LABEL = QRectF(180, 458, 302, 76)          # a chapa lisa embaixo do flange, onde o ângulo aparece

# Aro USB (firmware/aro-usb), em pixels da própria foto, 1024 x 1024. Os LEDs dela já vêm apagados.
RIM_PATH = os.path.join(_HERE, "assets", "aro-ontrack.png")
RIM_CENTER = QPointF(511.5, 511.5)
RIM_EXTENT = 494
RIM_LEDS = [QPointF(364.7 + 32.55 * i, 333.2) for i in range(10)]
RIM_LED_R = 7.8
RIM_LED_COLORS = [theme.GREEN] * 4 + [theme.YELLOW] * 3 + [theme.RED] * 3    # as do perfil de RPM no SimHub
RIM_HUB = QPointF(511, 481)                     # círculo do centro: o aro não tem tela, o ângulo fica aqui
RIM_HUB_R = 70

_images: dict[str, QImage | None] = {}          # foto de cada arquivo, ou None se não abriu
_photo_cache: tuple | None = None               # ((arquivo, escala, dpr), pixmap)
_disc_cache: tuple | None = None                # ((escala, dpr), as partes do servo que giram)


def photo(path: str) -> QImage | None:
    """A foto, ou None se ela não existir ou não abrir."""
    if path not in _images:
        im = QImage(path)
        _images[path] = None if im.isNull() else im.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    return _images[path]


def photo_pixmap(path: str, scale: float, dpr: float) -> QPixmap:
    """A foto já reduzida para esta escala, com filtro suave. Assim cada quadro só gira
    uma imagem pronta, e o painel redesenha 25 vezes por segundo."""
    global _photo_cache
    key = (path, round(scale, 4), dpr)
    if _photo_cache is None or _photo_cache[0] != key:
        im = photo(path)
        scaled = im.scaled(max(1, round(im.width() * scale * dpr)), max(1, round(im.height() * scale * dpr)),
                           Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        pm = QPixmap.fromImage(scaled)
        pm.setDevicePixelRatio(dpr)
        _photo_cache = (key, pm)
    return _photo_cache[1]


def _disc(center: QPointF, radius: float, scale: float, dpr: float) -> QPixmap:
    """Um círculo recortado da foto do servo, já na escala."""
    side = 2 * radius * scale
    pm = QPixmap(math.ceil(side * dpr), math.ceil(side * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(Qt.GlobalColor.black)
    p.drawEllipse(QRectF(0, 0, side, side))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.drawPixmap(QPointF((radius - center.x()) * scale, (radius - center.y()) * scale), photo_pixmap(BASE_PATH, scale, dpr))
    p.end()
    return pm


def draw_base(p: QPainter, scale: float, dpr: float, angle: float, torque: float,
              active: bool = True, tele: dict | None = None):
    """Desenha o servo com o centro do flange na origem do painter, que aqui não vem girado: a base fica parada."""
    global _disc_cache
    stopped = (tele or {}).get("estop") == 1
    key = (round(scale, 4), dpr)
    if _disc_cache is None or _disc_cache[0] != key:
        _disc_cache = key, [(c, r, _disc(c, r, scale, dpr)) for c, r in ((BASE_CENTER, BASE_FLANGE_R), (BASE_CAP, BASE_CAP_R))]
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.translate(-BASE_CENTER.x() * scale, -BASE_CENTER.y() * scale)
    p.drawPixmap(QPointF(0, 0), photo_pixmap(BASE_PATH, scale, dpr))
    for center, radius, pm in _disc_cache[1]:
        p.save()
        p.translate(center * scale)
        p.rotate(angle)
        p.drawPixmap(QPointF(-radius * scale, -radius * scale), pm)
        p.restore()
    p.scale(scale, scale)

    # O anel acende com o torque, para o lado da força; na parada de emergência, inteiro em vermelho
    sweep = 180 * max(-1.0, min(1.0, torque)) if active and not stopped else 0
    if stopped or abs(sweep) > 1:
        color = theme.RED if stopped or abs(torque) > 0.95 else theme.CYAN
        for width, alpha in ((16, 60), (6, 255)):
            p.setPen(QPen(qc(color, alpha), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(BASE_RING, 90 * 16, round((360 if stopped else -sweep) * 16))
    if active:
        _text(p, BASE_LABEL, f"{angle:.0f}°", 58, theme.TEXT)
    else:
        _text(p, BASE_LABEL, "IGNITION OFF" if stopped else "SEM SINAL", 36, theme.TEXT if stopped else theme.MUTED)
    p.restore()


def draw_photo(p: QPainter, wheel: ScreenWheel, scale: float, dpr: float, angle: float, torque: float,
               active: bool = True, tele: dict | None = None):
    """Desenha o volante da foto centrado na origem do painter (já girado), em `scale` px por pixel da foto."""
    tele = tele or {}
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawPixmap(QPointF(-wheel.center.x() * scale, -wheel.center.y() * scale), photo_pixmap(wheel.path, scale, dpr))
    p.scale(scale, scale)
    p.translate(-wheel.center.x(), -wheel.center.y())

    # LEDs de cima acendem com o torque; os das laterais, com a parada de emergência.
    # Apagados ficam escuros, por cima dos pontos brancos da foto.
    lit = round(min(1.0, abs(torque)) * len(wheel.top_leds)) if active else 0
    for i, (c, color) in enumerate(zip(wheel.top_leds, TOP_LED_COLORS)):
        _glow_dot(p, c, LED_R, color, i < lit)
    stopped = tele.get("estop") == 1
    for c in wheel.side_leds:
        _glow_dot(p, c, LED_R, theme.RED, stopped)

    # tela: cobre a da foto e mostra o ângulo, como o volante desenhado em código
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qc("#05070A"))
    p.drawRoundedRect(wheel.screen.adjusted(-0.5, -0.5, 0.5, 0.5), SCREEN_RADIUS, SCREEN_RADIUS)
    s = wheel.screen.height() / SCREEN_UNITS_H
    p.translate(wheel.screen.topLeft())
    p.scale(s, s)
    scr = QRectF(0, 0, wheel.screen.width() / s, SCREEN_UNITS_H)
    if active:
        _screen(p, scr, angle)
    else:
        _text(p, scr, "IGNITION OFF" if stopped else "SEM SINAL", 8.5, theme.TEXT if stopped else theme.FAINT)
    p.restore()


def draw_rim(p: QPainter, scale: float, dpr: float, angle: float, torque: float,
             active: bool = True, tele: dict | None = None):
    """Desenha a foto do aro USB, do mesmo jeito que draw_photo."""
    stopped = (tele or {}).get("estop") == 1
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawPixmap(QPointF(-RIM_CENTER.x() * scale, -RIM_CENTER.y() * scale), photo_pixmap(RIM_PATH, scale, dpr))
    p.scale(scale, scale)
    p.translate(-RIM_CENTER.x(), -RIM_CENTER.y())

    # LEDs: acendem com o torque; na parada de emergência, todos vermelhos
    lit = round(min(1.0, abs(torque)) * len(RIM_LEDS)) if active else 0
    for i, (c, color) in enumerate(zip(RIM_LEDS, RIM_LED_COLORS)):
        _glow_dot(p, c, RIM_LED_R, theme.RED if stopped else color, stopped or i < lit)

    # O ângulo fica sempre de pé, mesmo com o aro girado
    p.translate(RIM_HUB)
    p.rotate(-angle)
    hub = QRectF(-RIM_HUB_R, -RIM_HUB_R, 2 * RIM_HUB_R, 2 * RIM_HUB_R)
    if active:
        text = f"{angle:.0f}°"
        _text(p, hub, text, 50 if len(text) < 5 else 40, theme.TEXT)
    else:
        _text(p, hub, "IGNITION\nOFF" if stopped else "SEM\nSINAL", 23, theme.TEXT if stopped else theme.FAINT)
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


def draw(p: QPainter, angle: float, torque: float, active: bool = True, tele: dict | None = None):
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
        _screen(p, scr, angle)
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


def _screen(p: QPainter, scr: QRectF, angle: float):
    """Tela do volante: só o ângulo, grande. É o único lugar do app que mostra o ângulo."""
    _text(p, scr, f"{angle:.0f}°", scr.height() * 0.46, theme.TEXT)
