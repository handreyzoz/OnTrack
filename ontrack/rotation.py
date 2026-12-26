"""Troca a rotação do volante por uma lista (360°, 540°, 900°…) e diz o que mostrar por cima do jogo."""

from dataclasses import dataclass

from PySide6.QtCore import QObject, QSettings, Signal

from . import settings
from .board import CONNECTED, Board
from .shortcuts import ROTATION_DOWN, ROTATION_UP, Shortcuts

KEY = settings.DEGREES.key
PREF = "rotation_steps"


@dataclass(frozen=True)
class Notice:
    """Um aviso por cima do jogo."""
    title: str
    value: str
    before: str = ""                     # o valor anterior, menor, antes da seta
    options: tuple[str, ...] = ()        # as escolhas, com a atual (`value`) acesa
    note: str = ""
    waiting: bool = False                # fica na tela até vir outro no lugar


class Rotation(QObject):
    notice = Signal(object)              # Notice
    steps_changed = Signal()

    def __init__(self, board: Board, shortcuts: Shortcuts, prefs: QSettings, parent: QObject | None = None):
        super().__init__(parent)
        self.board, self.shortcuts, self.prefs = board, shortcuts, prefs
        self.steps = self._saved()
        self._angle: float | None = None
        self._waiting: tuple[int, int] | None = None       # (antes, pedida), enquanto o volante não volta
        shortcuts.fired.connect(self._on_shortcut)
        board.telemetry.connect(self._on_telemetry)
        board.rotation_settled.connect(self._on_settled)
        board.state_changed.connect(self._on_state)

    # ---------- a lista ----------

    def _saved(self) -> list[int]:
        text = str(self.prefs.value(PREF, "") or "")
        return self._clean(int(s) for s in text.split(",") if s.isdigit()) or list(settings.DEGREES.presets)

    @staticmethod
    def _clean(steps) -> list[int]:
        return sorted({s for s in steps if settings.DEGREES.min <= s <= settings.DEGREES.max})

    def set_steps(self, steps):
        """Uma lista vazia volta para a de fábrica."""
        self.steps = self._clean(steps) or list(settings.DEGREES.presets)
        self.prefs.setValue(PREF, ",".join(map(str, self.steps)))
        self.steps_changed.emit()

    # ---------- a troca ----------

    def _on_shortcut(self, action: str):
        if action in (ROTATION_UP, ROTATION_DOWN):
            other = ROTATION_DOWN if action == ROTATION_UP else ROTATION_UP
            self.step(action == ROTATION_UP, around=not self.shortcuts.bindings[other])

    def step(self, up: bool, around: bool = False):
        """Vai para a próxima da lista. `around`: no fim, volta ao começo (quando só há um atalho)."""
        now = self.board.values.get(KEY)
        if self.board.state != CONNECTED or now is None:
            self.notice.emit(Notice("Rotação", "Base desconectada", note="Ligue a base para trocar a rotação"))
            return
        ahead = [s for s in self.steps if (s > now if up else s < now)]
        new = (ahead[0] if up else ahead[-1]) if ahead else (self.steps[0 if up else -1] if around else now)
        if new == now:
            self.notice.emit(self._notice(now, now, "É a maior da lista" if up else "É a menor da lista"))
            return
        self.board.set_value(KEY, new, immediate=True)
        inside = self._angle is None or abs(self._angle) < new / 2
        self._waiting = None if inside else (now, new)
        self.notice.emit(self._notice(now, new) if inside else
                         self._notice(now, new, "Vale quando você endireitar o volante", waiting=True))

    def _notice(self, before: int, now: int, note: str = "", waiting: bool = False) -> Notice:
        text = lambda v: settings.DEGREES.text(v, {})
        return Notice("Rotação", text(now), "" if before == now else text(before), tuple(map(text, self.steps)), note, waiting)

    def preview(self) -> Notice:
        """Um exemplo, para ver como fica."""
        return self._notice(self.steps[0], self.steps[-1])

    # ---------- a resposta da base ----------

    def _on_telemetry(self, t: dict):
        self._angle = t.get("angle")

    def _on_settled(self, value: int):
        if self._waiting:
            (before, asked), self._waiting = self._waiting, None
            self.notice.emit(self._notice(before if value == asked else value, value,
                                          "" if value == asked else "A base não aceitou a troca"))

    def _on_state(self, state: str):
        if state != CONNECTED:
            self._angle = None
            if self._waiting:            # tira da tela o aviso que ficaria esperando
                self._waiting = None
                self.notice.emit(Notice("Rotação", "Base desconectada"))
