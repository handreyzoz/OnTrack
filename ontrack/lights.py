"""Acende o aro e o iFlag com a telemetria do jogo, sem o SimHub.

Os dois programas usam o mesmo canal. Se mandassem juntos, as luzes ficariam pulando de um para o outro: por isso o OnTrack
sai da frente quando o SimHub está mandando.
"""

import time

from PySide6.QtCore import QObject, QSettings, QTimer, Signal

from . import light_art
from .board import CONNECTED
from .devices import light_link
from .devices.light_link import LightLink
from .devices.ontrack_device import OnTrackDevice
from .games import Game
from .games.counter_strike import Match
from .games.watcher import GameWatcher
from .match_art import MatchArt
from .pref_settings import PrefSettings
from .settings import CHOICE, TOGGLE, Param

AUTO, ONTRACK, SIMHUB = range(3)
SOURCE = Param("luzes", "quem", "Quem manda nas luzes", "No automático, é o OnTrack, e o SimHub enquanto ele estiver aberto. Escolha OnTrack se você "
               "deixa o SimHub aberto para outras coisas, e desligue nele o aro e o iFlag.", 0, 2, default=AUTO, kind=CHOICE,
               choices=[("Automático", AUTO), ("OnTrack", ONTRACK), ("SimHub", SIMHUB)])
FIRST = Param("luzes", "comeco", "Começo da barra", "Em que giro o primeiro LED do aro acende, em % do ponto de troca. Se a barra fica apagada "
              "quando você anda em giro baixo, diminua.", 10, 90, default=70, fmt=lambda v, _: f"{v}%")
SHIFT = Param("luzes", "troca", "Ponto de troca", "Em que giro a barra do aro completa e pisca em azul, e a marcha do iFlag pisca em vermelho. "
              "Em % do giro máximo do carro.", 70, 100, default=95, fmt=lambda v, _: f"{v}%")
SPOTTER = Param("luzes", "spotter", "Carro do lado", "Quando há um carro do seu lado, a borda do iFlag daquele lado acende em laranja. "
                "Funciona no AC EVO, no LMU, no AMS2 e no iRacing: os outros não dizem onde estão os outros carros.", 0, 1, default=1,
                kind=TOGGLE)

NEUTRAL_S = 0.4          # em cada troca, a marcha passa um instante pelo neutro: ele só aparece se durar
OFF_BAR, OFF_PANEL = light_art.BLACK * len(light_art.BAR), light_art.BLACK * light_art.SIDE ** 2
GRACE_S = 1.5            # ao largar os LEDs, o equipamento demora um pouco para avisar que ninguém está mandando


class Lamp:
    """As luzes de um equipamento."""

    def __init__(self, device: OnTrackDevice):
        self.device = device
        self.link: LightLink | None = None
        self.picture: bytes | None = None        # o que está nos LEDs, se é o OnTrack que manda
        self.mine_until = 0.0
        self.status = ""

    def show(self, picture: bytes | None):
        if self.picture and not picture:
            self.mine_until = time.monotonic() + GRACE_S
        self.picture = picture
        if self.link:
            self.link.show(picture)

    @property
    def taken(self) -> bool:
        """Outro programa está mandando nos LEDs."""
        return self.device.simhub and not self.picture and time.monotonic() > self.mine_until


class Lights(PrefSettings):
    changed = Signal()                   # quem manda em cada equipamento
    drawn = Signal()                     # `bar` e `panel` mudaram

    def __init__(self, watcher: GameWatcher, rim: OnTrackDevice, iflag: OnTrackDevice, prefs: QSettings, parent: QObject | None = None,
                 make_link=None):
        super().__init__(prefs, (SOURCE, FIRST, SHIFT, SPOTTER), parent)
        self.watcher = watcher
        self._make_link = make_link or (lambda device, parent: LightLink(parent, lambda: light_link.open_channel(device.known)))
        self.rim, self.iflag = self.lamps = Lamp(rim), Lamp(iflag)
        self.bar: bytes | None = None    # o desenho de agora, mesmo sem o equipamento ligado
        self.panel: bytes | None = None
        self.dark = False                # apagadas de propósito, até o jogo fechar
        self._gear, self._neutral_at = 0, 0.0
        self._flag, self._flag_at = "", 0.0
        self._match = MatchArt()
        self._later = QTimer(self, singleShot=True, interval=round(GRACE_S * 1000) + 100, timeout=self.refresh)
        watcher.ticked.connect(self._draw)
        watcher.game_changed.connect(self._on_game)
        watcher.simhub_changed.connect(lambda _: self.refresh())
        for lamp in self.lamps:
            lamp.device.state_changed.connect(lambda _: self.refresh())
            lamp.device.simhub_changed.connect(lambda _: self.refresh())
        self.value_changed.connect(lambda *_: self.refresh())
        self.refresh()

    # ---------- quem manda ----------

    def _obstacle(self, lamp: Lamp) -> str:
        """Por que o OnTrack não manda neste equipamento. Vazio: manda."""
        d, source = lamp.device, self.values[SOURCE.key]
        if d.state != CONNECTED:
            return d.status
        if d.demo:
            return "Demonstração"
        if source == SIMHUB:
            return "Com o SimHub"
        if source == AUTO and self.watcher.simhub:
            return "Com o SimHub, que está aberto"
        if lamp.taken:
            return f"Com o SimHub: desligue o {d.known.noun} nele para o OnTrack assumir"
        return ""

    def refresh(self):
        game = self.watcher.game
        waiting = game.waiting if game else Game.waiting
        before = [lamp.status for lamp in self.lamps]
        for lamp, picture in zip(self.lamps, (self.bar, self.panel)):
            obstacle = self._obstacle(lamp)
            if obstacle or not game:
                self._release(lamp)
            else:
                if not lamp.link:
                    lamp.link = self._make_link(lamp.device, self)
                    lamp.link.start()
                lamp.show(picture)
            lamp.status = obstacle or ("Com o OnTrack" if lamp.picture else f"Com o OnTrack, esperando {waiting}")
        if before != [lamp.status for lamp in self.lamps]:
            self.changed.emit()

    def _release(self, lamp: Lamp):
        if lamp.link:
            lamp.show(None)
            lamp.link.stop()
            lamp.link.deleteLater()
            lamp.link = None
            self._later.start()

    # ---------- o desenho ----------

    def set_dark(self, on: bool):
        """Apaga tudo sem largar os LEDs: largados, eles mostrariam a animação de espera."""
        self.dark = on
        self._draw(changed=True)

    def _on_game(self, _):
        self.dark = False
        self._draw(changed=True)

    def _draw(self, changed: bool = False):
        """Chamado a cada leitura da telemetria, porque as bandeiras se mexem mesmo com o carro parado."""
        t, now = self.watcher.telemetry, time.monotonic()
        bar = panel = None
        if isinstance(t, Match):
            bar, panel = self._match.draw(t, now)
        elif t and t.driving:
            if t.gear:
                self._gear, self._neutral_at = t.gear, now
            elif now - self._neutral_at > NEUTRAL_S:
                self._gear = 0
            if t.flag != self._flag:
                self._flag, self._flag_at = t.flag, now
            shift = self.values[SHIFT.key]
            bar = light_art.bar(t, self.values[FIRST.key], shift, now)
            panel = light_art.panel(t, self._gear, now - self._flag_at, shift, now, bool(self.values[SPOTTER.key]))
        if self.dark:
            bar, panel = OFF_BAR, OFF_PANEL
        changed = changed or bool(bar) != bool(self.bar)     # entrou na pista ou saiu dela
        if (bar, panel) != (self.bar, self.panel):
            self.bar, self.panel = bar, panel
            for lamp, picture in zip(self.lamps, (bar, panel)):
                if lamp.link:
                    lamp.show(picture)
            self.drawn.emit()
        if changed:
            self.refresh()
            self._later.start()          # quando o prazo passar, dá para saber se havia outro mandando
