"""Equipamento simulado para o modo demonstração: responde como o firmware, sem USB."""

from PySide6.QtCore import QObject, QTimer, Signal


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
    def here(self, on: bool): ...
    def show(self, key: str, line: str): ...


class PressingLink(DemoLink):
    """Um que também aperta botões sozinho. `presses`: o número de cada botão, 0 = nenhum."""

    def __init__(self, info: dict, config: dict, presses: tuple[int, ...], parent: QObject | None = None):
        super().__init__(info, config, parent)
        self._presses, self._step = presses, 0
        self._timer = QTimer(self, interval=350, timeout=self._press)

    def start(self):
        super().start()
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def _press(self):
        number = self._presses[self._step % len(self._presses)]
        self._step += 1
        self.message.emit({"state": {"btn": 1 << (number - 1) if number else 0, "simhub": False}})
