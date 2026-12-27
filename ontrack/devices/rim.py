"""O aro OnTrack com USB próprio (firmware/aro-usb) como equipamento."""

from functools import partial

from PySide6.QtCore import QObject, QTimer, Signal

from ..board import CONNECTED
from ..settings import CHOICE, TOGGLE
from ..updater import parse_version
from . import RIM
from .ontrack_device import OnTrackDevice, param, since
from .rim_demo import DemoRimLink

_param = partial(param, RIM)

# Faixas e padrões do PROTOCOLO.md
BRIGHT = _param("bright", "Brilho máximo", "Vale para tudo: RPM, espera e teste. O brilho escolhido no SimHub "
                "vale em cima deste.", 0, 100, 30, "%")
LEDREV = _param("ledrev", "Inverter a ordem", "Ligue se a barra encher da direita para a esquerda.", 0, 1, 0, kind=TOGGLE,
                in_profile=False)      # depende de como a barra foi montada
IDLE = _param("idle", "Animação", "O que os LEDs mostram enquanto nenhum jogo manda cores.", 0, 13, 1, kind=CHOICE,
              choices=[("Apagado", 0), ("Arco-íris", 1), ("Cometa", 2), ("Cor fixa", 3), ("Respirar", 4), ("Do centro", 5),
                       ("Onda", 6), ("Estrelas", 7), ("Fogo", 8), ("Aurora", 9), ("Largada", 10), ("Conta-giros", 11),
                       ("Safety car", 12), ("Brasil", 13)], choice_if=since(("2.8.0", 4)))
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


class RimDevice(OnTrackDevice):
    PARAMS = PARAMS
    COLORED = range(2, 8)
    TEST_MS = 9000
    HIDE_SINCE = "2.7.0"                  # o firmware que sabe esconder combinações do jogo
    HIDE_MS = 5000                        # ele esquece em 12 s: se o OnTrack fechar, o jogo volta a ver tudo

    pressed_changed = Signal(int)         # bit 0 = botão 1

    def __init__(self, parent: QObject | None = None, link=None, update_link=None):
        super().__init__(RIM, DemoRimLink, parent, link, update_link)
        self.pressed = 0
        self._hidden: list[int] = []
        self._hide_timer = QTimer(self, interval=self.HIDE_MS, timeout=self._send_hidden)
        self.state_changed.connect(lambda _: self._hidden and self._send_hidden())

    def _forget(self):
        super()._forget()
        self._set_pressed(0)

    def _read_state(self, state: dict):
        super()._read_state(state)
        if isinstance(state.get("btn"), int):
            self._set_pressed(state["btn"])

    def _set_pressed(self, pressed: int):
        if pressed != self.pressed:
            self.pressed = pressed
            self.pressed_changed.emit(pressed)

    @property
    def buttons(self) -> list[str]:
        return button_names(self.info.get("buttons", 0), self.info.get("encoders", 0), self.info.get("fw", ""))

    # ---------- o que o jogo não vê ----------

    @property
    def hides(self) -> bool:
        return self.state == CONNECTED and parse_version(self.info.get("fw", "")) >= parse_version(self.HIDE_SINCE)

    def hide_from_game(self, combos: list[int]):
        """Combinações de botões que são atalho aqui. Em cada uma, o bit 0 é o botão 1."""
        combos = sorted(set(combos))
        if combos != self._hidden:
            self._hidden = combos
            self._send_hidden()
            (self._hide_timer.start if combos else self._hide_timer.stop)()

    def _send_hidden(self):
        if self.hides:
            self._link.hide(self._hidden)

    # ---------- perfis ----------

    def profile_values(self) -> dict[str, int]:
        """Os ajustes de agora que entram num perfil, pelo nome que o aro usa."""
        return {cmd: self.values[p.key] for cmd, p in PARAMS.items() if p.in_profile and p.key in self.values}

    def apply(self, values: dict[str, int]):
        for cmd, value in values.items():
            p = PARAMS.get(cmd)
            if p and p.in_profile and p.key in self.values:
                self.set_value(p.key, max(p.min, min(p.max, value)))
