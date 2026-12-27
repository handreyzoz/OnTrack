import math
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ontrack import light_art
from ontrack.games import readers
from ontrack.games.readers import Telemetry
from ontrack.games.spotter import Spotter
from tests.test_games import IRacingMemory, LMU_CAR, ac, ams2, ets2, evo, iracing, lmu, read

LEFT, RIGHT, BOTH, NOBODY = (True, False), (False, True), (True, True), (False, False)
ANGLES = [math.radians(a) for a in range(-180, 181, 30)]


def beside(key, maps):
    t = read(key, maps)
    return t.left, t.right


class GeometryTest(unittest.TestCase):
    def look(self, *others, spotter=None, speed=100.0):
        return (spotter or Spotter()).look(speed, (100.0, 5.0, 200.0), (0.0, -1.0),
                                           [(100.0 + left, 5.0 + up, 200.0 + back) for left, back, up in others])

    def test_sides(self):
        self.assertEqual(self.look(), NOBODY)
        self.assertEqual(self.look((2.5, 0, 0)), LEFT)
        self.assertEqual(self.look((-2.5, 3.0, 0)), RIGHT)
        self.assertEqual(self.look((3, 0, 0), (-3, -2, 0)), BOTH)
        for far in ((0.5, 4.0, 0), (0, -6, 0), (12, 0, 0), (3, 7, 0), (3, -7, 0), (3, 0, 6)):   # atrás, longe, ou num viaduto
            self.assertEqual(self.look(far), NOBODY, far)
        self.assertEqual(self.look((2.5, 0, 0), speed=5.0), NOBODY)            # parado na garagem

    def test_does_not_flicker_at_the_edge(self):
        spotter = Spotter()
        self.assertEqual(self.look((3, 5.0, 0), spotter=spotter), NOBODY)
        self.assertEqual(self.look((3, 4.5, 0), spotter=spotter), LEFT)
        self.assertEqual(self.look((3, 5.0, 0), spotter=spotter), LEFT)        # só sai com um pouco de folga
        self.assertEqual(self.look((-3, 5.0, 0), spotter=spotter), NOBODY)     # e a folga é de cada lado
        self.assertEqual(self.look((3, 5.0, 0), spotter=spotter), NOBODY)


class GamesTest(unittest.TestCase):
    def test_who_does_not_say_where_the_others_are(self):
        self.assertEqual([beside("ac", ac()), beside("ets2", ets2())], [NOBODY] * 2)

    def around(self, place):
        """Um carro de cada lado, com o meu apontando para todos os lados. `place(ângulo, à esquerda, atrás)` lê o jogo."""
        for angle in ANGLES:
            for left, back, expected in ((3, 1, LEFT), (-3, -1, RIGHT), (3, 9, NOBODY), (0, 4, NOBODY)):
                with self.subTest(angle=round(math.degrees(angle)), left=left, back=back):
                    self.assertEqual(place(angle, left, back), expected)

    def test_le_mans(self):
        maps = lmu()
        m = maps["LMU_Data"]
        car = lambda i: 128468 + 1888 * i
        score = lambda i: 1632 + 560 + 584 * i
        for i in range(30):                                # os números e a ordem das duas listas não combinam
            m.put(car(i), "i", 100 + i)
            m.put(car(i) + 160, "3d", 5000.0 + 50 * i, 0.0, 0.0)
            m.put(score(i), "i", 100 + (i - 2) % 30)       # o jogador é o carro 3, na linha 5
        self.assertEqual(LMU_CAR, car(3))

        def place(angle, left, back):
            c, s = math.cos(angle), math.sin(angle)
            rows = (c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)      # do carro para o mundo: x é a esquerda dele, z é atrás
            m.put(car(3) + 232, "9d", *(v for row in rows for v in row))
            world = [sum(a * b for a, b in zip(row, (left, 0.0, back))) for row in rows]
            m.put(car(3) + 160, "3d", -300.0, 12.0, 700.0)
            m.put(car(8) + 160, "3d", -300.0 + world[0], 12.0 + world[1], 700.0 + world[2])
            return beside("lmu", maps)

        self.around(place)
        self.assertEqual(place(0.5, 3, 0), LEFT)
        m.put(score(10) + 198, "?", True)                  # o carro 8 entrou nos boxes
        self.assertEqual(beside("lmu", maps), NOBODY)
        m.put(score(10) + 198, "?", False)
        m.put(score(5) + 198, "?", True)                   # e agora eu
        self.assertEqual(beside("lmu", maps), NOBODY)

    def test_evo(self):
        maps = evo()
        physics, graphics = maps["Local\\acevo_pmf_physics"], maps["Local\\acevo_pmf_graphics"]
        me, other = 7, 2
        graphics.put(24, "2Q", 0xABCDEF0123456789, 7)
        graphics.put(3940 + 16 * me, "2Q", 0xABCDEF0123456789, 7)
        graphics.put(3940 + 16 * other, "2Q", 55, 0)
        graphics.put(3124 + 12 * me, "3f", 900.0, 30.0, -400.0)
        graphics.put(3124 + 12 * 20, "3f", 897.0, 30.0, -400.0)        # um lugar sem dono, com sobra de outro carro

        def place(heading, left, back):
            c, s = math.cos(heading), math.sin(heading)
            physics.put(208, "f", heading)
            graphics.put(3124 + 12 * other, "3f", 900.0 + c * left - s * back, 30.0, -400.0 + s * left + c * back)
            return beside("ace", maps)

        self.around(place)
        self.assertEqual(place(1.0, 3, 0), LEFT)
        graphics.put(3120, "?", True)                      # nos boxes
        self.assertEqual(beside("ace", maps), NOBODY)
        graphics.put(3120, "?", False)
        graphics.put(24, "2Q", 1, 1)                       # o jogo não disse qual é o meu
        self.assertEqual(beside("ace", maps), NOBODY)

    def test_an_older_evo_without_the_list_still_has_the_rest(self):
        maps = evo()
        maps["Local\\acevo_pmf_graphics"]._data = maps["Local\\acevo_pmf_graphics"]._data[:4096]
        t = read("ace", maps)
        self.assertEqual((t.rpm, t.left, t.right), (7210, False, False))

    def test_automobilista(self):
        maps = ams2()
        m = maps["$pcars2$"]
        at = lambda i: 28 + 100 * i
        m.put(20, "2i", 4, 10)
        m.put(at(4), "?67x3f", True, 60.0, 0.0, 80.0)

        def place(turn, left, back):
            c, s = math.cos(-turn), math.sin(-turn)
            m.put(6908, "3f", 0.0, turn, 0.0)
            m.put(at(9), "?67x3f", True, 60.0 + c * left - s * back, 0.0, 80.0 + s * left + c * back)
            return beside("ams2", maps)

        self.around(place)
        self.assertEqual(place(1.0, 3, 0), LEFT)
        m.put(at(9), "?", False)                           # saiu da sessão
        self.assertEqual(beside("ams2", maps), NOBODY)
        m.put(at(9), "?", True)
        m.put(6808, "I", 2)                                # nos boxes
        self.assertEqual(beside("ams2", maps), NOBODY)
        m.put(20, "2i", -1, -1)                            # o menu
        self.assertEqual(beside("ams2", maps), NOBODY)

    def test_iracing_says_it_ready(self):
        old = IRacingMemory.VARS
        IRacingMemory.VARS = (*old, ("CarLeftRight", 2, "i"))
        self.addCleanup(setattr, IRacingMemory, "VARS", old)
        for value, expected in enumerate((NOBODY, NOBODY, LEFT, RIGHT, BOTH, LEFT, RIGHT)):
            maps = iracing()
            maps["Local\\IRSDKMemMapFileName"].write(1, 102, 0, True, 7000.0, 4, 50.0, value)
            self.assertEqual(beside("iracing", maps), expected, value)

    def test_wheel_range_of_the_car(self):
        maps = lmu()
        maps["LMU_Data"].put(LMU_CAR + 692, "f", 539.99)
        maps["LMU_Data"].text(LMU_CAR + 796, "Ferrari 499P")
        t = read("lmu", maps)
        self.assertEqual((t.wheel_range, t.car), (540, "Ferrari 499P"))
        for strange in (math.nan, math.inf, -540.0, 1e30):             # o resto da telemetria continua
            maps["LMU_Data"].put(LMU_CAR + 692, "f", strange)
            self.assertEqual((read("lmu", maps).wheel_range, read("lmu", maps).gear), (0, 7))
        self.assertEqual({read(k, make()).wheel_range for k, make in (("ace", evo), ("ac", ac), ("ams2", ams2), ("iracing", iracing))}, {0})


class PanelTest(unittest.TestCase):
    def columns(self, picture):
        return [[picture[3 * (8 * y + x):3 * (8 * y + x) + 3] for y in range(8)] for x in range(8)]

    def panel(self, spotter=True, **t):
        return self.columns(light_art.panel(Telemetry(rpm=1, max_rpm=9000, **t), 3, 0.0, 95, 0.0, spotter))

    def test_the_edge_lights_up_and_the_gear_stays(self):
        plain, lit = self.panel(), [light_art.BESIDE] * 8
        self.assertEqual(self.panel(left=True), [lit, *plain[1:]])
        self.assertEqual(self.panel(right=True), [*plain[:7], lit])
        self.assertEqual(self.panel(left=True, right=True), [lit, *plain[1:7], lit])
        self.assertEqual(self.panel(spotter=False, left=True, right=True), plain)
        self.assertFalse(any(any(c) for c in plain[0] + plain[7]))     # as bordas são livres: nenhuma marcha passa por elas

    def test_over_a_flag_there_is_a_gap(self):
        flag, dark, lit = self.panel(flag=readers.WHITE), [light_art.BLACK] * 8, [light_art.BESIDE] * 8
        self.assertEqual(self.panel(flag=readers.WHITE, left=True), [lit, dark, *flag[2:]])
        self.assertEqual(self.panel(flag=readers.WHITE, right=True), [*flag[:6], dark, lit])


if __name__ == "__main__":
    unittest.main()
