"""Jogos: a telemetria ao vivo do jogo aberto, o perfil de cada jogo, a rotação de cada carro e as luzes do aro e do iFlag."""

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from .. import lights, settings
from ..car_rotation import PER_CAR, CarRotation
from ..devices.device import BUSY, OFF, ON
from ..game_profiles import GameProfiles
from ..games import GAMES, Game, readers
from ..games.counter_strike import Match
from ..games.readers import Telemetry
from ..lights import Lights
from . import icons, theme
from .home import StatusDot
from .led_pictures import LedPicture
from .match_cards import ConfigCard, MatchTiles, match_notice, match_text
from .pages import Page, grid_of
from .theme import qc
from .widgets import FlowLayout, SettingCard, StatTile, label, section

FLAG_COLORS = {readers.GREEN: theme.GREEN, readers.YELLOW: theme.YELLOW, readers.BLUE: theme.CYAN, readers.RED: theme.RED,
               readers.REPAIR: theme.YELLOW, readers.SLIPPERY: theme.YELLOW}
NONE, NEW = object(), object()           # as escolhas da lista que não são um perfil


def gear_name(gear: int) -> str:
    return "R" if gear < 0 else str(gear or "N")


class RpmBar(QWidget):
    """O giro do motor em segmentos, com o fim em vermelho."""

    SEGMENTS, RED_FROM = 40, 0.94

    def __init__(self):
        super().__init__()
        self.level = 0.0
        self.setFixedHeight(20)

    def set_level(self, level: float):
        level = max(0.0, min(1.0, level))
        if level != self.level:
            self.level = level
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        step = (self.width() + 3) / self.SEGMENTS
        lit = round(self.level * self.SEGMENTS)
        for i in range(self.SEGMENTS):
            hot = (i + 1) / self.SEGMENTS > self.RED_FROM
            p.setBrush(qc((theme.RED if hot else theme.GREEN) if i < lit else theme.INPUT))
            p.drawRoundedRect(QRectF(i * step, 0, step - 3, self.height()), 2, 2)


class LiveCard(QFrame):
    """O jogo aberto agora."""

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.dot = StatusDot()
        top.addWidget(self.dot)
        self.name_lbl = label("", "deviceTitle")
        top.addWidget(self.name_lbl)
        top.addStretch()
        self.notice_lbl = label("", "chip")
        self.notice_lbl.setStyleSheet(f"color: {theme.YELLOW};")
        self.notice_lbl.hide()
        top.addWidget(self.notice_lbl)
        self.state_lbl = label("", "chip")
        top.addWidget(self.state_lbl)
        lay.addLayout(top)
        self.text_lbl = label("", "muted", wrap=True)
        lay.addWidget(self.text_lbl)

        self.live = QWidget()
        col = QVBoxLayout(self.live)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        self.bar = RpmBar()
        col.addWidget(self.bar)
        tiles = QHBoxLayout()
        tiles.setSpacing(10)
        self.rpm, self.gear = StatTile("Giro", "rpm"), StatTile("Marcha")
        self.speed, self.flag = StatTile("Velocidade", "km/h"), StatTile("Bandeira")
        for tile in (self.rpm, self.gear, self.speed, self.flag):
            tiles.addWidget(tile, 1)
        col.addLayout(tiles)
        lay.addWidget(self.live)
        self.match = MatchTiles()
        lay.addWidget(self.match)

    def show_game(self, game: Game | None, t: Telemetry | Match | None):
        self.dot.set(OFF if not game else ON if t else BUSY)
        self.name_lbl.setText(game.name if game else "Nenhum jogo aberto")
        self.state_lbl.setVisible(bool(game))
        car, match = isinstance(t, Telemetry), isinstance(t, Match)
        if car:
            state, text = "Na pista" if t.driving else "No menu ou em pausa", "  ·  ".join(filter(None, (t.car, t.track)))
            notice = ("Carros dos dois lados" if t.left and t.right else "Carro à esquerda" if t.left else
                      "Carro à direita" if t.right else "")
        elif match:
            state, text, notice = "Na partida" if t.playing else "No menu", match_text(t), match_notice(t)
        else:
            state, notice = "Esperando a telemetria", ""
            text = game.hint if game else "Abra um dos jogos abaixo: o OnTrack reconhece sozinho."
        self.state_lbl.setText(state)
        self.text_lbl.setText(text)
        self.text_lbl.setVisible(bool(text))
        self.notice_lbl.setText(notice)
        self.notice_lbl.setVisible(bool(notice))
        self.live.setVisible(car)
        self.match.setVisible(match and t.playing)
        if match:
            self.match.show_match(t)
        if car:
            self.bar.set_level(t.rpm / t.max_rpm if t.max_rpm > 0 else 0)
            self.rpm.set(str(t.rpm))
            self.rpm.unit.setText(f"de {t.max_rpm} rpm" if t.max_rpm > 0 else "rpm")
            self.gear.set(gear_name(t.gear))
            self.speed.set(str(round(t.speed)))
            self.flag.set(t.flag or "Nenhuma", FLAG_COLORS.get(t.flag) if t.flag else theme.FAINT)


class LightsCard(QFrame):
    """Quem manda nas luzes de cada equipamento, e o que elas mostram agora."""

    def __init__(self, control: Lights):
        super().__init__()
        self.setObjectName("card")
        self.full_row = True
        self.control = control
        self.bar, self.panel = LedPicture(10, 1, 230), LedPicture(8, 8, 96)
        self.bar.setFixedSize(230, 34)
        self.panel.setFixedSize(96, 96)
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(16)
        self.status: dict[str, QLabel] = {}
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addStretch()
        for lamp in control.lamps:
            if self.status:
                texts.addSpacing(10)
            texts.addWidget(label(lamp.device.known.name, "cardTitle"))
            self.status[lamp.device.known.key] = label("", "cardHelp", wrap=True)
            texts.addWidget(self.status[lamp.device.known.key])
        texts.addStretch()
        row.addLayout(texts, 1)
        row.addWidget(self.bar)
        row.addWidget(self.panel)
        control.changed.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        for lamp in self.control.lamps:
            self.status[lamp.device.known.key].setText(lamp.status)

    def draw(self):
        self.bar.set_colors(self.control.bar)
        self.panel.set_colors(self.control.panel)


class CarsCard(QFrame):
    """A rotação do carro de agora e as que estão guardadas."""

    def __init__(self, control: CarRotation):
        super().__init__()
        self.setObjectName("card")
        self.full_row = True
        self.control = control
        self.names = {g.key: g.name for g in GAMES}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(10)
        self.now_lbl = label("", "cardHelp", wrap=True)
        lay.addWidget(self.now_lbl)
        self.chips = FlowLayout(8)
        lay.addLayout(self.chips)
        control.changed.connect(self.refresh)
        self.refresh()

    def _now(self) -> str:
        if not self.control.car:
            return "Entre num carro e a rotação dele aparece aqui."
        game, car = self.control.car
        rotation = self.control.wanted()
        if not rotation:
            return f"{car}: usa a rotação de sempre. Mude a rotação agora, e a nova fica guardada para ele."
        chosen = car in self.control.store.cars.get(game, {})
        return f"{car}: {settings.DEGREES.text(rotation, {})}, " + ("escolhida por você." if chosen else "a que o jogo informa.")

    def refresh(self):
        if not self.control.on:
            self.hide()
        elif self.parentWidget():        # antes de entrar na tela, mostrar abriria uma janela só dele
            self.show()
        self.now_lbl.setText(self._now())
        while item := self.chips.takeAt(0):
            item.widget().hide()
            item.widget().deleteLater()
        for game, cars in self.control.store.cars.items():
            for car, rotation in reversed(cars.items()):
                self.chips.addWidget(self._chip(game, car, rotation))

    def _chip(self, game: str, car: str, rotation: int) -> QFrame:
        chip = QFrame(self)
        chip.setObjectName("carChip")
        chip.setToolTip(self.names.get(game, ""))
        row = QHBoxLayout(chip)
        row.setContentsMargins(12, 5, 6, 5)
        row.setSpacing(8)
        row.addWidget(label(car))
        row.addWidget(label(settings.DEGREES.text(rotation, {}), "muted"))
        forget = QToolButton()
        forget.setObjectName("reset")
        forget.setIcon(icons.icon("close", theme.MUTED, 12))
        forget.setIconSize(QSize(12, 12))
        forget.setCursor(Qt.CursorShape.PointingHandCursor)
        forget.setToolTip("Esquecer a rotação deste carro")
        forget.setAccessibleName(f"Esquecer a rotação do {car}")
        forget.clicked.connect(lambda: self.control.forget(game, car))
        row.addWidget(forget)
        return chip


class ProfileCombo(QComboBox):
    def __init__(self):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)      # encolhe na janela pequena
        self.setMinimumWidth(110)
        self.setMaximumWidth(190)
        self.view().setMinimumWidth(240)
        self.arrow = icons.pixmap("down", theme.MUTED, 16)

    def paintEvent(self, e):
        super().paintEvent(e)
        QPainter(self).drawPixmap(self.width() - 24, (self.height() - 16) // 2, self.arrow)

    def wheelEvent(self, e):             # rolar a página não troca o perfil
        e.ignore()


class GameCard(QFrame):
    chosen = Signal(object, object)      # Game, e o nome do perfil, NONE ou NEW

    def __init__(self, game: Game):
        super().__init__()
        self.game = game
        self.setObjectName("card")
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 14, 14, 14)
        row.setSpacing(12)
        self.dot = StatusDot()
        row.addWidget(self.dot)
        row.addWidget(label(game.name, "cardTitle"))
        row.addStretch()
        self.combo = ProfileCombo()
        self.combo.setAccessibleName(f"Perfil do {game.name}")
        self.combo.activated.connect(lambda i: self.chosen.emit(game, self.combo.itemData(i)))
        row.addWidget(self.combo, 1)

    def fill(self, names: list[str], current: str | None, can_create: bool):
        self.combo.clear()
        self.combo.addItem("Não trocar", NONE)
        for name in names:
            self.combo.addItem(name, name)
        if can_create:
            self.combo.insertSeparator(self.combo.count())
            self.combo.addItem("Criar com os ajustes de agora", NEW)
        self.combo.setCurrentIndex(1 + names.index(current) if current in names else 0)
        self.combo.setToolTip(current or "")


class GamesPage(Page):
    title = "Jogos"
    subtitle = "O OnTrack reconhece o jogo e o carro, acende as luzes e troca o perfil e a rotação."

    links_changed = Signal()
    FRAME_MS = 40                        # a telemetria chega mais rápido do que o olho precisa na tela

    def __init__(self, profiles: GameProfiles, cars: CarRotation, control: Lights):
        super().__init__()
        self.profiles, self.watcher, self.store = profiles, profiles.watcher, profiles.store
        self.body.addWidget(section("Agora"))
        self.live = LiveCard()
        self.body.addWidget(self.live)
        self.body.addSpacing(6)
        self.body.addWidget(section("Perfil de cada jogo"))
        self.body.addWidget(label("O perfil escolhido entra sozinho quando o jogo abre, com a força, a rotação e os ajustes do aro.",
                                  "muted", wrap=True))
        self.cards = [GameCard(g) for g in GAMES]
        for c in self.cards:
            c.chosen.connect(self._choose)
        self.body.addLayout(grid_of(self.cards))
        self.body.addSpacing(6)
        self.body.addWidget(section("Counter-Strike 2"))
        self.cs2 = ConfigCard(self.watcher)
        self.body.addWidget(self.cs2)
        self.body.addSpacing(6)
        self.body.addWidget(section("Rotação de cada carro"))
        self.cars = CarsCard(cars)
        self.body.addLayout(grid_of([self._wide(SettingCard(PER_CAR, cars)), self.cars]))
        self.body.addSpacing(6)
        self.body.addWidget(section("Luzes do aro e do iFlag"))
        self.lights = LightsCard(control)
        self.body.addLayout(grid_of([SettingCard(lights.SOURCE, control), self.lights, SettingCard(lights.FIRST, control),
                                     SettingCard(lights.SHIFT, control), self._wide(SettingCard(lights.SPOTTER, control))]))
        self.body.addStretch()

        self._frame = QTimer(self, singleShot=True, interval=self.FRAME_MS, timeout=self._refresh_live)
        self.watcher.game_changed.connect(lambda _: self._refresh_game())
        self.watcher.telemetry_changed.connect(lambda _: self._soon())
        control.drawn.connect(self._soon)
        for device in (profiles.board, profiles.rim):
            device.state_changed.connect(lambda _: self.refresh())
        self.refresh()

    @staticmethod
    def _wide(card: SettingCard) -> SettingCard:
        card.full_row = True
        return card

    def showEvent(self, e):
        super().showEvent(e)
        self.cs2.look()
        self.refresh()                   # os perfis mudam na outra tela

    def refresh(self):
        names = [p.name for p in self.store.profiles]
        for c in self.cards:
            c.fill(names, self.store.games.get(c.game.key), self.profiles.can_capture)
        self._refresh_game()

    def _refresh_game(self):
        for c in self.cards:
            c.dot.set(ON if c.game is self.watcher.game else OFF)
        self._refresh_live()

    def _soon(self):
        if self.isVisible() and not self._frame.isActive():
            self._frame.start()

    def _refresh_live(self):
        self.live.show_game(self.watcher.game, self.watcher.telemetry)
        self.cs2.refresh()
        self.lights.draw()

    def _choose(self, game: Game, choice):
        if choice is NEW:
            self.profiles.create(game)
        else:
            self.profiles.choose(game, None if choice is NONE else choice)
        self.refresh()
        self.links_changed.emit()
