import os
import subprocess
import sys
import textwrap
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage
from PySide6.QtSvg import QSvgRenderer

from ontrack.ui import brand

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class AssetsTest(unittest.TestCase):
    def test_svgs_exist_and_open(self):
        for path in (brand.LOGO_SVG, brand.ICON_SVG):
            self.assertTrue(os.path.isfile(path), path)
            self.assertTrue(QSvgRenderer(path).isValid(), path)

    def test_every_version_art_exists_and_opens(self):
        for version, name in brand.SPLASH_ART.items():
            path = os.path.join(brand.ART_DIR, name)
            self.assertTrue(os.path.isfile(path), (version, path))
            self.assertFalse(QImage(path).isNull(), (version, path))

    def test_version_without_art_uses_the_closest_older_one(self):
        art = os.path.join(brand.ART_DIR, "0.2.1.jpg")
        self.assertEqual(brand.splash_art("0.2.1"), art)
        self.assertEqual(brand.splash_art("0.2.2"), art)
        self.assertEqual(brand.splash_art("0.1.0"), art)  # mais antiga que todas: a primeira

    def test_logo_splits_into_word_and_seven_columns(self):
        parts = brand.logo_parts()
        self.assertTrue(parts.word.isValid())
        self.assertEqual(len(parts.columns), 7)
        self.assertTrue(all(len(col) == 2 for col in parts.columns))
        first = parts.columns[0][0][1]
        self.assertEqual((first.name().upper(), first.alphaF()), ("#E10600", 1.0))
        alphas = [col[0][1].alphaF() for col in parts.columns]
        self.assertEqual(alphas, sorted(alphas, reverse=True))  # cada coluna mais transparente

    def test_icon_file_has_every_size(self):
        from PySide6.QtGui import QImageReader
        r = QImageReader(os.path.join(ROOT, "ontrack.ico"))
        sizes = set()
        for i in range(r.imageCount()):
            r.jumpToImage(i)
            sizes.add(r.read().width())
        self.assertEqual(sizes, set(brand.ICON_SIZES))


# Monta a tela de início numa QApplication à parte (os outros testes já criaram uma QCoreApplication)
SPLASH = textwrap.dedent("""
    import os
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    from ontrack.ui.splash import BG, INFO_W, Splash
    s = Splash("9.9.9")
    s.show()
    s.set_status("Testando…")
    QTimer.singleShot(1000, app.quit)  # deixa a entrada do logo terminar
    app.exec()
    img = s.grab().toImage()
    art = img.pixelColor(INFO_W + 220, 260).name()
    print(img.width(), img.height(), art != BG.lower(), s._status)
""")


class ColorsTest(unittest.TestCase):
    def test_setting_values_are_not_red(self):
        # Texto vermelho fica para erro e alerta: um valor normal em vermelho parece problema.
        from ontrack.ui import theme
        rule = next(line for line in theme.STYLE.splitlines() if line.startswith("#value {"))
        self.assertIn(f"color: {theme.TEXT};", rule)


class SplashTest(unittest.TestCase):
    def test_splash_builds_offscreen(self):
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        out = subprocess.run([sys.executable, "-c", SPLASH], cwd=ROOT, env=env, capture_output=True,
                             text=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        width, height, art_drawn, status = out.stdout.strip().splitlines()[-1].split(" ", 3)
        self.assertEqual((int(width), int(height)), (900, 520))
        self.assertEqual(art_drawn, "True")      # a arte foi desenhada à direita
        self.assertEqual(status, "Testando…")


if __name__ == "__main__":
    unittest.main()
