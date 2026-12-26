"""Placa simulada para o modo demonstração (sem volante conectado)."""

import math
import random
import time

from PySide6.QtCore import QTimer

from . import settings
from .board import Transport

_EXTRA = {"tmc.0.trqbq_mode": 1, "tmc.0.trqbq_f": 500, "tmc.0.trqbq_q": 70}
_INFO = {"sys.0.swver": "1.17.1", "sys.0.hwtype": "OpenFFBoard F407 (demo):1",
         "tmc.0.iScale": "0.000848", "axis.0.exposcale": "50"}


class DemoTransport(Transport):
    name = "Demonstração"

    def __init__(self):
        super().__init__()
        self.values = {p.key: p.default for p in settings.ALL if p.default is not None}
        self.values.update(_EXTRA)
        self.values["axis.0.power"] = 14000
        self.values["axis.0.degrees"] = 900
        self._next_degrees = 900
        self.estop = 0
        self.t0 = time.monotonic()
        self._queue: list[str] = []
        self._timer = QTimer(self, singleShot=True, interval=3, timeout=self._emit)

    def open(self) -> bool:
        return True

    def close(self):
        self._timer.stop()

    def write(self, text: str):
        # Como no firmware: a rotação pedida só vale na volta seguinte, e com o volante dentro dela
        if abs(self._angle()) < self._next_degrees / 2:
            self.values["axis.0.degrees"] = self._next_degrees
        for cmd in text.split(";"):
            if cmd:
                reply = self._handle(cmd.strip())
                if reply:
                    self._queue.append(reply)
        if self._queue and not self._timer.isActive():
            self._timer.start()

    def _emit(self):
        out, self._queue = "".join(self._queue), []
        self.data.emit(out)

    def _angle(self) -> float:
        t = time.monotonic() - self.t0
        return 210 * math.sin(t * 0.55) + 35 * math.sin(t * 2.1)

    def _handle(self, cmd: str) -> str:
        if "=" in cmd:
            head, val = cmd.split("=", 1)
            key = head
            if key == "axis.0.degrees":
                self._next_degrees = int(val)
                return f"[{cmd}|OK]\n"
            if key in self.values:
                self.values[key] = int(val.split("?")[0])
                return f"[{cmd}|OK]\n"
            if key == "main.0.estop":
                self.estop = 1 if int(val) else 0
                return f"[{cmd}|OK]\n"
            return f"[{cmd}|NOT_FOUND]\n"
        key = cmd.rstrip("?!")
        if key in self.values:
            value = self.values[key]
        elif key in _INFO:
            value = _INFO[key]
        elif key == "axis.0.curpos":
            value = int(self._angle() / (self.values["axis.0.degrees"] / 2) * 32767)
        elif key in ("axis.0.curtorque", "tmc.0.acttrq"):
            gain = self.values["axis.0.power"] / 32767
            t = time.monotonic() - self.t0
            trq = -self._angle() / 450 * 0.7 + 0.15 * math.sin(t * 9) + random.uniform(-0.03, 0.03)
            trq = 0 if self.estop else max(-1, min(1, trq * (0.4 + gain)))
            value = int(trq * 32767) if key == "axis.0.curtorque" else f"{int(trq * self.values['axis.0.power'])}:{random.randint(-40, 40)}"
        elif key == "tmc.0.temp":
            value = int((38 + 2 * math.sin((time.monotonic() - self.t0) / 30)) * 100)
        elif key == "sys.0.vext":
            value = 24000 + random.randint(-80, 80)
        elif key == "main.0.ffbactive":
            value = -1 if self.estop else 1
        elif key == "main.0.hidrate":
            value = 1000
        elif key == "main.0.estop":
            value = self.estop
        elif key in ("sys.0.save", "axis.0.zeroenc"):
            value = "OK"
            if key == "axis.0.zeroenc":
                self.t0 = time.monotonic()
        else:
            value = "NOT_FOUND"
        return f"[{cmd}|{value}]\n"
