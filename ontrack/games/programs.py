"""Os programas abertos no Windows, pelo nome. É só a lista: nenhum deles é tocado."""

import ctypes
from ctypes import wintypes

_SNAPSHOT_PROCESSES = 0x0002


class _Entry(ctypes.Structure):          # PROCESSENTRY32W
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                ("module", wintypes.DWORD), ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("priority", wintypes.LONG),
                ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)]


def running() -> set[str]:
    """Os nomes dos executáveis, em minúsculas."""
    dll = ctypes.WinDLL("kernel32")
    dll.CreateToolhelp32Snapshot.argtypes = wintypes.DWORD, wintypes.DWORD
    dll.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    for f in (dll.Process32FirstW, dll.Process32NextW):
        f.argtypes = wintypes.HANDLE, ctypes.POINTER(_Entry)
    dll.CloseHandle.argtypes = wintypes.HANDLE,

    snapshot = dll.CreateToolhelp32Snapshot(_SNAPSHOT_PROCESSES, 0)
    names, entry = set(), _Entry(size=ctypes.sizeof(_Entry))
    more = dll.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        names.add(entry.name.lower())
        more = dll.Process32NextW(snapshot, ctypes.byref(entry))
    dll.CloseHandle(snapshot)
    return names
