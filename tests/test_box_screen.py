import os
import re
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QObject, Signal
from PySide6.QtWidgets import QApplication

from ontrack import box_screen
from ontrack.board import CONNECTED
from ontrack.box_screen import ASK, LIST, TUNE, TUNES, BoxScreen, text_message
from ontrack.games.counter_strike import Match
from ontrack.games.readers import Telemetry
from ontrack.lights import Lights
from ontrack.profiles import Profile
from ontrack.rotation import KEY
from tests.test_box import FX, POWER, Rig, source
from tests.test_shortcuts import pause, wait_for


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


class Watcher(QObject):
    """O jogo, com a telemetria que o teste quiser."""
    ticked = Signal()
    game_changed = Signal(object)
    simhub_changed = Signal(bool)
    game, simhub, telemetry = None, False, None

    def play(self, telemetry):
        self.telemetry = telemetry
        self.ticked.emit()


class SourceTest(unittest.TestCase):
    """O app e o firmware/button-box têm que dizer a mesma coisa."""

    def test_pages_texts_and_taps(self):
        header, code = source("screen.h"), source("screen.cpp")
        pages = re.search(r"enum Page[^{]*\{([^}]*)\}", header).group(1).replace("PAGE_", "").replace(" ", "").split(",")
        self.assertEqual([getattr(box_screen, name) for name in pages[:-1]], list(range(len(pages) - 1)))
        slots = {k: int(v) for k, v in re.findall(r"TEXT_(\w+) = (\d+)", header)}
        ours = {name: getattr(box_screen, name) for name in ("NAME", "VALUE", "TITLE", "BIG", "NOTE", "ROW", "FOOT")}
        self.assertEqual({k: v for k, v in slots.items() if k != "COUNT"}, {**ours, "ASK": box_screen.ASKED})
        self.assertEqual(slots["ASK"] - slots["ROW"], box_screen.ROWS)
        taps = re.findall(r'"(\w+)"', re.search(r"NAMES\[TAP_COUNT\] = \{([^}]*)\}", code).group(1))
        self.assertEqual(sorted(taps), sorted(["tunes", "back", "down", "up", "use", "prev", "next", "no", *(f"row{i}" for i in range(3)),
                                               *(f"{name}{i}" for name in ("tune", "open") for i in range(6)),
                                               *(f"scene{i}" for i in range(5))]))

    def test_every_text_fits_in_a_report(self):
        for text in ("", "Força", "ç" * 80, '"aspas" e \\ barras ' * 5, "日本" * 30, "😀" * 30):
            line = text_message(18, text)
            self.assertLessEqual(len(line.encode()), box_screen.LINE)
        self.assertEqual(text_message(0, "Força"), '{"t":[0,"Força"]}')
        self.assertTrue(text_message(0, "a" * 99).endswith('a…"]}'))


class ScreenTest(Rig):
    def make_lights(self, prefs):
        self.watcher = Watcher()
        return Lights(self.watcher, self.rim, self.iflag, prefs)

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(BoxScreen, "TICK_MS", 10)
        patch.start()
        self.addCleanup(patch.stop)
        self.screen = BoxScreen(self.control)

    # ---------- o que a button box recebeu ----------

    def got(self, key: str) -> list:
        return [m[key] for m in self.fake.got if key in m]

    @property
    def page(self) -> list | None:
        return (self.got("page") or [None])[-1]

    def text(self, slot: int) -> str | None:
        return dict(map(tuple, self.got("t"))).get(slot)

    def shows(self, page=None, **texts):
        """Espera a tela mostrar isto."""
        def ready():
            return (page is None or self.page == page) and all(self.text(getattr(box_screen, k)) == v for k, v in texts.items())
        self.assertTrue(wait_for(ready, 3), (self.page, {k: self.text(getattr(box_screen, k)) for k in texts}, texts))

    def tap(self, *names):
        for name in names:
            self.fake.say({"tap": name})
        self.assertTrue(wait_for(lambda: not self.fake._out))
        pause(0.05)

    def drive(self):
        self.watcher.play(Telemetry(driving=True))

    # ---------- os testes ----------

    def test_on_the_track_the_touch_only_shows(self):
        self.plug(self.box, self.rim)
        self.store.profiles = [Profile("Drift", rim={"bright": 70})]
        self.drive()
        self.shows([TUNES, -1, 0, 0])
        self.tap("tune4", "up", "up+", "use")
        self.shows([TUNE, 4, 0, 300], TITLE="Brilho do aro", BIG="30%", NOTE="Aperte MODO para mudar")
        self.assertEqual(self.fake_rim.config["bright"], 30)
        self.tap("back", "tune3")
        self.shows([LIST, -1, 0, 0], ROW="Drift", FOOT="Aperte MODO para mudar")
        self.tap("row0", "use")
        self.assertEqual((self.page, self.applied), ([LIST, -1, 0, 0], []))
        self.fake.state(mode=1)                                          # o MODO libera e abre os ajustes
        self.shows([TUNES, 3, 1, 0])
        self.tap("tune4", "up")
        self.shows([TUNE, 4, 1, 350], BIG="35%", NOTE="")
        self.assertTrue(wait_for(lambda: self.fake_rim.config["bright"] == 35))
        self.fake.state(mode=0)
        self.shows([TUNES, -1, 0, 0])
        for other in (Telemetry(driving=False), Match(playing=True), None):      # o CS2 não tem carro
            self.watcher.play(other)
            self.shows([TUNES, -1, 1, 0])

    def test_tunes_by_touch(self):
        self.plug(self.box, self.rim)
        self.plug_base()
        self.put(POWER, 14745)                                           # 45%
        self.tap("tunes")
        self.shows([TUNES, -1, 1, 0], NAME="Força", VALUE="45%")
        self.assertEqual([self.text(box_screen.NAME + i) for i in range(6)], ["Força", "Rotação", "Efeitos", "Perfil", "Brilho aro", "Brilho iFlag"])
        self.assertEqual([self.text(box_screen.VALUE + i) for i in (1, 3, 4, 5)], ["900°", "—", "30%", "—"])
        self.notices.clear()
        self.tap("tune0")
        self.assertEqual(self.notices, [])                               # abrir na tela não põe um aviso por cima do jogo
        self.shows([TUNE, 0, 1, 450], TITLE="Força", BIG="45%")
        self.tap("up", "up+", "up+", "down")
        self.shows([TUNE, 0, 1, 470], BIG="47%")
        self.assertEqual(len(self.notices), 4)                           # mudar põe
        self.assertTrue(wait_for(lambda: self.base.values[POWER] == round(47 * 327.67)))
        self.tap("use", "tune1", "row0", "prev")                         # destes, nenhum existe nesta página
        self.shows([TUNE, 0, 1, 470])
        self.tap("back", "tune1", "up", "up+")                           # segurar não anda pela lista de rotações
        self.shows([TUNE, 1, 1, 1000], BIG="1080°")
        self.tap("up")
        self.assertIn("maior", self.text(box_screen.NOTE))
        self.tap("back", "tune5", "up")
        self.shows([TUNE, 5, 1, -1], BIG="iFlag desconectado")
        self.tap("back", "tune2")
        self.board.set_value(FX, 255, immediate=True)
        self.tap("up")
        self.shows([TUNE, 2, 1, 1000], BIG="100%", NOTE="É o máximo")
        self.tap("back", "tune9", "nada", "open7", "open", "tune", "row", "é", "")      # o que não existe não derruba nada
        self.shows([TUNES, -1, 1, 0])

    def test_a_key_opens_its_tune_even_if_it_was_already_open(self):
        self.plug(self.box, self.rim)
        self.tap("open4")
        self.shows([TUNE, 4, 1, 300])
        before = len(self.got("page"))
        self.tap("open4")                                                # a tela tinha voltado sozinha para as teclas
        self.assertGreater(len(self.got("page")), before)
        self.assertEqual(self.page, [TUNE, 4, 1, 300])
        self.tap("open3")
        self.shows([LIST, -1, 1, 0], FOOT="Nenhum perfil salvo. Salve um no PC.")
        before = len(self.got("page"))
        self.fake.state(mode=1)
        self.shows([TUNES, 3, 1, 0])
        self.fake.state(mode=0)
        self.shows([TUNES, -1, 1, 0])
        self.assertGreaterEqual(len(self.got("page")), before + 2)

    def test_broadcast_keys(self):
        asked = []
        self.control.scene_asked.connect(asked.append)
        self.plug(self.box)
        self.drive()                                                     # na pista, trocar de tela continua valendo
        self.assertTrue(wait_for(lambda: self.got("scene") == [-2]))
        self.tap("scene1", "scene4", "scene5", "scene")
        self.assertEqual(asked, ["pista", "fim"])
        self.screen.show_on_air(1)
        self.screen.show_on_air(1)
        self.assertTrue(wait_for(lambda: self.got("scene") == [-2, 1]))
        self.box.set_present(False)
        self.assertTrue(wait_for(lambda: self.box.state != CONNECTED))
        self.fake.got.clear()
        self.plug(self.box)                                              # ela reiniciou: sabe de novo o que está no ar
        self.assertTrue(wait_for(lambda: self.got("scene") == [1]))

    def test_an_old_firmware_does_not_hear_about_the_broadcast(self):
        del self.fake.info["scenes"]
        self.plug(self.box)
        self.screen.show_on_air(1)
        self.shows([TUNES, -1, 1, 0])
        self.assertEqual(self.got("scene"), [])

    def test_the_wheel_has_to_be_straight(self):
        self.plug(self.box)
        self.base.angle = 400.0
        self.plug_base()
        self.assertTrue(wait_for(lambda: self.rotation._angle and self.rotation._angle > 390))
        self.tap("tunes", "tune1", "down")
        with mock.patch.object(box_screen, "NOTE_S", 0.01):
            self.shows(NOTE="Vale quando você endireitar o volante")
            pause(0.1)
            self.shows(NOTE="Vale quando você endireitar o volante")     # fica enquanto espera
            self.base.angle = 0.0
            self.shows(NOTE="")
        self.assertEqual(self.board.values[KEY], 540)

    def test_a_profile_by_the_encoder_and_by_the_list(self):
        self.plug(self.box, self.rim)
        self.store.profiles = [Profile(f"Perfil {i}", rim={"bright": 10 * i}) for i in range(1, 6)]
        self.use(4, 18, 18)
        self.shows([TUNE, 3, 1, -1], BIG="Perfil 2", NOTE="Toque no nome para usar")
        self.assertEqual(self.applied, [])
        self.tap("use")
        self.shows(NOTE="Em uso", BIG="Perfil 2")
        self.assertTrue(wait_for(lambda: self.fake_rim.config["bright"] == 20))
        self.fake.state(mode=0)

        self.tap("tunes", "tune3")
        self.shows([LIST, 1, 1, 2], ROW="Perfil 1", FOOT="1 a 3 de 5")
        self.tap("next")
        self.shows([LIST, -1, 1, 1], ROW="Perfil 4")
        self.assertEqual([self.text(box_screen.ROW + i) for i in range(3)], ["Perfil 4", "Perfil 5", ""])
        self.tap("row2")                                                 # linha vazia
        self.shows([LIST, -1, 1, 1])
        self.tap("row1")
        self.shows([ASK, -1, 1, 0], ASKED="Perfil 5")
        self.tap("no")
        self.shows([LIST, -1, 1, 1])
        self.assertEqual(self.applied, ["Perfil 2"])
        self.tap("row1", "use")
        self.shows([LIST, 1, 1, 1])
        self.assertEqual((self.applied, self.store.active), (["Perfil 2", "Perfil 5"], "Perfil 5"))
        self.tap("back", "tune3")                                        # reabre na parte da lista em que está o perfil em uso
        self.shows([LIST, 1, 1, 1], ROW="Perfil 4")
        self.store.profiles = []
        self.shows([LIST, -1, 1, 0], ROW="", FOOT="Nenhum perfil salvo. Salve um no PC.")

    def test_the_buttons_open_the_tunes(self):
        self.plug(self.box)
        self.use(16)                                                     # o encoder 1 anda pelo quadro
        self.shows([TUNES, 1, 1, 0])
        self.use(18)                                                     # o 2 abre o que muda
        self.shows([TUNE, 1, 1, -1], TITLE="Rotação", BIG="Base desconectada")
        self.use(16)                                                     # e com um aberto, o 1 passa para o próximo
        self.shows([TUNE, 2, 1, -1], TITLE="Efeitos")
        self.use(13)
        self.shows([TUNES, 2, 1, 0])
        self.use(5)                                                      # um botão com a função de ajustar
        self.shows([TUNE, 4, 1, -1], TITLE="Brilho do aro")
        self.use(12)
        self.shows([TUNE, 4, 1, -1], NOTE="Luzes: Nada para apagar")

    def test_everything_again_after_a_restart_and_nothing_without_the_keys(self):
        self.plug(self.box)
        self.shows([TUNES, -1, 1, 0], NAME="Força")
        self.box.set_present(False)
        self.assertTrue(wait_for(lambda: self.box.state != "connected"))
        self.fake.got.clear()
        self.plug(self.box)
        self.shows([TUNES, -1, 1, 0], NAME="Força")
        self.box.set_present(False)
        self.fake.got.clear()
        del self.fake.info["keys"]
        self.plug(self.box)
        self.drive()
        pause(0.1)
        self.assertEqual([m for m in self.fake.got if {"t", "page"} & set(m)], [])


if __name__ == "__main__":
    unittest.main()
