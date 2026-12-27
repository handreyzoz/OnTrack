"""A tela da button box desenhada no app, com as mesmas letras, ícones e medidas do firmware (firmware/button-box/src/screen.cpp)."""

import os
from functools import lru_cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase, QFontMetricsF, QPainter, QPen, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import box_keys
from ..box_control import BoxControl
from ..box_screen import short_name, short_value
from ..devices.box import BoxDevice
from . import theme
from .box_icons import ICONS, svg
from .theme import qc

# As medidas e as cores do screen.cpp e do draw.h
W, H, NAV_Y, NAV_H = 320, 240, 200, 40
WIDE, NARROW, RADIUS, LEAN = 125, 65, 11, 0.2126          # LEAN: a inclinação do logo, 12 graus
NAV, KEY, INK, SOFT, DIM = "#12151B", "#1C212A", "#FFFFFF", "#B4BCCB", "#667085"
TAB_ICONS = ("wheel", "tool", "bolt", "tune")
TITLES = (*box_keys.PAGES, "Ajustes")
TUNES_TAB = len(box_keys.PAGES)
BEZEL = 12
FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fontes")
W_ = QFont.Weight


@lru_cache
def font(file: str, size: int, weight: QFont.Weight, italic: bool = False) -> QFont:
    families = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(os.path.join(FONTS, file)))
    f = QFont(families[0] if families else "")
    f.setPixelSize(size)
    f.setWeight(weight)
    f.setItalic(italic)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def small() -> QFont:
    return font("SairaCondensed-SemiBold.ttf", 17, W_.DemiBold)


def italic(size: int = 17) -> QFont:
    return font("Saira-BlackItalic.ttf", size, W_.Black, True)


@lru_cache(maxsize=None)
def _drawing(name: str, color: str) -> QSvgRenderer:
    return QSvgRenderer(QByteArray(svg(name, color)))


def draw_icon(p: QPainter, name: str, color: str, x: float, y: float, size: float):
    _drawing(name, color).render(p, QRectF(x, y, size, size))


def cell(i: int) -> QRectF:
    return QRectF(6 + i % 3 * 105, 6 + i // 3 * 97, 98, 90)


class ScreenPicture(QWidget):
    tab_picked = Signal(int)
    key_picked = Signal(int)             # a posição na página, de 0 a 5

    def __init__(self, device: BoxDevice, control: BoxControl):
        super().__init__()
        self.device, self.control = device, control
        self.tab, self.selected = 0, 0
        self.setMinimumSize(300, 230)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Tela da button box")
        device.key_changed.connect(lambda _: self.update())
        device.changed.connect(self.update)

    def sizeHint(self) -> QSize:
        return QSize(440, 336)

    def show_key(self, tab: int, selected: int):
        self.tab, self.selected = tab, selected
        self.update()

    def _tab_rect(self, t: int) -> QRectF:
        return QRectF(t * NARROW + (WIDE - NARROW if t > self.tab else 0), NAV_Y, WIDE if t == self.tab else NARROW, NAV_H)

    @property
    def _place(self) -> tuple[float, float, float]:
        """A escala e o canto da tela no widget."""
        k = min((self.width() - 2 * BEZEL) / W, (self.height() - 2 * BEZEL) / H)
        return k, (self.width() - W * k) / 2, (self.height() - H * k) / 2

    def mousePressEvent(self, e):
        k, x0, y0 = self._place
        at = QPointF((e.position().x() - x0) / k, (e.position().y() - y0) / k)
        for t in range(len(TITLES)):
            if self._tab_rect(t).contains(at):
                self.tab_picked.emit(t)
                return
        if self.tab != TUNES_TAB:
            for i in range(box_keys.KEYS_IN_PAGE):
                if cell(i).contains(at):
                    self.key_picked.emit(i)

    # ---------- o desenho ----------

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        k, x, y = self._place
        p.setPen(QPen(qc(theme.BORDER_HI), 1))
        p.setBrush(qc("#07080A"))
        p.drawRoundedRect(QRectF(x - BEZEL + 0.5, y - BEZEL + 0.5, W * k + 2 * BEZEL - 1, H * k + 2 * BEZEL - 1), 14, 14)
        p.translate(x, y)
        p.scale(k, k)
        p.setClipRect(QRectF(0, 0, W, H))
        p.fillRect(QRectF(0, 0, W, H), qc(theme.BG))
        for i in range(box_keys.KEYS_IN_PAGE):
            self._draw_tune(p, i) if self.tab == TUNES_TAB else self._draw_key(p, i)
        self._draw_tabs(p)

    def _card(self, p: QPainter, r: QRectF, color: str):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qc(color))
        p.drawRoundedRect(r, RADIUS, RADIUS)

    def _text(self, p: QPainter, f: QFont, r: QRectF, text: str, color: str, lines: int = 1):
        p.setFont(f)
        p.setPen(qc(color))
        center = Qt.AlignmentFlag.AlignCenter
        if lines == 1:
            p.drawText(r, center, QFontMetricsF(f).elidedText(text, Qt.TextElideMode.ElideRight, r.width()))
        else:
            p.drawText(r, center | Qt.TextFlag.TextWordWrap, text)

    def _draw_key(self, p: QPainter, i: int):
        r = cell(i)
        key = self.device.keys.get(self.tab * box_keys.KEYS_IN_PAGE + i, box_keys.ScreenKey())
        self._card(p, r, NAV if key.kind == box_keys.NOTHING else KEY)
        if i == self.selected:
            p.setPen(QPen(qc(theme.ACCENT), 2.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1.25, 1.25, -1.25, -1.25), RADIUS - 1, RADIUS - 1)
        if key.kind == box_keys.NOTHING:
            return
        if key.icon in ICONS:
            draw_icon(p, key.icon, INK, r.x() + 30, r.y() + (14 if key.name else 26), 38)
            self._text(p, small(), QRectF(r.x() + 4, r.y() + 61, 90, 20), key.name, INK)
        else:
            self._text(p, italic(), QRectF(r.x() + 5, r.y(), 88, r.height()), key.name, INK, 2)

    def _draw_tune(self, p: QPainter, i: int):
        r, tune = cell(i), self.control.tunes[i]
        value = short_value(tune)
        self._card(p, r, KEY)
        self._text(p, small(), QRectF(r.x() + 4, r.y() + 12, 90, 20), short_name(tune), SOFT)
        number = value[:1].isdigit() and len(value) <= 5
        self._text(p, italic(29 if number else 17), QRectF(r.x() + 4, r.y() + 34, 90, 48), value, INK, 1 if number else 2)

    def _draw_tabs(self, p: QPainter):
        p.fillRect(QRectF(0, NAV_Y, W, NAV_H), qc(NAV))
        for t, title in enumerate(TITLES):
            r = self._tab_rect(t)
            if t != self.tab:
                draw_icon(p, TAB_ICONS[t], DIM, r.x() + (r.width() - 24) / 2, r.y() + 8, 24)
                continue
            left = r.x() - (20 if t == 0 else 0)                       # na ponta, o vermelho encosta na borda
            right = r.right() - 16 + (40 if t == TUNES_TAB else 0)
            lean = NAV_H * LEAN
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc(theme.ACCENT))
            p.drawPolygon(QPolygonF([QPointF(left + lean, NAV_Y), QPointF(right + lean, NAV_Y), QPointF(right, H), QPointF(left, H)]))
            draw_icon(p, TAB_ICONS[t], INK, r.x() + 14, r.y() + 8, 24)
            p.setFont(italic())
            p.setPen(qc(INK))
            p.drawText(QRectF(r.x() + 42, NAV_Y, 90, NAV_H), Qt.AlignmentFlag.AlignVCenter, title)
