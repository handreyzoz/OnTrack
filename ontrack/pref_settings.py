"""Ajustes que ficam no PC, com os valores e os sinais que um cartão de ajuste espera (SettingCard)."""

from PySide6.QtCore import QObject, QSettings, Signal

from .board import CONNECTED
from .settings import Param


class PrefSettings(QObject):
    value_changed = Signal(str, int)
    state_changed = Signal(str)
    unsupported = Signal(str)

    state, missing, info = CONNECTED, frozenset(), {}

    def __init__(self, prefs: QSettings, params: tuple[Param, ...], parent: QObject | None = None):
        super().__init__(parent)
        self.prefs = prefs
        self.values = {p.key: self._saved(p) for p in params}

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
