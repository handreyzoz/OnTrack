"""O Counter-Strike 2 conta sozinho o que acontece na partida (Game State Integration, da Valve).

O jogo manda uma mensagem a cada mudança para o endereço que está num arquivo de configuração (cs2_config), e quem escuta
é este leitor. Nada é lido da memória do jogo. Os nomes dos campos são os que as bibliotecas abertas deste recurso leem:
CounterStrike2GSI e cs2-gsi.
"""

import json
import socketserver
import threading
import time
from dataclasses import dataclass, replace
from http.server import BaseHTTPRequestHandler

from .readers import Reader

ADDRESS = "127.0.0.1", 37730             # só este PC alcança
LARGEST = 1 << 20                        # uma mensagem tem uns 2 KB
SILENCE_S = 20.0                         # mesmo sem nada novo, o jogo repete a cada 5 s
TEAMS = "CT", "T"


@dataclass(frozen=True)
class Match:
    playing: bool = False                # numa partida; falso no menu
    map: str = ""
    team: str = ""                       # um dos TEAMS
    health: int = 0                      # 0: morto, ou assistindo outro jogador
    armor: int = 0
    ammo: int = 0                        # o que há no pente
    clip: int = 0                        # o que cabe nele; 0: arma sem pente
    reserve: int = 0
    flashed: int = 0                     # de 0 a 255
    burning: int = 0                     # de 0 a 255
    kills: int | None = None             # neste round; None: assistindo outro jogador
    bomb: bool = False                   # plantada, com o round valendo
    won: bool | None = None              # o resultado, quando o round acaba


def _part(data: dict, key: str) -> dict:
    part = data.get(key)
    return part if isinstance(part, dict) else {}


def _number(part: dict, key: str) -> int:
    """O jogo manda alguns números como texto."""
    try:
        return max(0, int(part.get(key, 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


class _Listener(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = False          # no Windows, deixaria outro programa escutar no mesmo endereço

    def handle_error(self, request, client_address):
        """Uma conexão que caiu no meio, ou uma mensagem estranha: vale a próxima."""


class _Message(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"        # a mesma conexão serve para as próximas mensagens
    timeout = 60

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if self.headers.get("Origin") or not 0 < size <= LARGEST:      # uma página no navegador também alcança este endereço
            self.close_connection = True
            return self._answer(400)
        self.server.heard(json.loads(self.rfile.read(size)))
        self._answer(200)                # sem isto, o jogo acha que não chegou

    def _answer(self, code: int):
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_):
        pass


class CounterStrike(Reader):
    def __init__(self, _=None):
        """Dá OSError se outro programa estiver usando o endereço."""
        super().__init__()
        self._team = ""
        self._last: tuple[float, Match] | None = None
        self._listener = _Listener(ADDRESS, _Message)
        self._listener.heard = self._heard
        self.port = self._listener.server_address[1]
        threading.Thread(target=self._listener.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self._listener.shutdown()
        self._listener.server_close()

    def read(self) -> Match | None:
        last = self._last
        return last[1] if last and time.monotonic() - last[0] < SILENCE_S else None

    def _heard(self, data: dict):
        """Na thread da conexão."""
        self._last = time.monotonic(), self._match(data)

    def _match(self, data: dict) -> Match:
        place, turn, player = _part(data, "map"), _part(data, "round"), _part(data, "player")
        if not place:
            self._team = ""
            return Match()
        # Depois que você morre, `player` é quem você está assistindo
        me = player.get("steamid") == _part(data, "provider").get("steamid")
        if me and player.get("team") in TEAMS:
            self._team = player["team"]
        over, winner = turn.get("phase") == "over", turn.get("win_team")
        match = Match(playing=True, map=str(place.get("name", "")).split("/")[-1], team=self._team,
                      bomb=turn.get("bomb") == "planted" and not over,
                      won=winner == self._team if over and winner in TEAMS and self._team else None)
        if not me:
            return match
        state = _part(player, "state")
        guns = (w for w in _part(player, "weapons").values() if isinstance(w, dict))
        gun = next((w for w in guns if w.get("state") in ("active", "reloading")), {})
        return replace(match, health=_number(state, "health"), armor=_number(state, "armor"), ammo=_number(gun, "ammo_clip"),
                       clip=_number(gun, "ammo_clip_max"), reserve=_number(gun, "ammo_reserve"),
                       flashed=min(255, _number(state, "flashed")), burning=min(255, _number(state, "burning")),
                       kills=_number(state, "round_kills"))
