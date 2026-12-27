"""O que o aro e o iFlag mostram durante o jogo. Cada quadro são o vermelho, o verde e o azul de cada LED, em bytes.

É o mesmo que os perfis do SimHub deste repositório mostravam: a barra de giro no aro, e a marcha e as bandeiras no iFlag.
"""

from .games import readers

BLACK, WHITE = b"\0\0\0", b"\xff\xff\xff"
GREEN, AMBER, RED, BLUE = b"\0\xff\0", b"\xff\xa0\0", b"\xff\0\0", b"\0\0\xff"
YELLOW, ORANGE = b"\xff\xb4\0", b"\xff\x50\0"

BAR = (GREEN,) * 4 + (AMBER,) * 3 + (RED,) * 3
FULL_AT = 97             # onde o último LED do aro acende, em % do ponto de troca
SIDE = 8                 # o iFlag tem 8 x 8 pontos, linha por linha a partir do canto de cima à esquerda

# Uma linha por byte, com o ponto da esquerda no bit mais alto. A coluna da esquerda fica livre para o 1 de 10 em diante.
GLYPHS = {
    "R": (0x7C, 0x7E, 0x66, 0x7E, 0x7C, 0x6C, 0x66, 0x66),
    "N": (0x66, 0x66, 0x76, 0x7E, 0x7E, 0x6E, 0x66, 0x66),
    "0": (0x3C, 0x7E, 0x66, 0x66, 0x66, 0x66, 0x7E, 0x3C),
    "1": (0x18, 0x38, 0x78, 0x18, 0x18, 0x18, 0x7E, 0x7E),
    "2": (0x3C, 0x7E, 0x66, 0x0C, 0x18, 0x30, 0x7E, 0x7E),
    "3": (0x3C, 0x7E, 0x06, 0x1C, 0x1E, 0x06, 0x7E, 0x3C),
    "4": (0x0C, 0x1C, 0x3C, 0x6C, 0x7E, 0x7E, 0x0C, 0x0C),
    "5": (0x7E, 0x7E, 0x60, 0x7C, 0x7E, 0x06, 0x7E, 0x3C),
    "6": (0x3C, 0x7E, 0x60, 0x7C, 0x7E, 0x66, 0x7E, 0x3C),
    "7": (0x7E, 0x7E, 0x06, 0x0C, 0x0C, 0x18, 0x18, 0x18),
    "8": (0x3C, 0x66, 0x66, 0x3C, 0x7E, 0x66, 0x66, 0x3C),
    "9": (0x3C, 0x7E, 0x66, 0x7E, 0x3E, 0x06, 0x7E, 0x3C),
}
DISC = (0x00, 0x18, 0x3C, 0x7E, 0x7E, 0x3C, 0x18, 0x00), (0x00, 0x00, 0x18, 0x3C, 0x3C, 0x18, 0x00, 0x00)
FRAME = (0xFF, 0x81, 0x81, 0x81, 0x81, 0x81, 0x81, 0xFF)

BESIDE = ORANGE          # o carro do lado: a coluna daquela borda inteira
BRIEF_S = 5.0            # estas podem ficar a volta inteira no jogo: depois disso, a marcha volta
BRIEF = {readers.GREEN, readers.WHITE}


def level(t: readers.Telemetry, shift: int) -> float:
    """O giro em % do ponto de troca, que é `shift`% do giro máximo."""
    return 10000 * t.rpm / (t.max_rpm * shift) if t.max_rpm > 0 else 0.0


def _blink(now: float, on_ms: int, off_ms: int) -> bool:
    return now * 1000 % (on_ms + off_ms) < on_ms


def bar(t: readers.Telemetry, first: int, shift: int, now: float) -> bytes:
    """A barra de giro do aro, que pisca em azul na hora de trocar. `first`: onde o primeiro LED acende, em % do ponto de troca."""
    at = level(t, shift)
    if at >= 100:
        return (BLUE if _blink(now, 60, 60) else BLACK) * len(BAR)
    step = (FULL_AT - first) / (len(BAR) - 1)
    return b"".join(color if at >= first + step * i else BLACK for i, color in enumerate(BAR))


def _paint(rows, color: bytes, back: bytes = BLACK) -> bytes:
    return b"".join(color if row << x & 0x80 else back for row in rows for x in range(SIDE))


def _each(color_at) -> bytes:
    return b"".join(color_at(x, y) for y in range(SIDE) for x in range(SIDE))


def _gear(gear: int) -> tuple[int, ...]:
    if gear < 10:
        return GLYPHS["R" if gear < 0 else "N" if gear == 0 else str(gear)]
    return tuple(row >> 1 | 0x80 for row in GLYPHS[str(gear % 10)])      # caminhão: um traço na frente vale 10


def _flag(flag: str, age: float) -> bytes | None:
    """`age`: há quantos segundos ela apareceu."""
    if flag in BRIEF and age > BRIEF_S:
        return None
    if flag == readers.YELLOW:           # uma metade e depois a outra
        left = _blink(age, 150, 150)
        return _each(lambda x, y: YELLOW if (x < SIDE // 2) == left else BLACK)
    if flag == readers.RED:
        return (RED if _blink(age, 300, 300) else BLACK) * SIDE * SIDE
    if flag == readers.BLUE:             # com a faixa amarela em diagonal
        on = _blink(age, 800, 200)
        return _each(lambda x, y: BLACK if not on else YELLOW if abs(x + y - SIDE + 1) < 2 else BLUE)
    if flag == readers.GREEN:
        return GREEN * SIDE * SIDE
    if flag == readers.WHITE:
        return WHITE * SIDE * SIDE
    if flag == readers.CHECKERED:
        turn = _blink(age, 300, 300)
        return _each(lambda x, y: WHITE if (x // 2 + y // 2) % 2 == turn else BLACK)
    if flag == readers.BLACK:            # preto não acende: só o contorno
        return _paint(FRAME, WHITE) if _blink(age, 300, 300) else BLACK * SIDE * SIDE
    if flag == readers.WARNING:          # metade preta e metade branca, em diagonal
        on = _blink(age, 600, 200)
        return _each(lambda x, y: WHITE if on and x > y else BLACK)
    if flag == readers.REPAIR:
        return _paint(DISC[0 if _blink(age, 500, 500) else 1], ORANGE)
    if flag == readers.SLIPPERY:         # listras andando
        step = int(age * 6)
        return _each(lambda x, y: YELLOW if (x + step) // 2 % 2 else RED)
    return None


def _beside(picture: bytes, left: bool, right: bool, over_flag: bool) -> bytes:
    """Acende a borda do lado em que há um carro. Por cima de uma bandeira, um espaço apagado separa as duas."""
    colors = {}
    for on, edge, gap in ((left, 0, 1), (right, SIDE - 1, SIDE - 2)):
        if on:
            colors[edge] = BESIDE
            if over_flag:
                colors[gap] = BLACK
    return b"".join(colors.get(i % SIDE, picture[3 * i:3 * i + 3]) for i in range(SIDE * SIDE)) if colors else picture


def panel(t: readers.Telemetry, gear: int, flag_age: float, shift: int, now: float, spotter: bool = True) -> bytes:
    """O painel do iFlag: a bandeira, se houver uma, ou a marcha, que pisca em vermelho na hora de trocar. Nas bordas, os
    carros que estão do lado."""
    flag = _flag(t.flag, flag_age)
    change = level(t, shift) >= 100
    picture = flag or _paint(_gear(gear), BLUE if not change else RED if _blink(now, 100, 100) else BLACK)
    return _beside(picture, t.left, t.right, bool(flag)) if spotter else picture
