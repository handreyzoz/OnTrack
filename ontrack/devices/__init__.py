"""Os equipamentos que o OnTrack conhece.

Para acrescentar um: uma linha aqui e, se ele tiver ajustes, um Device próprio (como o
openffboard.py) e a tela dele em ontrack/ui.
"""

from dataclasses import dataclass

from ..board import OFFICIAL_VID_PID


@dataclass(frozen=True)
class Known:
    key: str       # nome interno, usado nas preferências: não mude depois de publicado
    name: str
    kind: str      # o que ele é, em uma palavra
    vid: int       # identificação USB
    pid: int


BASE = Known("base", "Base OpenFFBoard", "Base", *OFFICIAL_VID_PID)
RIM = Known("aro", "Aro OnTrack", "Aro", 0xF055, 0xA520)    # firmware/aro-usb/PROTOCOLO.md

KNOWN = (BASE, RIM)
