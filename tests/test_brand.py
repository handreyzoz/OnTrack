import json
import os
import random
import subprocess
import sys
import tempfile
import textwrap
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage
from PySide6.QtSvg import QSvgRenderer

from ontrack.ui import brand
from ontrack.ui.splash import PhrasePicker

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


# Abre a tela de início numa QApplication à parte (os outros testes já criaram uma QCoreApplication),
# com as preferências numa pasta temporária, e anota cada frase que aparece até ela fechar.
SPLASH = textwrap.dedent("""
    import json, os, tempfile
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QCoreApplication, QSettings, QTimer
    from PySide6.QtWidgets import QApplication, QWidget
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    QCoreApplication.setOrganizationName("OnTrackTest")
    QCoreApplication.setApplicationName("OnTrackTest")
    app = QApplication([])
    from ontrack.ui.splash import BG, INFO_W, RECENT_KEY, Splash
    s = Splash("9.9.9")
    s.show()
    win = QWidget()
    seen, shots = [s.phrase], {}
    watch = QTimer(interval=10)
    watch.timeout.connect(lambda: seen.append(s.phrase) if s.phrase != seen[-1] else None)
    watch.start()
    QTimer.singleShot(1000, lambda: shots.update(img=s.grab().toImage()))
    QTimer.singleShot(200, lambda: s.finish(win, 1700))     # janela "pronta" cedo; mínimo de 1,7 s
    state = {"win": False, "splash": True}

    def check():  # anota antes de sair: no Qt 6, quit() fecha as janelas
        state.update(win=win.isVisible(), splash=s.isVisible())
        if state["win"] and not state["splash"]:
            app.quit()

    done = QTimer(interval=20)
    done.timeout.connect(check)
    done.start()
    QTimer.singleShot(10000, app.quit)
    app.exec()
    img = shots["img"]
    print(json.dumps({"size": [img.width(), img.height()], "art": img.pixelColor(INFO_W + 220, 260).name() != BG.lower(),
                      "seen": seen, "saved": QSettings().value(RECENT_KEY), **state}, ensure_ascii=False))
""")


class PhrasesTest(unittest.TestCase):
    def write(self, text: str) -> str:
        f = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False)
        f.write(text)
        f.close()
        self.addCleanup(os.remove, f.name)
        return f.name

    def test_comments_and_blank_lines_are_ignored(self):
        path = self.write("# Frases\n\nContando os 900°… ou eram 1080°?\n   \n  # comentário\nBox, box.  \n")
        self.assertEqual(brand.load_phrases(path), (["Contando os 900°… ou eram 1080°?", "Box, box."], []))

    def test_phrases_after_the_end_mark_are_end_phrases(self):
        path = self.write("Ativando El Plan\n\n# [fim] Daqui para baixo: quando o app abre\nBandeira verde!\n"
                          "# comentário no fim\nPista liberada!\n")
        self.assertEqual(brand.load_phrases(path), (["Ativando El Plan"], ["Bandeira verde!", "Pista liberada!"]))

    def test_missing_or_empty_file_falls_back_to_the_default_phrase(self):
        missing = os.path.join(tempfile.mkdtemp(), "frases.txt")
        self.assertEqual(brand.load_phrases(missing), ([brand.DEFAULT_PHRASE], []))
        self.assertEqual(brand.load_phrases(self.write("")), ([brand.DEFAULT_PHRASE], []))
        self.assertEqual(brand.load_phrases(self.write("# só comentário\n# [fim]\nFim!\n")),
                         ([brand.DEFAULT_PHRASE], ["Fim!"]))

    def test_shipped_file_has_normal_and_end_phrases(self):
        normal, end = brand.load_phrases()
        self.assertGreater(len(normal), 20)
        self.assertTrue(end)
        self.assertFalse([p for p in normal + end if p.startswith("#")])
        self.assertIn("Bandeira verde!", end)


class PickerTest(unittest.TestCase):
    PHRASES = [f"frase {i}" for i in range(20)]

    def test_no_phrase_repeats_in_one_opening(self):
        picker = PhrasePicker(self.PHRASES, rng=random.Random(1))
        self.assertEqual(sorted(picker.next() for _ in self.PHRASES), sorted(self.PHRASES))

    def test_last_opening_phrases_are_avoided(self):
        recent = self.PHRASES[:4]
        for seed in range(30):
            picker = PhrasePicker(self.PHRASES, recent, random.Random(seed))
            self.assertFalse({picker.next() for _ in range(16)} & set(recent))

    def test_all_come_back_when_too_few_are_left(self):
        phrases, recent = self.PHRASES[:10], self.PHRASES[:6]   # sobrariam só 4
        firsts = {PhrasePicker(phrases, recent, random.Random(seed)).next() for seed in range(30)}
        self.assertTrue(firsts & set(recent))

    def test_a_single_phrase_is_not_shown_again(self):
        picker = PhrasePicker(["só uma"])
        self.assertEqual(picker.next(), "só uma")
        self.assertIsNone(picker.next())


class ColorsTest(unittest.TestCase):
    def test_setting_values_are_not_red(self):
        # Texto vermelho fica para erro e alerta: um valor normal em vermelho parece problema.
        from ontrack.ui import theme
        rule = next(line for line in theme.STYLE.splitlines() if line.startswith("#value {"))
        self.assertIn(f"color: {theme.TEXT};", rule)


class PhrasesTest(unittest.TestCase):
    def write(self, text: str) -> str:
        f = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False)
        f.write(text)
        f.close()
        self.addCleanup(os.remove, f.name)
        return f.name

    def test_comments_and_blank_lines_are_ignored(self):
        path = self.write("# Frases\n\nContando os 900°… ou eram 1080°?\n   \n  # comentário\nBox, box.  \n")
        self.assertEqual(brand.load_phrases(path), (["Contando os 900°… ou eram 1080°?", "Box, box."], []))

    def test_phrases_after_the_end_mark_are_end_phrases(self):
        path = self.write("Ativando El Plan\n\n# [fim] Daqui para baixo: quando o app abre\nBandeira verde!\n"
                          "# comentário no fim\nPista liberada!\n")
        self.assertEqual(brand.load_phrases(path), (["Ativando El Plan"], ["Bandeira verde!", "Pista liberada!"]))

    def test_missing_or_empty_file_falls_back_to_the_default_phrase(self):
        missing = os.path.join(tempfile.mkdtemp(), "frases.txt")
        self.assertEqual(brand.load_phrases(missing), ([brand.DEFAULT_PHRASE], []))
        self.assertEqual(brand.load_phrases(self.write("")), ([brand.DEFAULT_PHRASE], []))
        self.assertEqual(brand.load_phrases(self.write("# só comentário\n# [fim]\nFim!\n")),
                         ([brand.DEFAULT_PHRASE], ["Fim!"]))

    def test_shipped_file_has_normal_and_end_phrases(self):
        normal, end = brand.load_phrases()
        self.assertGreater(len(normal), 20)
        self.assertTrue(end)
        self.assertFalse([p for p in normal + end if p.startswith("#")])
        self.assertIn("Bandeira verde!", end)


class PickerTest(unittest.TestCase):
    PHRASES = [f"frase {i}" for i in range(20)]

    def test_no_phrase_repeats_in_one_opening(self):
        picker = PhrasePicker(self.PHRASES, rng=random.Random(1))
        self.assertEqual(sorted(picker.next() for _ in self.PHRASES), sorted(self.PHRASES))

    def test_last_opening_phrases_are_avoided(self):
        recent = self.PHRASES[:4]
        for seed in range(30):
            picker = PhrasePicker(self.PHRASES, recent, random.Random(seed))
            self.assertFalse({picker.next() for _ in range(16)} & set(recent))

    def test_all_come_back_when_too_few_are_left(self):
        phrases, recent = self.PHRASES[:10], self.PHRASES[:6]   # sobrariam só 4
        firsts = {PhrasePicker(phrases, recent, random.Random(seed)).next() for seed in range(30)}
        self.assertTrue(firsts & set(recent))

    def test_a_single_phrase_is_not_shown_again(self):
        picker = PhrasePicker(["só uma"])
        self.assertEqual(picker.next(), "só uma")
        self.assertIsNone(picker.next())


class ColorsTest(unittest.TestCase):
    def test_setting_values_are_not_red(self):
        # Texto vermelho fica para erro e alerta: um valor normal em vermelho parece problema.
        from ontrack.ui import theme
        rule = next(line for line in theme.STYLE.splitlines() if line.startswith("#value {"))
        self.assertIn(f"color: {theme.TEXT};", rule)

    def test_no_text_in_brand_red(self):
        # Nem item selecionado: vermelho em cima do fundo vermelho escuro da seleção fica ilegível.
        import re
        from ontrack.ui import theme
        colors = re.findall(r"(?<![\w-])(?:selection-)?color:\s*(#\w+)", theme.STYLE)
        self.assertTrue(colors)
        self.assertFalse({c.upper() for c in colors} & {theme.ACCENT.upper(), theme.ACCENT_HI.upper()})


class SplashTest(unittest.TestCase):
    def test_splash_shows_phrases_then_an_end_phrase_and_closes(self):
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        out = subprocess.run([sys.executable, "-c", SPLASH], cwd=ROOT, env=env, capture_output=True,
                             text=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        got = json.loads(out.stdout.strip().splitlines()[-1])
        normal, end = brand.load_phrases()
        self.assertEqual(got["size"], [900, 520])
        self.assertTrue(got["art"])                       # a arte foi desenhada à direita
        self.assertTrue(got["win"])                       # abriu a janela principal
        self.assertFalse(got["splash"])                   # e fechou a tela de início
        *phrases, last = got["seen"]
        self.assertIn(last, end)                          # termina com uma frase de fim
        self.assertGreaterEqual(len(phrases), 2)          # 1,7 s dá umas três frases
        self.assertTrue(set(phrases) <= set(normal))
        self.assertEqual(len(set(phrases)), len(phrases)) # nenhuma repete
        self.assertEqual(got["saved"], got["seen"])       # guardadas para a próxima abertura


if __name__ == "__main__":
    unittest.main()
