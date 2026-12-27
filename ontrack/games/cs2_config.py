"""O arquivo que faz o Counter-Strike 2 contar ao OnTrack o que acontece na partida. Ele fica na pasta do jogo, e o jogo só o
lê quando abre."""

import os
import re
import winreg

from .counter_strike import ADDRESS

NAME = "gamestate_integration_ontrack.cfg"
FOLDER = os.path.join("common", "Counter-Strike Global Offensive", "game", "csgo", "cfg")
TEXT = f""""OnTrack"
{{
    "uri"          "http://{ADDRESS[0]}:{ADDRESS[1]}"
    "timeout"      "2.0"
    "buffer"       "0.05"
    "throttle"     "0.05"
    "heartbeat"    "5.0"
    "data"
    {{
        "provider"          "1"
        "map"               "1"
        "round"             "1"
        "player_id"         "1"
        "player_state"      "1"
        "player_weapons"    "1"
    }}
}}
"""


def _steam() -> str | None:
    try:
        return winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"), "SteamPath")[0]
    except OSError:
        return None


def folder(steam: str | None = None) -> str | None:
    """A pasta de configurações do CS2, em qualquer biblioteca da Steam deste PC."""
    steam = steam or _steam()
    if not steam:
        return None
    libraries = [steam]
    try:
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace") as f:
            libraries += [path.replace("\\\\", "\\") for path in re.findall(r'"path"\s+"(.*?)"', f.read())]
    except OSError:
        pass
    for library in libraries:
        apps = os.path.join(library, "steamapps")
        # Um jogo que mudou de disco pode ter deixado a pasta para trás: vale a que a Steam conhece
        if os.path.isfile(os.path.join(apps, "appmanifest_730.acf")) and os.path.isdir(os.path.join(apps, FOLDER)):
            return os.path.normpath(os.path.join(apps, FOLDER))
    return None


def is_on(cfg: str) -> bool:
    """O arquivo está lá, e é o desta versão."""
    try:
        with open(os.path.join(cfg, NAME), encoding="utf-8", errors="replace") as f:
            return f.read() == TEXT
    except OSError:
        return False


def turn_on(cfg: str):
    with open(os.path.join(cfg, NAME), "w", encoding="utf-8") as f:
        f.write(TEXT)


def turn_off(cfg: str):
    try:
        os.remove(os.path.join(cfg, NAME))
    except FileNotFoundError:
        pass
