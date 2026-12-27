"""Quem está do seu lado, pela posição dos carros na pista."""

from collections.abc import Iterable

# Em metros, entre o centro de um carro e o do outro
ALONG, KEEP = 4.6, 5.6       # na direção em que você anda: até onde ele está do seu lado, e até onde continua, para não piscar
NEAR, FAR = 1.5, 8.0         # para o lado: menos do que isso é um atrás do outro; mais, é outro pedaço da pista
HEIGHT = 3.0                 # num viaduto, ele está em cima ou embaixo
MIN_SPEED = 10.0             # km/h: parado na garagem ou no grid, não interessa

Point = tuple[float, float, float]


class Spotter:
    def __init__(self):
        self.left = self.right = False

    def look(self, speed: float, me: Point, forward: tuple[float, float], others: Iterable[Point]) -> tuple[bool, bool]:
        """Se há um carro à esquerda e se há um à direita. `forward` é para onde o carro aponta, no chão (x, z).

        Nos jogos que chegam aqui o y é a altura e, para quem anda no sentido em que o z diminui, o x cresce para a esquerda.
        """
        left = right = False
        if speed >= MIN_SPEED:
            fx, fz = forward
            size = (fx * fx + fz * fz) ** 0.5 or 1.0
            for x, y, z in others:
                x, y, z = x - me[0], y - me[1], z - me[2]
                side = (fx * z - fz * x) / size                  # para a esquerda é positivo
                was = self.left if side > 0 else self.right
                if NEAR < abs(side) < FAR and abs(y) < HEIGHT and abs(fx * x + fz * z) / size < (KEEP if was else ALONG):
                    left, right = left or side > 0, right or side < 0
        self.left, self.right = left, right
        return left, right
