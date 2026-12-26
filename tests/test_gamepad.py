import json
import os
import random
import subprocess
import sys
import textwrap
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from ontrack import devices
from ontrack.devices import hid_report
from ontrack.devices.device import OFF, ON
from ontrack.devices.gamepad import GamepadDevice, GamepadLink
from ontrack.devices.hid_report import State
from ontrack.ui import photos

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# O do aro OnTrack (firmware/aro-usb/src/usb_device.cpp): 32 botões, X e Y de 8 bits com sinal, sem ID
SIMPLE = bytes.fromhex("0501 0905 a101 0509 1901 2920 1500 2501 7501 9520 8102 0501 0930 0931 1581 257f 7508 9502 8102 c0")

# Um mais complicado: ID 1 com direcional, enchimento, 12 botões e dois eixos de 12 bits (0 a 4095, com o
# máximo que só cabe sem sinal em Z); ID 2 com mais 8 botões
COMPLEX = bytes.fromhex(
    "0501 0904 a101"
    "8501 0939 1500 2507 7504 9501 8142 7504 9501 8103"           # direcional de 4 bits + 4 de enchimento
    "0509 1901 290c 1500 2501 7501 950c 8102 7504 9501 8101"       # botões 1 a 12 + 4 de enchimento
    "0501 a4 0930 1500 26ff0f 750c 9502 0931 8102 b4"              # X e Y de 12 bits, com push/pop
    "0932 1500 25ff 7508 9501 8102"                                # Z de 0 a 255
    "8502 0509 190d 2914 1500 2501 7501 9508 8102"                 # botões 13 a 20
    "85037508 953f 0600ff 0901 9102 c0")                           # saída: não entra na conta


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


def wait_for(ready, seconds=5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if ready():
            return True
        time.sleep(0.005)
    return False


class ReportTest(unittest.TestCase):
    def test_simple_controller(self):
        layout = hid_report.parse(SIMPLE)
        self.assertEqual((layout.button_count, [n for n, _ in layout.axes], layout.hat, layout.has_ids), (32, ["X", "Y"], None, False))
        state = hid_report.update(layout, State(), bytes([0b101, 0, 0, 0x80, 0x81, 127]))
        self.assertEqual(state.buttons, 1 << 31 | 0b101)
        self.assertEqual(state.axes, (0.0, 1.0))                   # -127 e 127
        self.assertEqual(hid_report.update(layout, state, bytes(6)).axes, (0.5, 0.5))

    def test_reports_with_ids_hat_padding_and_odd_sizes(self):
        layout = hid_report.parse(COMPLEX)
        self.assertEqual((layout.button_count, [n for n, _ in layout.axes], layout.has_ids), (20, ["X", "Y", "Z"], True))
        x, y = 4095, 2048
        state = hid_report.update(layout, State(), bytes([1, 0xF2, 0b1, 0xF8]) + (x | y << 12).to_bytes(3, "little") + bytes([255]))
        self.assertEqual(state.buttons, 1 | 1 << 11)               # o enchimento ligado não vira botão
        self.assertEqual(state.hat, 2)
        self.assertEqual(state.axes[0], 1.0)
        self.assertAlmostEqual(state.axes[1], 0.5, places=3)
        self.assertEqual(state.axes[2], 1.0)
        both = hid_report.update(layout, state, bytes([2, 0b10000001]))
        self.assertEqual(both.buttons, 1 | 1 << 11 | 1 << 12 | 1 << 19)      # o outro relatório soma, não apaga
        self.assertEqual((both.hat, both.axes), (state.hat, state.axes))
        self.assertIsNone(hid_report.update(layout, both, bytes([1, 0x08]) + bytes(6)).hat)     # 8 = solto

    def test_short_or_strange_data_does_not_break(self):
        layout = hid_report.parse(COMPLEX)
        for data in (b"", b"\1", b"\1\2", b"\x09" + bytes(20)):
            hid_report.update(layout, State(), data)
        rng = random.Random(1)
        for _ in range(500):
            hid_report.parse(bytes(rng.randrange(256) for _ in range(rng.randrange(60))))
        for cut in range(len(COMPLEX)):
            hid_report.parse(COMPLEX[:cut])


class FakePad:
    """Só tem o que o app pode usar num aro de outra marca: ler. Escrever nele daria erro no teste."""

    def __init__(self):
        self.unplugged = self.closed = False
        self._reports: list[bytes] = []
        self._lock = threading.Lock()

    def press(self, *masks: int):
        with self._lock:
            self._reports += [m.to_bytes(4, "little") + bytes(2) for m in masks]

    def get_report_descriptor(self):
        return list(SIMPLE)

    def read(self, size, timeout_ms):
        if self.unplugged:
            raise OSError("read error")
        with self._lock:
            if self._reports:
                return list(self._reports.pop(0))
        time.sleep(timeout_ms / 1000)
        return []

    def close(self):
        self.closed = True


class GamepadDeviceTest(unittest.TestCase):
    def setUp(self):
        self.pads = []
        self.device = GamepadDevice(devices.F499, link=lambda known, parent: GamepadLink(known, parent, self.open))
        self.states = []
        self.device.state_read.connect(lambda state, touched: self.states.append((state.buttons, touched)))
        self.addCleanup(self.device.close)

    def open(self):
        self.pads.append(FakePad())
        return self.pads[-1]

    def test_recognizing_does_not_open_it(self):
        self.device.set_present(True)
        self.assertEqual((self.device.level, self.device.status), (ON, "Conectado"))
        self.assertFalse(wait_for(lambda: self.pads, 0.1))
        self.device.set_present(False)
        self.assertEqual(self.device.level, OFF)

    def test_reads_only_while_the_screen_is_open(self):
        self.device.set_present(True)
        self.device.watch(True)
        self.assertTrue(wait_for(lambda: self.device.layout))
        self.assertEqual(self.device.layout.button_count, 32)
        self.pads[0].press(0b100)
        self.assertTrue(wait_for(lambda: (0b100, 0b100) in self.states))
        self.pads[0].press(0)
        self.assertTrue(wait_for(lambda: self.states[-1][0] == 0))
        self.device.watch(False)
        self.assertTrue(self.pads[0].closed)
        self.assertIsNone(self.device.layout)
        self.assertEqual(self.device.level, ON)          # continua no USB

    def test_the_last_button_of_the_report(self):
        self.device.set_present(True)
        self.device.watch(True)
        self.assertTrue(wait_for(lambda: self.device.layout))
        self.pads[0].press(1 << 31)
        self.assertTrue(wait_for(lambda: (1 << 31, 1 << 31) in self.states))

    def test_a_press_shorter_than_a_frame_still_shows(self):
        self.device.set_present(True)
        self.device.watch(True)
        self.assertTrue(wait_for(lambda: self.device.layout))
        self.pads[0].press(1, 0, 2, 0, 4, 0)
        self.assertTrue(wait_for(lambda: {b for b in range(3) for _, touched in self.states if touched >> b & 1} == {0, 1, 2}))
        self.assertEqual(self.states[-1][0], 0)          # e nenhum fica preso aceso

    def test_unplugging_with_the_screen_open(self):
        self.device.set_present(True)
        self.device.watch(True)
        self.assertTrue(wait_for(lambda: self.device.layout))
        self.pads[0].unplugged = True
        self.assertTrue(wait_for(lambda: self.device.layout is None))
        self.device.set_present(False)
        self.assertTrue(self.pads[0].closed)
        opened = len(self.pads)
        self.device.set_present(True)
        self.assertTrue(wait_for(lambda: len(self.pads) > opened and self.device.layout))


# A tela de verdade na janela, com o aro falso. Num processo à parte, como em test_startup.py.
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
    from tests.test_gamepad import FakePad
    openffboard.list_ports = lambda: []                  # sem tocar no que estiver ligado neste PC
    usb.is_present = lambda *_: False
    opened = []

    def open_channel(vid, pid, wanted):
        opened.append((vid, pid, wanted({"usage_page": 1, "usage": 5}), wanted({"usage_page": 1, "usage": 6})))
        pads.append(FakePad())
        return pads[-1]

    pads = []
    hid_link.open_channel = open_channel
    from ontrack.ui.window import MainWindow
    win = MainWindow()
    win.show()

    def wait(ready):
        end = time.monotonic() + 5
        while time.monotonic() < end and not ready():
            app.processEvents()
            time.sleep(0.005)

    out = {"cards": [c.device.known.name for c in win.home.cards]}
    win._on_usb("f499", True)
    app.processEvents()
    out["card"] = [win.home.cards[2].status_lbl.text(), win.home.cards[3].status_lbl.text()]
    out["opened_at_home"] = len(opened)
    win.nav_buttons["hypr"].click()
    out["other"] = [win.title_lbl.text(), win.views["hypr"].offline.isVisible(), len(opened)]
    win.nav_buttons["f499"].click()
    page = win.views["f499"].page_list[0]
    wait(lambda: len(page.glow.levels) == 32)
    pads[0].press(1 << 6)
    wait(lambda: page.last_lbl.text() == "Último: 7")
    pads[0].press(1 << 6 | 1 << 2)                       # o 7 continua apertado
    wait(lambda: page.last_lbl.text() == "Último: 3")
    app.processEvents()
    out["page"] = [win.title_lbl.text(), page.isVisible(), len(page.glow.levels), page.last_lbl.text(), page.axes.names]
    win.nav_buttons["inicio"].click()
    app.processEvents()
    out["closed_when_leaving"] = pads[0].closed
    out["opened"] = list(opened)
    win.nav_buttons["f499"].click()
    wait(lambda: len(opened) == 2)
    win.close()
    out["closed_with_the_window"] = pads[1].closed
    print(json.dumps(out, ensure_ascii=False))
""")


class PhotoTest(unittest.TestCase):
    def test_every_photo_exists_and_opens(self):
        for key, path in photos.PHOTOS.items():
            self.assertIn(key, [k.key for k in devices.KNOWN])
            self.assertFalse(QImage(path).isNull(), path)


class WindowTest(unittest.TestCase):
    def test_button_screen_opens_the_rim_only_while_visible(self):
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-c", WINDOW], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(got["cards"], [k.name for k in devices.KNOWN])
        self.assertEqual(got["card"], ["Conectado", "Desconectado"])
        self.assertEqual(got["opened_at_home"], 0)
        self.assertEqual(got["other"], ["Pokornyi HYP-R", True, 0])
        self.assertEqual(got["page"], ["Pokornyi F499", True, 32, "Último: 3", ["X", "Y"]])
        self.assertTrue(got["closed_when_leaving"])
        self.assertEqual(got["opened"], [[0x0483, 0xCB14, True, False]])      # só o canal de controle de jogo
        self.assertTrue(got["closed_with_the_window"])


if __name__ == "__main__":
    unittest.main()
