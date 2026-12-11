import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF
from PySide6.QtSvg import QSvgRenderer

from ontrack.ui import formula_wheel


class WheelSvgTest(unittest.TestCase):
    def test_svg_ships_with_the_package_and_opens(self):
        self.assertTrue(os.path.isfile(formula_wheel.SVG_PATH), formula_wheel.SVG_PATH)
        r = QSvgRenderer(formula_wheel.SVG_PATH)
        self.assertTrue(r.isValid())
        vb = r.viewBoxF()
        self.assertEqual((vb.width(), vb.height()), (970, 700))

    def test_live_parts_sit_inside_the_drawing(self):
        vb = QSvgRenderer(formula_wheel.SVG_PATH).viewBoxF()
        for pt in formula_wheel.SVG_TOP_LEDS + formula_wheel.SVG_SIDE_LEDS:
            self.assertTrue(vb.contains(pt), pt)
        self.assertTrue(vb.contains(formula_wheel.SVG_SCREEN))
        # o desenho inteiro cabe no círculo em que ele gira
        c, ext = formula_wheel.SVG_CENTER, formula_wheel.SVG_EXTENT
        for x, y in ((73, 320), (176, 641), (100, 172), (897, 320), (794, 641)):
            d = QPointF(x, y) - c
            self.assertLessEqual((d.x() ** 2 + d.y() ** 2) ** 0.5, ext, (x, y))


if __name__ == "__main__":
    unittest.main()
