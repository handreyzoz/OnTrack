"""Percebe se o aro com USB próprio (firmware/aro-usb) está conectado no PC.

Só pergunta ao Windows quais dispositivos existem: não abre o aro nem conversa com ele, e por
isso não atrapalha o SimHub nem os jogos.
"""

import ctypes
import sys

from PySide6.QtCore import QObject, QTimer, Signal

DEVICE_ID = "USB\\VID_F055&PID_A520"             # firmware/aro-usb/PROTOCOLO.md
CHECK_MS = 1500

_FILTER_ENUMERATOR, _FILTER_PRESENT = 0x001, 0x100   # cfgmgr32.h, CM_GETIDLIST_FILTER_*


def is_connected(device_id: str = DEVICE_ID) -> bool:
    if sys.platform != "win32":
        return False
    size = ctypes.c_ulong(0)
    failed = ctypes.windll.cfgmgr32.CM_Get_Device_ID_List_SizeW(
        ctypes.byref(size), ctypes.c_wchar_p(device_id), _FILTER_ENUMERATOR | _FILTER_PRESENT)
    # A lista é uma sequência de textos que termina com um vazio: até 1 letra, não tem ninguém
    return not failed and size.value > 1


class RimWatcher(QObject):
    """Avisa quando o aro entra e sai do USB."""

    changed = Signal(bool)

    def __init__(self, parent: QObject | None = None, check=is_connected):
        super().__init__(parent)
        self._check = check
        self.connected = False
        self._timer = QTimer(self, interval=CHECK_MS, timeout=self.refresh)
        self._timer.start()

    def refresh(self):
        now = self._check()
        if now != self.connected:
            self.connected = now
            self.changed.emit(now)
