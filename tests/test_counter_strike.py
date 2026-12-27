import copy
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication

from ontrack import light_art, match_art
from ontrack.board import CONNECTED, Board
from ontrack.car_rotation import PER_CAR, CarRotation
from ontrack.devices.app_link import AppLink
from ontrack.devices.iflag import IFlagDevice
from ontrack.devices.light_link import LightLink
from ontrack.devices.rim import RimDevice
from ontrack.game_profiles import GameProfiles
from ontrack.games import GAMES, counter_strike, cs2_config
from ontrack.games.counter_strike import CounterStrike, Match
from ontrack.games.watcher import GameWatcher
from ontrack.lights import Lights
from ontrack.match_art import MatchArt
from ontrack.profiles import ProfileStore
from tests.test_devices import FakeRim
from tests.test_games import Pc
from tests.test_iflag import FakeIFlag
from tests.test_lights import Leds
from tests.test_shortcuts import wait_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ME, FRIEND = "76561198000000001", "76561198000000002"
RED, GREEN, WHITE, BLACK = light_art.RED, light_art.GREEN, light_art.WHITE, light_art.BLACK

# No formato dos exemplos das bibliotecas CounterStrike2GSI, csgogsi e cs2-gsi
MESSAGE = {
    "provider": {"name": "Counter-Strike 2", "appid": 730, "version": 14000, "steamid": ME, "timestamp": 1700000000},
    "map": {"mode": "competitive", "name": "de_dust2", "phase": "live", "round": 5, "team_ct": {"score": 3}, "team_t": {"score": 1}},
    "round": {"phase": "live"},
    "player": {
        "steamid": ME, "name": "alguém", "observer_slot": 0, "team": "CT", "activity": "playing",
        "state": {"health": 86, "armor": 93, "helmet": True, "flashed": 0, "smoked": 0, "burning": 0, "money": 3500, "round_kills": 1,
                  "round_killhs": 0, "equip_value": 5000},
        "weapons": {
            "weapon_0": {"name": "weapon_knife", "paintkit": "default", "type": "Knife", "state": "holstered"},
            "weapon_1": {"name": "weapon_usp_silencer", "type": "Pistol", "ammo_clip": 12, "ammo_clip_max": 12, "ammo_reserve": 24,
                         "state": "holstered"},
            "weapon_2": {"name": "weapon_ak47", "type": "Rifle", "ammo_clip": 21, "ammo_clip_max": 30, "ammo_reserve": 90, "state": "active"},
            "weapon_3": {"name": "weapon_flashbang", "type": "Grenade", "ammo_reserve": 2, "state": "holstered"}}},
}


def message(**changes) -> dict:
    """`round_bomb="planted"` troca `bomb` dentro de `round`, e assim por diante."""
    data = copy.deepcopy(MESSAGE)
    places = {"round": data["round"], "state": data["player"]["state"], "player": data["player"], "gun": data["player"]["weapons"]["weapon_2"]}
    for key, value in changes.items():
        place, name = key.split("_", 1)
        places[place][name] = value
    return data


def post(port: int, data, **headers) -> int:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("POST", "/", data if isinstance(data, bytes) else json.dumps(data).encode(), headers)
        return connection.getresponse().status
    finally:
        connection.close()


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])
    counter_strike.ADDRESS = "127.0.0.1", 0          # um endereço livre: o de verdade pode estar em uso neste PC


class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.reader = CounterStrike()
        self.addCleanup(self.reader.close)

    def say(self, data=None, **changes) -> Match | None:
        self.assertEqual(post(self.reader.port, data or message(**changes)), 200)
        return self.reader.read()

    def test_a_live_round(self):
        self.assertIsNone(self.reader.read())
        me = Match(playing=True, map="de_dust2", team="CT", health=86, armor=93, ammo=21, clip=30, reserve=90, kills=1)
        self.assertEqual(self.say(), me)
        as_text = json.loads(json.dumps(MESSAGE), parse_int=str)         # alguns exemplos trazem os números como texto
        self.assertEqual(self.say(as_text), me)

    def test_what_happens_to_the_player(self):
        now = self.say(state_flashed=255, state_burning=180, round_bomb="planted", gun_state="reloading", state_round_kills=3)
        self.assertEqual((now.flashed, now.burning, now.bomb, now.ammo, now.kills), (255, 180, True, 21, 3))
        knife = self.say(gun_state="holstered")
        self.assertEqual((knife.ammo, knife.clip, knife.health), (0, 0, 86))

    def test_the_end_of_the_round(self):
        won = lambda team, winner: self.say(player_team=team, round_phase="over", round_win_team=winner).won
        self.assertEqual([won("CT", "CT"), won("CT", "T"), won("T", "T"), won("T", "CT")], [True, False, True, False])
        self.assertIsNone(self.say(round_win_team="CT").won)             # o round já recomeçou
        self.assertFalse(self.say(round_phase="over", round_bomb="planted").bomb)

    def test_watching_someone_else(self):
        self.say()
        friend = dict(player_steamid=FRIEND, state_health=100, state_round_kills=4, state_flashed=255, state_burning=255)
        watching = self.say(**friend, round_bomb="planted")
        self.assertEqual(watching, Match(playing=True, map="de_dust2", team="CT", bomb=True))
        # O resultado é o do meu time, mesmo assistindo o outro
        self.assertFalse(self.say(**friend, player_team="T", round_phase="over", round_win_team="T").won)
        self.say({"provider": MESSAGE["provider"], "player": {"steamid": ME, "activity": "menu"}})
        self.assertEqual(self.say(**friend, round_phase="over", round_win_team="T"), Match(playing=True, map="de_dust2"))

    def test_the_menu(self):
        self.assertEqual(self.say({"provider": MESSAGE["provider"], "player": {"steamid": ME, "activity": "menu"}}), Match())
        workshop = message()
        workshop["map"]["name"] = "workshop/2126169449/de_mirage"
        self.assertEqual(self.say(workshop).map, "de_mirage")

    def test_strange_messages(self):
        me = self.say()
        for data in (b"", b"{", b"\xff\xfe", b"[]", b"3", b"[" * 100000):
            try:
                self.assertNotEqual(post(self.reader.port, data), 200, data[:9])
            except (http.client.HTTPException, OSError):
                pass                                                     # a conexão cai: o jogo tenta de novo
        self.assertEqual(post(self.reader.port, MESSAGE, Origin="https://exemplo.com"), 400)       # uma página do navegador
        self.assertEqual(post(self.reader.port, b"", **{"Content-Length": str(1 << 30)}), 400)
        self.assertIs(self.reader.read(), self.reader.read())
        self.assertEqual(self.reader.read(), me)
        for odd in ({"map": 3}, {"map": {"name": None}, "player": [], "round": "x"}, {**MESSAGE, "player": {"steamid": ME, "team": [], "weapons": {"weapon_0": 7}, "state": {
                "health": None, "armor": "x", "flashed": 9e99, "burning": -4, "round_kills": float("inf")}}}):
            self.assertIsInstance(self.say(odd), Match)
        self.assertEqual((self.reader.read().health, self.reader.read().flashed, self.reader.read().burning), (0, 255, 0))
        self.assertEqual(self.say(), me)

    def test_one_connection_for_many_messages(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.reader.port, timeout=5)
        self.addCleanup(connection.close)
        start = time.monotonic()
        for health in range(100, 0, -1):
            connection.request("POST", "/", json.dumps(message(state_health=health)))
            answer = connection.getresponse()
            answer.read()
            self.assertEqual((answer.status, self.reader.read().health), (200, health))
        self.assertLess(time.monotonic() - start, 5)

    def test_silence_means_it_stopped(self):
        old, counter_strike.SILENCE_S = counter_strike.SILENCE_S, 0.05
        self.addCleanup(setattr, counter_strike, "SILENCE_S", old)
        self.say()
        time.sleep(0.1)
        self.assertIsNone(self.reader.read())

    def test_the_address(self):
        old = counter_strike.ADDRESS
        self.addCleanup(setattr, counter_strike, "ADDRESS", old)
        counter_strike.ADDRESS = "127.0.0.1", self.reader.port
        with self.assertRaises(OSError):                                 # já tem alguém escutando nele
            CounterStrike()
        with socket.create_connection(counter_strike.ADDRESS):           # uma conexão parada não segura o fechamento
            start = time.monotonic()
            self.reader.close()
            self.assertLess(time.monotonic() - start, 1)
        again = CounterStrike()
        self.addCleanup(again.close)
        self.assertEqual(post(again.port, MESSAGE), 200)


class ConfigTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.steam, self.other = os.path.join(folder.name, "Steam"), os.path.join(folder.name, "Jogos", "SteamLibrary")
        os.makedirs(os.path.join(self.steam, "steamapps"))
        listed = "\n".join(f'\t"{i}"\n\t{{\n\t\t"path"\t\t"{p}"\n\t}}'.replace("\\", "\\\\") for i, p in enumerate((self.steam, self.other)))
        with open(os.path.join(self.steam, "steamapps", "libraryfolders.vdf"), "w", encoding="utf-8") as f:
            f.write(f'"libraryfolders"\n{{\n{listed}\n}}\n')

    def install(self, library, manifest=True) -> str:
        cfg = os.path.join(library, "steamapps", cs2_config.FOLDER)
        os.makedirs(cfg)
        if manifest:
            open(os.path.join(library, "steamapps", "appmanifest_730.acf"), "w").close()
        return cfg

    def test_finding_the_game(self):
        self.assertIsNone(cs2_config.folder(self.steam))
        self.install(self.steam, manifest=False)                         # o que sobrou de quando ele ficava neste disco
        self.assertIsNone(cs2_config.folder(self.steam))
        cfg = self.install(self.other)
        self.assertEqual(cs2_config.folder(self.steam), cfg)
        self.assertIsNone(cs2_config.folder(os.path.join(self.steam, "nada")))

    def test_putting_and_removing_the_file(self):
        cfg = self.install(self.steam)
        mine = os.path.join(cfg, "autoexec.cfg")
        with open(mine, "w") as f:
            f.write("sensitivity 1")
        self.assertFalse(cs2_config.is_on(cfg))
        cs2_config.turn_on(cfg)
        self.assertTrue(cs2_config.is_on(cfg))
        self.assertEqual(sorted(os.listdir(cfg)), ["autoexec.cfg", "gamestate_integration_ontrack.cfg"])
        with open(os.path.join(cfg, cs2_config.NAME), "a") as f:         # de outra versão, ou mexido à mão
            f.write("//")
        self.assertFalse(cs2_config.is_on(cfg))
        cs2_config.turn_on(cfg)
        self.assertTrue(cs2_config.is_on(cfg))
        cs2_config.turn_off(cfg)
        cs2_config.turn_off(cfg)
        self.assertEqual(os.listdir(cfg), ["autoexec.cfg"])
        with open(mine) as f:
            self.assertEqual(f.read(), "sensitivity 1")

    def test_the_file(self):
        words = cs2_config.TEXT.split()
        self.assertEqual((words.count("{"), words.count("}"), cs2_config.TEXT.count('"') % 2), (2, 2, 0))
        self.assertIn('"http://127.0.0.1:37730"', words)
        for part in ("provider", "map", "round", "player_id", "player_state", "player_weapons"):
            self.assertIn(f'"{part}"', words)
        self.assertNotIn("allplayers", cs2_config.TEXT)                  # nada além do que as luzes usam


class ArtTest(unittest.TestCase):
    BASE = Match(playing=True, map="de_dust2", team="CT", health=86, ammo=30, clip=30, kills=0)

    def setUp(self):
        self.art, self.now = MatchArt(), 1000.0
        self.see()

    def see(self, after=0.0, **changes):
        """O aro e o iFlag, `after` segundos depois da mudança."""
        m = Match(**{**vars(self.BASE), **changes})
        self.art.draw(m, self.now)
        bar, panel = self.art.draw(m, self.now + after)
        self.assertEqual((len(bar), len(panel)), (30, 192))
        return bar, panel

    @staticmethod
    def count(colors):
        return sum(any(colors[i:i + 3]) for i in range(0, len(colors), 3))

    def test_health(self):
        panels = {h: self.see(health=h)[1] for h in range(101)}
        self.assertEqual(len(set(panels.values())), 101)
        self.assertEqual(self.count(panels[0]), 0)
        color = lambda h: max(panels[h][i:i + 3] for i in range(0, 192, 3))
        self.assertEqual((color(100)[0], color(100)[1], color(20), color(1)), (0, 255, RED, RED))
        reds = [match_art.health_color(h)[0] for h in range(101)]
        self.assertEqual(reds, sorted(reds, reverse=True))
        self.assertEqual(self.see(health=130)[1], panels[100])

    def test_ammo(self):
        bar = lambda ammo, clip=30, after=0.0: self.see(after, ammo=ammo, clip=clip)[0]
        self.assertEqual([self.count(bar(a)) for a in (30, 28, 27, 16, 15, 8)], [10, 10, 9, 6, 5, 3])
        self.assertEqual([bar(a) for a in (30, 8)], [light_art.AMBER * 10, light_art.AMBER * 3 + BLACK * 7])
        blinking = lambda ammo, clip=30: {bar(ammo, clip, t / 100) for t in range(0, 60, 5)}
        self.assertEqual(blinking(7), {RED * 3 + BLACK * 7, BLACK * 10})
        self.assertEqual(blinking(0), {RED * 10, BLACK * 10})
        self.assertEqual(blinking(1, 5), {RED * 2 + BLACK * 8, BLACK * 10})        # a AWP
        for clip in (0, 1):                                              # faca, granada e zeus
            self.assertEqual(blinking(0, clip), {BLACK * 10})
        self.assertEqual(self.see(health=0)[0], BLACK * 10)

    def test_a_kill(self):
        calm = self.see()
        skull = light_art.paint(match_art.SKULL, WHITE)
        self.assertEqual(self.see(0.2, kills=1)[1], skull)
        self.assertNotEqual(self.see(0.2, kills=1)[0], calm[0])
        self.assertEqual(self.see(1.0, kills=1), calm)
        self.now += 10
        self.assertEqual(self.see(0.1, kills=0), calm)                   # outro round
        self.assertEqual(self.see(0.1, kills=None, health=0)[1], BLACK * 64)       # morreu, e assiste quem já tem três
        self.assertEqual(self.see(0.1, kills=3), calm)                   # voltou: estas não são novas
        self.assertEqual(self.see(0.1, kills=4)[1], skull)
        self.assertEqual(self.see(0.1, kills=5, won=True)[1], skull)     # a que acaba o round
        self.assertEqual(self.see(1.0, kills=5, won=True)[1], GREEN * 64)

    def test_opening_the_app_in_the_middle_of_a_round(self):
        self.art = MatchArt()
        calm = self.see()
        self.art = MatchArt()
        self.assertEqual(self.see(0.1, kills=3), calm)

    def test_the_bomb(self):
        calm = self.see()
        on = lambda after: self.see(after, bomb=True) == (RED * 10, RED * 64)
        first, later = ([on(t / 100) for t in range(a, a + 100, 5)] for a in (2, 1002))
        self.assertEqual((sum(first), sum(later)), (11, 3))              # avisa, e depois deixa ver a vida
        self.assertEqual(self.see(10.5, bomb=True), calm)
        self.assertEqual(self.see(10.05, bomb=True, health=0, kills=None), (RED * 10, RED * 64))
        self.assertEqual(self.see(10.5, bomb=True, health=0, kills=None), (BLACK * 10, BLACK * 64))

    def test_the_result(self):
        self.assertEqual(self.see(1.0, won=True), (GREEN * 10, GREEN * 64))
        self.assertEqual(self.see(6.0, won=True), self.see())
        self.now += 100
        self.assertEqual(self.see(1.0, won=False, health=0, kills=None), (RED * 10, RED * 64))
        self.see()
        self.now += 100
        rising = [self.count(self.see(t / 100, won=False)[1]) for t in range(0, 40, 5)]
        self.assertEqual((rising, rising[-1]), (sorted(rising), 64))

    def test_fire_and_flash(self):
        calm, fire = self.see(), {self.see(t / 10, burning=255) for t in range(10)}
        self.assertGreater(len(fire), 5)
        for bar, panel in fire:
            self.assertEqual(self.count(bar), 10)
            self.assertTrue(20 < self.count(panel) < 64)
        self.assertEqual(self.see(flashed=255), (WHITE * 10, WHITE * 64))
        self.assertEqual(self.see(flashed=255, burning=255, bomb=True), (WHITE * 10, WHITE * 64))
        light = [sum(self.see(flashed=f)[1]) for f in (255, 180, 90, 20, 0)]
        self.assertEqual(light, sorted(set(light), reverse=True))        # some junto com o efeito
        self.assertEqual(self.see(), calm)

    def test_the_menu(self):
        self.assertEqual(self.art.draw(Match(), self.now), (None, None))


class LightsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.prefs = QSettings(os.path.join(folder.name, "prefs.ini"), QSettings.Format.IniFormat)
        self.pc = Pc()
        self.watcher = GameWatcher(None, self.pc.running, self.pc.open)
        rim, flag = FakeRim(), FakeIFlag()
        self.leds = {"aro": Leds(10, rim), "iflag": Leds(64, flag)}
        self.rim = RimDevice(link=lambda parent: AppLink(parent, lambda: rim))
        self.iflag = IFlagDevice(link=lambda parent: AppLink(parent, lambda: flag))
        self.lights = Lights(self.watcher, self.rim, self.iflag, self.prefs,
                             make_link=lambda device, parent: LightLink(parent, self.leds[device.known.key].open))
        for thing in (self.watcher, self.iflag, self.rim):
            self.addCleanup(thing.close)
        self.pc.names.add("cs2.exe")
        self.watcher.scan()

    def say(self, **changes):
        self.assertEqual(post(self.watcher._reader.port, message(**changes)), 200)

    def shows(self, bar=None, panel=None):
        return wait_for(lambda: bar in (None, self.leds["aro"].shown) and panel in (None, self.leds["iflag"].shown))

    def test_from_the_message_to_the_leds(self):
        for d in (self.rim, self.iflag):
            d.set_present(True)
        self.assertTrue(wait_for(lambda: self.rim.state == self.iflag.state == CONNECTED))
        self.assertEqual(self.watcher.game.name, "Counter-Strike 2")
        self.assertEqual([lamp.status for lamp in self.lights.lamps], ["Com o OnTrack, esperando a partida"] * 2)
        self.say()
        self.assertTrue(self.shows(light_art.AMBER * 7 + BLACK * 3, match_art.life(86)))
        self.assertTrue(wait_for(lambda: [lamp.status for lamp in self.lights.lamps] == ["Com o OnTrack"] * 2))
        self.say(state_flashed=255)
        self.assertTrue(self.shows(WHITE * 10, WHITE * 64))
        self.say(state_round_kills=2)
        self.assertTrue(self.shows(panel=light_art.paint(match_art.SKULL, WHITE)))
        self.assertTrue(self.shows(panel=match_art.life(86)))
        self.assertEqual(post(self.watcher._reader.port, {"provider": MESSAGE["provider"]}), 200)       # saiu da partida
        self.assertTrue(wait_for(lambda: not any(leds.active for leds in self.leds.values())))
        self.say()
        self.assertTrue(self.shows(panel=match_art.life(86)))
        self.pc.names.clear()
        self.watcher.scan()
        self.assertEqual((self.watcher.game, self.watcher.telemetry, self.lights.bar), (None, None, None))
        self.assertTrue(wait_for(lambda: not any(leds.active for leds in self.leds.values())))

    def test_the_rotation_of_each_car_ignores_it(self):
        store = ProfileStore(os.path.join(self.folder, "perfis.json"))
        cars = CarRotation(GameProfiles(self.watcher, store, Board(), self.rim), self.prefs)
        cars.set_value(PER_CAR.key, 1)
        self.say()
        self.assertTrue(wait_for(lambda: self.watcher.telemetry))
        self.assertEqual((cars.car, cars._driving_fast()), (None, False))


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
    from ontrack.devices import hid_link, openffboard, usb
    from ontrack.games import counter_strike, cs2_config, watcher
    from ontrack.ui import window
    from tests import test_games
    from tests.test_counter_strike import message, post
    openffboard.list_ports = lambda: []                  # sem tocar no que estiver ligado neste PC
    usb.is_present = lambda *_: False
    hid_link.open_channel = lambda *_: None
    counter_strike.ADDRESS = "127.0.0.1", 0
    game_folder = None
    cs2_config.folder = lambda: game_folder
    data = tempfile.mkdtemp()
    window.data_dir = lambda: data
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
    page, live, card = win.games_page, win.games_page.live, win.games_page.cs2
    out = {"no_game": [card.status.text(), card.button.isVisible()]}
    game_folder = tempfile.mkdtemp()
    win.nav_buttons["inicio"].click()
    win.nav_buttons["jogos"].click()
    out["found"] = [card.button.text(), card.button.isVisible()]
    card.button.click()
    out["put"] = [card.button.text(), os.listdir(game_folder), "sempre que" in card.status.text()]
    pc.names.add("cs2.exe")
    win.games.scan()
    out["waiting"] = [live.name_lbl.text(), live.state_lbl.text(), live.match.isVisible(), "abra de novo" in card.status.text()]
    say = lambda **changes: post(win.games._reader.port, message(**changes))
    say()
    wait(lambda: live.match.isVisible())
    m = live.match
    tiles = lambda: [t.value.text() for t in (m.health, m.armor, m.ammo, m.kills)]
    out["live"] = [live.state_lbl.text(), live.text_lbl.text(), tiles(), m.ammo.unit.text(), live.live.isVisible(), live.notice_lbl.isVisible(),
                   "sempre que" in card.status.text()]
    say(round_bomb="planted", player_steamid="outro")
    wait(lambda: live.notice_lbl.isVisible())
    out["watching"] = [live.notice_lbl.text(), tiles()]
    say(round_phase="over", round_win_team="CT")
    wait(lambda: live.notice_lbl.text() != "Bomba plantada")
    out["over"] = live.notice_lbl.text()
    page.lights.grab()
    pc.names, pc.maps = {"le mans ultimate.exe"}, test_games.lmu()
    win.games.scan()
    wait(lambda: live.live.isVisible())
    out["a_race"] = [live.match.isVisible(), live.notice_lbl.isVisible(), live.gear.value.text()]
    card.button.click()
    out["removed"] = [card.button.text(), os.listdir(game_folder)]
    os.rmdir(game_folder)
    card.button.click()
    out["refused"] = "não deixou" in card.status.text()
    win.close()
    print(json.dumps(out, ensure_ascii=False))
""")


class WindowTest(unittest.TestCase):
    def test_the_screen(self):
        r = subprocess.run([sys.executable, "-c", WINDOW], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), {
            "no_game": ["Não encontrei o Counter-Strike 2 na Steam deste PC.", False],
            "found": ["Colocar arquivo", True],
            "put": ["Tirar arquivo", ["gamestate_integration_ontrack.cfg"], True],
            "waiting": ["Counter-Strike 2", "Esperando a telemetria", False, True],
            "live": ["Na partida", "de_dust2  ·  CT", ["86", "93", "21", "1"], "de 30, mais 90", False, False, True],
            "watching": ["Bomba plantada", ["—"] * 4],
            "over": "Round ganho",
            "a_race": [False, False, "7"],
            "removed": ["Colocar arquivo", []],
            "refused": True,
        })
        self.assertEqual(r.stderr.strip(), "")


if __name__ == "__main__":
    unittest.main()
