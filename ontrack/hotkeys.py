"""Teclas de atalho que funcionam com qualquer programa na frente, inclusive o jogo.

O Windows entrega a tecla só para quem a registrou: enquanto o OnTrack está aberto, ela não chega aos
outros programas. Por isso só algumas podem ser usadas sem Ctrl ou Alt.
"""

import ctypes
import threading
from ctypes import wintypes
from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt, Signal

ALT, CTRL, SHIFT = 1, 2, 4               # MOD_* do Windows
_NOREPEAT = 0x4000                       # segurar a tecla conta uma vez só
_WM_HOTKEY, _WM_QUIT, _WM_USER = 0x0312, 0x0012, 0x0400

_NAMES = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x13: "Pause", 0x20: "Espaço", 0x21: "Page Up", 0x22: "Page Down",
          0x23: "End", 0x24: "Home", 0x25: "←", 0x26: "↑", 0x27: "→", 0x28: "↓", 0x2D: "Insert", 0x2E: "Delete",
          0x6A: "Num *", 0x6B: "Num +", 0x6D: "Num -", 0x6E: "Num ,", 0x6F: "Num /", 0x91: "Scroll Lock",
          **{0x60 + n: f"Num {n}" for n in range(10)}, **{0x70 + n: f"F{n + 1}" for n in range(24)}}
_ALONE = {0x13, 0x91, *range(0x60, 0x70), *range(0x70, 0x88)}      # Pause, Scroll Lock, teclado numérico e F1 a F24


def _user32():
    dll = ctypes.WinDLL("user32", use_last_error=True)
    dll.RegisterHotKey.argtypes = wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT
    dll.UnregisterHotKey.argtypes = wintypes.HWND, ctypes.c_int
    dll.GetMessageW.argtypes = ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
    dll.PeekMessageW.argtypes = *dll.GetMessageW.argtypes, wintypes.UINT
    dll.PostThreadMessageW.argtypes = wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    dll.MapVirtualKeyW.argtypes = wintypes.UINT, wintypes.UINT
    return dll


def _char(code: int) -> str:
    """O que a tecla escreve no teclado deste PC, ou vazio."""
    return chr(_user32().MapVirtualKeyW(code, 2) & 0x7FFF).strip("\0").upper()


def scan_name(scan: int) -> str:
    """O mesmo, pela posição da tecla no teclado."""
    return _char(_user32().MapVirtualKeyW(scan, 1))


@dataclass(frozen=True)
class Key:
    code: int                            # código virtual do Windows
    mods: int = 0

    @staticmethod
    def from_event(code: int, modifiers: Qt.KeyboardModifier) -> "Key":
        M = Qt.KeyboardModifier
        return Key(code, sum(bit for m, bit in ((M.AltModifier, ALT), (M.ControlModifier, CTRL), (M.ShiftModifier, SHIFT))
                             if modifiers & m))

    @property
    def allowed(self) -> bool:
        """Sozinha, uma letra pararia de funcionar no computador inteiro."""
        return self.code in _ALONE or bool(self.mods & (CTRL | ALT))

    @property
    def name(self) -> str:
        key = _NAMES.get(self.code) or _char(self.code) or f"tecla {self.code}"
        return "+".join([text for bit, text in ((CTRL, "Ctrl"), (ALT, "Alt"), (SHIFT, "Shift")) if self.mods & bit] + [key])


class Hotkeys(QObject):
    """Registra as teclas numa thread própria: o Windows avisa a thread que registrou."""

    pressed = Signal(object)             # Key

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.keys: tuple[Key, ...] = ()
        self.refused: set[Key] = set()   # outro programa já usa
        self._thread: threading.Thread | None = None
        self._thread_id = 0

    def set_keys(self, keys: set[Key]):
        keys = tuple(sorted(keys, key=lambda k: (k.code, k.mods)))
        if keys == self.keys:
            return
        self.close()
        self.keys = keys
        if keys:
            ready = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(keys, ready), daemon=True, name="teclas")
            self._thread.start()
            ready.wait(2)

    def close(self):
        if self._thread:
            _user32().PostThreadMessageW(self._thread_id, _WM_QUIT, 0, 0)
            self._thread.join(2)
            self._thread = None
        self.keys = ()
        self.refused = set()

    def _run(self, keys: tuple[Key, ...], ready: threading.Event):
        user32, msg = _user32(), wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, _WM_USER, _WM_USER, 0)      # cria a fila de mensagens da thread
        self._thread_id = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        taken = [i for i, k in enumerate(keys) if user32.RegisterHotKey(None, i, k.mods | _NOREPEAT, k.code)]
        self.refused = {k for i, k in enumerate(keys) if i not in taken}
        ready.set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == _WM_HOTKEY:
                try:
                    self.pressed.emit(keys[msg.wParam])
                except RuntimeError:     # o app já está fechando
                    break
        for i in taken:
            user32.UnregisterHotKey(None, i)
