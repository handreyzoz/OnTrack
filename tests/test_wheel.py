import math
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from ontrack.ui import formula_wheel


def setUpModule():
    global app
    app = QApplication.instance() or QApplication([])


class WheelPhotoTest(unittest.TestCase):
    def test_photos_ship_with_the_package_and_their_live_parts_sit_inside(self):
        for wheel, size in ((formula_wheel.F499, (768, 521)), (formula_wheel.HYPR, (512, 341))):
            im = QImage(wheel.path)
            self.assertEqual((im.width(), im.height()), size, wheel.path)
            self.assertTrue(im.hasAlphaChannel())
            area = QRectF(0, 0, im.width(), im.height())
            for pt in wheel.top_leds + wheel.side_leds:
                self.assertTrue(area.contains(pt), pt)
            self.assertTrue(area.contains(wheel.screen))
            self.check_fits(im, wheel.center, wheel.extent)

    def test_only_the_flange_of_the_base_turns(self):
        im = QImage(formula_wheel.BASE_PATH)
        self.check_fits(im, formula_wheel.BASE_CENTER, formula_wheel.BASE_EXTENT)
        for pt in (formula_wheel.BASE_CENTER, formula_wheel.BASE_CAP, formula_wheel.BASE_LABEL.center()):
            self.assertEqual(im.pixelColor(round(pt.x()), round(pt.y())).alpha(), 255, pt)

        def shot(angle, **tele):
            pm = QImage(600, 600, QImage.Format.Format_RGB32)
            pm.fill(0)
            p = QPainter(pm)
            p.translate(300, 300)
            formula_wheel.draw_base(p, 0.7, 1.0, angle, 0.0, True, tele)
            p.end()
            return pm

        still, turned = shot(0), shot(90)
        at = lambda im, x, y: im.pixelColor(round(300 + 0.7 * (x - formula_wheel.BASE_CENTER.x())),
                                            round(300 + 0.7 * (y - formula_wheel.BASE_CENTER.y())))
        for spot in ((147, 80), (513, 80), (147, 440), (40, 520), (331, 20)):       # os parafusos, o pé e o motor
            self.assertEqual(at(still, *spot), at(turned, *spot), spot)
        screw, hole = (267, 180), (397, 180)          # um parafuso claro do flange, e o furo escuro 60° depois
        self.assertGreater(at(still, *screw).value(), at(still, *hole).value() + 30)
        around = shot(60)
        self.assertGreater(at(around, *hole).value(), at(around, *screw).value() + 30)

    def check_fits(self, im, c, ext):
        im = im.convertToFormat(QImage.Format.Format_ARGB32)
        for y in range(0, im.height(), 2):
            for x in range(0, im.width(), 2):
                if im.pixelColor(x, y).alpha() > 40:
                    self.assertLessEqual(math.hypot(x - c.x(), y - c.y()), ext, (x, y))

    def test_rim_photo_opens_and_its_live_parts_are_on_solid_places(self):
        im = QImage(formula_wheel.RIM_PATH)
        self.assertEqual((im.width(), im.height()), (1024, 1024))
        self.assertEqual(len(formula_wheel.RIM_LEDS), len(formula_wheel.RIM_LED_COLORS))
        for pt in [*formula_wheel.RIM_LEDS, formula_wheel.RIM_HUB]:
            color = im.pixelColor(round(pt.x()), round(pt.y()))
            self.assertEqual(color.alpha(), 255, pt)
            self.assertLess(color.value(), 100, pt)    # LED apagado: quem acende é o app
        self.check_fits(im, formula_wheel.RIM_CENTER, formula_wheel.RIM_EXTENT)


if __name__ == "__main__":
    unittest.main()
