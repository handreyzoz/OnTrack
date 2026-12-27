"""O que o aro, o iFlag e a button box têm em comum: os três usam o firmware deste repositório.

Os ajustes moram no equipamento: mudar um aqui manda para ele, e a resposta dele atualiza a tela. Ele
grava sozinho. Para os cartões de ajuste, oferece o mesmo que o Board: values, missing, info, state e
set_value.
"""

import time

from PySide6.QtCore import QObject, Signal

from ..board import CONNECTED, CONNECTING, DISCONNECTED
from ..settings import Param
from ..updater import parse_version
from . import OwnKnown, app_link
from .app_link import AppLink
from .device import BUSY, OFF, ON, Device
from .firmware_update import IDLE as NOT_UPDATING, FirmwareUpdate

EDIT_HOLD_S = 0.6        # enquanto o controle está sendo arrastado, vale o que está na tela


def param(known: OwnKnown, cmd: str, label: str, help: str, low: int, high: int, default: int, unit: str = "", **more) -> Param:
    return Param(known.key, cmd, label, help, low, high, default=default, fmt=(lambda v, _: f"{v}{unit}") if unit else None, **more)


def since(*steps: tuple[str, int]):
    """Para choice_if: em cada par, as escolhas daquele número em diante só existem a partir daquele firmware."""
    return lambda value, info: all(value < first or parse_version(info.get("fw", "")) >= parse_version(version)
                                   for version, first in steps)


class OnTrackDevice(Device):
    PARAMS: dict[str, Param] = {}         # ajustes, pelo nome que o firmware usa
    COLORED = range(0)                    # as animações de espera que usam a cor escolhida
    TEST_MS = 0                           # quanto dura o teste dos LEDs

    state_changed = Signal(str)
    value_changed = Signal(str, int)      # chave do ajuste, valor
    unsupported = Signal(str)             # ajuste que o firmware não tem
    info_changed = Signal()               # firmware, quantidade de botões...
    simhub_changed = Signal(bool)         # o SimHub ou o OnTrack (lights.py) começou ou parou de mandar cores
    test_started = Signal()
    pressed_changed = Signal(int)         # os botões apertados, com o bit 0 no botão 1

    def __init__(self, known: OwnKnown, demo_link, parent: QObject | None = None, link=None, update_link=None):
        """`demo_link`, `link` e `update_link` criam os canais: o simulado, o de verdade e o de gravação."""
        super().__init__(known, parent)
        self._make_demo_link = demo_link
        self._make_link = link or (lambda parent: AppLink(parent, lambda: app_link.open_channel(known)))
        self._link: AppLink | None = None
        self._demo_wanted = False
        self._held = False
        self._edited: dict[str, float] = {}
        self.demo = False
        self.state = DISCONNECTED
        self.values: dict[str, int] = {}
        self.missing: set[str] = set()
        self.info: dict = {}
        self.simhub = False
        self.pressed = 0
        self.update = FirmwareUpdate(self, update_link)
        self.update.changed.connect(self.changed)

    # ---------- conexão ----------

    def set_present(self, present: bool):
        if present != self.present:
            self.present = present
            self._choose_link()

    def set_demo(self, on: bool):
        """Um equipamento de mentira, só enquanto não houver um de verdade no USB."""
        if on != self._demo_wanted:
            self._demo_wanted = on
            self._choose_link()

    def set_waiting(self, on: bool):
        """Ele entrou ou saiu do modo de atualização."""
        self.update.set_waiting(on)
        self._choose_link()

    def hold(self, on: bool):
        """Durante a gravação de um firmware, o app não procura o equipamento."""
        self._held = on
        self._choose_link()

    def close(self):
        self.update.close()
        self.present = self._demo_wanted = self._held = False
        self._choose_link()

    def _choose_link(self):
        real = self.present and not self._held
        demo = self._demo_wanted and not (self.present or self._held or self.update.waiting)
        if self._link:
            if self.demo == demo and (real or demo):
                return
            old, self._link = self._link, None
            old.stop()
            old.deleteLater()
            self._forget()
        self.demo = demo
        if real or demo:
            self._link = (self._make_demo_link if demo else self._make_link)(self)
            self._link.message.connect(self._on_message)
            self._link.connection_changed.connect(self._on_connection)
            self._link.start()
        self._refresh_state()
        self.changed.emit()

    def _on_connection(self, connected: bool):
        self._forget()
        self._refresh_state()
        self.changed.emit()

    def _forget(self):
        self.values.clear()
        self.missing.clear()
        self.info.clear()
        self._edited.clear()
        self._set_simhub(False)
        self._set_pressed(0)

    def _refresh_state(self):
        state = CONNECTED if self.info and self.values else CONNECTING if self._link else DISCONNECTED
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)
            self.changed.emit()

    # ---------- mensagens do equipamento ----------

    def _on_message(self, message: dict):
        info, config, state = (message.get(k) for k in ("info", "config", "state"))
        if isinstance(info, dict):
            self.info = dict(info)
        changed = self._read_config(config) if isinstance(config, dict) else []
        self._refresh_state()        # antes dos valores: desconectado, o cartão de ajuste não mostra nenhum
        if isinstance(info, dict):
            self.info_changed.emit()
        for p in changed:
            self.value_changed.emit(p.key, self.values[p.key])
        if isinstance(state, dict):
            self._read_state(state)

    def _read_config(self, config: dict) -> list[Param]:
        """Guarda os ajustes que vieram do equipamento e devolve os que mudaram."""
        now = time.monotonic()
        changed = []
        for cmd, p in self.PARAMS.items():
            value = config.get(cmd)
            if not isinstance(value, int):
                if p.key not in self.missing:
                    self.missing.add(p.key)
                    self.unsupported.emit(p.key)
                continue
            held = now - self._edited.get(p.key, -EDIT_HOLD_S) < EDIT_HOLD_S
            if not held and self.values.get(p.key) != value:
                self.values[p.key] = value
                changed.append(p)
        return changed

    def _read_state(self, state: dict):
        self._set_simhub(state.get("simhub") is True)
        if isinstance(state.get("btn"), int):
            self._set_pressed(state["btn"])

    def _set_pressed(self, pressed: int):
        if pressed != self.pressed:
            self.pressed = pressed
            self.pressed_changed.emit(pressed)

    def _set_simhub(self, on: bool):
        if on != self.simhub:
            self.simhub = on
            self.simhub_changed.emit(on)

    # ---------- o que a tela pede ----------

    def set_value(self, key: str, value: int, immediate: bool = False):
        """Muda um ajuste. O envio já é agrupado pelo canal, por isso `immediate` não muda nada."""
        if self.state != CONNECTED or self.values.get(key) == value:
            return
        self.values[key] = int(value)
        self._edited[key] = time.monotonic()
        self._link.set(key.rpartition(".")[2], int(value))
        self.value_changed.emit(key, int(value))

    def test_leds(self):
        if self._link:
            self._link.test_leds()
            self.test_started.emit()

    def request_update(self):
        if self._link:
            self._link.request_update()

    # ---------- o que aparece na tela ----------

    @property
    def level(self) -> str:
        if self.update.waiting or self.update.phase != NOT_UPDATING:
            return BUSY
        return {CONNECTED: ON, CONNECTING: BUSY}.get(self.state, OFF)

    @property
    def status(self) -> str:
        if self.update.phase != NOT_UPDATING:
            return f"Atualizando, {self.update.percent}%"
        if self.update.waiting:
            return "Esperando firmware"
        if self.state == CONNECTED:
            return "Demonstração" if self.demo else "Conectado"
        return "Conectando…" if self.state == CONNECTING else "Desconectado"

    @property
    def detail(self) -> str:
        if self.update.phase != NOT_UPDATING:
            return "Não tire o cabo dele"
        if self.update.waiting:
            return "Abra para terminar a atualização"
        if self.state == CONNECTED:
            new = f"  ·  {self.update.bundled.version} disponível" if self.update.newer else ""
            return f"{self.known.title} simulado" if self.demo else f"Firmware {self.info.get('fw', '?')}{new}"
        return "Está no USB, esperando ele responder" if self.state == CONNECTING else "Procurando no USB…"
