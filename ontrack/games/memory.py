"""A memória compartilhada em que os jogos publicam a telemetria. Aqui ela só é lida."""

import ctypes
import struct
from ctypes import wintypes

_FILE_MAP_READ = 0x0004


class _Region(ctypes.Structure):         # MEMORY_BASIC_INFORMATION
    _fields_ = [("base", ctypes.c_void_p), ("allocation", ctypes.c_void_p), ("allocation_protect", wintypes.DWORD),
                ("partition", wintypes.WORD), ("size", ctypes.c_size_t), ("state", wintypes.DWORD),
                ("protect", wintypes.DWORD), ("type", wintypes.DWORD)]


def _kernel32():
    dll = ctypes.WinDLL("kernel32", use_last_error=True)
    dll.OpenFileMappingW.argtypes = wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR
    dll.OpenFileMappingW.restype = wintypes.HANDLE
    dll.MapViewOfFile.argtypes = wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t
    dll.MapViewOfFile.restype = ctypes.c_void_p
    dll.UnmapViewOfFile.argtypes = ctypes.c_void_p,
    dll.VirtualQuery.argtypes = ctypes.c_void_p, ctypes.POINTER(_Region), ctypes.c_size_t
    dll.CloseHandle.argtypes = wintypes.HANDLE,
    return dll


class Memory:
    """Um mapa de memória que já existe. Nunca cria um: o jogo encontraria o lugar dele ocupado."""

    def __init__(self, name: str):
        self._dll = _kernel32()
        self._view = self._data = None
        # Fica aberto até o jogo fechar: se o jogo refizer o mapa no meio, ele recebe este mesmo de volta
        self._handle = self._dll.OpenFileMappingW(_FILE_MAP_READ, False, name)
        if self._handle:
            self._view = self._dll.MapViewOfFile(self._handle, _FILE_MAP_READ, 0, 0, 0)
        if not self._view:
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error
        region = _Region()
        self._dll.VirtualQuery(self._view, ctypes.byref(region), ctypes.sizeof(region))
        self._data = (ctypes.c_char * region.size).from_address(self._view)

    def get(self, layout: str, offset: int) -> tuple:
        """Os valores de um formato do `struct`. Dá struct.error se o mapa for menor do que isso."""
        return struct.unpack_from("<" + layout, self._data, offset)

    def raw(self, offset: int, size: int) -> bytes:
        return self._data[offset:offset + size]

    def close(self):
        self._data = None
        if self._view:
            self._dll.UnmapViewOfFile(self._view)
        if self._handle:
            self._dll.CloseHandle(self._handle)
        self._view = self._handle = None
