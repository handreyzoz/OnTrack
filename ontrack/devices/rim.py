"""O aro OnTrack com USB próprio (firmware/aro-usb) como equipamento.

Os ajustes moram no aro: mudar um aqui manda para ele, e a resposta dele atualiza a tela. Ele grava
sozinho. Para os cartões de ajuste, oferece o mesmo que o Board: values, missing, info, state e set_value.
"""

import time

from PySide6.QtCore import QObject, Signal

from ..board import CONNECTED, CONNECTING, DISCONNECTED
from ..settings import CHOICE, TOGGLE, Param
from ..updater import parse_version
from . import RIM
from .device import BUSY, OFF, ON, Device
from .rim_demo import DemoRimLink
from .rim_firmware import UpdateLink
from .rim_link import RimLink
from .rim_update import IDLE as NOT_UPDATING, RimUpdate

EDIT_HOLD_S = 0.6        # enquanto o controle está sendo arrastado, vale o que está na tela


def _param(cmd: str, label: str, help: str, low: int, high: int, default: int, unit: str = "", **more) -> Param:
    return Param("aro", cmd, label, help, low, high, default=default, fmt=(lambda v, _: f"{v}{unit}") if unit else None, **more)


# Faixas e padrões do PROTOCOLO.md
BRIGHT = _param("bright", "Brilho máximo", "Vale para tudo: RPM, espera e teste. O brilho escolhido no SimHub "
                "vale em cima deste.", 0, 100, 30, "%")
LEDREV = _param("ledrev", "Inverter a ordem", "Ligue se a barra encher da direita para a esquerda.", 0, 1, 0, kind=TOGGLE,
                in_profile=False)      # depende de como a barra foi montada
IDLE = _param("idle", "Animação", "O que os LEDs mostram enquanto nenhum jogo manda cores.", 0, 3, 1, kind=CHOICE,
              choices=[("Apagado", 0), ("Arco-íris", 1), ("Cometa", 2), ("Cor fixa", 3)])
IDLEBR = _param("idlebr", "Brilho da espera", "Em % do brilho máximo. Mexer no brilho do aro no SimHub muda este "
                "também.", 0, 100, 50, "%", enabled_if=lambda v: v.get(IDLE.key) != 0)
ENCMS = _param("encms", "Duração do toque do encoder", "Se o jogo perde cliques do encoder, aumente.", 10, 200, 50, " ms")
DEBOUNCE = _param("debounce", "Filtro de trepidação", "Se um aperto conta duas vezes, aumente.", 1, 30, 5, " ms",
                  in_profile=False)    # depende dos botões
COLOR = tuple(_param(c, "Cor da espera", "", 0, 255, d) for c, d in (("idler", 0), ("idleg", 80), ("idleb", 255)))

PARAMS = {p.cmd: p for p in (BRIGHT, LEDREV, IDLE, IDLEBR, ENCMS, DEBOUNCE, *COLOR)}


def button_names(total: int, encoders: int, firmware: str) -> list[str]:
    """O nome de cada botão, na numeração do PROTOCOLO.md: borboletas, botões, cliques e giros dos encoders."""
    turns = total - 2 * encoders
    clicks = turns - encoders
    left, right = "anti-horário", "horário"
    if parse_version(firmware) < parse_version("2.6.2"):    # até a 2.6.1, o horário vinha primeiro
        left, right = right, left
    names = ["Borboleta direita", "Borboleta esquerda"][:max(0, clicks)]
    names += [f"Botão {i + 1}" for i in range(2, clicks)]
    names += [f"Encoder {i + 1}, clique" for i in range(encoders)]
    for i in range(encoders):
        names += [f"Encoder {i + 1}, {left}", f"Encoder {i + 1}, {right}"]
    return names


class RimDevice(Device):
    state_changed = Signal(str)
    value_changed = Signal(str, int)      # chave do ajuste, valor
    unsupported = Signal(str)             # ajuste que o firmware do aro não tem
    info_changed = Signal()               # firmware, quantidade de botões...
    pressed_changed = Signal(int)         # bit 0 = botão 1
    simhub_changed = Signal(bool)         # o SimHub começou ou parou de mandar cores

    def __init__(self, parent: QObject | None = None, link=RimLink, update_link=UpdateLink):
        super().__init__(RIM, parent)
        self._make_link = link
        self._link: RimLink | DemoRimLink | None = None
        self._demo_wanted = False
        self._held = False
        self._edited: dict[str, float] = {}
        self.demo = False
        self.state = DISCONNECTED
        self.values: dict[str, int] = {}
        self.missing: set[str] = set()
        self.info: dict = {}
        self.pressed = 0
        self.simhub = False
        self.update = RimUpdate(self, update_link)
        self.update.changed.connect(self.changed)

    # ---------- conexão ----------

    def set_present(self, present: bool):
        if present != self.present:
            self.present = present
            self._choose_link()

    def set_demo(self, on: bool):
        """Um aro de mentira, só enquanto não houver um de verdade no USB."""
        if on != self._demo_wanted:
            self._demo_wanted = on
            self._choose_link()

    def set_waiting(self, on: bool):
        """O aro entrou ou saiu do modo de atualização."""
        self.update.set_waiting(on)
        self._choose_link()

    def hold(self, on: bool):
        """Durante a gravação de um firmware, o app não procura o aro."""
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
            self._link = DemoRimLink(self) if demo else self._make_link(self)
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
        self._set_pressed(0)
        self._set_simhub(False)

    def _refresh_state(self):
        state = CONNECTED if self.info and self.values else CONNECTING if self._link else DISCONNECTED
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)
            self.changed.emit()

    # ---------- mensagens do aro ----------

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
            if isinstance(state.get("btn"), int):
                self._set_pressed(state["btn"])
            self._set_simhub(state.get("simhub") is True)

    def _read_config(self, config: dict) -> list[Param]:
        """Guarda os ajustes que vieram do aro e devolve os que mudaram."""
        now = time.monotonic()
        changed = []
        for cmd, p in PARAMS.items():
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

    def request_update(self):
        if self._link:
            self._link.request_update()

    def profile_values(self) -> dict[str, int]:
        """Os ajustes de agora que entram num perfil, pelo nome que o aro usa."""
        return {cmd: self.values[p.key] for cmd, p in PARAMS.items() if p.in_profile and p.key in self.values}

    def apply(self, values: dict[str, int]):
        for cmd, value in values.items():
            p = PARAMS.get(cmd)
            if p and p.in_profile and p.key in self.values:
                self.set_value(p.key, max(p.min, min(p.max, value)))

    @property
    def buttons(self) -> list[str]:
        return button_names(self.info.get("buttons", 0), self.info.get("encoders", 0), self.info.get("fw", ""))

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
            return "Aro simulado" if self.demo else f"Firmware {self.info.get('fw', '?')}{new}"
        return "Está no USB, esperando ele responder" if self.state == CONNECTING else "Procurando no USB…"
