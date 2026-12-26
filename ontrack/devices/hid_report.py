"""Lê o descritor HID de um controle de jogo: onde estão os botões, os eixos e o direcional em cada
relatório. Com isso, um aro novo funciona sem ninguém escrever o formato dele."""

from dataclasses import dataclass, field

DESKTOP, BUTTONS = 0x01, 0x09            # páginas de uso
HAT = 0x39
AXES = {0x30: "X", 0x31: "Y", 0x32: "Z", 0x33: "Rx", 0x34: "Ry", 0x35: "Rz", 0x36: "Slider", 0x37: "Dial", 0x38: "Roda"}

GLOBALS = {0: "page", 1: "low", 2: "high", 7: "size", 8: "id", 9: "count"}     # etiqueta do item -> nome


@dataclass(frozen=True)
class Field:
    report_id: int
    bit: int                             # posição no relatório, depois do ID
    size: int
    low: int
    high: int

    def read(self, data: bytes) -> int:
        value = int.from_bytes(data, "little") >> self.bit & (1 << self.size) - 1
        if self.low < 0 and value >> self.size - 1:
            value -= 1 << self.size
        return value


@dataclass
class Layout:
    has_ids: bool = False                          # o primeiro byte do relatório é o ID
    buttons: dict[int, Field] = field(default_factory=dict)      # número do botão -> onde está
    axes: list[tuple[str, Field]] = field(default_factory=list)
    hat: Field | None = None

    @property
    def button_count(self) -> int:
        return max(self.buttons, default=0)


@dataclass
class State:
    """O que está apertado. Relatórios com IDs diferentes trazem partes diferentes, por isso ele é acumulado."""
    buttons: int = 0                               # bit 0 = botão 1
    axes: tuple[float, ...] = ()                   # 0 a 1, na ordem do Layout
    hat: int | None = None                         # 0 = para cima, no sentido horário até 7; None = solto


def parse(descriptor: bytes) -> Layout:
    layout = Layout()
    glob = {"page": 0, "low": 0, "high": 0, "size": 0, "count": 0, "id": 0}
    stack: list[dict] = []
    usages: list[tuple[int, int]] = []             # (página, uso)
    first: tuple[int, int] | None = None           # começo de uma faixa de usos
    bits: dict[int, int] = {}                      # quanto de cada relatório já foi descrito
    i = 0
    while i < len(descriptor):
        prefix = descriptor[i]
        if prefix == 0xFE:                         # item longo: ninguém usa, só pula
            i += 3 + (descriptor[i + 1] if i + 1 < len(descriptor) else 0)
            continue
        size = (0, 1, 2, 4)[prefix & 3]
        raw = descriptor[i + 1:i + 1 + size]
        i += 1 + size
        value, signed = int.from_bytes(raw, "little"), int.from_bytes(raw, "little", signed=True)
        kind, tag = prefix >> 2 & 3, prefix >> 4
        if kind == 1:                              # global
            if tag in GLOBALS:
                # O máximo só tem sinal quando o mínimo é negativo: 0xFF sozinho quer dizer 255
                glob[GLOBALS[tag]] = signed if tag == 1 or tag == 2 and glob["low"] < 0 else value
                layout.has_ids |= tag == 8
            elif tag == 10:
                stack.append(dict(glob))
            elif tag == 11 and stack:
                glob = stack.pop()
        elif kind == 2:                            # local
            usage = (value >> 16, value & 0xFFFF) if size == 4 else (glob["page"], value)
            if tag == 0:
                usages.append(usage)
            elif tag == 1:
                first = usage
            elif tag == 2 and first:
                usages += [(usage[0], u) for u in range(first[1], min(usage[1], first[1] + 1023) + 1)]
                first = None
        elif kind == 0:                            # principal
            if tag == 8:                           # entrada
                start = bits.get(glob["id"], 0)
                if value & 0b11 == 0b10 and usages:      # dado, um campo por uso (não é lista nem enchimento)
                    for n in range(glob["count"]):
                        page, usage = usages[min(n, len(usages) - 1)]
                        f = Field(glob["id"], start + n * glob["size"], glob["size"], glob["low"], glob["high"])
                        if page == BUTTONS and usage:
                            layout.buttons.setdefault(usage, f)
                        elif page == DESKTOP and usage == HAT:
                            layout.hat = layout.hat or f
                        elif page == DESKTOP and usage in AXES:
                            layout.axes.append((AXES[usage], f))
                bits[glob["id"]] = start + glob["size"] * glob["count"]
            usages, first = [], None
    return layout


def update(layout: Layout, state: State, report: bytes) -> State:
    """O estado depois deste relatório."""
    report_id, data = (report[0], report[1:]) if layout.has_ids and report else (0, report)
    here = lambda f: f.report_id == report_id and len(data) * 8 >= f.bit + f.size
    buttons = state.buttons
    for number, f in layout.buttons.items():
        if here(f):
            mask = 1 << number - 1
            buttons = buttons | mask if f.read(data) else buttons & ~mask
    axes = list(state.axes or [0.0] * len(layout.axes))
    for n, (_, f) in enumerate(layout.axes):
        if here(f) and f.high > f.low:
            axes[n] = min(1.0, max(0.0, (f.read(data) - f.low) / (f.high - f.low)))
    hat = state.hat
    if layout.hat and here(layout.hat):
        f = layout.hat
        value, steps = f.read(data), f.high - f.low + 1
        hat = (value - f.low) * 8 // steps if f.low <= value <= f.high else None      # fora da faixa = solto
    return State(buttons, tuple(axes), hat)
