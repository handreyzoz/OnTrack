"""As teclas da tela da button box: três páginas de seis. Elas moram na placa e funcionam sem o app, que só as edita.

O que está aqui tem que combinar com o firmware (firmware/button-box/src/keys.h e PROTOCOLO.md).
"""

import json
from dataclasses import dataclass

from . import hotkeys
from .broadcast.scenes import SCREENS

PAGES = ("Carro", "Boxes", "Atalhos")
KEYS_IN_PAGE = 6
COUNT = len(PAGES) * KEYS_IN_PAGE
NOTHING, GAME, KEYBOARD, MEDIA, TUNE, SCENE = range(6)  # o que uma tecla faz
GAME_BUTTONS = 32
NAME_MAX, NAME_BYTES = 12, 24

CTRL, SHIFT, ALT, WIN = 1, 2, 4, 8                       # como o teclado USB manda
MEDIA_NAMES = {0xCD: "Tocar ou pausar a música", 0xB5: "Próxima música", 0xB6: "Música anterior", 0xB7: "Parar a música",
               0xEA: "Diminuir o volume", 0xE9: "Aumentar o volume", 0xE2: "Tirar o som"}


@dataclass(frozen=True)
class ScreenKey:
    icon: str = ""                       # do ontrack/ui/box_icons.py; vazio mostra só o nome, maior
    kind: int = NOTHING
    value: int = 0                       # botão do jogo, tecla (Ctrl e os outros vezes 256), tecla de mídia, ou a posição do ajuste ou da tela
    name: str = ""


DEFAULTS = (
    ScreenKey("key", GAME, 19, "Ignição"), ScreenKey("power", GAME, 20, "Partida"), ScreenKey("limit", GAME, 21, "Limitador"),
    ScreenKey("low", GAME, 22, "Farol"), ScreenKey("high", GAME, 23, "Lampejo"), ScreenKey("wiper", GAME, 24, "Limpador"),
    ScreenKey("left", GAME, 25, "Anterior"), ScreenKey("up", GAME, 26, "Subir"), ScreenKey("right", GAME, 27, "Próxima"),
    ScreenKey("minus", GAME, 28, "Menos"), ScreenKey("down", GAME, 29, "Descer"), ScreenKey("plus", GAME, 30, "Mais"),
    ScreenKey("rec", KEYBOARD, 0x0142, "Gravar"), ScreenKey("photo", KEYBOARD, 0x0045, "Foto"),
    ScreenKey("micoff", KEYBOARD, 0x0110, "Microfone"), ScreenKey("play", MEDIA, 0xCD, "Música"),
    ScreenKey("voldown", MEDIA, 0xEA, "Volume"), ScreenKey("volup", MEDIA, 0xE9, "Volume"),
)

# As teclas das telas da transmissão, na ordem do SCREENS
SCENE_KEYS = tuple(ScreenKey(icon, SCENE, i, s.name) for i, (icon, s) in enumerate(zip(("timer", "wheel", "pause", "chat", "flag"), SCREENS)))


def clean_name(text: str) -> str:
    """O nome que cabe numa tecla e na memória da placa."""
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())[:NAME_MAX].rstrip()
    while len(json.dumps(text, ensure_ascii=False).encode()) - 2 > NAME_BYTES:
        text = text[:-1].rstrip()
    return text


def line(index: int, key: ScreenKey) -> str:
    """A mensagem que muda uma tecla."""
    return json.dumps({"key": [*divmod(index, KEYS_IN_PAGE), key.icon, key.kind, key.value, key.name]}, ensure_ascii=False,
                      separators=(",", ":"))


def read(values) -> tuple[int, ScreenKey] | None:
    """A posição e a tecla que vieram da placa, ou None se não der para entender."""
    if not isinstance(values, list) or [type(v) for v in values] != [int, int, str, int, int, str]:
        return None
    page, place, icon, kind, value, name = values
    if page not in range(len(PAGES)) or place not in range(KEYS_IN_PAGE) or kind not in range(6):
        return None
    return page * KEYS_IN_PAGE + place, ScreenKey(icon, kind, value, name)


# ---------- teclas do teclado ----------

# O USB numera as teclas pela posição (HID), e o Windows também, com outros números. 0x100: as que vieram depois, como as setas.
_LETTERS = "1E 30 2E 20 12 21 22 23 17 24 25 26 32 31 18 19 10 13 1F 14 16 2F 11 2D 15 2C"
_BLOCKS = {
    0x04: _LETTERS, 0x1E: "02 03 04 05 06 07 08 09 0A 0B", 0x28: "1C 01 0E 0F 39 0C 0D 1A 1B 2B", 0x33: "27 28 29 33 34 35 3A",
    0x3A: "3B 3C 3D 3E 3F 40 41 42 43 44 57 58 137 46 45 152 147 149 153 14F 151 14D 14B 150 148 145",
    0x54: "135 37 4A 4E 11C 4F 50 51 4B 4C 4D 47 48 49 52 53 56 15D", 0x68: "64 65 66 67 68 69 6A 6B 6C 6D 6E 76", 0x85: "7E", 0x87: "73",
}
_SCANS = {first + i: int(scan, 16) for first, scans in _BLOCKS.items() for i, scan in enumerate(scans.split())}
_USAGES = {scan: usage for usage, scan in _SCANS.items()}
_NAMES = {0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Espaço", 0x39: "Caps Lock", 0x46: "Print Screen",
          0x47: "Scroll Lock", 0x48: "Pause", 0x49: "Insert", 0x4A: "Home", 0x4B: "Page Up", 0x4C: "Delete", 0x4D: "End", 0x4E: "Page Down",
          0x4F: "→", 0x50: "←", 0x51: "↓", 0x52: "↑", 0x53: "Num Lock", 0x54: "Num /", 0x55: "Num *", 0x56: "Num -", 0x57: "Num +",
          0x58: "Num Enter", 0x62: "Num 0", 0x63: "Num ,", 0x65: "Menu", 0x85: "Num .", **{0x59 + i: f"Num {i + 1}" for i in range(9)},
          **{0x3A + i: f"F{i + 1}" for i in range(12)}, **{0x68 + i: f"F{i + 13}" for i in range(12)}}


def keyboard_value(scan: int, mods: int) -> int | None:
    """O valor de uma tecla que o Windows viu (nativeScanCode do Qt), ou None se o teclado USB não tiver uma igual."""
    usage = _USAGES.get(scan)
    return usage and mods << 8 | usage


def keyboard_name(value: int) -> str:
    """Ctrl+F9. As letras e os sinais são os do teclado deste PC."""
    usage = value & 0xFF
    name = _NAMES.get(usage) or hotkeys.scan_name(_SCANS.get(usage, 0)) or f"tecla {usage}"
    return "+".join([text for bit, text in ((CTRL, "Ctrl"), (ALT, "Alt"), (SHIFT, "Shift"), (WIN, "Win")) if value >> 8 & bit] + [name])
