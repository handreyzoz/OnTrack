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
from .games.watcher import GameWatcher
from .settings import CHOICE, Param

AUTO, ONTRACK, SIMHUB = range(3)
SOURCE = Param("luzes", "quem", "Quem manda nas luzes", "No automático, é o OnTrack, e o SimHub enquanto ele estiver aberto. Escolha OnTrack se você "
               "deixa o SimHub aberto para outras coisas, e desligue nele o aro e o iFlag.", 0, 2, default=AUTO, kind=CHOICE,
               choices=[("Automático", AUTO), ("OnTrack", ONTRACK), ("SimHub", SIMHUB)])
FIRST = Param("luzes", "comeco", "Começo da barra", "Em que giro o primeiro LED do aro acende, em % do ponto de troca. Se a barra fica apagada "
              "quando você anda em giro baixo, diminua.", 10, 90, default=70, fmt=lambda v, _: f"{v}%")
SHIFT = Param("luzes", "troca", "Ponto de troca", "Em que giro a barra do aro completa e pisca em azul, e a marcha do iFlag pisca em vermelho. "
              "Em % do giro máximo do carro.", 70, 100, default=95, fmt=lambda v, _: f"{v}%")

NEUTRAL_S = 0.4          # em cada troca, a marcha passa um instante pelo neutro: ele só aparece se durar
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


class Lights(QObject):
    changed = Signal()                   # quem manda em cada equipamento
    drawn = Signal()                     # `bar` e `panel` mudaram
    value_changed = Signal(str, int)     # daqui para baixo, o que um cartão de ajuste espera (SettingCard)
    state_changed = Signal(str)
    unsupported = Signal(str)

    state, missing, info = CONNECTED, frozenset(), {}

    def __init__(self, watcher: GameWatcher, rim: OnTrackDevice, iflag: OnTrackDevice, prefs: QSettings, parent: QObject | None = None,
                 make_link=None):
        super().__init__(parent)
        self.watcher, self.prefs = watcher, prefs
        self._make_link = make_link or (lambda device, parent: LightLink(parent, lambda: light_link.open_channel(device.known)))
        self.values = {p.key: self._saved(p) for p in (SOURCE, FIRST, SHIFT)}
        self.rim, self.iflag = self.lamps = Lamp(rim), Lamp(iflag)
        self.bar: bytes | None = None    # o desenho de agora, mesmo sem o equipamento ligado
        self.panel: bytes | None = None
        self._gear, self._neutral_at = 0, 0.0
        self._flag, self._flag_at = "", 0.0
        self._later = QTimer(self, singleShot=True, interval=round(GRACE_S * 1000) + 100, timeout=self.refresh)
        watcher.ticked.connect(self._draw)
        watcher.game_changed.connect(lambda _: self._draw(changed=True))
        watcher.simhub_changed.connect(lambda _: self.refresh())
        for lamp in self.lamps:
            lamp.device.state_changed.connect(lambda _: self.refresh())
            lamp.device.simhub_changed.connect(lambda _: self.refresh())
        self.refresh()

    def _saved(self, p: Param) -> int:
        try:
            value = int(self.prefs.value(p.key, p.default))
        except (TypeError, ValueError):
            return p.default
        return value if p.min <= value <= p.max else p.default

    def set_value(self, key: str, value: int, immediate: bool = False):
        if self.values.get(key) != value:
            self.values[key] = int(value)
            self.prefs.setValue(key, int(value))
            self.value_changed.emit(key, int(value))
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
        before = [lamp.status for lamp in self.lamps]
        for lamp, picture in zip(self.lamps, (self.bar, self.panel)):
            obstacle = self._obstacle(lamp)
            if obstacle or not self.watcher.game:
                self._release(lamp)
            else:
                if not lamp.link:
                    lamp.link = self._make_link(lamp.device, self)
                    lamp.link.start()
                lamp.show(picture)
            lamp.status = obstacle or ("Com o OnTrack" if lamp.picture else "Com o OnTrack, esperando você entrar na pista")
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

    def _draw(self, changed: bool = False):
        """Chamado a cada leitura da telemetria, porque as bandeiras se mexem mesmo com o carro parado."""
        t, now = self.watcher.telemetry, time.monotonic()
        bar = panel = None
        if t and t.driving:
            if t.gear:
                self._gear, self._neutral_at = t.gear, now
            elif now - self._neutral_at > NEUTRAL_S:
                self._gear = 0
            if t.flag != self._flag:
                self._flag, self._flag_at = t.flag, now
            shift = self.values[SHIFT.key]
            bar = light_art.bar(t, self.values[FIRST.key], shift, now)
            panel = light_art.panel(t, self._gear, now - self._flag_at, shift, now)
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
