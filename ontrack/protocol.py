"""Protocolo de texto do firmware OpenFFBoard (porta serial USB / CDC).

Comandos enviados:
    cls.inst.cmd?;          ler
    cls.inst.cmd=val;       gravar
    cls.inst.cmd!;          informação (listas, escalas)
    cls.inst.cmd?adr;       ler com endereço
    cls.inst.cmd=val?adr;   gravar com endereço

Respostas recebidas:
    [cls.inst.cmd?|valor]
    [cls.inst.cmd=val|OK]
"""

from dataclasses import dataclass
import re

GET, SET, INFO = "?", "=", "!"

_FRAME = re.compile(
    r"(\w+)\.(?:(\d+)\.)?(\w+)([?!=]?)(-?\d+)?(?:\?(-?\d+))?\|(.*)",
    re.DOTALL,
)


@dataclass(frozen=True)
class Reply:
    cls: str
    instance: int
    cmd: str
    type: str          # '?', '=' ou '!'
    val: int | None    # valor enviado num '='
    adr: int | None    # endereço num '?adr' ou '=val?adr'
    value: str         # texto da resposta

    @property
    def ok(self) -> bool:
        return self.value not in ("ERR", "NOT_FOUND")

    @property
    def key(self) -> tuple:
        return (self.cls, self.instance, self.cmd)


def build(cls: str, cmd: str, instance: int = 0, type: str = GET,
          val: int | None = None, adr: int | None = None) -> str:
    """Monta um comando terminado em ';'."""
    s = f"{cls}.{instance}.{cmd}"
    if type == SET:
        s += f"={int(val)}"
        if adr is not None:
            s += f"?{int(adr)}"
    elif type == INFO:
        s += "!"
    else:
        s += "?"
        if adr is not None:
            s += str(int(adr))
    return s + ";"


def parse_frame(body: str) -> Reply | None:
    """Interpreta o conteúdo entre '[' e ']'."""
    m = _FRAME.fullmatch(body)
    if not m:
        return None
    cls, inst, cmd, typ, n1, n2, value = m.groups()
    typ = typ or GET
    n1 = int(n1) if n1 is not None else None
    n2 = int(n2) if n2 is not None else None
    if typ == SET:
        val, adr = n1, n2
    else:
        val, adr = None, n1 if n1 is not None else n2
    return Reply(cls, int(inst) if inst else 0, cmd, typ, val, adr, value)


class FrameReader:
    """Junta os bytes recebidos e devolve respostas completas."""

    MAX_BUFFER = 65536

    def __init__(self):
        self._buf = ""

    def reset(self):
        self._buf = ""

    def feed(self, text: str) -> list[Reply]:
        self._buf += text
        if len(self._buf) > self.MAX_BUFFER:
            self._buf = ""
            return []
        out = []
        while True:
            start = self._buf.find("[")
            if start < 0:
                self._buf = ""
                break
            end = self._buf.find("]", start)
            if end < 0:
                self._buf = self._buf[start:]
                break
            reply = parse_frame(self._buf[start + 1:end])
            self._buf = self._buf[end + 1:]
            if reply:
                out.append(reply)
        return out


def parse_int(value: str) -> int:
    return int(value.strip().split(":")[0].split("\n")[0])


def parse_list(value: str, entry_sep: str = ",", data_sep: str = "=") -> list[tuple[str, int]]:
    """'OFF=0,Lowpass=1' -> [('OFF', 0), ('Lowpass', 1)]"""
    items = []
    for entry in value.replace("\n", entry_sep).split(entry_sep):
        if data_sep in entry:
            label, data = entry.rsplit(data_sep, 1)
            try:
                items.append((label.strip(), int(data)))
            except ValueError:
                pass
    return items
