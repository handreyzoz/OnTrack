"""Os arquivos das telas da transmissão, numa pasta deste PC. O OBS lê dali, então elas aparecem até com o OnTrack fechado."""

import filecmp
import json
import os
import re
import shutil

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "assets")
SHARED = "aro-ontrack.png", "fontes/Saira-BlackItalic.ttf", "fontes/SairaCondensed-SemiBold.ttf", "fontes/SairaCondensed-Bold.ttf"
STATE = "ajustes.js"

_VIDEO = re.compile(r"(?:[?&]v=|youtu\.be/|/(?:live|video|embed)/)([\w-]{11})(?![\w-])", re.ASCII)
_CODE = re.compile(r"[\w-]{11}", re.ASCII)


def install(folder: str):
    """Copia o que falta ou mudou nesta versão."""
    os.makedirs(folder, exist_ok=True)
    source = os.path.join(ASSETS, "transmissao")
    for path in [*(os.path.join(source, name) for name in os.listdir(source)), *(os.path.join(ASSETS, name) for name in SHARED)]:
        copy = os.path.join(folder, os.path.basename(path))
        if not os.path.exists(copy) or not filecmp.cmp(path, copy, shallow=False):
            shutil.copyfile(path, copy)


def write(folder: str, state: dict):
    """O que as telas mostram. Elas releem o arquivo a cada segundo."""
    with open(os.path.join(folder, STATE), "w", encoding="utf-8") as f:
        f.write(f"ajustes({json.dumps(state, ensure_ascii=False)});\n")


def chat_css(letter: int) -> str:
    with open(os.path.join(ASSETS, "transmissao", "chat.css"), encoding="utf-8") as f:
        return f"{f.read()}:root {{ --letra: {letter}px; --linha: {round(letter * 1.21)}px; }}\n"


def video_id(link: str) -> str:
    """O código da live, de qualquer link dela: do canal, do Studio ou do botão Compartilhar. Vazio se não houver."""
    link = link.strip()
    if _CODE.fullmatch(link):
        return link
    found = _VIDEO.search(link) if "youtu" in link else None
    return found[1] if found else ""
