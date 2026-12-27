"""A rotação do volante de cada carro: a que você escolheu dirigindo ele, ou a que o jogo informa."""

from PySide6.QtCore import QObject, QSettings, QTimer, Signal

from . import settings
from .board import CONNECTED
from .game_profiles import GameProfiles
from .games import Game
from .games.readers import Telemetry
from .pref_settings import PrefSettings
from .rotation import Notice
from .settings import TOGGLE, Param

KEY = settings.DEGREES.key
PER_CAR = Param("carros", "rotacao", "Uma rotação para cada carro", "Mude a rotação com o carro na pista, pelo atalho do volante ou pelo app, e "
                "o OnTrack guarda para aquele carro. Ela volta sozinha quando você entrar nele. No Le Mans Ultimate não precisa escolher: "
                "vale a que o jogo informa. Se o jogo pede a rotação do volante nas opções dele, deixe desligado: ele já adapta cada carro.",
                0, 1, default=0, kind=TOGGLE)

SLOW = 20.0              # km/h: acima disto a rotação não muda sozinha, porque a direção daria um salto
SAVE_MS = 800            # arrastando o ajuste, só o valor em que ele parou é guardado


class CarRotation(PrefSettings):
    notice = Signal(object)              # Notice, quando a rotação muda sozinha
    changed = Signal()                   # a lista de carros, ou o carro de agora

    def __init__(self, profiles: GameProfiles, prefs: QSettings, parent: QObject | None = None):
        super().__init__(prefs, (PER_CAR,), parent)
        self.watcher, self.store, self.board = profiles.watcher, profiles.store, profiles.board
        self.car: tuple[str, str] | None = None          # Game.key e o nome do carro, desde que você entrou nele
        self._range = 0                  # a rotação que o jogo informa para ele
        self._due = False                # falta conferir a rotação deste carro
        self._moving = False             # e pode ser com ele andando, porque a base perdeu a que estava valendo
        self._mine: int | None = None    # a última que valeu por causa de um carro
        self._usual: int | None = None   # a de antes dos carros, que volta no fim
        self._chosen: tuple[str, str, int] | None = None
        self._save = QTimer(self, singleShot=True, interval=SAVE_MS, timeout=self._keep)
        self.watcher.telemetry_changed.connect(self._on_telemetry)
        self.watcher.game_changed.connect(self._on_game)
        self.board.chosen.connect(self._on_chosen)
        self.board.state_changed.connect(self._on_state)
        self.board.value_changed.connect(lambda key, _: key == KEY and self._due and self._apply())
        profiles.applied.connect(self._on_profile)
        self.value_changed.connect(lambda *_: self._on_switch())

    @property
    def on(self) -> bool:
        return bool(self.values[PER_CAR.key])

    def wanted(self) -> int | None:
        """A rotação do carro de agora, ou None se não há uma para ele."""
        if not self.car:
            return None
        game, car = self.car
        inside = settings.DEGREES.min <= self._range <= settings.DEGREES.max
        return self.store.cars.get(game, {}).get(car) or (self._range if inside else None)

    def forget(self, game: str, car: str):
        self.store.set_car(game, car, None)
        if (game, car) == self.car:
            self._check()
        self.changed.emit()

    def close(self):
        """O app vai fechar: devolve a rotação de sempre, se o carro não estiver andando."""
        self._keep()
        if not self._driving_fast():
            self._restore()
            self.board.flush()

    # ---------- o que acontece no jogo ----------

    def _on_telemetry(self, t: Telemetry | None):
        game = self.watcher.game
        if not (isinstance(t, Telemetry) and game and t.car):
            return                       # no menu continua valendo o último, e nem todo jogo tem carro
        car = game.key, t.car
        if (car, t.wheel_range) != (self.car, self._range):
            self._keep()
            new, self.car, self._range = car != self.car, car, t.wheel_range
            self._check()
            if new:
                self.changed.emit()
        elif self._due:
            self._apply()

    def _on_game(self, game: Game | None):
        self._keep()
        self.car, self._range, self._due = None, 0, False
        self._restore()
        self.changed.emit()

    def _on_profile(self, name: str):
        """Entrou um perfil, com a rotação dele: a do carro vale mais."""
        profile = self.store.get(name)
        if self._usual is not None and profile and KEY in profile.values:
            self._usual = profile.values[KEY]
        self._check(moving=True)

    def _on_state(self, state: str):
        if state == CONNECTED:
            self._check(moving=self._mine is not None)

    def _on_switch(self):
        if self.on:
            self._check()
        else:
            self._restore()
        self.changed.emit()

    def _on_chosen(self, key: str, before: int | None, value: int):
        if key != KEY or not self.on or not self.car or self.board.demo:
            return
        if self._usual is None:
            self._usual = before
        self._mine = value
        self._chosen = *self.car, value
        self._save.start()

    def _keep(self):
        self._save.stop()
        if self._chosen:
            game, car, value = self._chosen
            self._chosen = None
            self.store.set_car(game, car, value)
            self.changed.emit()

    # ---------- a troca ----------

    def _driving_fast(self) -> bool:
        t = self.watcher.telemetry
        return isinstance(t, Telemetry) and t.driving and t.speed > SLOW

    def _check(self, moving: bool = False):
        self._due, self._moving = True, moving
        self._apply()

    def _apply(self):
        """Só troca com a base ligada e o carro devagar. Enquanto não der, continua devendo."""
        now = self.board.values.get(KEY)
        if (not self.on or not self.car or not self.watcher.game or self.car[0] != self.watcher.game.key or now is None
                or self.board.state != CONNECTED or self.board.demo or self._driving_fast() and not self._moving):
            return
        self._due = False
        wanted = self.wanted() or self._usual
        if self._chosen or wanted is None:
            return
        if wanted != now:
            if self._usual is None:
                self._usual = now
            self.board.apply({KEY: wanted}, unsaved=False)
            text = lambda v: settings.DEGREES.text(v, {})
            self.notice.emit(Notice("Rotação", text(wanted), text(now), note=self.car[1]))
        self._mine = wanted

    def _restore(self):
        usual, mine, self._usual, self._mine = self._usual, self._mine, None, None
        # Se alguém mudou depois, por exemplo com um perfil, essa escolha fica
        if usual is not None and usual != mine and self.board.values.get(KEY) == mine and self.board.state == CONNECTED:
            self.board.apply({KEY: usual}, unsaved=False)
