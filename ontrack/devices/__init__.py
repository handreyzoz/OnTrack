"""Os equipamentos que o OnTrack conhece.

Para acrescentar um aro que seja um controle de jogo comum, basta uma linha em GAMEPADS. Um feito com
o firmware deste repositório precisa de uma linha em OWN, de um OnTrackDevice com os ajustes dele (como
o rim.py, o iflag.py e o box.py) e da tela em ontrack/ui.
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


@dataclass(frozen=True)
class OwnKnown(Known):
    """Equipamento com o firmware deste repositório: tem o canal do OnTrack e atualiza pelo USB."""
    noun: str = ""         # como as frases chamam ele, sempre no masculino: "o aro", "o iFlag"
    update_pid: int = 0    # no modo de atualização, ele aparece no USB como outro aparelho
    magic: bytes = b""     # a marca do firmware dele, no src/image.h: um não aceita o do outro
    writing: str = "Os LEDs dele enchem de verde."     # o que se vê nele durante a gravação

    @property
    def title(self) -> str:
        """O `noun` no começo de uma frase."""
        return self.noun.capitalize() if self.noun.islower() else self.noun

    @property
    def updating(self) -> Known:
        """Ele no modo de atualização. Não é um equipamento a mais."""
        return Known(f"{self.key}-atualizacao", self.name, self.kind, self.vid, self.update_pid)


BASE = Known("base", "Base OpenFFBoard", "Base", *OFFICIAL_VID_PID)

# O PROTOCOLO.md de cada um está em firmware/aro-usb, firmware/iflag e firmware/button-box
RIM = OwnKnown("aro", "Aro OnTrack", "Aro", 0xF055, 0xA520, noun="aro", update_pid=0xA521, magic=b"OTA1")
IFLAG = OwnKnown("iflag", "iFlag OnTrack", "Bandeiras", 0xF055, 0xA530, noun="iFlag", update_pid=0xA531, magic=b"OTF1")
BOX = OwnKnown("box", "Button box OnTrack", "Botões", 0xF055, 0xA540, noun="box", update_pid=0xA541, magic=b"OTX1",
               writing="Os LEDs da placa piscam depressa.")
OWN = (RIM, IFLAG, BOX)

# 0x0483 é da ST, a fabricante do chip, e aparece em muita placa caseira: por isso o nome também conta
F499 = Known("f499", "Pokornyi F499", "Aro", 0x0483, 0xCB14, "PE F499")
HYPR = Known("hypr", "Pokornyi HYP-R", "Aro", 0x0483, 0xCB10, "PE HYP-R")
GAMEPADS = (F499, HYPR)                  # controles de jogo comuns: só reconhece e mostra os botões

KNOWN = (BASE, RIM, *GAMEPADS, IFLAG, BOX)    # na ordem em que aparecem no app
WATCHED = (*KNOWN, *(k.updating for k in OWN))
