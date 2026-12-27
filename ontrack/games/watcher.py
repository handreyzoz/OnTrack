"""Descobre qual jogo está aberto e lê a telemetria dele."""

import struct

from PySide6.QtCore import QObject, QTimer, Signal

from . import GAMES, Game, programs
from .memory import Memory
from .readers import Reader, Telemetry


class GameWatcher(QObject):
    game_changed = Signal(object)        # Game, ou None quando ele fecha
    telemetry_changed = Signal(object)   # Telemetry, ou None enquanto o jogo não publica nada

    SCAN_MS = 2000
    READ_MS = 33

    def __init__(self, parent: QObject | None = None, running=programs.running, open_memory=Memory):
        super().__init__(parent)
        self.game: Game | None = None
        self.telemetry: Telemetry | None = None
        self._running, self._open = running, open_memory
        self._reader: Reader | None = None
        self._scan_timer = QTimer(self, interval=self.SCAN_MS, timeout=self.scan)
        self._read_timer = QTimer(self, interval=self.READ_MS, timeout=self.read)

    def start(self):
        self._scan_timer.start()
        self.scan()

    def close(self):
        self._scan_timer.stop()
        self._leave()

    def scan(self):
        names = self._running()
        is_open = lambda game: not names.isdisjoint(game.programs)
        if not (self.game and is_open(self.game)):       # com dois abertos, vale o que já estava
            game = next(filter(is_open, GAMES), None)
            if game is not self.game:
                self._leave()
                self.game = game
                self.game_changed.emit(game)
        if self.game and not self._reader:
            try:
                self._reader = self.game.reader(self._open)
            except OSError:
                return                                   # o jogo ainda não publicou: tenta na próxima
            self._read_timer.start()

    def read(self):
        try:
            now = self._reader.read()
        except (struct.error, ValueError, OverflowError):    # menor ou diferente do que se conhece
            now = None
        if now != self.telemetry:
            self.telemetry = now
            self.telemetry_changed.emit(now)

    def _leave(self):
        self._read_timer.stop()
        if self._reader:
            self._reader.close()
            self._reader = None
        if self.telemetry:
            self.telemetry = None
            self.telemetry_changed.emit(None)
