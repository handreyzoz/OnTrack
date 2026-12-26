"""Tela de início do OnTrack.

Segue marca/README.md e marca/splash/tela-inicio.html: janela sem moldura de 900 x 520 com cantos
de 10 px; à esquerda o logo com a animação "Largada", o texto legal, a linha de frases e a versão;
à direita a arte da versão (brand.SPLASH_ART). A "Largada" roda uma vez, só a entrada (a saída para
a direita do marca/animacao/largada.html fica de fora: a tela fecha antes).

A linha ao lado dos três quadradinhos não mostra etapas do carregamento: mostra frases de corrida
sorteadas de brand.PHRASES, trocando a cada PHRASE_MS, e uma frase de fim quando o app abre.
"""

import ctypes
import random
import sys
import time

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSettings, Qt,
                            QTimer, QVariantAnimation)
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication, QImage, QPainter,
                           QPainterPath, QPixmap)
from PySide6.QtWidgets import QWidget

from .. import __version__
from . import brand

W, H = 900, 520
RADIUS = 10
INFO_W = 460
PAD_TOP, PAD_RIGHT, PAD_BOTTOM, PAD_LEFT = 64, 48, 48, 56
LOGO_W, LOGO_H = 270, 36
ART_W = W - INFO_W                     # 440
ART_FOCUS_Y = 0.20                     # o corte vertical tira 20% da sobra em cima e 80% embaixo
GAP = 18

BG = "#0D0F13"
TEXT = "#E9ECF2"
LEGAL = "#C9CED8"
MUTED = "#8C95A8"
RED = "#E10600"
WHITE = "#FFFFFF"

SUBTITLE = "Central dos seus equipamentos de sim racing"
LEGAL_LINES = ("© 2026 OnTrack. Todos os direitos reservados.",
               "Avisos legais e mais detalhes na tela Sobre.")

# "Largada" (ciclo de 2,6 s do marca/animacao/largada.html; tempos em segundos)
WORD_IN, WORD_OVER, WORD_SETTLE = 0.078, 0.312, 0.442     # 3%, 12%, 17%
WORD_FROM, WORD_OVERSHOOT = -150.0, 8.0                    # unidades do SVG do logo
# traços: x, y, largura, altura, cor, atraso (unidades do SVG)
TRACES = ((-40, 58, 90, 3, WHITE, 0.00), (-70, 74, 120, 3, RED, 0.03), (-30, 90, 70, 3, WHITE, 0.06))
# (tempo, opacidade, escala, deslocamento) nos keyframes 3%, 8% e 19%
TRACE_KEYS = ((0.078, 0.0, 0.2, 0.0), (0.208, 1.0, 1.4, 60.0), (0.494, 0.0, 0.1, 120.0))
SQUARES_IN, SQUARES_DONE, SQUARES_FROM, COLUMN_STEP = 0.286, 0.546, -24.0, 0.035       # 11%, 21%
ENTRY_S = SQUARES_DONE + 6 * COLUMN_STEP                   # a última coluna termina em ~0,76 s

# três quadradinhos do status: x, y, lado, cor, atraso; ciclo de 1,2 s com pico em 30%
DOTS = ((0.0, 0.0, 8.0, RED, 0.00), (11.0, 2.0, 6.0, WHITE, 0.15), (20.0, 3.0, 4.5, WHITE, 0.30))
DOTS_CYCLE, DOTS_PEAK, DOTS_LOW = 1.2, 0.36, 0.2
SKEW = -0.2126                         # tan(-12°): a inclinação do itálico
DOTS_GAP, DOTS_W = 10, 27              # espaço entre a frase e os quadradinhos; largura deles

# frases: troca a cada PHRASE_MS com um fade de PHRASE_FADE_MS; a de fim fica END_MS antes de fechar
PHRASE_MS, PHRASE_FADE_MS, END_MS = 800, 150, 500
RECENT_KEY = "splash/ultimas_frases"   # frases da última abertura, para não repetir na próxima
MIN_LEFT = 8                           # se evitar as da última abertura deixar menos que isso, libera todas


def _bezier(x1: float, y1: float, x2: float, y2: float):
    """Curva de tempo do CSS: cubic-bezier(x1, y1, x2, y2)."""
    def coord(t, a, b):
        return 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3

    def ease(x: float) -> float:
        if x <= 0 or x >= 1:
            return min(max(x, 0.0), 1.0)
        lo, hi = 0.0, 1.0
        for _ in range(30):
            mid = (lo + hi) / 2
            if coord(mid, x1, x2) < x:
                lo = mid
            else:
                hi = mid
        return coord((lo + hi) / 2, y1, y2)
    return ease


ENTRA = _bezier(0.15, 0.85, 0.3, 1.0)
EASE = _bezier(0.25, 0.1, 0.25, 1.0)
EASE_OUT = _bezier(0.0, 0.0, 0.58, 1.0)


def _segment(t: float, t0: float, t1: float, curve) -> float:
    return curve((t - t0) / (t1 - t0))


def word_state(t: float) -> tuple[float, float]:
    """(deslocamento em unidades do SVG, opacidade) do nome no instante t."""
    if t <= WORD_IN:
        return WORD_FROM, 0.0
    if t < WORD_OVER:
        k = _segment(t, WORD_IN, WORD_OVER, ENTRA)
        return WORD_FROM + (WORD_OVERSHOOT - WORD_FROM) * k, k
    if t < WORD_SETTLE:
        return WORD_OVERSHOOT * (1 - _segment(t, WORD_OVER, WORD_SETTLE, ENTRA)), 1.0
    return 0.0, 1.0


def trace_state(t: float) -> tuple[float, float, float]:
    """(opacidade, escala, deslocamento) de um traço de velocidade, já descontado o atraso dele."""
    if t <= TRACE_KEYS[0][0]:
        return TRACE_KEYS[0][1:]
    for a, b in zip(TRACE_KEYS, TRACE_KEYS[1:]):
        if t < b[0]:
            k = _segment(t, a[0], b[0], EASE)
            return tuple(av + (bv - av) * k for av, bv in zip(a[1:], b[1:]))
    return TRACE_KEYS[-1][1:]


def column_state(t: float) -> tuple[float, float]:
    """(deslocamento em unidades do SVG, opacidade) de uma coluna do quadriculado."""
    if t <= SQUARES_IN:
        return SQUARES_FROM, 0.0
    if t < SQUARES_DONE:
        k = _segment(t, SQUARES_IN, SQUARES_DONE, EASE_OUT)
        return SQUARES_FROM * (1 - k), k
    return 0.0, 1.0


def dot_opacity(t: float) -> float:
    """Opacidade de um quadradinho do status, com t contado do início do ciclo dele."""
    t %= DOTS_CYCLE
    if t < DOTS_PEAK:
        return DOTS_LOW + (1 - DOTS_LOW) * EASE(t / DOTS_PEAK)
    return 1 - (1 - DOTS_LOW) * EASE((t - DOTS_PEAK) / (DOTS_CYCLE - DOTS_PEAK))


def reduced_motion() -> bool:
    """Se o sistema pede menos movimento (no Windows: "Efeitos de animação" desligado)."""
    if sys.platform != "win32":
        return False
    enabled = ctypes.c_int(1)
    SPI_GETCLIENTAREAANIMATION = 0x1042
    if not ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0):
        return False
    return not enabled.value


def _font(px: float) -> QFont:
    family = "Segoe UI" if "Segoe UI" in QFontDatabase.families() else QFont().family()
    f = QFont(family)
    f.setPixelSize(round(px))
    return f


def _cover(path: str, w: int, h: int, focus_y: float, dpr: float) -> QPixmap:
    """A imagem cortada para preencher w x h: centrada na horizontal e, na vertical, com
    `focus_y` da sobra cortada em cima (object-fit: cover; object-position: 50% 20%)."""
    img = QImage(path)
    out = QPixmap(round(w * dpr), round(h * dpr))
    out.fill(QColor(BG))
    if not img.isNull():
        scale = max(out.width() / img.width(), out.height() / img.height())
        sw, sh = round(img.width() * scale), round(img.height() * scale)
        scaled = img.scaled(sw, sh, Qt.AspectRatioMode.IgnoreAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
        p = QPainter(out)
        p.drawImage(0, 0, scaled, (sw - out.width()) // 2, round((sh - out.height()) * focus_y),
                    out.width(), out.height())
        p.end()
    out.setDevicePixelRatio(dpr)
    return out


class PhrasePicker:
    """Sorteia frases sem repetir na mesma abertura e evitando as da abertura anterior (`recent`).
    Se evitar essas deixar poucas, todas voltam ao sorteio."""

    def __init__(self, phrases: list[str], recent=(), rng: random.Random | None = None):
        self._all = list(phrases)
        self._rng = rng or random.Random()
        recent = set(recent)
        pool = [f for f in self._all if f not in recent]
        if len(pool) < max(1, min(MIN_LEFT, len(self._all) // 2)):
            pool = list(self._all)
        self._rng.shuffle(pool)
        self._pool = pool
        self.shown: list[str] = []

    def next(self) -> str | None:
        """A próxima frase, ou None se não houver outra diferente da última."""
        if not self._pool:  # abertura longa demais: todas já saíram; recomeça sem repetir a última
            self._pool = [f for f in self._all if not self.shown or f != self.shown[-1]]
            self._rng.shuffle(self._pool)
            if not self._pool:
                return None
        phrase = self._pool.pop()
        self.shown.append(phrase)
        return phrase


def _recent_phrases() -> list[str]:
    value = QSettings().value(RECENT_KEY, [])
    if isinstance(value, str):              # uma frase só volta como texto, não como lista
        return [value]
    return [str(v) for v in value or []]


class Splash(QWidget):
    def __init__(self, version: str = __version__):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.SplashScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # para os cantos arredondados
        self.setFixedSize(W, H)
        screen = QGuiApplication.primaryScreen()
        dpr = screen.devicePixelRatio() if screen else 1.0
        if screen:
            self.move(screen.availableGeometry().center() - self.rect().center())

        self._version = version
        self._art = _cover(brand.splash_art(version), ART_W, H, ART_FOCUS_Y, dpr)
        self._logo = brand.logo_parts()
        self._word = brand.render_svg(self._logo.word, LOGO_W, dpr)
        self._still = reduced_motion()

        self._entry = QVariantAnimation(self, startValue=0.0, endValue=ENTRY_S, duration=round(ENTRY_S * 1000))
        self._entry.valueChanged.connect(self.update)
        self._dots = QVariantAnimation(self, startValue=0.0, endValue=DOTS_CYCLE,
                                       duration=round(DOTS_CYCLE * 1000), loopCount=-1)
        self._dots.valueChanged.connect(self.update)
        self._started = False
        self._fade: QPropertyAnimation | None = None

        normal, end = brand.load_phrases()
        recent = _recent_phrases()
        self._picker = PhrasePicker(normal, recent)
        self._end_picker = PhrasePicker(end, recent)
        self._phrase = self._picker.next() or brand.DEFAULT_PHRASE
        self._old_phrase = ""
        self._swap = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=PHRASE_FADE_MS)
        self._swap.valueChanged.connect(self.update)
        self._swap.finished.connect(self._maybe_end)
        self._ticker = QTimer(self, interval=PHRASE_MS)
        self._ticker.timeout.connect(self._tick)
        self._shown_at: float | None = None
        self._win: QWidget | None = None
        self._min_s = 0.0
        self._ending = False
        self._remember()

    # ---------- API ----------

    @property
    def phrase(self) -> str:
        """A frase que está na tela (ou entrando)."""
        return self._phrase

    def finish(self, win: QWidget, min_ms: int = 0):
        """Chamado quando a janela principal está pronta. Depois de `min_ms` desde que a tela
        apareceu, mostra uma frase de fim por END_MS, abre a janela e fecha com um fade curto."""
        self._win = win
        self._min_s = min_ms / 1000
        if self._swap.state() != QAbstractAnimation.State.Running:  # trocando frase: espera o fade acabar
            self._maybe_end()

    # ---------- frases ----------

    def _elapsed(self) -> float:
        return float("inf") if self._shown_at is None else time.monotonic() - self._shown_at

    def _maybe_end(self):
        if self._win is not None and not self._ending and self._elapsed() >= self._min_s - 0.05:
            self._ending = True
            self._ticker.stop()
            phrase = self._end_picker.next()
            if phrase:
                self._set_phrase(phrase)
                QTimer.singleShot(END_MS, self._reveal)
            else:
                self._reveal()

    def _tick(self):
        self._maybe_end()
        if not self._ending:
            phrase = self._picker.next()
            if phrase:
                self._set_phrase(phrase)

    def _set_phrase(self, phrase: str):
        self._old_phrase, self._phrase = self._phrase, phrase
        if not self._still:
            self._swap.start()
        self._remember()
        self.update()

    def _remember(self):
        QSettings().setValue(RECENT_KEY, self._picker.shown + self._end_picker.shown)

    def _reveal(self):
        win = self._win
        win.show()
        win.raise_()
        win.activateWindow()
        self._fade = QPropertyAnimation(self, b"windowOpacity", self, duration=180, startValue=1.0, endValue=0.0,
                                        easingCurve=QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self.close)
        self._fade.start()

    # ---------- Qt ----------

    def showEvent(self, e):
        super().showEvent(e)
        if self._shown_at is None:
            self._shown_at = time.monotonic()
            self._ticker.start()
        if not self._started and not self._still:
            self._started = True
            self._entry.start()
            self._dots.start()

    def hideEvent(self, e):
        self._entry.stop()
        self._dots.stop()
        self._ticker.stop()
        super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, 0, W, H), RADIUS, RADIUS)
        p.setClipPath(shape)
        p.fillRect(self.rect(), QColor(BG))
        p.drawPixmap(INFO_W, 0, self._art)

        self._paint_logo(p, ENTRY_S if self._still else float(self._entry.currentValue() or 0.0))

        width = INFO_W - PAD_LEFT - PAD_RIGHT
        body = _font(12)
        fm = QFontMetricsF(body)
        p.setFont(body)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(PAD_LEFT, PAD_TOP + LOGO_H + 8, width, fm.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, SUBTITLE)

        # pé da coluna, de baixo para cima: versão, status e texto legal, com 18 px entre eles
        small = _font(11)
        fm_small = QFontMetricsF(small)
        version_top = H - PAD_BOTTOM - fm_small.height()
        status_h = max(fm.height(), 10.0)
        status_top = version_top - GAP - status_h
        legal_line = 18.0                                        # 12 px com line-height 1.5
        legal_top = status_top - GAP - legal_line * len(LEGAL_LINES)

        p.setPen(QColor(LEGAL))
        for i, line in enumerate(LEGAL_LINES):
            p.drawText(QRectF(PAD_LEFT, legal_top + i * legal_line, width, legal_line),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, line)
        # frase: a que sai some na primeira metade do fade e a nova aparece na segunda
        k = 1.0 if self._swap.state() != QAbstractAnimation.State.Running else float(self._swap.currentValue())
        if k < 0.5 and self._old_phrase:
            phrase, alpha = self._old_phrase, 1 - 2 * k
        else:
            phrase, alpha = self._phrase, (2 * k - 1) if self._old_phrase else 1.0
        phrase = fm.elidedText(phrase, Qt.TextElideMode.ElideRight, width - DOTS_GAP - DOTS_W)
        color = QColor(TEXT)
        color.setAlphaF(max(0.0, min(1.0, alpha)))
        p.setPen(color)
        p.drawText(QRectF(PAD_LEFT, status_top, width, status_h),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, phrase)
        self._paint_dots(p, PAD_LEFT + fm.horizontalAdvance(phrase) + DOTS_GAP, status_top + (status_h - 10) / 2)

        p.setFont(small)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(PAD_LEFT, version_top, width, fm_small.height()),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, f"Versão {self._version}")

    def _paint_logo(self, p: QPainter, t: float):
        view = self._logo.view
        s = LOGO_W / view.width()
        p.save()
        p.translate(PAD_LEFT, PAD_TOP)
        p.scale(s, s)
        p.translate(-view.x(), -view.y())       # daqui em diante, unidades do SVG
        p.setPen(Qt.PenStyle.NoPen)

        # traços de velocidade atrás do nome, esticando a partir da ponta direita
        if not self._still:
            for x, y, w, h, color, delay in TRACES:
                opacity, scale, shift = trace_state(t - delay)
                if opacity <= 0:
                    continue
                c = QColor(color)
                c.setAlphaF(opacity)
                p.setBrush(c)
                p.drawRect(QRectF(x + w + scale * (shift - w), y, scale * w, h))

        # o nome
        dx, opacity = word_state(t)
        if opacity > 0:
            p.save()
            p.setOpacity(opacity)
            p.translate(view.x() + dx, view.y())
            p.scale(1 / s, 1 / s)
            p.drawPixmap(QPointF(0, 0), self._word)
            p.restore()

        # quadriculado, uma coluna a cada 35 ms
        for i, column in enumerate(self._logo.columns):
            dx, opacity = column_state(t - i * COLUMN_STEP)
            if opacity <= 0:
                continue
            p.save()
            p.translate(dx, 0)
            p.setOpacity(opacity)
            for poly, color in column:
                p.setBrush(color)
                p.drawPolygon(poly)
            p.restore()
        p.restore()

    def _paint_dots(self, p: QPainter, x: float, y: float):
        cycle = float(self._dots.currentValue() or 0.0)
        first_loop = self._dots.currentLoop() == 0
        p.save()
        p.translate(x, y)
        p.shear(SKEW, 0)
        p.translate(2, 0)
        p.setPen(Qt.PenStyle.NoPen)
        for dx, dy, size, color, delay in DOTS:
            if self._still:
                opacity = 1.0
            elif first_loop and cycle < delay:
                opacity = DOTS_LOW                  # antes do atraso dele: o começo do ciclo
            else:
                opacity = dot_opacity(cycle - delay)
            c = QColor(color)
            c.setAlphaF(opacity)
            p.setBrush(c)
            p.drawRect(QRectF(dx, dy, size, size))
        p.restore()
