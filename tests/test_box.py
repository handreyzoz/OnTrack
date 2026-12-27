import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from dataclasses import replace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from ontrack import box_control, box_keys, devices, settings
from ontrack.board import CONNECTED, Board
from ontrack.box_control import DEFAULTS, LIGHTS, NOTHING, SCENE, TUNE, BoxControl
from ontrack.broadcast.scenes import SCREENS
from ontrack.devices import box, hid_link, iflag, rim
from ontrack.devices.app_link import AppLink
from ontrack.devices.box import BoxDevice
from ontrack.devices.iflag import IFlagDevice
from ontrack.devices.rim import RimDevice
from ontrack.profiles import PROFILE, Profile, ProfileStore
from ontrack.rotation import KEY, Notice, Rotation
from ontrack.shortcuts import Shortcuts
from ontrack.ui import box_icons, screen_picture
from tests.test_devices import FakeRim
from tests.test_iflag import FakeIFlag
from tests.test_shortcuts import Base, FakeHotkeys, Prefs, pause, wait_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "firmware", "button-box", "src")
POWER, FX = settings.POWER.key, settings.FXRATIO.key


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


def source(name: str) -> str:
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        return f.read()


class FakeBox(FakeRim):
    """Uma button box no lugar do canal da hidapi."""

    def __init__(self, **config):
        super().__init__()
        self.config = {"encms": 50, "debounce": 5, "back": 10, "bright": 80, **config}
        self.info = {"fw": "1.3.0", "model": "box", "name": "OnTrack Box", "buttons": 18, "encoders": 2, "screen": 1, "keys": 18, "scenes": 5,
                     "boot": 1}
        self.keys = list(box_keys.DEFAULTS)

    def state(self, own=0, mode=1, btn=0):
        self.say({"state": {"btn": btn, "mode": mode, "own": own}})

    def use(self, *numbers):
        """Aperta e solta cada um, no modo OnTrack."""
        for n in numbers:
            self.state(1 << (n - 1))
            self.state()

    def write(self, data: bytes) -> int:
        seen = len(self.got)
        result = super().write(data)
        for m in self.got[seen:]:
            if "key" in m:
                index, self.keys[index] = box_keys.read(m["key"])
                self.say(m)
            if m.get("keys") == "default":
                self.keys = list(box_keys.DEFAULTS)
            if "keys" in (m.get("get"), *m):
                for i, key in enumerate(self.keys):
                    self.say(json.loads(box_keys.line(i, key)))
        return result

    @property
    def here(self) -> list[int]:
        return [m["app"] for m in self.got if "app" in m]


class SourceTest(unittest.TestCase):
    """O app e o firmware/button-box têm que dizer a mesma coisa."""

    def test_settings_are_the_ones_in_the_firmware(self):
        rows = re.findall(r'\{"(\w+)", &\w+, (\d+), (\d+), (\d+)\}', source("settings.cpp"))
        self.assertEqual({cmd: (int(low), int(high), int(default)) for cmd, low, high, default in rows},
                         {cmd: (p.min, p.max, p.default) for cmd, p in BoxDevice.PARAMS.items()})

    def test_usb_ids_mark_and_buttons(self):
        config = source("config.h")
        ids = dict(re.findall(r"#define USB_(VID|PID) (0x[0-9A-Fa-f]+)", config))
        ids["update"] = re.search(r"\.idProduct = (0x[0-9A-Fa-f]+)", source("../boot/boot.cpp")).group(1)
        self.assertEqual({k: int(v, 16) for k, v in ids.items()},
                         {"VID": devices.BOX.vid, "PID": devices.BOX.pid, "update": devices.BOX.update_pid})
        mark = int(re.search(r"APP_MAGIC = (0x[0-9A-Fa-f]+)", source("image.h")).group(1), 16)
        self.assertEqual(mark.to_bytes(4, "little"), devices.BOX.magic)
        pins = re.search(r"BUTTON_PINS\[\] = \{(.*?)\n\};", config, re.S).group(1)
        encoders = re.search(r"ENCODER_PINS\[\]\[2\] = \{(.*?)\n\};", config, re.S).group(1)
        count = len(re.findall(r"\bP[A-E]\d+\b", re.sub(r"//.*", "", pins)))
        turns = len(re.findall(r"\{P", encoders))
        self.assertEqual((count + 2 * turns, turns), (box.DEMO_INFO["buttons"], box.DEMO_INFO["encoders"]))
        self.assertIn(f'FW_VERSION "{box.DEMO_INFO["fw"]}"', config)

    def test_screen_keys(self):
        header, code = source("keys.h"), source("keys.cpp")
        kinds = re.findall(r"^  KEY_(\w+),", header, re.M)
        self.assertEqual(kinds, ["NONE", "GAME", "KEYBOARD", "MEDIA", "TUNE", "SCENE"])
        self.assertEqual((box_keys.NOTHING, box_keys.GAME, box_keys.KEYBOARD, box_keys.MEDIA, box_keys.TUNE, box_keys.SCENE), tuple(range(6)))
        self.assertIn(f"SCENE_COUNT = {len(SCREENS)};", header)
        for key in box_keys.SCENE_KEYS:          # o nome da tela cabe na tecla, e o ícone existe na placa
            self.assertEqual((box_keys.clean_name(key.name), key.icon in box_icons.ICONS), (key.name, True))
        rows = re.findall(r'\{"(\w+)", KEY_(\w+), (\w+), "([^"]+)"\}', code)
        self.assertEqual([box_keys.ScreenKey(icon, kinds.index(kind), int(value, 0), name) for icon, kind, value, name in rows],
                         list(box_keys.DEFAULTS))
        self.assertIn(f"KEY_PAGES = {len(box_keys.PAGES)}, KEYS_IN_PAGE = {box_keys.KEYS_IN_PAGE},", header)
        self.assertIn(f"KEY_NAME_MAX = {box_keys.NAME_BYTES};", header)
        titles = re.search(r"TITLES\[TAB_COUNT\] = \{([^}]*)\}", source("screen.cpp")).group(1)
        self.assertEqual(tuple(re.findall(r'"(\w+)"', titles)), screen_picture.TITLES)
        # a placa guarda o número do ícone: a ordem é a do app
        self.assertEqual(re.findall(r'^    \{"(\w+)", \d+\}', source("art.cpp"), re.M), list(box_icons.ICONS))
        self.assertLessEqual({k.icon for k in box_keys.DEFAULTS}, set(box_icons.ICONS))
        self.assertNotIn("{", "".join(box_icons.ICONS.values()))

    def test_forgets_the_app_later_than_it_repeats(self):
        limit = int(re.search(r"FORGET_MS = (\d+)", source("mode.cpp")).group(1))
        self.assertGreater(limit, 2 * BoxDevice.HERE_MS)

    def test_names(self):
        names = box.button_names(18, 2)
        self.assertEqual(len(names), 18)
        self.assertEqual((names[0], names[11], names[12], names[14], names[17]),
                         ("Botão 1", "Botão 12", "Encoder 1, clique", "Encoder 1, anti-horário", "Encoder 2, horário"))


class Rig(unittest.TestCase):
    """A button box, a base, o aro e o iFlag simulados."""

    def setUp(self):
        for patch in (mock.patch.object(hid_link, "RETRY_S", 0.02), mock.patch.object(BoxDevice, "HERE_MS", 40)):
            patch.start()
            self.addCleanup(patch.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "profiles.json")
        self.fake, self.fake_rim, self.fake_flag = FakeBox(), FakeRim(), FakeIFlag()
        self.box = BoxDevice(link=lambda parent: AppLink(parent, lambda: self.fake))
        self.rim = RimDevice(link=lambda parent: AppLink(parent, lambda: self.fake_rim))
        self.iflag = IFlagDevice(link=lambda parent: AppLink(parent, lambda: self.fake_flag))
        self.board, self.base = Board(), Base()
        prefs = Prefs()
        self.rotation = Rotation(self.board, Shortcuts(prefs, self.rim, [], hotkeys=FakeHotkeys()), prefs)
        self.store = ProfileStore(self.path)
        self.lights = self.make_lights(prefs)
        self.control = BoxControl(self.box, self.rotation, self.rim, self.iflag, self.store, self.lights)
        self.notices: list[Notice] = []
        self.control.notice.connect(self.notices.append)
        self.rotation.notice.connect(self.notices.append)
        self.applied = []
        self.control.applied.connect(self.applied.append)
        for thing in (self.box, self.rim, self.iflag):
            self.addCleanup(thing.close)
        self.addCleanup(self.board.disconnect)

    def make_lights(self, prefs):
        return mock.Mock(lamps=[], dark=False)

    def plug(self, *things):
        for d in things:
            d.set_present(True)
        self.assertTrue(wait_for(lambda: all(d.state == CONNECTED for d in things)))

    def plug_base(self):
        self.board.connect_transport(self.base, demo=True)
        self.assertTrue(wait_for(lambda: self.board.values.get(KEY) == 900 and POWER in self.board.values and FX in self.board.values))

    def use(self, *numbers, notices=None) -> Notice:
        """Usa os controles e devolve o último aviso."""
        if not self.box.commanding:                                      # entrar no modo já mostra um aviso
            self.fake.state()
            self.assertTrue(wait_for(lambda: self.box.commanding))
        want = len(self.notices) + (len(numbers) if notices is None else notices)
        self.fake.use(*numbers)
        self.assertTrue(wait_for(lambda: len(self.notices) >= want), self.notices)
        return self.notices[-1]

    def put(self, key: str, value: int):
        """Muda na base por fora da button box, e espera as confirmações antigas passarem."""
        pause(box_control.HOLD_S)
        self.board.set_value(key, value, immediate=True)
        self.assertTrue(wait_for(lambda: self.base.values[key] == value))
        pause(0.1)
        self.assertEqual(self.board.values[key], value)

    def pick(self, key: str):
        self.control.choose(next(t for t in self.control.tunes if t.key == key))


class BoxDeviceTest(Rig):
    def test_says_the_app_is_open_until_it_closes(self):
        self.plug(self.box)
        self.assertTrue(wait_for(lambda: len(self.fake.here) >= 3))       # repete, para ela não esquecer
        self.box.close()
        self.assertEqual(self.fake.here[-1], 0)
        self.assertNotIn(0, self.fake.here[:-1])

    def test_only_what_is_pressed_in_the_mode_is_a_command(self):
        self.plug(self.box)
        got, modes, lit = [], [], []
        self.box.pushed.connect(lambda n: got.append(("botão", n)))
        self.box.clicked.connect(lambda n: got.append(("clique", n)))
        self.box.turned.connect(lambda n, right: got.append((n, right)))
        self.box.mode_changed.connect(modes.append)
        self.box.pressed_changed.connect(lit.append)
        self.fake.state(btn=0b11, mode=0)                                # com o jogo: acende na tela e só
        self.assertTrue(wait_for(lambda: lit == [0b11]))
        self.assertEqual((got, modes), ([], []))
        self.fake.state(own=0b1)
        self.fake.state(own=0b1)                                         # segurar não repete
        self.fake.state(own=0b101)
        self.fake.state()
        self.fake.use(12, 13, 14, 15, 16, 17, 18)
        self.assertTrue(wait_for(lambda: len(got) == 9))
        self.assertEqual(got, [("botão", 1), ("botão", 3), ("botão", 12), ("clique", 1), ("clique", 2),
                               (1, False), (1, True), (2, False), (2, True)])
        self.assertEqual((modes, self.box.commanding), ([True], True))
        self.box.set_present(False)
        self.assertTrue(wait_for(lambda: self.box.state != CONNECTED))
        self.assertFalse(self.box.commanding)

    def test_settings(self):
        self.plug(self.box)
        self.assertEqual({p.cmd: self.box.values[p.key] for p in self.box.PARAMS.values()}, self.fake.config)
        self.box.set_value(box.BACK.key, 0)
        self.assertTrue(wait_for(lambda: self.fake.config["back"] == 0))
        self.assertEqual((box.BACK.text(0, {}), box.BACK.text(25, {})), ("Nunca", "25 s"))


class ScreenKeysTest(Rig):
    def ready(self):
        self.plug(self.box)
        self.assertTrue(wait_for(lambda: len(self.box.keys) == box_keys.COUNT))

    def test_come_from_the_box_and_go_back_to_it(self):
        mine = box_keys.ScreenKey("", box_keys.KEYBOARD, 0x0304, "DRS")
        self.fake.keys[2] = mine
        self.ready()
        self.assertEqual([self.box.keys[i] for i in range(18)], self.fake.keys)
        self.assertEqual(self.box.keys[2], mine)
        changed = []
        self.box.key_changed.connect(changed.append)
        new = box_keys.ScreenKey("wing", box_keys.TUNE, 3, "Asa")
        self.box.set_key(7, new)
        self.box.set_key(7, new)                                         # igual: nada a fazer
        self.assertEqual((changed, self.box.keys[7]), ([7], new))
        self.assertTrue(wait_for(lambda: self.fake.keys[7] == new))
        self.box.reset_keys()
        self.assertTrue(wait_for(lambda: [self.box.keys[i] for i in range(18)] == list(box_keys.DEFAULTS)))

    def test_a_late_answer_does_not_undo_what_is_being_typed(self):
        self.ready()
        for name in ("D", "DR", "DRS"):
            self.box.set_key(0, replace(self.box.keys[0], name=name))
        self.fake.say(json.loads(box_keys.line(0, replace(self.box.keys[0], name="D"))))
        self.assertTrue(wait_for(lambda: self.fake.keys[0].name == "DRS" and not self.fake._out))
        pause(0.05)
        self.assertEqual(self.box.keys[0].name, "DRS")

    def test_an_old_firmware_has_none_and_nothing_breaks(self):
        del self.fake.info["keys"]
        self.plug(self.box)
        self.box.set_key(0, box_keys.ScreenKey())
        for broken in ([], [0, 9, "key", 1, 1, "x"], [0, 0, "key", 7, 1, "x"], [0, 0, None, 1, 1, "x"], [0, 0, "key", True, 1, "x"], "x", 3):
            self.fake.say({"key": broken})
        pause(0.1)
        self.assertEqual((self.box.has_keys, self.box.keys), (False, {}))
        self.assertFalse([m for m in self.fake.got if "keys" in (m.get("get"), *m) or "key" in m])

    def test_every_key_fits_in_a_report(self):
        icon, longest = max(box_icons.ICONS, key=len), 0
        for text in ("W" * 30, "ç" * 30, '"' * 30, "\\" * 30, "€" * 30, "😀" * 30, '"' * 8 + "😀" * 4, "a\n\tb", "  a   b  ", "\x00" * 9):
            name = box_keys.clean_name(text)
            self.assertLessEqual(len(name), box_keys.NAME_MAX)
            self.assertLessEqual(len(name.encode()), box_keys.NAME_BYTES)
            longest = max(longest, len(box_keys.line(17, box_keys.ScreenKey(icon, 2, 0x0FFF, name)).encode()))
        self.assertLessEqual(longest, 61)
        self.assertEqual(box_keys.clean_name("  Luz   do painel "), "Luz do paine")

    def test_the_demo_has_them_too(self):
        self.box.set_demo(True)
        self.assertEqual([self.box.keys[i] for i in range(18)], list(box_keys.DEFAULTS))
        self.box.set_key(3, box_keys.ScreenKey("fog", box_keys.GAME, 22, "Neblina"))
        self.assertEqual(self.box.keys[3].name, "Neblina")
        self.box.reset_keys()
        self.assertEqual(self.box.keys[3], box_keys.DEFAULTS[3])

    def test_keyboard_keys(self):
        name = box_keys.keyboard_name
        self.assertEqual((name(0x0142), name(0x0045), name(0x0110), name(0x0F52)), ("Ctrl+F9", "F12", "Ctrl+M", "Ctrl+Alt+Shift+Win+↑"))
        # o que o Windows diz de cada tecla, contra o que o teclado USB manda
        for scan, usage in ((0x1E, 0x04), (0x2C, 0x1D), (0x0B, 0x27), (0x01, 0x29), (0x3B, 0x3A), (0x58, 0x45), (0x45, 0x48), (0x145, 0x53),
                            (0x148, 0x52), (0x48, 0x60), (0x1C, 0x28), (0x11C, 0x58), (0x35, 0x38), (0x135, 0x54), (0x56, 0x64), (0x73, 0x87)):
            self.assertEqual(box_keys.keyboard_value(scan, box_keys.CTRL), 0x100 + usage, hex(scan))
        self.assertIsNone(box_keys.keyboard_value(0x1D, 0))
        self.assertEqual(len(box_keys._USAGES), len(box_keys._SCANS))
        self.assertTrue(all(name(usage) for usage in box_keys._SCANS))


class BoxControlTest(Rig):
    def test_the_mode_shows_the_menu_and_encoder_1_walks_it(self):
        self.plug(self.box)
        self.fake.state()
        self.assertTrue(wait_for(lambda: self.notices))
        self.assertEqual(self.notices[-1], Notice("Modo OnTrack", "Força", note="Agora: Base desconectada", options=(
            "Força", "Rotação", "Efeitos", "Perfil", "Brilho do aro", "Brilho do iFlag")))
        self.assertEqual(self.use(16).value, "Rotação")
        self.assertEqual(self.use(15, 15).value, "Brilho do iFlag")      # dá a volta
        self.assertEqual(self.use(13).value, "Brilho do iFlag")
        self.fake.state(mode=0)
        self.assertTrue(wait_for(lambda: self.notices[-1].title == "Button box"))

    def test_the_power_goes_one_percent_at_a_time_and_stops_at_the_ends(self):
        self.plug(self.box)
        self.plug_base()
        self.put(POWER, 16000)                                           # 48,8%: vai para o próximo inteiro
        n = self.use(18)
        self.assertEqual((n.title, n.value), ("Força", "49%"))
        self.assertEqual((self.use(18).value, self.use(17, 17).value), ("50%", "48%"))
        self.assertTrue(wait_for(lambda: self.base.values[POWER] == round(48 * 327.67)))
        self.put(POWER, 32767)
        n = self.use(18)
        self.assertEqual((n.value, n.before, n.note), ("100%", "", "É o máximo"))
        self.put(POWER, 0)
        self.assertEqual(self.use(17).note, "É o mínimo")

    def test_a_late_confirmation_does_not_take_a_click_back(self):
        self.plug_base()
        self.put(POWER, 0)
        for want in ("1%", "2%", "3%"):
            self.control.tune.turn(True)
            self.assertEqual(self.control.tune.now, want)
            self.board.values[POWER] = 0                                 # a base ainda confirmava o de antes
        self.store.profiles = [Profile("Drift", values={POWER: 9000})]
        self.control.use_profile("Drift")                                # o perfil vale na hora, sem esperar
        self.assertEqual(self.control.tune.value, 9000)

    def test_rotation_and_effects(self):
        self.plug(self.box)
        self.plug_base()
        self.pick("rotacao")
        n = self.use(18)
        self.assertEqual((n.before, n.value), ("900°", "1080°"))
        self.assertEqual(self.board.values[KEY], 1080)
        self.pick("efeitos")
        self.put(FX, 255)
        self.assertEqual(self.use(17).value, "99%")
        self.assertTrue(wait_for(lambda: self.base.values[FX] == 252))

    def test_brightness(self):
        self.plug(self.box, self.rim, self.iflag)
        self.pick("brilho_aro")
        self.assertEqual(self.use(18, 18).value, "40%")
        self.assertTrue(wait_for(lambda: self.fake_rim.config["bright"] == 40))
        self.pick("brilho_iflag")
        self.assertEqual(self.use(17).value, "25%")
        self.assertTrue(wait_for(lambda: self.fake_flag.config["bright"] == 25))
        self.assertEqual(self.fake_rim.config["bright"], 40)

    def test_says_what_is_unplugged(self):
        self.plug(self.box)
        for key, text in (("forca", "Base"), ("rotacao", "Base"), ("efeitos", "Base"), ("brilho_aro", "Aro"), ("brilho_iflag", "iFlag")):
            self.pick(key)
            self.assertEqual(self.use(18).value, f"{text} desconectad{'a' if text == 'Base' else 'o'}")

    def test_a_profile_only_changes_the_power_on_the_click(self):
        self.plug(self.box)
        self.pick("perfil")
        self.assertEqual(self.use(18).value, "Nenhum salvo")
        self.plug_base()
        self.store.profiles = [Profile("Corrida", values={POWER: 20000}), Profile("Drift", values={POWER: 9000})]
        self.store.set_active("Corrida")
        n = self.use(18)
        self.assertEqual((n.value, n.note), ("Drift", "Aperte o encoder 2 para usar"))
        self.assertEqual((self.store.active, self.applied), ("Corrida", []))
        self.assertNotIn(self.board.values[POWER], (20000, 9000))
        n = self.use(14)
        self.assertEqual((n.value, n.note, self.store.active, self.applied), ("Drift", "Em uso", "Drift", ["Drift"]))
        self.assertTrue(wait_for(lambda: self.base.values[POWER] == 9000))
        self.fake.state(mode=0)                                          # sair esquece o que foi só escolhido
        self.fake.state()
        self.assertTrue(wait_for(lambda: self.notices[-1].title == "Modo OnTrack"))
        self.assertIsNone(self.control.profile.picked)

    def test_buttons_do_what_was_chosen_for_them(self):
        self.plug(self.box, self.rim)
        self.assertEqual([self.control.action(n) for n in (2, 7, 12)], [TUNE + "rotacao", SCENE + "inicio", LIGHTS])
        self.assertTrue(set(DEFAULTS.values()) <= {key for key, _ in self.control.choices()})
        self.assertEqual(self.use(2).value, "Rotação")
        asked = []
        self.control.scene_asked.connect(asked.append)
        self.use(7, 8, 9, 10, 11, notices=0)
        self.assertTrue(wait_for(lambda: len(asked) == 5))
        self.assertEqual(asked, [s.key for s in SCREENS])
        self.store.profiles = [Profile("Drift", rim={"bright": 70})]
        self.assertIn((PROFILE + "Drift", "Usar o perfil: Drift"), self.control.choices())
        self.store.set_button(7, PROFILE + "Drift")
        self.assertEqual(self.use(7).note, "Em uso")
        self.assertEqual(self.applied, ["Drift"])
        self.store.set_button(2, NOTHING)                                # tirar a função de um que vem com uma
        self.assertIn("Sem função", self.use(2).note)

    def test_a_profile_needs_something_to_go_to(self):
        self.plug(self.box)
        self.store.profiles = [Profile("Drift", values={POWER: 9000})]
        self.store.set_button(7, PROFILE + "Drift")
        self.assertIn("Ligue a base", self.use(7).note)
        self.store.set_button(8, PROFILE + "Sumiu")
        self.assertIn("não existe mais", self.use(8).note)
        self.assertEqual((self.applied, self.store.active), ([], None))

    def test_the_lights_button(self):
        self.plug(self.box, self.rim)
        lamp = mock.Mock(link=None, status="Com o SimHub", device=self.rim)
        self.lights.lamps = [lamp]
        self.assertEqual(self.use(12).note, "Com o SimHub")
        self.lights.set_dark.assert_not_called()
        lamp.link = object()
        self.lights.set_dark.side_effect = lambda on: setattr(self.lights, "dark", on)
        self.assertEqual((self.use(12).value, self.use(12).value), ("Apagadas", "Acesas"))


class ButtonsInTheFileTest(unittest.TestCase):
    def test_saved_renamed_and_deleted_with_the_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "profiles.json")
            store = ProfileStore(path)
            store.put("Drift", {})
            store.set_button(7, PROFILE + "Drift")
            store.set_button(8, LIGHTS)
            store.rename("Drift", "Chuva")
            self.assertEqual(ProfileStore(path).buttons, {"7": PROFILE + "Chuva", "8": LIGHTS})
            store.delete("Chuva")
            self.assertEqual(ProfileStore(path).buttons, {"7": NOTHING, "8": LIGHTS})
            for broken in ([], {"1": 3}):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"version": 1, "profiles": [], "buttons": broken}, f)
                self.assertEqual(ProfileStore(path).buttons, {})


class StepsTest(unittest.TestCase):
    def test_every_step_has_its_own_text_and_fits(self):
        for p, unit, step, count in ((settings.POWER, 327.67, 1, 101), (settings.FXRATIO, 2.55, 1, 61), (rim.BRIGHT, 1, 5, 21),
                                     (iflag.BRIGHT, 1, 5, 21)):
            values = box_control.percents(p, unit, step)
            self.assertEqual((len(values), len({p.text(v, {}) for v in values})), (count, count), p.cmd)
            self.assertEqual((values == sorted(values), values[0] >= p.min, values[-1]), (True, True, p.max), p.cmd)


# A tela de verdade na janela, com a button box falsa. Num processo à parte, como em test_startup.py.
WINDOW = textwrap.dedent("""
    import json, os, sys, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QSettings, QStandardPaths, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    QStandardPaths.setTestModeEnabled(True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    QCoreApplication.setOrganizationName("OnTrackTest")
    QCoreApplication.setApplicationName("OnTrackTest")
    app = QApplication([])
    from ontrack import profiles
    from ontrack.devices import app_link, hid_link, openffboard, usb
    from tests.test_box import FakeBox
    openffboard.list_ports = lambda: []                  # sem tocar no que estiver ligado neste PC
    usb.is_present = lambda *_: False
    hid_link.open_channel = lambda *_: None
    hid_link.RETRY_S = 0.02
    fake = FakeBox()
    app_link.open_channel = lambda known: fake if known.key == "box" else None
    from ontrack.ui.window import MainWindow
    win = MainWindow()
    win.store.path = os.path.join(tempfile.mkdtemp(), "profiles.json")
    win.store.profiles, win.store.buttons = [profiles.Profile("Drift")], {}
    shown = []
    win.overlay.show_notice = shown.append
    win.resize(1180, 900)
    win.show()

    def wait(ready):
        end = time.monotonic() + 8
        while time.monotonic() < end and not ready():
            app.processEvents()
            time.sleep(0.005)

    def shot(name):
        if len(sys.argv) > 1:                            # python -c ... pasta: guarda uma imagem de cada aba
            app.processEvents()
            win.grab().save(os.path.join(sys.argv[1], name + ".png"))

    def choose(combo, text):
        combo.setCurrentIndex(combo.findText(text))
        combo.activated.emit(combo.currentIndex())

    def press(widget, key, scan, mods=Qt.KeyboardModifier.NoModifier, kind=QEvent.Type.KeyPress):
        QApplication.sendEvent(widget, QKeyEvent(kind, key, mods, scan, 0, 0))

    def click(picture, x, y):
        k, x0, y0 = picture._place
        QTest.mouseClick(picture, Qt.MouseButton.LeftButton, pos=QPoint(round(x0 + x * k), round(y0 + y * k)))

    def editor(page):
        seen = []
        def see(index):
            app.processEvents()
            wait(lambda: fake.keys[index] == win.box.keys[index])
            k = fake.keys[index]
            seen.append([page.title_lbl.text(), k.icon, k.kind, k.value, k.name, page.help_lbl.text()[:12]])
        shot("tela")
        click(page.picture, 160, 150)                    # Carro, tecla 5
        page.name_edit.setText("")
        QTest.keyClicks(page.name_edit, "Luz do painel")
        page.icon_btns["fog"].click()
        see(4)
        choose(page.value_combo, "Botão 31")
        see(4)
        choose(page.value_combo, "Botão 19 (também em Ignição)")
        see(4)
        choose(page.kind_combo, "Tecla do teclado")
        seen.append([page.keyboard_lbl.text(), page.capture_btn.text(), win.box.keys[4].kind])
        shot("tela_espera")
        press(page, Qt.Key.Key_Control, 0x1D, Qt.KeyboardModifier.ControlModifier)
        press(page, Qt.Key.Key_F9, 0x43, Qt.KeyboardModifier.ControlModifier)
        see(4)
        seen.append([page.keyboard_lbl.text(), page.capture_btn.text(), page.capturing])
        page.capture_btn.click()
        press(page, Qt.Key.Key_Print, 0x137, kind=QEvent.Type.KeyRelease)
        see(4)
        page.capture_btn.click()
        page.capture_btn.click()                         # desistiu
        see(4)
        click(page.picture, 220, 220)                    # a aba Atalhos
        click(page.picture, 50, 50)
        choose(page.kind_combo, "Música e volume")
        see(12)
        choose(page.value_combo, "Próxima música")
        see(12)
        choose(page.kind_combo, "Ajuste do OnTrack")
        choose(page.value_combo, "Perfil")
        see(12)
        choose(page.kind_combo, "Tela da transmissão")   # com o nome e o ícone dela
        see(12)
        choose(page.value_combo, "Já volto")
        see(12)
        page.name_edit.setText("")
        QTest.keyClicks(page.name_edit, "Pausa")
        choose(page.value_combo, "Conversa")             # o nome escolhido fica
        see(12)
        shot("tela_cena")
        fake.info.pop("scenes")
        fake.say({"info": fake.info})
        wait(lambda: not win.box.has_scene_keys)
        at = page.kind_combo.findData(5)
        seen.append([page.kind_combo.itemText(at), page.kind_combo.model().item(at).isEnabled()])
        choose(page.kind_combo, "Botão do jogo")         # o primeiro livre: o 23 era da tecla que mudou
        see(12)
        choose(page.kind_combo, "Nada")
        page.icon_btns[""].click()
        see(12)
        shot("tela_atalhos")
        click(page.picture, 300, 220)
        seen.append([page.title_lbl.text(), page.fields.isVisible(), page.icons.isVisible()])
        shot("tela_ajustes")
        return seen

    view = win.views["box"]
    buttons, screen, control, firmware = view.page_list
    win.nav_buttons["box"].click()
    out = {"off": [win.title_lbl.text(), view.offline.title_lbl.text(), view.offline.isVisible()]}
    win._on_usb("box", True)
    wait(lambda: win.box.state == "connected")
    fake.state(btn=0b100000000000101, mode=0)
    wait(lambda: win.box.pressed == 0b100000000000101)
    out["glow"] = [i + 1 for i, level in enumerate(buttons.glow.levels) if level > 0]
    shot("botoes")
    view.tabs.button(1).click()
    wait(lambda: len(win.box.keys) == 18)
    out["screen"] = editor(screen)
    view.tabs.button(2).click()
    out["mode"] = [control.mode_lbl.text()]
    fake.state()
    wait(lambda: win.box.commanding and shown)
    out["mode"].append(control.mode_lbl.text())
    out["notice"] = [shown[-1].title, shown[-1].value]
    shot("modo")
    out["rows"] = [c.currentText() for c in control.combos]
    combo = control.combos[6]
    combo.setCurrentIndex(combo.findText("Usar o perfil: Drift"))
    combo.activated.emit(combo.currentIndex())
    out["saved"] = win.store.buttons
    win.store.rename("Drift", "Chuva")
    view.tabs.button(0).click()
    view.tabs.button(2).click()
    out["renamed"] = combo.currentText()
    control.preview_btn.click()
    out["preview"] = shown[-1].title
    view.tabs.button(3).click()
    out["firmware"] = [firmware.title_lbl.text(), firmware.now_tile.value.text()]
    shot("firmware")
    win.nav_buttons["inicio"].click()
    shot("inicio")
    win.close()
    out["closed"] = [not win.isVisible(), fake.here[-1]]
    print(json.dumps(out, ensure_ascii=False))
""")


SCREEN = [
    ["Carro, tecla 5", "fog", 1, 23, "Luz do paine", "No jogo, abr"],
    ["Carro, tecla 5", "fog", 1, 31, "Luz do paine", "No jogo, abr"],
    ["Carro, tecla 5", "fog", 1, 19, "Luz do paine", "No jogo, abr"],
    ["Aperte a tecla…", "Cancelar", 1],
    ["Carro, tecla 5", "fog", 2, 0x142, "Luz do paine", "Chega como s"],
    ["Ctrl+F9", "Trocar", False],
    ["Carro, tecla 5", "fog", 2, 0x46, "Luz do paine", "Chega como s"],
    ["Carro, tecla 5", "fog", 2, 0x46, "Luz do paine", "Chega como s"],
    ["Atalhos, tecla 1", "rec", 3, 0xCD, "Gravar", "Vale para o "],
    ["Atalhos, tecla 1", "rec", 3, 0xB5, "Gravar", "Vale para o "],
    ["Atalhos, tecla 1", "rec", 4, 3, "Gravar", "Abre este aj"],
    ["Atalhos, tecla 1", "timer", 5, 0, "Começando", "Põe esta tel"],
    ["Atalhos, tecla 1", "pause", 5, 2, "Já volto", "Põe esta tel"],
    ["Atalhos, tecla 1", "pause", 5, 3, "Pausa", "Põe esta tel"],
    ["Tela da transmissão (atualize o firmware)", False],
    ["Atalhos, tecla 1", "pause", 1, 23, "Pausa", "No jogo, abr"],
    ["Atalhos, tecla 1", "", 0, 0, "Pausa", "O lugar dela"],
    ["Ajustes", False, False],
]


class WindowTest(unittest.TestCase):
    maxDiff = None

    def test_screen(self):
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        shots = [os.environ["ONTRACK_SHOTS"]] if os.environ.get("ONTRACK_SHOTS") else []
        r = subprocess.run([sys.executable, "-c", WINDOW, *shots], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), {
            "off": ["Button box OnTrack", "Ligue a sua button box", True],
            "glow": [1, 3, 15],
            "mode": ["Com o jogo", "Com o OnTrack"],
            "notice": ["Modo OnTrack", "Força"],
            "rows": ["Ajustar: Força", "Ajustar: Rotação", "Ajustar: Efeitos", "Ajustar: Perfil", "Ajustar: Brilho do aro",
                     "Ajustar: Brilho do iFlag", *(f"Transmissão: {s.name}" for s in SCREENS), "Apagar e acender as luzes"],
            "saved": {"7": "perfil:Drift"},
            "renamed": "Usar o perfil: Chuva",
            "preview": "Modo OnTrack",
            "firmware": ["O box está em dia", "1.3.0"],
            "screen": SCREEN,
            "closed": [True, 0],
        })


if __name__ == "__main__":
    unittest.main()
