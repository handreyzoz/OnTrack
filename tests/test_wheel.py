import math
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage

from ontrack.ui import formula_wheel


class WheelPhotoTest(unittest.TestCase):
    def setUp(self):
        self.im = QImage(formula_wheel.PHOTO_PATH)

    def test_photo_ships_with_the_package_and_opens(self):
        self.assertTrue(os.path.isfile(formula_wheel.PHOTO_PATH), formula_wheel.PHOTO_PATH)
        self.assertFalse(self.im.isNull())
        self.assertEqual((self.im.width(), self.im.height()), (768, 521))
        self.assertTrue(self.im.hasAlphaChannel())

    def test_live_parts_sit_inside_the_photo(self):
        area = QRectF(0, 0, self.im.width(), self.im.height())
        for pt in formula_wheel.PHOTO_TOP_LEDS + formula_wheel.PHOTO_SIDE_LEDS:
            self.assertTrue(area.contains(pt), pt)
        self.assertTrue(area.contains(formula_wheel.PHOTO_SCREEN))

    def test_whole_wheel_fits_the_circle_it_turns_in(self):
        self.check_fits(self.im, formula_wheel.PHOTO_CENTER, formula_wheel.PHOTO_EXTENT)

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
