"""O perfil de cada jogo: quando o jogo abre, o perfil escolhido para ele entra sozinho."""

from PySide6.QtCore import QObject, Signal

from .board import CONNECTED, Board
from .devices.rim import RimDevice
from .games import Game
from .games.watcher import GameWatcher
from .profiles import ProfileStore
from .rotation import Notice


class GameProfiles(QObject):
    applied = Signal(str)                # nome do perfil
    notice = Signal(object)              # Notice, uma vez a cada vez que o jogo abre

    def __init__(self, watcher: GameWatcher, store: ProfileStore, board: Board, rim: RimDevice, parent: QObject | None = None):
        super().__init__(parent)
        self.watcher, self.store, self.board, self.rim = watcher, store, board, rim
        self._told = self._rim_done = False
        watcher.game_changed.connect(self._start)
        # Um equipamento ligado depois de o jogo abrir recebe a parte dele
        board.state_changed.connect(lambda state: state == CONNECTED and self._apply(base=True))
        rim.state_changed.connect(lambda state: state == CONNECTED and self._apply(rim=True))

    def choose(self, game: Game, name: str | None):
        self.store.set_game(game.key, name)
        if game is self.watcher.game:
            self._start()

    @property
    def can_capture(self) -> bool:
        return CONNECTED in (self.board.state, self.rim.state)

    def create(self, game: Game):
        """Um perfil com o nome do jogo e os ajustes de agora."""
        name = self.store.unique_name(game.name)
        self.store.capture(name, self.board, self.rim)
        self.choose(game, name)

    def _start(self, _=None):
        self._told = self._rim_done = False
        self._apply(base=True, rim=True)

    def _apply(self, base: bool = False, rim: bool = False):
        game = self.watcher.game
        profile = self.store.for_game(game.key) if game else None
        if not profile:
            return
        base = base and bool(profile.values) and self.board.state == CONNECTED and not self.board.demo
        # O aro guarda os ajustes nele: se o cabo falhar no meio da corrida, não precisa receber de novo
        rim = rim and bool(profile.rim) and self.rim.state == CONNECTED and not self.rim.demo and not self._rim_done
        if base:
            self.board.apply(profile.values, unsaved=False)
        if rim:
            self.rim.apply(profile.rim)
            self._rim_done = True
        if base or rim:
            self.store.set_active(profile.name)
            self.applied.emit(profile.name)
            if not self._told:
                self._told = True
                self.notice.emit(Notice("Perfil", profile.name, note=game.name))
