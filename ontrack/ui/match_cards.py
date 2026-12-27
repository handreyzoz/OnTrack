"""O Counter-Strike 2 na tela Jogos: a partida ao vivo, e o arquivo que faz o jogo contar o que acontece nela."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..games import cs2_config
from ..games.counter_strike import Match
from ..games.watcher import GameWatcher
from ..match_art import LOW, WEAK
from . import theme
from .widgets import StatTile, label

TEAMS = {"CT": "CT", "T": "TR"}


def match_text(m: Match) -> str:
    return "  ·  ".join(filter(None, (m.map, TEAMS.get(m.team))))


def match_notice(m: Match) -> str:
    return "Bomba plantada" if m.bomb else "" if m.won is None else "Round ganho" if m.won else "Round perdido"


class MatchTiles(QWidget):
    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        self.health, self.armor = StatTile("Vida"), StatTile("Colete")
        self.ammo, self.kills = StatTile("Munição"), StatTile("Kills", "no round")
        for tile in (self.health, self.armor, self.ammo, self.kills):
            row.addWidget(tile, 1)

    def show_match(self, m: Match):
        alive = m.health > 0
        self.health.set(str(m.health) if alive else "—", theme.RED if alive and m.health <= WEAK else None)
        self.armor.set(str(m.armor) if alive else "—")
        armed = alive and m.clip > 0
        self.ammo.set(str(m.ammo) if armed else "—", theme.RED if armed and m.ammo <= LOW * m.clip else None)
        self.ammo.unit.setText(f"de {m.clip}, mais {m.reserve}" if armed else "")
        self.kills.set("—" if m.kills is None else str(m.kills))


class ConfigCard(QFrame):
    """Coloca e tira o arquivo da pasta do CS2."""

    def __init__(self, watcher: GameWatcher):
        super().__init__()
        self.setObjectName("card")
        self.watcher = watcher
        self.folder: str | None = None
        self.on = False
        self._error = ""
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(16)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(label("Aviso do que acontece na partida", "cardTitle"))
        self.status = label("", "cardHelp", wrap=True)
        texts.addWidget(self.status)
        texts.addWidget(label("O iFlag mostra a sua vida, e o aro, a munição do pente. Por cima aparecem o flash, o fogo, a kill, "
                              "a bomba plantada e o resultado do round.", "cardHelp", wrap=True))
        row.addLayout(texts, 1)
        self.button = QPushButton()
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self._switch)
        row.addWidget(self.button)
        self.look()

    def look(self):
        """Confere a pasta do jogo no disco."""
        self.folder = cs2_config.folder()
        self.on = bool(self.folder) and cs2_config.is_on(self.folder)
        self.refresh()

    def refresh(self):
        self.button.setVisible(bool(self.folder))
        self.button.setText("Tirar arquivo" if self.on else "Colocar arquivo")
        game = self.watcher.game
        is_open = bool(game and game.key == "cs2")
        if self._error:
            text = self._error
        elif not self.folder:
            text = "Não encontrei o Counter-Strike 2 na Steam deste PC."
        elif not self.on:
            text = ("O CS2 só avisa o OnTrack com um arquivo de configuração na pasta dele. O botão coloca esse arquivo, "
                    "e você tira quando quiser.")
        elif is_open and not self.watcher.telemetry:
            text = "O arquivo está no lugar. Feche o CS2 e abra de novo: ele só lê o arquivo quando abre."
        else:
            text = "O arquivo está no lugar. O CS2 avisa o OnTrack sempre que estiver aberto."
        self.status.setText(text)

    def _switch(self):
        self._error = ""
        try:
            (cs2_config.turn_off if self.on else cs2_config.turn_on)(self.folder)
        except OSError:
            self._error = "O Windows não deixou mexer na pasta do CS2. Confira se ela não está só para leitura."
        self.look()
