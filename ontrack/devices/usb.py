"""Vê quais equipamentos conhecidos estão no USB.

Só pergunta ao Windows quais dispositivos existem: não abre nenhum nem conversa com eles, e por
isso não atrapalha o SimHub nem os jogos.
"""

import ctypes
import sys
import uuid

from PySide6.QtCore import QObject, QTimer, Signal

from . import WATCHED, Known

CHECK_MS = 1500

_FILTER_ENUMERATOR, _FILTER_PRESENT = 0x001, 0x100   # cfgmgr32.h, CM_GETIDLIST_FILTER_*


class _PropertyKey(ctypes.Structure):
    _fields_ = [("guid", ctypes.c_byte * 16), ("pid", ctypes.c_ulong)]


# DEVPKEY_Device_BusReportedDeviceDesc: o nome que o próprio aparelho diz no USB
_USB_NAME = _PropertyKey((ctypes.c_byte * 16).from_buffer_copy(
    uuid.UUID("540b947e-8b40-45bc-a8a2-6a0b894cbda2").bytes_le), 4)


def _instances(vid: int, pid: int) -> list[str]:
    """Os aparelhos ligados com esta identificação, pelo nome interno do Windows."""
    cfg = ctypes.windll.cfgmgr32
    wanted = ctypes.c_wchar_p(f"USB\\VID_{vid:04X}&PID_{pid:04X}")
    flags = _FILTER_ENUMERATOR | _FILTER_PRESENT
    size = ctypes.c_ulong(0)
    if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), wanted, flags) or size.value <= 1:
        return []
    names = ctypes.create_unicode_buffer(size.value)
    if cfg.CM_Get_Device_ID_ListW(wanted, names, size, flags):
        return []
    return [n for n in names[:].split("\0") if n]


def _usb_name(instance: str) -> str:
    cfg = ctypes.windll.cfgmgr32
    node, kind = ctypes.c_ulong(0), ctypes.c_ulong(0)
    if cfg.CM_Locate_DevNodeW(ctypes.byref(node), ctypes.c_wchar_p(instance), 0):
        return ""
    text = ctypes.create_unicode_buffer(256)
    size = ctypes.c_ulong(ctypes.sizeof(text))
    if cfg.CM_Get_DevNode_PropertyW(node, ctypes.byref(_USB_NAME), ctypes.byref(kind), text, ctypes.byref(size), 0):
        return ""
    return text.value


def is_present(vid: int, pid: int, usb_name: str = "") -> bool:
    if sys.platform != "win32":
        return False
    found = _instances(vid, pid)
    return any(_usb_name(i).strip() == usb_name for i in found) if usb_name else bool(found)


class UsbWatcher(QObject):
    """Avisa quando um equipamento conhecido entra ou sai do USB."""

    changed = Signal(str, bool)      # Known.key, está no USB

    def __init__(self, parent: QObject | None = None, known: tuple[Known, ...] = WATCHED, check=None):
        super().__init__(parent)
        self._known = known
        self._check = check or is_present
        self.present: set[str] = set()
        self._timer = QTimer(self, interval=CHECK_MS, timeout=self.refresh)
        self._timer.start()

    def refresh(self):
        for k in self._known:
            now = self._check(k.vid, k.pid, k.usb_name)
            if now != (k.key in self.present):
                (self.present.add if now else self.present.discard)(k.key)
                self.changed.emit(k.key, now)
