"""O que o aro e o iFlag mostram no Counter-Strike 2: a vida no iFlag, a munição no aro, e por cima o que acontecer na partida."""

import math

from .games.counter_strike import Match
from .light_art import AMBER, BLACK, GREEN, ORANGE, RED, SIDE, WHITE, YELLOW, blink, each, paint

LEDS = 10                # do aro
# Três colunas por algarismo, com o ponto da esquerda no bit mais alto
DIGITS = {"0": (2, 5, 5, 5, 5, 5, 2), "1": (2, 6, 2, 2, 2, 2, 7), "2": (6, 1, 1, 2, 4, 4, 7), "3": (6, 1, 1, 2, 1, 1, 6),
          "4": (5, 5, 5, 7, 1, 1, 1), "5": (7, 4, 4, 6, 1, 1, 6), "6": (3, 4, 4, 6, 5, 5, 2), "7": (7, 1, 1, 2, 2, 2, 2),
          "8": (2, 5, 5, 2, 5, 5, 2), "9": (2, 5, 5, 3, 1, 1, 6)}
HUNDRED = (0x92, 0xAD, 0xAD, 0xAD, 0xAD, 0xAD, 0x92, 0)    # o 1 só com uma coluna, para caber
MIDDLE = 2, 3, 4         # as colunas do primeiro zero: mais escuro, porque encosta no outro
SKULL = (0x7E, 0xFF, 0x99, 0x99, 0xE7, 0x7E, 0x5A, 0x5A)

WEAK, FULL = 20, 100     # a vida que já é vermelha, e a que é verde
LOW = 0.25               # pouca munição: esta parte do pente
KILL_S, PULSE_S = 0.9, 0.5
ALERT_S = 3.0            # a bomba plantada pisca direto por este tempo, e depois uma vez por segundo
RESULT_S, RISE_S = 5.0, 0.3
FLAME_S = 0.08           # cada quadro das chamas


def mix(a: bytes, b: bytes, much: float) -> bytes:
    """De `a` (0) até `b` (1)."""
    return bytes(round(x + (y - x) * much) for x, y in zip(a, b))


def health_color(health: int) -> bytes:
    level = 2 * min(1.0, max(0.0, (health - WEAK) / (FULL - WEAK)))
    return mix(RED, YELLOW, level) if level < 1 else mix(YELLOW, GREEN, level - 1)


def life(health: int) -> bytes:
    color = health_color(health)
    if health >= 100:
        shade = mix(BLACK, color, 0.4)
        return each(lambda x, y: BLACK if not HUNDRED[y] << x & 0x80 else shade if x in MIDDLE else color)
    if health < 10:
        return paint((*(row << 2 for row in DIGITS[str(health)]), 0), color)
    tens, units = (DIGITS[d] for d in str(health))
    return paint((*(a << 5 | b for a, b in zip(tens, units)), 0), color)


def ammo(m: Match, now: float) -> bytes:
    """A munição do pente. Faca, granada e a arma de um tiro só não têm barra."""
    if m.clip < 2 or not m.health:
        return BLACK * LEDS
    lit = min(LEDS, math.ceil(LEDS * m.ammo / m.clip))
    if m.ammo > LOW * m.clip:
        return AMBER * lit + BLACK * (LEDS - lit)
    if not blink(now, 150, 150):
        return BLACK * LEDS
    return RED * (lit or LEDS) + BLACK * (LEDS - lit if lit else 0)


def flames(now: float) -> bytes:
    step = now // FLAME_S
    tops = [4.8 + 1.7 * math.sin(step * 0.8 + x * 1.1) + 1.3 * math.sin(step * 1.5 - x * 1.6) for x in range(SIDE)]

    def color(x, y):
        high = (SIDE - y) / tops[x]
        return BLACK if high > 1 else RED if high > 0.75 else ORANGE if high > 0.4 else YELLOW

    return each(color)


def embers(now: float) -> bytes:
    step = now // FLAME_S
    return b"".join(mix(BLACK, ORANGE, 0.7 + 0.3 * math.sin(step * 1.3 + i * 2.1)) for i in range(LEDS))


def pulse(age: float) -> bytes:
    """Sai do meio do aro para as pontas."""
    front = age / PULSE_S * (LEDS / 2 + 1)
    return b"".join(mix(BLACK, WHITE, max(0.0, 1 - abs(abs(i - (LEDS - 1) / 2) - front) / 2)) for i in range(LEDS))


class MatchArt:
    """Guarda quando cada coisa aconteceu, porque o jogo só diz como a partida está agora."""

    def __init__(self):
        self._before = Match()
        self._kill_at = self._bomb_at = self._over_at = -math.inf

    def draw(self, m: Match, now: float) -> tuple[bytes | None, bytes | None]:
        """A barra do aro e o painel do iFlag. No menu, nenhum dos dois."""
        before, self._before = self._before, m
        if not m.playing:
            return None, None
        if None not in (m.kills, before.kills) and m.kills > before.kills:
            self._kill_at = now
        if m.bomb and not before.bomb:
            self._bomb_at = now
        if m.won is not None and before.won is None:
            self._over_at = now

        bar = ammo(m, now)
        panel = life(m.health) if m.health else BLACK * SIDE * SIDE
        if m.bomb:
            age = now - self._bomb_at
            if blink(age, 150, 150) if age < ALERT_S else blink(age, 150, 850):
                bar, panel = RED * LEDS, RED * SIDE * SIDE
        if m.burning:
            bar, panel = embers(now), flames(now)
        age = now - self._over_at
        if m.won is not None and age < RESULT_S:
            color, risen = GREEN if m.won else RED, min(1.0, age / RISE_S)
            bar = b"".join(color if abs(i - (LEDS - 1) / 2) < risen * LEDS / 2 else BLACK for i in range(LEDS))
            panel = each(lambda x, y: color if SIDE - y <= risen * SIDE else BLACK)
        age = now - self._kill_at
        if age < KILL_S:
            bar = pulse(age) if age < PULSE_S else bar
            panel = paint(SKULL, WHITE)
        if m.flashed:
            much = m.flashed / 255
            bar, panel = mix(bar, WHITE * LEDS, much), mix(panel, WHITE * SIDE * SIDE, much)
        return bar, panel
