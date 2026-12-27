import json
import os
import re
import subprocess
import sys
import textwrap
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from ontrack import devices
from ontrack.board import CONNECTED
from ontrack.devices import hid_link, iflag
from ontrack.devices.app_link import AppLink
from ontrack.devices.device import ON
from ontrack.devices.firmware import Firmware, UpdateLink
from ontrack.devices.firmware_update import IDLE
from ontrack.ui.iflag_view import LETTER
from tests.test_devices import FakeRim, wait_for
from tests.test_rim_update import FakeUsb, make_image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "firmware", "iflag", "src")


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


def source(name: str) -> str:
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        return f.read()


class FakeIFlag(FakeRim):
    """Um iFlag no lugar do canal da hidapi."""

    def __init__(self, fw="1.0.0", **config):
        super().__init__()
        self.config = {"rot": 0, "flip": 0, "zigzag": 0, "bright": 30, "idle": 1, "idler": 0, "idleg": 80, "idleb": 255,
                       "idlebr": 50, **config}
        self.info = {"fw": fw, "model": "iflag", "name": "OnTrack iFlag", "leds": 64, "boot": 1}


def fake_usb(fw: str) -> FakeUsb:
    return FakeUsb(fw, make=FakeIFlag, magic=devices.IFLAG.magic)


class SourceTest(unittest.TestCase):
    """O app e o firmware/iflag têm que dizer a mesma coisa."""

    def test_settings_are_the_ones_in_the_firmware(self):
        code = source("settings.cpp").replace("IDLE_COUNT - 1, IDLE_LOGO", "%d, 13" % (len(iflag.IDLE.choices) - 1))   # a lista é conferida em test_devices
        rows = re.findall(r'\{"(\w+)", &\w+(?:\[\d\])?, (\d+), (\d+), (\d+)\}', code)
        self.assertEqual({cmd: (int(low), int(high), int(default)) for cmd, low, high, default in rows},
                         {cmd: (p.min, p.max, p.default) for cmd, p in iflag.IFlagDevice.PARAMS.items()})

    def test_usb_ids_and_letter(self):
        ids = dict(re.findall(r"#define USB_(VID|PID) (0x[0-9A-Fa-f]+)", source("config.h")))
        ids["update"] = re.search(r"\.idProduct = (0x[0-9A-Fa-f]+)", source("../boot/boot.cpp")).group(1)
        self.assertEqual({k: int(v, 16) for k, v in ids.items()},
                         {"VID": devices.IFLAG.vid, "PID": devices.IFLAG.pid, "update": devices.IFLAG.update_pid})
        letter = re.search(r"LETTER\[PANEL_SIDE\] = \{([^}]*)\}", source("leds.cpp")).group(1)
        self.assertEqual(tuple(int(b, 16) for b in letter.split(",")), LETTER)


class IFlagDeviceTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(hid_link, "RETRY_S", 0.02)
        patch.start()
        self.addCleanup(patch.stop)

    def connect(self, usb: FakeUsb, bundled="1.1.0"):
        self.device = iflag.IFlagDevice(
            link=lambda parent: AppLink(parent, usb.open_rim),
            update_link=lambda firmware, parent: UpdateLink(firmware, parent, usb.open_updater))
        self.addCleanup(self.device.close)
        self.device.update.bundled = Firmware(make_image(bundled, magic=devices.IFLAG.magic), bundled)
        self.device.set_present(True)
        self.assertTrue(wait_for(lambda: self.device.state == CONNECTED))

    def test_reads_and_changes_the_settings(self):
        usb = fake_usb("1.1.0")
        self.connect(usb)
        self.assertEqual((self.device.level, self.device.detail, self.device.missing), (ON, "Firmware 1.1.0", set()))
        self.assertEqual({p.cmd: self.device.values[p.key] for p in self.device.PARAMS.values()}, usb.rim.config)
        simhub = []
        self.device.simhub_changed.connect(simhub.append)
        usb.rim.say({"state": {"simhub": True}})
        self.assertTrue(wait_for(lambda: simhub == [True]))
        self.device.set_value(iflag.ROT.key, 3)
        self.assertTrue(wait_for(lambda: usb.rim.config["rot"] == 3))

    def test_updates_by_usb(self):
        usb = fake_usb("1.0.0")
        self.connect(usb)
        update = self.device.update
        self.assertTrue(update.offered)
        update.start(update.bundled)
        self.assertTrue(wait_for(lambda: update.phase == IDLE))
        self.assertEqual((update.result, update.failed), ("Pronto: o iFlag está com o firmware 1.1.0.", False))
        self.assertEqual(usb.written, update.bundled.image)

    def test_says_when_it_refuses_the_firmware_of_the_rim(self):
        usb = fake_usb("1.0.0")
        self.connect(usb)
        update = self.device.update
        update.start(Firmware(make_image("2.7.0"), "2.7.0"))
        self.assertTrue(wait_for(lambda: update.phase == IDLE))
        self.assertIn("o iFlag não reconheceu o firmware", update.result)
        self.assertEqual(usb.written, b"")


# A tela de verdade na janela, com o iFlag falso. Num processo à parte, como em test_startup.py.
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
    from ontrack import devices
    from ontrack.devices import app_link, hid_link, openffboard, usb
    from ontrack.devices.firmware import Firmware, UpdateLink
    from ontrack.ui.leds_page import ColorCard
    from ontrack.ui.widgets import SettingCard
    from tests.test_iflag import fake_usb, make_image
    openffboard.list_ports = lambda: []                  # sem tocar no que estiver ligado neste PC
    usb.is_present = lambda *_: False
    hid_link.open_channel = lambda *_: None
    hid_link.RETRY_S = 0.02
    fake = fake_usb("1.0.0")
    app_link.open_channel = lambda known: fake.open_rim() if known.key == "iflag" else None
    from ontrack.ui.window import MainWindow
    win = MainWindow()
    update = win.iflag.update
    update._make_link = lambda firmware, parent: UpdateLink(firmware, parent, fake.open_updater)
    update.bundled = Firmware(make_image("1.2.0", 8000, devices.IFLAG.magic), "1.2.0")
    fake.delay_s = 0.003
    win.show()

    def wait(ready):
        end = time.monotonic() + 8
        while time.monotonic() < end and not ready():
            app.processEvents()
            time.sleep(0.005)

    out = {"cards": [c.device.known.name for c in win.home.cards], "nav": list(win.nav_buttons)}
    view = win.views["iflag"]
    leds, position, firmware = view.page_list
    win.nav_buttons["iflag"].click()
    out["off"] = [win.title_lbl.text(), view.offline.title_lbl.text(), view.offline.isVisible()]
    win._on_usb("iflag", True)
    wait(lambda: win.iflag.state == "connected")
    fake.rim.say({"state": {"simhub": True}})
    wait(lambda: leds.busy_lbl.isVisible())
    colors = leds.findChildren(ColorCard)[0]
    out["leds"] = [leds.isVisible(), leds.busy_lbl.isVisible(), colors.buttons[1].isEnabled()]
    idle = next(c for c in leds.findChildren(SettingCard) if c.p.cmd == "idle")
    offered = lambda: [sum(b.isVisible() for b in idle.seg.buttons()), idle.more_lbl.isVisible(),
                       idle.reset_btn.isVisible()]       # o padrão é a OnTrack, que só o firmware novo tem
    out["offered"] = [offered()]
    win.iflag.set_value("iflag.0.idle", 2)               # a cor só vale nas animações de uma cor
    colors.buttons[1].click()                            # #FF5000
    wait(lambda: fake.rim.config["idler"] == 255 and fake.rim.config["idle"] == 2)
    out["color"] = [fake.rim.config[c] for c in ("idler", "idleg", "idleb")]

    view.tabs.button(1).click()
    out["before_test"] = [position.isVisible(), position.test_btn.isEnabled()]
    position.test_btn.click()
    wait(lambda: {"test": "leds"} in fake.rim.got)
    out["test"] = [fake.rim.got.count({"test": "leds"}), position.test_btn.isEnabled(), leds.test_btn.isEnabled()]
    cards = {c.p.cmd: c for c in position.findChildren(SettingCard)}
    cards["rot"].seg.button(1).click()
    cards["flip"].toggle.click()
    wait(lambda: fake.rim.config["rot"] == 1 and fake.rim.config["flip"] == 1)
    out["position"] = [fake.rim.config[c] for c in ("rot", "flip", "zigzag")]

    view.tabs.button(2).click()
    out["old"] = [firmware.title_lbl.text(), firmware.now_tile.value.text(), firmware.update_btn.text()]
    firmware.update_btn.click()
    wait(lambda: update.percent > 3)
    win.close()
    out["still_open"] = [win.isVisible(), win.toast.text()]
    wait(lambda: update.phase == "idle")
    out["done"] = [firmware.title_lbl.text(), firmware.result_lbl.text()]
    view.tabs.button(0).click()
    out["offered"].append(offered())
    idle.seg.button(6).click()                           # cobrinha
    out["colored"] = [colors.buttons[1].isEnabled()]
    idle.seg.button(7).click()                           # quadriculada
    out["colored"].append(colors.buttons[1].isEnabled())
    wait(lambda: fake.rim.config["idle"] == 7)
    out["chosen"] = fake.rim.config["idle"]
    win._on_usb("iflag", False)
    view.go(0)
    win._on_usb("iflag-atualizacao", True)
    out["waiting"] = [view.pages.currentIndex(), firmware.title_lbl.text(), win.home.cards[4].status_lbl.text(), win.rim.status]
    win.close()
    out["closed"] = not win.isVisible()
    print(json.dumps(out, ensure_ascii=False))
""")


class WindowTest(unittest.TestCase):
    def test_screen_from_unplugged_to_updated(self):
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-c", WINDOW], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), {
            "cards": [k.name for k in devices.KNOWN],
            "nav": ["inicio", "jogos", "transmissao", *(k.key for k in devices.KNOWN)],
            "off": ["iFlag OnTrack", "Ligue o seu iFlag", True],
            "leds": [True, True, False],
            "color": [255, 80, 0],
            "offered": [[3, True, False], [14, False, True]],
            "colored": [True, False],
            "chosen": 7,
            "before_test": [True, True],
            "test": [1, False, False],
            "position": [1, 1, 0],
            "old": ["Há uma versão mais nova", "1.0.0", "Atualizar para a 1.2.0"],
            "still_open": [True, "Espere o iFlag terminar de atualizar."],
            "done": ["O iFlag está em dia", "Pronto: o iFlag está com o firmware 1.2.0."],
            "waiting": [2, "O iFlag está esperando um firmware", "Esperando firmware", "Desconectado"],
            "closed": True,
        })


if __name__ == "__main__":
    unittest.main()
