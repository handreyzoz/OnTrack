"""Aro simulado para o modo demonstração: aperta uns botões sozinho."""

from PySide6.QtCore import QObject, QTimer

from .demo_link import DemoLink

INFO = {"fw": "2.6.2", "model": "formula", "name": "OnTrack Aro", "buttons": 12, "encoders": 2, "leds": 10, "boot": 1}
CONFIG = {"encms": 50, "debounce": 5, "bright": 30, "ledrev": 0, "idle": 1, "idler": 0, "idleg": 80, "idleb": 255,
          "idlebr": 50}
PRESSES = (1, 0, 2, 0, 3, 4, 0, 5, 6, 0, 7, 0, 10, 0, 10, 0, 9, 0, 8, 0, 11, 0, 12, 0)   # número do botão, 0 = nenhum


class DemoRimLink(DemoLink):
    def __init__(self, parent: QObject | None = None):
        super().__init__(INFO, CONFIG, parent)
        self._step = 0
        self._timer = QTimer(self, interval=350, timeout=self._press)

    def start(self):
        super().start()
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def _press(self):
        number = PRESSES[self._step % len(PRESSES)]
        self._step += 1
        self.message.emit({"state": {"btn": 1 << (number - 1) if number else 0, "simhub": False}})
