import json
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication

from ontrack import car_rotation, settings
from ontrack.board import CONNECTED, Board
from ontrack.car_rotation import PER_CAR, CarRotation
from ontrack.demo import DemoTransport
from ontrack.devices.app_link import AppLink
from ontrack.devices.rim import RimDevice
from ontrack.game_profiles import GameProfiles
from ontrack.games.watcher import GameWatcher
from ontrack.profiles import ProfileStore
from tests.test_devices import FakeRim
from tests.test_games import DEGREES, LMU_CAR, POWER, Pc, evo, lmu
from tests.test_shortcuts import wait_for


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


class CarRotationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "p.json")
        self.prefs = os.path.join(folder.name, "prefs.ini")
        old, car_rotation.SAVE_MS = car_rotation.SAVE_MS, 30
        self.addCleanup(setattr, car_rotation, "SAVE_MS", old)
        self.store = ProfileStore(self.path)
        self.pc = Pc()
        self.watcher = GameWatcher(None, self.pc.running, self.pc.open)
        self.board = Board()
        self.rim = RimDevice(link=lambda parent: AppLink(parent, FakeRim))
        self.profiles = GameProfiles(self.watcher, self.store, self.board, self.rim)
        self.cars = CarRotation(self.profiles, QSettings(self.prefs, QSettings.Format.IniFormat))
        self.notices = []
        self.cars.notice.connect(lambda n: self.notices.append((n.before, n.value, n.note)))
        for thing in (self.watcher.close, self.rim.close, self.board.disconnect):
            self.addCleanup(thing)
        self.cars.set_value(PER_CAR.key, 1)

    def connect_base(self):
        self.board.connect_transport(DemoTransport())
        self.assertTrue(wait_for(lambda: self.board.state == CONNECTED and POWER in self.board.values and DEGREES in self.board.values))

    def drive(self, car="BMW M4 CSL", speed=0.0):
        """Entra num carro do EVO, que não informa a rotação."""
        self.pc.names = {"assettocorsaevo.exe"}
        self.pc.maps = self.pc.maps if "Local\\acevo_pmf_physics" in self.pc.maps else evo()
        self.set_car(car, speed)
        self.watcher.scan()
        self.watcher.read()

    def set_car(self, car, speed=0.0):
        self.pc.maps["Local\\acevo_pmf_graphics"]._data[3086:3119] = car.encode().ljust(33, b"\0")
        self.pc.maps["Local\\acevo_pmf_physics"].put(28, "f", speed)

    def drive_le_mans(self, car="Ferrari 499P", degrees=540.0, speed=0.0):
        self.pc.names = {"le mans ultimate.exe"}
        self.pc.maps = lmu()
        m = self.pc.maps["LMU_Data"]
        m.text(LMU_CAR + 796, car)
        m.put(LMU_CAR + 692, "f", degrees)
        m.put(LMU_CAR + 184, "3d", 0.0, 0.0, -speed / 3.6)
        self.watcher.scan()
        self.watcher.read()
        return m

    def quit(self):
        self.pc.names = set()
        self.watcher.scan()

    @property
    def degrees(self):
        return self.board.values[DEGREES]

    def saved(self):
        return ProfileStore(self.path).cars.get("ace", {})

    def test_each_car_gets_back_the_one_you_chose(self):
        self.connect_base()
        self.assertEqual(self.degrees, 900)
        self.drive("BMW M4 CSL")
        self.assertEqual((self.degrees, self.notices), (900, []))      # carro novo: não mexe
        for v in (800, 700, 600, 540):                                 # arrastando
            self.board.set_value(DEGREES, v)
        self.assertTrue(wait_for(lambda: self.saved() == {"BMW M4 CSL": 540}))
        self.drive("Porsche 992")
        self.assertEqual((self.degrees, self.notices), (900, [("540°", "900°", "Porsche 992")]))   # a de sempre voltou
        self.board.set_value(DEGREES, 720)
        self.drive("BMW M4 CSL")                                       # trocou de carro antes de o ajuste ser guardado
        self.assertEqual((self.degrees, self.saved()), (540, {"BMW M4 CSL": 540, "Porsche 992": 720}))
        self.quit()
        self.assertEqual((self.degrees, self.cars.car), (900, None))
        self.drive("Porsche 992")                                      # noutro dia
        self.assertEqual((self.degrees, self.notices[-1]), (720, ("900°", "720°", "Porsche 992")))

    def test_le_mans_already_says_it(self):
        self.connect_base()
        m = self.drive_le_mans()
        self.assertEqual((self.degrees, self.notices), (540, [("900°", "540°", "Ferrari 499P")]))
        self.assertFalse(self.board.dirty)                             # ela entra de novo sozinha
        self.assertEqual(self.store.cars, {})
        m.put(LMU_CAR + 692, "f", 0.0)                                 # nem todo carro diz
        m.text(LMU_CAR + 796, "Oreca 07\0\0\0\0\0")
        self.watcher.read()
        self.assertEqual(self.degrees, 900)
        m.put(LMU_CAR + 692, "f", 480.0)                               # disse um pouco depois
        self.watcher.read()
        self.assertEqual(self.degrees, 480)
        self.board.set_value(DEGREES, 600)                             # a sua vale mais
        self.assertTrue(wait_for(lambda: self.store.cars == {"lmu": {"Oreca 07": 600}}))
        self.watcher.read()
        self.assertEqual((self.degrees, self.cars.wanted()), (600, 600))
        self.cars.forget("lmu", "Oreca 07")
        self.assertEqual(self.degrees, 480)

    def test_never_with_the_car_moving(self):
        self.connect_base()
        m = self.drive_le_mans(speed=180.0)
        self.assertEqual(self.degrees, 900)
        m.put(LMU_CAR + 184, "3d", 0.0, 0.0, -3.0)
        self.watcher.read()
        self.assertEqual(self.degrees, 540)

    def test_the_base_coming_back_in_the_middle_of_the_race(self):
        self.connect_base()
        m = self.drive_le_mans()
        m.put(LMU_CAR + 184, "3d", 0.0, 0.0, -60.0)
        self.watcher.read()
        self.board.disconnect()
        self.connect_base()                                            # voltou com a que está gravada nela
        self.assertTrue(wait_for(lambda: self.degrees == 540))
        self.quit()
        self.assertEqual(self.degrees, 900)

    def test_the_base_arriving_late(self):
        self.drive_le_mans()
        self.connect_base()
        self.assertTrue(wait_for(lambda: self.degrees == 540))
        self.quit()
        self.assertEqual(self.degrees, 900)

    def test_with_a_profile_of_the_game(self):
        self.store.put("GT3", {POWER: 9000, DEGREES: 1080})
        self.store.set_game("lmu", "GT3")
        self.connect_base()
        self.drive_le_mans()
        self.assertEqual((self.board.values[POWER], self.degrees), (9000, 540))
        self.profiles.choose(self.watcher.game, "GT3")                 # escolhido de novo, com o carro na pista
        self.assertEqual(self.degrees, 540)
        self.quit()
        self.assertEqual(self.degrees, 1080)                           # a do perfil, que entrou antes do carro

    def test_what_you_change_later_is_not_undone(self):
        self.connect_base()
        self.drive_le_mans()
        self.board.apply({DEGREES: 360})                               # um perfil escolhido na tela Perfis
        self.quit()
        self.assertEqual(self.degrees, 360)

    def test_off(self):
        self.connect_base()
        self.cars.set_value(PER_CAR.key, 0)
        self.drive_le_mans()
        self.board.set_value(DEGREES, 700)
        self.assertFalse(wait_for(lambda: self.store.cars, 0.15))
        self.cars.set_value(PER_CAR.key, 1)                            # ligado no meio do jogo
        self.assertEqual(self.degrees, 540)
        self.cars.set_value(PER_CAR.key, 0)
        self.assertEqual(self.degrees, 700)
        fresh = CarRotation(self.profiles, QSettings(os.path.join(os.path.dirname(self.prefs), "novo.ini"), QSettings.Format.IniFormat))
        self.assertFalse(fresh.on)

    def test_closing_the_app(self):
        self.connect_base()
        m = self.drive_le_mans()
        m.put(LMU_CAR + 184, "3d", 0.0, 0.0, -60.0)
        self.watcher.read()
        self.cars.close()                                              # no meio da curva, a direção daria um salto
        self.assertEqual(self.degrees, 540)
        m.put(LMU_CAR + 184, "3d", 0.0, 0.0, 0.0)
        self.watcher.read()
        self.cars.close()
        self.assertEqual(self.degrees, 900)

    def test_the_simulated_base_saves_nothing(self):
        self.board.connect_transport(DemoTransport(), demo=True)
        self.assertTrue(wait_for(lambda: DEGREES in self.board.values))
        self.drive_le_mans()
        self.board.set_value(DEGREES, 700)
        self.assertFalse(wait_for(lambda: self.store.cars, 0.15))
        self.assertEqual(self.degrees, 700)

    def test_strange_files(self):
        for cars, expected in ((None, {}), ([1], {}), ({"ace": {"A": 540, "B": "x", "C": 9, "D": True}, "lmu": 3}, {"ace": {"A": 540}, "lmu": {}})):
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "cars": cars, "profiles": []}, f)
            self.assertEqual(ProfileStore(self.path).cars, expected)
        self.assertEqual(settings.DEGREES.min, 90)


if __name__ == "__main__":
    unittest.main()
