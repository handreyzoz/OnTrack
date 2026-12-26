"""Os equipamentos que o OnTrack conhece.

Para acrescentar um aro que seja um controle de jogo comum, basta uma linha em GAMEPADS. Um que
tenha ajustes precisa também de um Device próprio (como o rim.py) e da tela dele em ontrack/ui.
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
    usb_name: str = ""    # para quem usa um VID de todo mundo: o nome que ele diz no USB tem que ser este


BASE = Known("base", "Base OpenFFBoard", "Base", *OFFICIAL_VID_PID)
RIM = Known("aro", "Aro OnTrack", "Aro", 0xF055, 0xA520)    # firmware/aro-usb/PROTOCOLO.md

# 0x0483 é da ST, a fabricante do chip, e aparece em muita placa caseira: por isso o nome também conta
F499 = Known("f499", "Pokornyi F499", "Aro", 0x0483, 0xCB14, "PE F499")
HYPR = Known("hypr", "Pokornyi HYP-R", "Aro", 0x0483, 0xCB10, "PE HYP-R")
GAMEPADS = (F499, HYPR)                  # controles de jogo comuns: só reconhece e mostra os botões

KNOWN = (BASE, RIM, *GAMEPADS)

# O aro OnTrack no modo de atualização aparece no USB como outro aparelho. Não é um equipamento a mais
RIM_UPDATE = Known("aro-atualizacao", "Aro OnTrack", "Aro", 0xF055, 0xA521)
WATCHED = (*KNOWN, RIM_UPDATE)
