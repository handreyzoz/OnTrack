"""Componentes visuais: cartões de ajuste, volante animado, gráfico ao vivo."""

from collections import deque
import math

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QGraphicsOpacityEffect, QHBoxLayout,
                               QInputDialog, QLabel, QLayout, QPushButton, QSizePolicy, QSlider, QToolButton,
                               QVBoxLayout, QWidget)

from .. import settings
from ..board import CONNECTED, Board
from ..devices import F499, HYPR, RIM
from . import formula_wheel, icons, theme
from .theme import qc


def label(text: str = "", name: str | None = None, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def card(name: str = "card") -> QFrame:
    f = QFrame()
    f.setObjectName(name)
    return f


def section(text: str) -> QLabel:
    return label(text.upper(), "section")


class FlowLayout(QLayout):
    """Põe um do lado do outro e passa para a linha de baixo quando a largura acaba."""

    def __init__(self, gap: int):
        super().__init__()
        self.setSpacing(gap)
        self.setContentsMargins(0, 0, 0, 0)
        self._items = []

    def addItem(self, item):
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect):
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect: QRect, move: bool) -> int:
        """Devolve a altura que os itens ocupam nesta largura."""
        x = y = row = 0
        for item in self._items:
            if item.isEmpty():        # escondido
                continue
            size = item.sizeHint()
            if x and x + size.width() > rect.width():
                x, y, row = 0, y + row + self.spacing(), 0
            if move:
                item.setGeometry(QRect(rect.topLeft() + QPoint(x, y), size))
            x, row = x + size.width() + self.spacing(), max(row, size.height())
        return y + row


class Slider(QSlider):
    """Slider que só reage à rolagem do mouse quando está em foco (evita mudar sem querer ao rolar a página)."""

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()

    def mousePressEvent(self, e):
        # Clicar na trilha leva o slider direto até o ponto clicado
        if e.button() == Qt.MouseButton.LeftButton:
            span = max(1, self.width() - 18)
            x = min(max(e.position().x() - 9, 0), span)
            value = self.minimum() + round((self.maximum() - self.minimum()) * x / span / self.singleStep()) * self.singleStep()
            self.setValue(value)
        super().mousePressEvent(e)


class Toggle(QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._pos = 0.0
        self._anim = QVariantAnimation(self, duration=140, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_pos)
        self.toggled.connect(self._animate)

    def _set_pos(self, v):
        self._pos = float(v)
        self.update()

    def _animate(self, on: bool):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def set_silent(self, on: bool):
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._set_pos(1.0 if on else 0.0)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        off, on = qc(theme.INPUT), qc(theme.ACCENT)
        if not self.isEnabled():
            on = qc(theme.BORDER_HI)
        c = QColor.fromRgbF(off.redF() + (on.redF() - off.redF()) * self._pos,
                            off.greenF() + (on.greenF() - off.greenF()) * self._pos,
                            off.blueF() + (on.blueF() - off.blueF()) * self._pos)
        p.setPen(QPen(qc(theme.BORDER_HI), 1) if self._pos < 0.5 else Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), r.height() / 2, r.height() / 2)
        d = r.height() - 8
        x = 4 + (r.width() - d - 8) * self._pos
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qc(theme.TEXT if self.isEnabled() else theme.FAINT))
        p.drawEllipse(QRectF(x, 4, d, d))


class SettingCard(QFrame):
    """Um ajuste do equipamento: título, valor, explicação e controle. `board` é o Board ou qualquer
    equipamento com values, missing, info, state, set_value e os mesmos sinais (OnTrackDevice)."""

    def __init__(self, param: settings.Param, board: Board, compact: bool = False):
        super().__init__()
        self.setObjectName("card")
        self.p = param
        self.board = board
        self._value: int | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 14, 14)
        lay.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.title = label(param.label, "cardTitle")
        top.addWidget(self.title)
        top.addStretch()
        self.value_btn = QPushButton("—")
        self.value_btn.setObjectName("value")
        self.value_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.value_btn.setToolTip("Clique para digitar um valor exato")
        self.value_btn.clicked.connect(self._type_value)
        top.addWidget(self.value_btn)
        self.reset_btn = QToolButton()
        self.reset_btn.setObjectName("reset")
        self.reset_btn.setIcon(icons.icon("reset", theme.FAINT, 14))
        self.reset_btn.setIconSize(QSize(14, 14))
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.setToolTip("Voltar ao padrão")
        self.reset_btn.clicked.connect(self._reset)
        top.addWidget(self.reset_btn)
        lay.addLayout(top)
        # Só depois de o botão estar dentro do cartão: mostrar um widget sem pai cria uma
        # janela própria, que pisca na tela enquanto o app abre.
        self.reset_btn.setVisible(param.default is not None)

        if param.help and not compact:
            self.help = label(param.help, "cardHelp", wrap=True)
            lay.addWidget(self.help)
            lay.addSpacing(4)

        self.slider = self.toggle = None
        self.seg: QButtonGroup | None = None
        if param.kind == settings.SLIDER:
            self.slider = Slider()
            self.slider.setRange(param.min, param.max)
            self.slider.setSingleStep(param.step)
            self.slider.setPageStep(param.step * 10)
            self.slider.valueChanged.connect(self._slider_moved)
            self.slider.sliderReleased.connect(lambda: self._commit(self.slider.value(), True))
            lay.addWidget(self.slider)
        elif param.kind == settings.TOGGLE:
            self.toggle = Toggle()
            self.toggle.toggled.connect(lambda on: self._commit(1 if on else 0, True))
            top.insertWidget(top.count() - 2, self.toggle)
            self.value_btn.hide()
        elif param.kind == settings.CHOICE:
            row = FlowLayout(6)
            self.seg = QButtonGroup(self)
            self.seg.setExclusive(True)
            for text, v in param.choices:
                b = QPushButton(text)
                b.setObjectName("seg")
                b.setCheckable(True)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                self.seg.addButton(b, v)
                row.addWidget(b)
            self.seg.idClicked.connect(lambda v: self._commit(v, True))
            lay.addLayout(row)
            self.more_lbl = label("", "muted", wrap=True)
            self.more_lbl.hide()
            lay.addWidget(self.more_lbl)
            self.value_btn.hide()

        self.presets: list[QPushButton] = []
        if param.presets:
            row = QHBoxLayout()
            row.setSpacing(6)
            for v in param.presets:
                b = QPushButton(param.text(v, {}))
                b.setObjectName("preset")
                b.setCheckable(True)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, v=v: self._commit(v, True))
                row.addWidget(b)
                self.presets.append(b)
            row.addStretch()
            lay.addLayout(row)

        self.missing_lbl = label("Não disponível neste firmware", "faint")
        self.missing_lbl.hide()
        lay.addWidget(self.missing_lbl)
        lay.addStretch()
        self.full_row = param.kind == settings.CHOICE

        board.value_changed.connect(self._on_value)
        board.unsupported.connect(self._on_unsupported)
        board.state_changed.connect(lambda _: self._refresh_enabled())
        if param.key in board.values:
            self._on_value(param.key, board.values[param.key])
        self._refresh_enabled()

    # vindo da placa
    def _on_value(self, key: str, value: int):
        if key != self.p.key:
            self._refresh_enabled()
            return
        self._value = value
        self.value_btn.setText(self.p.text(value, self.board.info))
        if self.slider and not self.slider.isSliderDown():
            if value > self.slider.maximum():
                self.slider.setMaximum(value)
            self.slider.blockSignals(True)
            self.slider.setValue(value)
            self.slider.blockSignals(False)
        if self.toggle:
            self.toggle.set_silent(bool(value))
        if self.seg and self.seg.button(value):
            self.seg.button(value).setChecked(True)
        for b, v in zip(self.presets, self.p.presets):
            b.setChecked(v == value)
        self._refresh_enabled()

    def _on_unsupported(self, key: str):
        if key == self.p.key:
            self._refresh_enabled()

    def _refresh_enabled(self):
        missing = self.p.key in self.board.missing
        ready = self.board.state == CONNECTED and not missing and self._value is not None
        if ready and self.p.enabled_if:
            ready = self.p.enabled_if(self.board.values)
        for w in (self.slider, self.toggle, self.value_btn, self.reset_btn, *self.presets):
            if w:
                w.setEnabled(ready)
        if self.seg:
            for b in self.seg.buttons():
                b.setEnabled(self.board.state == CONNECTED and not missing)
            self._refresh_choices()
        self.missing_lbl.setVisible(missing)
        if self.board.state != CONNECTED:
            self.value_btn.setText("—")

    def _refresh_choices(self):
        """Esconde as escolhas que o firmware do equipamento ainda não tem."""
        if not self.p.choice_if or self.board.state != CONNECTED:
            return
        new = [b for b in self.seg.buttons() if not self.p.choice_if(self.seg.id(b), self.board.info)]
        for b in self.seg.buttons():
            b.setVisible(b not in new)
        self.more_lbl.setText(f"Atualize o firmware, na aba Firmware, para ter mais {len(new)}.")
        self.more_lbl.setVisible(bool(new))
        self.reset_btn.setVisible(self.p.choice_if(self.p.default, self.board.info))

    # vindo do usuário
    def _slider_moved(self, value: int):
        step = self.p.step
        if step > 1:
            value = round(value / step) * step
        self.value_btn.setText(self.p.text(value, self.board.info))
        for b, v in zip(self.presets, self.p.presets):
            b.setChecked(v == value)
        self._commit(value, not self.slider.isSliderDown())

    def _commit(self, value: int, immediate: bool):
        if value == self._value and not immediate:
            return
        self._value = value
        self.board.set_value(self.p.key, value, immediate=immediate)

    def _reset(self):
        if self.p.default is not None:
            self._commit(self.p.default, True)

    def _type_value(self):
        cur = self._value if self._value is not None else (self.p.default or self.p.min)
        maximum = 32767 if self.p.cmd == "degrees" else max(self.p.max, cur)
        v, ok = QInputDialog.getInt(self, self.p.label, f"Valor ({self.p.min} a {maximum}):",
                                    cur, self.p.min, maximum, self.p.step)
        if ok:
            self._commit(v, True)


class WheelGauge(QWidget):
    """Volante que gira junto com o real, com arco mostrando a posição dentro da rotação."""

    WHEELS = {F499.key: formula_wheel.F499, HYPR.key: formula_wheel.HYPR}

    def __init__(self):
        super().__init__()
        self.angle = 0.0
        self.range = 900
        self.torque = 0.0
        self.active = False
        self.tele: dict = {}
        self.rim = ""                           # Known.key do aro que está na base; vazio: mostra o servo dela
        self.setMinimumSize(260, 260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_rim(self, key: str):
        if key != self.rim:
            self.rim = key
            self.update()

    def set_angle(self, angle: float, rng: int, torque: float = 0.0, active: bool = True, tele: dict | None = None):
        self.angle, self.range, self.torque, self.active = angle, max(rng, 1), torque, active
        self.tele = tele or {}
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        c = QPointF(self.width() / 2, self.height() / 2)
        R = side / 2 - 8

        # arco de rotação (-135° a +135° = batente a batente)
        arc = QRectF(c.x() - R, c.y() - R, 2 * R, 2 * R)
        p.setPen(QPen(qc(theme.INPUT), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(arc, int(-45 * 16), int(270 * 16))
        frac = max(-1.0, min(1.0, self.angle / (self.range / 2)))
        sweep = -frac * 135
        grad = QConicalGradient(c, 90)
        grad.setColorAt(0, qc(theme.ACCENT_HI))
        grad.setColorAt(0.5, qc(theme.ACCENT))
        grad.setColorAt(1, qc(theme.ACCENT_HI))
        p.setPen(QPen(QBrush(grad), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if abs(sweep) > 0.5:
            p.drawArc(arc, 90 * 16, int(sweep * 16))
        # marcas
        p.setPen(QPen(qc(theme.FAINT), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for t in (-1, -0.5, 0, 0.5, 1):
            a = math.radians(90 - t * 135)
            p.drawLine(QPointF(c.x() + math.cos(a) * (R - 14), c.y() - math.sin(a) * (R - 14)),
                       QPointF(c.x() + math.cos(a) * (R - 19), c.y() - math.sin(a) * (R - 19)))
        # ponto da posição
        a = math.radians(90 - frac * 135)
        dot = QPointF(c.x() + math.cos(a) * R, c.y() - math.sin(a) * R)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qc(theme.ACCENT, 70))
        p.drawEllipse(dot, 9, 9)
        p.setBrush(qc(theme.TEXT))
        p.drawEllipse(dot, 4.5, 4.5)

        # a foto do aro ou do servo, girando junto com o real
        r, dpr = R - 14, self.devicePixelRatioF()
        now = self.angle, self.torque, self.active, self.tele
        wheel = self.WHEELS.get(self.rim)
        p.save()
        p.translate(c)
        if not self.rim and formula_wheel.photo(formula_wheel.BASE_PATH):
            formula_wheel.draw_base(p, (r - 6) / formula_wheel.BASE_EXTENT, dpr, *now)     # não encosta nas marcas do arco
            p.restore()
            return
        p.rotate(self.angle)
        if wheel and formula_wheel.photo(wheel.path):
            formula_wheel.draw_photo(p, wheel, r / wheel.extent, dpr, *now)
        elif self.rim == RIM.key and formula_wheel.photo(formula_wheel.RIM_PATH):
            formula_wheel.draw_rim(p, r / formula_wheel.RIM_EXTENT, dpr, *now)
        else:  # sem a foto, o volante desenhado em código
            k = r / formula_wheel.EXTENT
            p.scale(k, k)
            formula_wheel.draw(p, *now)
        p.restore()


class TorqueBar(QWidget):
    def __init__(self):
        super().__init__()
        self.value = 0.0
        self.setFixedHeight(14)

    def set_value(self, v: float):
        self.value = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(0, 1, self.width(), self.height() - 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qc(theme.INPUT))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        mid = r.center().x()
        w = r.width() / 2 * max(-1.0, min(1.0, self.value))
        fill = QRectF(min(mid, mid + w), r.top(), abs(w), r.height())
        color = theme.RED if abs(self.value) > 0.95 else theme.CYAN
        g = QLinearGradient(fill.topLeft(), fill.topRight())
        g.setColorAt(0, qc(color, 150 if w > 0 else 255))
        g.setColorAt(1, qc(color, 255 if w > 0 else 150))
        p.setBrush(g)
        p.drawRoundedRect(fill, r.height() / 2, r.height() / 2)
        p.setBrush(qc(theme.FAINT))
        p.drawRect(QRectF(mid - 1, r.top() - 1, 2, r.height() + 2))


class LiveChart(QWidget):
    """Posição (laranja) e torque (ciano) dos últimos segundos."""

    def __init__(self, points: int = 250):
        super().__init__()
        self.angle = deque([0.0] * points, maxlen=points)
        self.torque = deque([0.0] * points, maxlen=points)
        self.setMinimumHeight(150)

    def push(self, angle_frac: float, torque: float):
        self.angle.append(max(-1.0, min(1.0, angle_frac)))
        self.torque.append(max(-1.0, min(1.0, torque)))
        self.update()

    def clear(self):
        for d in (self.angle, self.torque):
            d.extend([0.0] * d.maxlen)
        self.update()

    def _path(self, data, r: QRectF) -> QPainterPath:
        path = QPainterPath()
        n = len(data) - 1
        for i, v in enumerate(data):
            pt = QPointF(r.left() + r.width() * i / n, r.center().y() - v * r.height() / 2)
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        return path

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(4, 26, self.width() - 8, self.height() - 34)
        p.setPen(QPen(qc(theme.BORDER), 1, Qt.PenStyle.DashLine))
        for t in (-1, -0.5, 0.5, 1):
            y = r.center().y() - t * r.height() / 2
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        p.setPen(QPen(qc(theme.BORDER_HI), 1))
        p.drawLine(QPointF(r.left(), r.center().y()), QPointF(r.right(), r.center().y()))

        tp = self._path(self.torque, r)
        area = QPainterPath(tp)
        area.lineTo(r.right(), r.center().y())
        area.lineTo(r.left(), r.center().y())
        area.closeSubpath()
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0, qc(theme.CYAN, 70))
        g.setColorAt(0.5, qc(theme.CYAN, 8))
        g.setColorAt(1, qc(theme.CYAN, 70))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawPath(area)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(qc(theme.CYAN), 1.6))
        p.drawPath(tp)
        p.setPen(QPen(qc(theme.ACCENT), 2.2))
        p.drawPath(self._path(self.angle, r))

        f = QFont(self.font())
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        x = 6
        for text, color in (("POSIÇÃO", theme.ACCENT), ("TORQUE", theme.CYAN)):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc(color))
            p.drawRoundedRect(QRectF(x, 7, 10, 4), 2, 2)
            p.setPen(qc(theme.MUTED))
            p.drawText(QPointF(x + 16, 13), text)
            x += 26 + p.fontMetrics().horizontalAdvance(text) + 10


class StatTile(QFrame):
    def __init__(self, caption: str, unit: str = ""):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        lay.addWidget(label(caption.upper(), "section"))
        row = QHBoxLayout()
        row.setSpacing(4)
        self.value = label("—", "bigValue")
        row.addWidget(self.value)
        self.unit = label(unit, "unit")
        row.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch()
        lay.addLayout(row)

    def set(self, text: str, color: str | None = None):
        self.value.setText(text)
        self.value.setStyleSheet(f"color: {color};" if color else "")


class Toast(QLabel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        self.hide()
        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._anim = QPropertyAnimation(self._fx, b"opacity", self, duration=220)
        self._timer = QTimer(self, singleShot=True, timeout=self._fade_out)

    def show_message(self, text: str, ms: int = 3200):
        self.setText(text)
        self.adjustSize()
        par = self.parentWidget()
        self.move((par.width() - self.width()) // 2, par.height() - self.height() - 28)
        self.raise_()
        self.show()
        self._anim.stop()
        self._anim.setStartValue(self._fx.opacity() if self.isVisible() else 0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(ms)

    def _fade_out(self):
        self._anim.stop()
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.finished.connect(self._hide_once)
        self._anim.start()

    def _hide_once(self):
        self._anim.finished.disconnect(self._hide_once)
        if self._fx.opacity() < 0.05:
            self.hide()
