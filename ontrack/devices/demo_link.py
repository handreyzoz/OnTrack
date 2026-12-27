"""Equipamento simulado para o modo demonstração: responde como o firmware, sem USB."""

from PySide6.QtCore import QObject, Signal


class DemoLink(QObject):
    """O mesmo que o AppLink oferece."""

    message = Signal(dict)
    connection_changed = Signal(bool)

    def __init__(self, info: dict, config: dict, parent: QObject | None = None):
        super().__init__(parent)
        self._info = info
        self._config = dict(config)

    def start(self):
        self.message.emit({"info": self._info})
        self.message.emit({"config": dict(self._config)})

    def stop(self): ...

    def set(self, key: str, value: int):
        self._config[key] = value

    def test_leds(self): ...
    def hide(self, combos: list[int]): ...
