import json
import mmap
import os
import struct
import subprocess
import sys
import tempfile
import textwrap
import unittest
import uuid

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from ontrack import settings
from ontrack.board import CONNECTED, Board
from ontrack.demo import DemoTransport
from ontrack.devices.app_link import AppLink
from ontrack.devices.rim import RimDevice
from ontrack.game_profiles import GameProfiles
from ontrack.games import GAMES, programs, readers
from ontrack.games.memory import Memory
from ontrack.games.readers import Telemetry
from ontrack.games.watcher import GameWatcher
from ontrack.profiles import ProfileStore
from tests.test_devices import FakeRim
from tests.test_shortcuts import wait_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BY_KEY = {g.key: g for g in GAMES}
POWER, DEGREES = settings.POWER.key, settings.DEGREES.key


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


class FakeMemory(Memory):
    """O mapa de um jogo de mentira."""

    def __init__(self, size: int):
        self._view = self._handle = None
        self._data = bytearray(size)
        self.closed = False

    def put(self, offset: int, layout: str, *values):
        struct.pack_into("<" + layout, self._data, offset, *values)

    def text(self, offset: int, value: str, encoding: str = "utf-8"):
        raw = value.encode(encoding)
        self._data[offset:offset + len(raw)] = raw

    def raw(self, offset, size):
        return bytes(self._data[offset:offset + size])

    def close(self):
        self.closed = True


# As posições abaixo saíram dos arquivos de cada jogo, passados por um compilador C++: são a conferência dos leitores.

def evo():
    physics, graphics, static = FakeMemory(4096), FakeMemory(8192), FakeMemory(4096)
    physics.put(16, "iiff", 5, 7210, 0.1, 201.6)          # marcha (0 ré, 1 neutro), giro, volante, velocidade
    physics.put(588, "i", 8000)
    graphics.put(4, "i", 2)
    graphics.text(3086, "Porsche 992 GT3 R")
    static.text(136, "Mount Panorama")
    static.text(169, "GP")
    return {"Local\\acevo_pmf_physics": physics, "Local\\acevo_pmf_graphics": graphics, "Local\\acevo_pmf_static": static}


def ac():
    physics, graphics, static = FakeMemory(4096), FakeMemory(4096), FakeMemory(4096)
    physics.put(16, "iiff", 0, 1500, 0.0, 4.0)
    graphics.put(4, "i", 2)
    graphics.put(268, "i", 2)
    static.put(412, "i", 8500)
    static.text(68, "ks_ferrari_488_gt3", "utf-16-le")
    static.text(134, "ks_nurburgring", "utf-16-le")
    static.text(524, "layout_gp_a", "utf-16-le")
    return {"Local\\acpmf_physics": physics, "Local\\acpmf_graphics": graphics, "Local\\acpmf_static": static}


LMU_CAR, LMU_SCORE = 128464 + 4 + 1888 * 3, 1632 + 560 + 584 * 5       # o jogador é o carro 3 numa lista e o 5 na outra


def lmu():
    m = FakeMemory(324824)
    m.text(1632, "Circuit de la Sarthe")
    m.put(1632 + 104, "i", 30)
    m.put(1632 + 108, "Bb3bBB?", 5, 0, 11, 11, 11, 0, 0, True)
    m.put(128464, "BB?", 30, 3, True)
    m.text(LMU_CAR + 32, "Ferrari 499P #51")
    m.text(LMU_CAR + 96, "Circuit de la Sarthe")
    m.put(LMU_CAR + 184, "3d", 0.0, 0.0, -80.0)
    m.put(LMU_CAR + 352, "id", 7, 7654.4)
    m.put(LMU_CAR + 532, "d", 8200.0)
    m.put(LMU_SCORE + 196, "?b", True, 0)
    return {"LMU_Data": m}


def ams2():
    m = FakeMemory(20700)
    m.put(0, "I", 14)
    m.put(8, "I", 2)
    m.text(6444, "Stock Car Pro Series")
    m.text(6576, "Interlagos")
    m.text(6640, "Grand Prix")
    m.put(6848, "3f", 50.0, 6100.0, 6800.0)
    m.put(6876, "i", 4)
    return {"$pcars2$": m}


def ets2():
    m = FakeMemory(32 * 1024)
    m.put(0, "?", True)
    m.put(40, "I", 12)
    m.put(504, "2i", 11, 9)                                # a marcha do câmbio e a que aparece no painel
    m.put(740, "f", 2100.0)
    m.put(948, "2f", 22.5, 1400.0)
    m.text(2364, "Scania")
    m.text(2492, "S")
    return {"Local\\SCSTelemetry": m}


SESSION = """---
WeekendInfo:
 TrackName: spa up
 TrackDisplayName: Circuit de Spa-Francorchamps
 TrackConfigName: Grand Prix Pits
DriverInfo:
 DriverCarIdx: 1
 DriverCarRedLine: 9250.000
 Drivers:
 - CarIdx: 0
   UserName: Pace Car
   CarScreenName: safety pcporsche911cup
 - CarIdx: 1
   UserName: Fulano
   CarScreenName: "Porsche 911 GT3 R (992)"
 - CarIdx: 10
   CarScreenName: Outro
...
"""


class IRacingMemory(FakeMemory):
    VARS = (("SessionFlags", 3, "I"), ("IsOnTrack", 1, "?"), ("RPM", 4, "f"), ("Gear", 2, "i"), ("Speed", 4, "f"))
    HEADERS, TEXT, BUFFERS = 200, 2000, (10000, 11000, 12000)

    def __init__(self):
        super().__init__(16384)
        self.text(self.TEXT, SESSION, "cp1252")
        self.put(0, "10i", 2, 1, 60, 7, 4000, self.TEXT, len(self.VARS), self.HEADERS, 3, 64)
        for i, (name, kind, _) in enumerate(self.VARS):
            self.put(self.HEADERS + 144 * i, "3i", kind, 8 * i, 1)
            self.text(self.HEADERS + 144 * i + 16, name)

    def write(self, buffer: int, tick: int, *values):
        self.put(48 + 16 * buffer, "2i", tick, self.BUFFERS[buffer])
        for i, ((_, _, layout), value) in enumerate(zip(self.VARS, values)):
            self.put(self.BUFFERS[buffer] + 8 * i, layout, value)


def iracing():
    m = IRacingMemory()
    m.write(0, 100, 0, True, 5000.0, 3, 40.0)
    m.write(1, 102, 0x8 | 0x4, True, 7000.0, 4, 50.0)     # o mais novo
    m.write(2, 101, 0, True, 6000.0, 3, 45.0)
    return {"Local\\IRSDKMemMapFileName": m}


def read(key: str, maps: dict) -> Telemetry | None:
    return BY_KEY[key].reader(maps.__getitem__).read()


class ReadersTest(unittest.TestCase):
    def test_each_game(self):
        for key, maps, expected in (
                ("ace", evo(), Telemetry(True, 7210, 8000, 4, 201.6, "", "Porsche 992 GT3 R", "Mount Panorama, GP")),
                ("ac", ac(), Telemetry(True, 1500, 8500, -1, 4.0, readers.YELLOW, "ks_ferrari_488_gt3", "ks_nurburgring, layout_gp_a")),
                ("lmu", lmu(), Telemetry(True, 7654, 8200, 7, 288.0, "", "Ferrari 499P #51", "Circuit de la Sarthe")),
                ("ams2", ams2(), Telemetry(True, 6100, 6800, 4, 180.0, "", "Stock Car Pro Series", "Interlagos, Grand Prix")),
                ("ets2", ets2(), Telemetry(True, 1400, 2100, 9, 81.0, "", "Scania S", "")),
                ("iracing", iracing(), Telemetry(True, 7000, 9250, 4, 180.0, readers.YELLOW, "Porsche 911 GT3 R (992)",
                                                 "Circuit de Spa-Francorchamps, Grand Prix Pits"))):
            with self.subTest(key):
                got = read(key, maps)
                self.assertAlmostEqual(got.speed, expected.speed, places=3)
                self.assertEqual(Telemetry(**{**vars(got), "speed": expected.speed}), expected)

    def test_flags_and_state_of_evo_and_ams2(self):
        maps = evo()
        graphics = maps["Local\\acevo_pmf_graphics"]
        for mine, everyone, expected in ((0, 5, readers.YELLOW), (4, 5, readers.BLUE), (8, 0, readers.CHECKERED), (0, 0, ""), (77, 0, "")):
            graphics.put(2404, "2i", mine, everyone)
            self.assertEqual(read("ace", maps).flag, expected)
        graphics.put(4, "i", 3)                            # pausa
        self.assertFalse(read("ace", maps).driving)
        maps = ams2()
        for color, expected in ((7, readers.YELLOW), (2, readers.BLUE), (11, readers.CHECKERED), (0, "")):
            maps["$pcars2$"].put(6800, "I", color)
            self.assertEqual(read("ams2", maps).flag, expected)

    def test_le_mans_flags(self):
        maps = lmu()
        m = maps["LMU_Data"]
        m.put(LMU_SCORE + 504, "B", 6)
        self.assertEqual(read("lmu", maps).flag, readers.BLUE)
        m.put(1632 + 111, "b", 1)                          # amarela no segundo setor
        self.assertEqual(read("lmu", maps).flag, readers.YELLOW)
        for phase, expected in ((6, readers.YELLOW), (7, readers.RED), (8, readers.CHECKERED)):
            m.put(1632 + 108, "B", phase)
            self.assertEqual(read("lmu", maps).flag, expected)
        m.put(1632 + 108, "B", 5)
        m.put(LMU_SCORE + 103, "b", 1)                     # você terminou, os outros não
        self.assertEqual(read("lmu", maps).flag, readers.CHECKERED)

    def test_le_mans_out_of_the_car(self):
        maps = lmu()
        maps["LMU_Data"].put(LMU_SCORE + 197, "b", 1)      # a IA dirigindo
        self.assertFalse(read("lmu", maps).driving)
        maps["LMU_Data"].put(128464, "BB?", 30, 3, False)
        self.assertEqual(read("lmu", maps), Telemetry(track="Circuit de la Sarthe"))

    def test_iracing_follows_the_session(self):
        maps = iracing()
        m = maps["Local\\IRSDKMemMapFileName"]
        reader = readers.IRacing(maps.__getitem__)
        self.assertEqual(reader.read().max_rpm, 9250)
        m.text(m.TEXT, SESSION.replace("9250.000", "7100.000"), "cp1252")
        self.assertEqual(reader.read().max_rpm, 9250)      # o texto só vale quando o jogo avisa
        m.put(12, "i", 8)
        self.assertEqual(reader.read().max_rpm, 7100)
        m.put(4, "i", 0)
        self.assertIsNone(reader.read())

    def test_unknown_versions_are_refused(self):
        old = ams2()
        old["$pcars2$"].put(0, "I", 5)
        self.assertIsNone(read("ams2", old))
        other = ets2()
        other["Local\\SCSTelemetry"].put(40, "I", 11)
        self.assertIsNone(read("ets2", other))


class WindowsTest(unittest.TestCase):
    def test_reads_a_real_map_and_never_creates_one(self):
        name = f"Local\\OnTrackTest-{uuid.uuid4()}"
        with self.assertRaises(OSError):
            Memory(name)
        with self.assertRaises(OSError):                   # a tentativa não deixou nada no lugar
            Memory(name)
        with mmap.mmap(-1, 5000, tagname=name) as game:
            game[4092:4100] = struct.pack("<2i", 7, 8)
            memory = Memory(name)
            self.assertEqual(memory.get("2i", 4092), (7, 8))
            game[4092:4096] = struct.pack("<i", 9)
            self.assertEqual((memory.get("i", 4092), memory.raw(4096, 4)), ((9,), b"\x08\0\0\0"))
            with self.assertRaises(struct.error):          # fora do mapa: erro, e não uma queda
                memory.get("i", 9000)
            memory.close()

    def test_lists_open_programs(self):
        self.assertIn(os.path.basename(sys._base_executable).lower(), programs.running())


class Pc:
    """Os programas abertos e a memória de cada jogo."""

    def __init__(self):
        self.names, self.maps = {"explorer.exe"}, {}

    def running(self):
        return set(self.names)

    def open(self, name):
        if name not in self.maps:
            raise FileNotFoundError(name)
        return self.maps[name]


class WatcherTest(unittest.TestCase):
    def setUp(self):
        self.pc = Pc()
        self.watcher = GameWatcher(None, self.pc.running, self.pc.open)
        self.addCleanup(self.watcher.close)
        self.games, self.read = [], []
        self.watcher.game_changed.connect(lambda g: self.games.append(g and g.key))
        self.watcher.telemetry_changed.connect(self.read.append)

    def test_from_the_game_opening_to_closing(self):
        self.watcher.start()
        self.assertEqual((self.games, self.watcher.game), ([], None))
        self.pc.names.add("le mans ultimate.exe")
        self.watcher.scan()                                # abriu, e ainda não publicou nada
        self.assertEqual((self.games, self.watcher.telemetry), (["lmu"], None))
        self.pc.maps = lmu()
        self.watcher.scan()
        self.assertTrue(wait_for(lambda: self.read))
        self.assertEqual(self.read[0].rpm, 7654)
        count = len(self.read)
        self.watcher.read()                                # nada mudou: ninguém é avisado
        self.assertEqual(len(self.read), count)
        self.pc.names.discard("le mans ultimate.exe")
        self.watcher.scan()
        self.assertEqual((self.games, self.read[-1], self.pc.maps["LMU_Data"].closed), (["lmu", None], None, True))

    def test_a_second_game_waits_for_the_first(self):
        self.pc.names.add("ams2avx.exe")
        self.watcher.scan()
        self.pc.names.add("assettocorsaevo.exe")
        self.watcher.scan()
        self.assertEqual(self.games, ["ams2"])
        self.pc.names.discard("ams2avx.exe")
        self.watcher.scan()
        self.assertEqual(self.games, ["ams2", "ace"])      # direto de um para o outro

    def test_a_map_that_is_too_small_is_not_telemetry(self):
        self.pc.names.add("eurotrucks2.exe")
        self.pc.maps = {"Local\\SCSTelemetry": FakeMemory(100)}
        self.pc.maps["Local\\SCSTelemetry"].put(40, "I", 12)
        self.watcher.scan()
        self.watcher.read()
        self.assertIsNone(self.watcher.telemetry)

    def test_closes_what_it_opened_when_a_map_is_missing(self):
        maps = evo()
        del maps["Local\\acevo_pmf_static"]
        self.pc.names.add("assettocorsaevo.exe")
        self.pc.maps = maps
        self.watcher.scan()
        self.assertEqual([m.closed for m in maps.values()], [True, True])


class StoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "p.json")
        self.store = ProfileStore(self.path)

    def test_the_link_follows_the_profile(self):
        self.store.put("GT3", {POWER: 1000})
        self.store.set_game("lmu", "GT3")
        self.store.set_game("ace", "GT3")
        self.store.set_game("ace", None)
        self.assertEqual(ProfileStore(self.path).games, {"lmu": "GT3"})
        self.store.rename("GT3", "Hypercar")
        self.assertEqual(ProfileStore(self.path).for_game("lmu").name, "Hypercar")
        self.store.delete("Hypercar")
        self.assertEqual((ProfileStore(self.path).games, self.store.for_game("lmu")), ({}, None))

    def test_strange_files(self):
        for games, expected in ((None, {}), (["x"], {}), ({"lmu": "Sumiu", "ace": "GT3", "ac": 3}, {"ace": "GT3"})):
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "games": games, "profiles": [{"name": "GT3"}]}, f)
            self.assertEqual(ProfileStore(self.path).games, expected)


class GameProfilesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = ProfileStore(os.path.join(folder.name, "p.json"))
        self.store.put("Hypercar", {POWER: 9000, DEGREES: 540}, {"bright": 70})
        self.pc = Pc()
        self.watcher = GameWatcher(None, self.pc.running, self.pc.open)
        self.board = Board()
        self.fake = FakeRim(bright=20)
        self.rim = RimDevice(link=lambda parent: AppLink(parent, lambda: self.fake))
        for thing in (self.watcher, self.rim):
            self.addCleanup(thing.close)
        self.addCleanup(self.board.disconnect)
        self.profiles = GameProfiles(self.watcher, self.store, self.board, self.rim)
        self.applied, self.notices = [], []
        self.profiles.applied.connect(self.applied.append)
        self.profiles.notice.connect(self.notices.append)

    def connect_base(self):
        self.board.connect_transport(DemoTransport())
        self.assertTrue(wait_for(lambda: self.board.state == CONNECTED and POWER in self.board.values))

    def connect_rim(self):
        self.rim.set_present(True)
        self.assertTrue(wait_for(lambda: self.rim.state == CONNECTED))

    def play(self, program="le mans ultimate.exe"):
        self.pc.names.add(program)
        self.watcher.scan()

    def quit(self):
        self.pc.names = set()
        self.watcher.scan()

    def test_enters_when_the_game_opens(self):
        self.connect_base()
        self.connect_rim()
        self.play()                                        # nenhum perfil escolhido: nada muda
        self.assertEqual((self.applied, self.board.values[POWER] == 9000), ([], False))
        self.quit()
        self.store.set_game("lmu", "Hypercar")
        self.play("ams2.exe")                              # outro jogo
        self.assertEqual(self.applied, [])
        self.quit()
        self.play()
        self.assertEqual((self.board.values[POWER], self.board.values[DEGREES]), (9000, 540))
        self.assertTrue(wait_for(lambda: self.fake.config["bright"] == 70))
        self.assertEqual((self.applied, self.store.active), (["Hypercar"], "Hypercar"))
        self.assertEqual([(n.value, n.note) for n in self.notices], [("Hypercar", "Le Mans Ultimate")])
        self.assertFalse(self.board.dirty)                 # ele entra de novo sozinho: não precisa gravar na placa
        self.board.set_value(POWER, 5000)                  # o que você muda durante o jogo fica
        self.watcher.scan()
        self.assertEqual((self.board.values[POWER], self.board.dirty), (5000, True))

    def test_devices_that_arrive_later(self):
        self.store.set_game("lmu", "Hypercar")
        self.play()
        self.assertEqual((self.applied, self.notices, self.store.active), ([], [], None))
        self.connect_base()
        self.assertTrue(wait_for(lambda: self.board.values.get(POWER) == 9000))
        self.connect_rim()
        self.assertTrue(wait_for(lambda: self.fake.config["bright"] == 70))
        self.assertEqual((len(self.applied), len(self.notices)), (2, 1))     # um aviso só por jogo
        self.rim.set_value("aro.0.bright", 33)
        self.assertTrue(wait_for(lambda: self.fake.config["bright"] == 33))
        self.rim.set_present(False)                        # mau contato: ele volta com os ajustes que tinha
        self.connect_rim()
        self.assertEqual((self.fake.config["bright"], len(self.applied)), (33, 2))

    def test_choosing_with_the_game_open_and_creating(self):
        self.connect_base()
        self.play()
        lmu_game = self.watcher.game
        self.profiles.choose(lmu_game, "Hypercar")
        self.assertEqual(self.board.values[POWER], 9000)
        self.board.set_value(POWER, 4000)
        self.profiles.create(lmu_game)
        self.assertEqual((self.store.games, self.store.get("Le Mans Ultimate").values[POWER]), ({"lmu": "Le Mans Ultimate"}, 4000))
        self.profiles.choose(lmu_game, None)
        self.assertEqual(self.store.games, {})
        self.assertEqual(self.board.values[POWER], 4000)   # soltar o jogo do perfil não mexe na base

    def test_the_simulated_base_is_left_alone(self):
        self.store.set_game("lmu", "Hypercar")
        self.play()
        self.board.connect_transport(DemoTransport(), demo=True)
        self.assertTrue(wait_for(lambda: self.board.state == CONNECTED))
        self.assertEqual(self.applied, [])


WINDOW = textwrap.dedent("""
    import json, os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QCoreApplication, QSettings, QStandardPaths
    from PySide6.QtWidgets import QApplication
    QStandardPaths.setTestModeEnabled(True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    QCoreApplication.setOrganizationName("OnTrackTest")
    QCoreApplication.setApplicationName("OnTrackTest")
    app = QApplication([])
    from ontrack.demo import DemoTransport
    from ontrack.devices import hid_link, openffboard, usb
    from ontrack.games import watcher
    from ontrack.ui import window
    from ontrack.ui.widgets import label
    from tests import test_games
    openffboard.list_ports = lambda: []                  # sem tocar no que estiver ligado neste PC
    usb.is_present = lambda *_: False
    hid_link.open_channel = lambda *_: None
    folder = tempfile.mkdtemp()
    window.data_dir = lambda: folder
    pc = test_games.Pc()
    class Watcher(watcher.GameWatcher):
        def __init__(self, parent):
            super().__init__(parent, pc.running, pc.open)
    window.GameWatcher = Watcher
    win = window.MainWindow()
    win.show()

    def wait(ready):
        end = time.monotonic() + 8
        while time.monotonic() < end and not ready():
            app.processEvents()
            time.sleep(0.005)

    win.nav_buttons["jogos"].click()
    page, live = win.games_page, win.games_page.live
    lmu, ets2 = page.cards[1], page.cards[5]
    items = lambda c: [c.combo.itemText(i) for i in range(c.combo.count()) if c.combo.itemText(i)]
    def pick(card, text):
        card.combo.setCurrentIndex(card.combo.findText(text))
        card.combo.activated.emit(card.combo.currentIndex())
    out = {"empty": [win.title_lbl.text(), live.name_lbl.text(), live.live.isVisible(), items(lmu)]}

    win.board.connect_transport(DemoTransport())
    wait(lambda: win.board.state == "connected" and test_games.DEGREES in win.board.values)
    out["base_on"] = items(lmu)
    pick(lmu, "Criar com os ajustes de agora")
    out["created"] = [items(lmu), lmu.combo.currentText(), ets2.combo.currentText()]
    win.board.set_value(test_games.DEGREES, 360)
    pc.names.add("le mans ultimate.exe")
    win.games.scan()
    out["waiting"] = [live.name_lbl.text(), live.state_lbl.text(), live.live.isVisible()]
    out["profile"] = [win.board.values[test_games.DEGREES] != 360, win.overlay.current.value, win.actions_bar.profile_lbl.text()]
    pc.maps = test_games.lmu()
    win.games.scan()
    wait(lambda: live.live.isVisible())
    out["live"] = [live.state_lbl.text(), live.text_lbl.text(), live.rpm.value.text(), live.rpm.unit.text(), live.gear.value.text(),
                   live.speed.value.text(), live.flag.value.text(), round(live.bar.level, 2)]
    pc.maps["LMU_Data"].put(1632 + 108, "B", 6)
    wait(lambda: live.flag.value.text() != "Nenhuma")
    out["flag"] = live.flag.value.text()
    pc.names, pc.maps = {"eurotrucks2.exe"}, {}
    win.games.scan()
    out["plugin"] = [live.name_lbl.text(), "scs-telemetry.dll" in live.text_lbl.text(), live.live.isVisible()]
    win._open_profiles()
    card = win.base_view.profiles.cards[0]
    out["chip"] = [w.text() for w in card.findChildren(type(label())) if w.text().startswith("Entra no")]
    win.base_view.profiles.store.delete("Le Mans Ultimate")
    win.nav_buttons["jogos"].click()
    out["deleted"] = [items(lmu), lmu.combo.currentText()]
    win.board.disconnect()
    win.close()
    out["closed"] = not win.isVisible()
    print(json.dumps(out, ensure_ascii=False))
""")


class WindowTest(unittest.TestCase):
    def test_games_screen(self):
        r = subprocess.run([sys.executable, "-c", WINDOW], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        new = "Criar com os ajustes de agora"
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), {
            "empty": ["Jogos", "Nenhum jogo aberto", False, ["Não trocar"]],
            "base_on": ["Não trocar", new],
            "created": [["Não trocar", "Le Mans Ultimate", new], "Le Mans Ultimate", "Não trocar"],
            "waiting": ["Le Mans Ultimate", "Esperando a telemetria", False],
            "profile": [True, "Le Mans Ultimate", "Perfil: Le Mans Ultimate"],
            "live": ["Na pista", "Ferrari 499P #51  ·  Circuit de la Sarthe", "7654", "de 8200 rpm", "7", "288", "Nenhuma", 0.93],
            "flag": "Amarela",
            "plugin": ["Euro Truck Simulator 2", True, False],
            "chip": ["Entra no Le Mans Ultimate"],
            "deleted": [["Não trocar", new], "Não trocar"],
            "closed": True,
        })
        self.assertEqual(r.stderr.strip(), "")


if __name__ == "__main__":
    unittest.main()
