"""O que a aba Ajustes da tela da button box mostra, e o que o toque nela faz.

O desenho, as posições e as abas de teclas são do firmware (firmware/button-box/src/screen.cpp): daqui vão só os textos e os números
dos ajustes. Com o carro na pista, o toque só mostra, para um esbarrão não mudar a força. Apertar MODO libera.
"""

import json
import time

from PySide6.QtCore import QObject, QTimer

from . import box_control
from .board import CONNECTED
from .box_control import BoxControl, ProfileTune, Tune
from .broadcast import UNKNOWN
from .broadcast.scenes import SCREENS
from .games.readers import Telemetry
from .rotation import Notice

TUNES, TUNE, LIST, ASK = range(4)                             # as páginas, na ordem do firmware
NAME, VALUE, TITLE, BIG, NOTE, ROW, ASKED, FOOT = 0, 6, 12, 13, 14, 15, 18, 19     # onde vai cada texto
SHORT = {"brilho_aro": "Brilho aro", "brilho_iflag": "Brilho iFlag"}    # o nome inteiro não cabe
ROWS = 3
LINE = 61                # uma mensagem tem que caber num relatório do USB, com o fim da linha
NOTE_S = 3.0             # por quanto tempo um recado fica


def message(key: str, *values) -> str:
    return json.dumps({key: values}, ensure_ascii=False, separators=(",", ":"))


def text_message(slot: int, text: str) -> str:
    """O texto, cortado se não couber."""
    line = message("t", slot, text)
    while len(line.encode()) > LINE:
        text = text.removesuffix("…")[:-1].rstrip() + "…"
        line = message("t", slot, text)
    return line


def short_name(tune: Tune | ProfileTune) -> str:
    return SHORT.get(tune.key, tune.name)


def short_value(tune: Tune | ProfileTune) -> str:
    if isinstance(tune, ProfileTune):
        return tune.store.active or "—"
    return "—" if tune.value is None else tune.now


class BoxScreen(QObject):
    TICK_MS = 100

    def __init__(self, control: BoxControl, parent: QObject | None = None):
        super().__init__(parent)
        self.control, self.box, self.store, self.watcher = control, control.box, control.store, control.lights.watcher
        self.page = TUNES
        self.top = 0                     # o primeiro perfil da lista
        self.asked = ""                  # o perfil esperando a confirmação
        self.on_air = UNKNOWN            # a tela da transmissão, pela posição
        self._note, self._note_until = "", 0.0
        self._sent: dict[str, str] = {}
        self._timer = QTimer(self, interval=self.TICK_MS, timeout=self.refresh)
        self.box.state_changed.connect(self._on_state)
        self.box.mode_changed.connect(lambda _: self.open(TUNES))
        self.box.tapped.connect(self._on_tap)
        self.box.pushed.connect(self._on_button)
        self.box.clicked.connect(lambda encoder: self.open(TUNE if encoder == 2 else TUNES))
        self.box.turned.connect(lambda encoder, _: self.open(TUNE if encoder == 2 or self.page == TUNE else TUNES))
        control.notice.connect(self._on_notice)
        control.rotation.notice.connect(self._on_notice)

    # ---------- a situação ----------

    @property
    def driving(self) -> bool:
        t = self.watcher.telemetry
        return isinstance(t, Telemetry) and t.driving

    @property
    def allowed(self) -> bool:
        """O toque pode mudar os ajustes."""
        return self.box.commanding or not self.driving

    def _on_state(self, state: str):
        self._sent.clear()               # ela pode ter reiniciado: manda tudo de novo
        if state == CONNECTED and self.box.has_keys:       # antes delas, as páginas eram outras
            self._timer.start()
            self.refresh()
        else:
            self._timer.stop()

    def _on_button(self, number: int):
        if self.control.action(number).startswith(box_control.TUNE):
            self.open(TUNE)

    def _on_notice(self, notice: Notice):
        here = notice.title == self.control.tune.name
        if notice.options and not here and notice.title == self.control.menu().title:       # a tela já mostra o menu
            self._note = ""
        else:
            self._note = notice.note if here else f"{notice.title}: {notice.value}"
        self._note_until = float("inf") if here and notice.waiting else time.monotonic() + NOTE_S

    @property
    def note(self) -> str:
        return self._note if time.monotonic() < self._note_until else ""

    # ---------- as páginas ----------

    def open(self, page: int):
        """Ela pode ter voltado sozinha para a página inicial: a página vai de novo, mesmo se for a mesma."""
        if page == LIST and self.page not in (LIST, ASK):
            names = self._names()
            self.top = names.index(self.store.active) // ROWS * ROWS if self.store.active in names else 0
        self.page = page
        self._sent.pop("page", None)
        self.refresh()

    def _open_tune(self, index: int):
        tune = self.control.tunes[index]
        self.control.choose(tune, tell=False)
        self._note = ""
        self.open(LIST if tune is self.control.profile else TUNE)

    def _names(self) -> list[str]:
        return [p.name for p in self.store.profiles]

    def show_on_air(self, screen: int):
        """A tecla da tela que está no ar fica acesa."""
        self.on_air = screen
        self.refresh()

    def refresh(self):
        """Manda o que mudou. Chamado sempre: os valores vêm de vários lugares."""
        if self._timer.isActive():
            if self.box.has_scene_keys:
                self._show("scene", json.dumps({"scene": self.on_air}, separators=(",", ":")))
            {TUNES: self._send_tunes, TUNE: self._send_tune, LIST: self._send_list, ASK: self._send_ask}[self.page]()

    def _show(self, key: str, line: str):
        if self._sent.get(key) != line:
            self._sent[key] = line
            self.box.show(key, line)

    def _text(self, slot: int, text: str):
        self._show(f"t{slot}", text_message(slot, text))

    def _page(self, page: int, selected: int = -1, more: int = 0):
        self._show("page", message("page", page, selected, int(self.allowed), more))      # por último: a página já abre pronta

    def _send_tunes(self):
        c = self.control
        for i, tune in enumerate(c.tunes):
            self._text(NAME + i, short_name(tune))
            self._text(VALUE + i, short_value(tune))
        self._page(TUNES, c.tunes.index(c.tune) if self.box.commanding else -1)     # com o encoder 1, é o que ele escolheu

    def _send_tune(self):
        c = self.control
        picked = c.profile.picked if c.tune is c.profile else None
        self._text(TITLE, c.tune.name)
        self._text(BIG, picked or c.tune.now)
        self._text(NOTE, "Aperte MODO para mudar" if not self.allowed else
                   "Toque no nome para usar" if picked and picked != self.store.active else self.note)
        self._page(TUNE, c.tunes.index(c.tune), -1 if c.tune.level is None else round(1000 * c.tune.level))

    def _send_list(self):
        names = self._names()
        if self.top >= len(names):
            self.top = 0
        rows = names[self.top:self.top + ROWS]
        for i in range(ROWS):
            self._text(ROW + i, rows[i] if i < len(rows) else "")
        last = self.top + len(rows)
        self._text(FOOT, "Nenhum perfil salvo. Salve um no PC." if not names else "Aperte MODO para mudar" if not self.allowed else
                   self.note or (f"{self.top + 1} a {last} de {len(names)}" if len(names) > ROWS else ""))
        self._page(LIST, rows.index(self.store.active) if self.store.active in rows else -1, (self.top > 0) + 2 * (last < len(names)))

    def _send_ask(self):
        self._text(ASKED, self.asked)
        self._page(ASK)

    # ---------- o toque ----------

    def _on_tap(self, tap: str):
        name, index = tap[:-1], ord(tap[-1:] or " ") - ord("0")
        if tap in ("tunes", "back"):
            self.open(TUNES)
        elif name == "open" and 0 <= index < len(self.control.tunes):      # uma tecla com a função de abrir um ajuste
            self._open_tune(index)
        elif name == "scene" and 0 <= index < len(SCREENS):      # vale também na pista: não mexe no volante
            self.control.scene_asked.emit(SCREENS[index].key)
        elif name == "tune" and self.page == TUNES and 0 <= index < len(self.control.tunes):
            self._open_tune(index)
        elif tap == "no":
            self.page = LIST
        elif self.page == LIST and tap in ("prev", "next"):
            self.top = max(0, self.top + (ROWS if tap == "next" else -ROWS))
        elif self.allowed:
            self._act(tap, name, index)
        self.refresh()

    def _act(self, tap: str, name: str, index: int):
        c = self.control
        if self.page == TUNE:
            if tap in ("up", "down") or tap in ("up+", "down+") and c.tune.repeats:     # com o +: o dedo continua lá
                c.turn(tap.startswith("up"))
            elif tap == "use" and c.tune is c.profile:
                c.click()
        elif self.page == LIST and name == "row":
            names = self._names()[self.top:self.top + ROWS]
            if 0 <= index < len(names):
                self.asked, self.page = names[index], ASK
        elif self.page == ASK and tap == "use":
            self.page = LIST
            c.use(self.asked)
