"""Vê quais equipamentos conhecidos estão no USB.

Só pergunta ao Windows quais dispositivos existem: não abre nenhum nem conversa com eles, e por
isso não atrapalha o SimHub nem os jogos.
"""

import ctypes
import sys

from PySide6.QtCore import QObject, QTimer, Signal

from . import KNOWN, Known

CHECK_MS = 1500

_FILTER_ENUMERATOR, _FILTER_PRESENT = 0x001, 0x100   # cfgmgr32.h, CM_GETIDLIST_FILTER_*


def is_present(vid: int, pid: int) -> bool:
    if sys.platform != "win32":
        return False
    size = ctypes.c_ulong(0)
    failed = ctypes.windll.cfgmgr32.CM_Get_Device_ID_List_SizeW(
        ctypes.byref(size), ctypes.c_wchar_p(f"USB\\VID_{vid:04X}&PID_{pid:04X}"),
        _FILTER_ENUMERATOR | _FILTER_PRESENT)
    # A lista é uma sequência de textos que termina com um vazio: até 1 letra, não tem ninguém
    return not failed and size.value > 1


class UsbWatcher(QObject):
    """Avisa quando um equipamento conhecido entra ou sai do USB."""

    changed = Signal(str, bool)      # Known.key, está no USB

    def __init__(self, parent: QObject | None = None, known: tuple[Known, ...] = KNOWN, check=None):
        super().__init__(parent)
        self._known = known
        self._check = check or is_present
        self.present: set[str] = set()
        self._timer = QTimer(self, interval=CHECK_MS, timeout=self.refresh)
        self._timer.start()

    def refresh(self):
        for k in self._known:
            now = self._check(k.vid, k.pid)
            if now != (k.key in self.present):
                (self.present.add if now else self.present.discard)(k.key)
                self.changed.emit(k.key, now)
