import json
import os
import re
import subprocess
import sys
import textwrap
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from ontrack import board, devices
from ontrack.board import CONNECTED, CONNECTING, DISCONNECTED, Transport
from ontrack.demo import DemoTransport
from ontrack.devices import app_link, firmware, hid_link, iflag, rim, usb
from ontrack.devices.device import BUSY, OFF, ON, Device
from ontrack.devices.openffboard import BaseDevice

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


class UsbTest(unittest.TestCase):
    def test_device_that_does_not_exist_is_not_found(self):
        self.assertFalse(usb.is_present(0xF055, 0x0000))
        self.assertIsInstance(usb.is_present(devices.RIM.vid, devices.RIM.pid), bool)

    def test_warns_only_when_it_changes_and_says_which(self):
        plugged = set()
        watcher = usb.UsbWatcher(check=lambda vid, pid, name: (vid, pid) in plugged)
        seen = []
        watcher.changed.connect(lambda key, on: seen.append((key, on)))
        rim = (devices.RIM.vid, devices.RIM.pid)
        for now in (set(), {rim}, {rim}, set()):
            plugged.clear()
            plugged.update(now)
            watcher.refresh()
        self.assertEqual(seen, [("aro", True), ("aro", False)])
        self.assertEqual(watcher.present, set())

    def test_known_devices_do_not_repeat(self):
        self.assertEqual(len({k.key for k in devices.KNOWN}), len(devices.KNOWN))
        self.assertEqual(len({(k.vid, k.pid) for k in devices.KNOWN}), len(devices.KNOWN))


class DeviceTest(unittest.TestCase):
    def test_simple_device_is_on_when_it_is_in_the_usb(self):
        d = Device(devices.RIM)
        changes = []
        d.changed.connect(lambda: changes.append(d.level))
        for present in (False, True, True, False):
            d.set_present(present)
        self.assertEqual(changes, [ON, OFF])


class FakePort(Transport):
    """Porta que abre, mas só responde quando o teste manda. Os nomes em `locked` não abrem."""
    locked: set[str] = set()
    opened: list[str] = []

    def __init__(self, name):
        super().__init__()
        self.name = name

    def open(self):
        self.opened.append(self.name)
        return self.name not in self.locked

    def write(self, text): ...
    def close(self): ...


class BaseDeviceTest(unittest.TestCase):
    def setUp(self):
        FakePort.locked, FakePort.opened = set(), []
        patch = mock.patch.object(board, "SerialTransport", FakePort)
        patch.start()
        self.addCleanup(patch.stop)
        self.ports = []
        self.prefs = mock.Mock(saved={})
        self.prefs.value.side_effect = lambda k, d=None: self.prefs.saved.get(k, d)
        self.prefs.setValue.side_effect = self.prefs.saved.__setitem__
        self.base = BaseDevice(self.prefs, ports=lambda: list(self.ports))
        self.shown = []
        self.base.ports_changed.connect(lambda ports, busy: self.shown.append(busy))
        self.addCleanup(self.base._timer.stop)
        self.addCleanup(self.base.board.disconnect)
        self.base.start()

    def answer(self):
        self.base.board.transport.data.emit("[sys.0.swver?|1.17.1]\n")

    def test_connects_by_itself_and_remembers_the_port(self):
        self.ports = [("COM5", "", True), ("COM3", "", False)]
        self.base.scan()
        self.assertEqual((self.base.level, self.base.detail), (BUSY, "COM5"))
        self.answer()
        self.assertEqual((self.base.level, self.base.status), (ON, "Conectada"))
        self.assertEqual(self.base.detail, "COM5  ·  firmware 1.17.1")
        self.assertEqual(self.prefs.saved["port"], "COM5")
        self.assertFalse(self.base._timer.isActive())

    def test_prefers_the_last_port_and_ignores_unknown_ones(self):
        self.prefs.saved["port"] = "COM7"
        self.ports = [("COM3", "", False)]
        self.base.scan()
        self.assertEqual(FakePort.opened, [])
        self.ports = [("COM5", "", True), ("COM7", "", True)]
        self.base.scan()
        self.assertEqual(FakePort.opened, ["COM7"])

    def test_port_that_does_not_open_waits_until_it_is_plugged_again(self):
        FakePort.locked = {"COM5"}
        self.ports = [("COM5", "", True)]
        self.base.scan()
        self.assertEqual(self.shown[-1], "")            # a tela não fica presa em "Conectando em COM5…"
        self.base.scan()
        self.assertEqual(FakePort.opened, ["COM5"])
        ports, self.ports = self.ports, []
        self.base.scan()
        self.ports = ports
        self.base.scan()
        self.assertEqual(FakePort.opened, ["COM5", "COM5"])

    def test_disconnecting_by_hand_does_not_connect_again(self):
        self.ports = [("COM5", "", True)]
        self.base.scan()
        self.answer()
        self.base.disconnect_base()
        self.assertEqual((self.base.level, self.base.status), (OFF, "Desconectada"))
        self.base.scan()
        self.assertEqual(FakePort.opened, ["COM5"])
        self.assertTrue(self.base._timer.isActive())

    def test_changing_port_while_connecting_keeps_the_new_name(self):
        self.ports = [("COM5", "", True), ("COM7", "", True)]
        self.base.connect_port("COM5")
        self.base.connect_port("COM7")
        self.assertEqual((self.base.board.state, self.base.detail), (CONNECTING, "COM7"))
        self.answer()
        self.assertEqual(self.prefs.saved["port"], "COM7")

    def test_demo_says_it_is_a_demo_and_does_not_touch_the_saved_port(self):
        self.prefs.saved["port"] = "COM5"
        self.base.start_demo()
        self.assertIsInstance(self.base.board.transport, DemoTransport)
        self.answer()
        self.assertEqual((self.base.board.state, self.base.status), (CONNECTED, "Demonstração"))
        self.assertEqual(self.prefs.saved["port"], "COM5")
        self.base.disconnect_base()
        self.assertEqual(self.base.board.state, DISCONNECTED)


NEWEST = firmware.read(firmware.bundled_path(devices.RIM), devices.RIM.magic).version


class FakeRim:
    """Um aro no lugar do canal da hidapi: recebe relatórios e responde como o firmware."""

    def __init__(self, fw=NEWEST, **config):
        self.config = {"encms": 50, "debounce": 5, "bright": 30, "ledrev": 0, "idle": 1, "idler": 0, "idleg": 80,
                       "idleb": 255, "idlebr": 50, **config}
        self.info = {"fw": fw, "name": "OnTrack Aro", "buttons": 12, "encoders": 2, "leds": 10}
        self.got: list[dict] = []
        self.unplugged = self.closed = False
        self._out = b""
        self._lock = threading.Lock()

    def say(self, message: dict):
        with self._lock:
            self._out += json.dumps(message).encode() + b"\n"

    def write(self, data: bytes) -> int:
        if self.unplugged:
            return -1
        assert len(data) == 64 and data[0] == 1 and data[1] <= 62
        for line in data[2:2 + data[1]].decode().splitlines():
            m = json.loads(line)
            self.got.append(m)
            if "set" in m:
                self.config.update(m["set"])
            if "set" in m or m.get("get") == "config":
                self.say({"config": self.config})
            elif m.get("get") == "info":
                self.say({"info": self.info})
            elif m.get("get") == "state":
                self.say({"state": {"btn": 0, "simhub": False}})
        return len(data)

    def read(self, size: int, timeout_ms: int):
        if self.unplugged:
            raise OSError("read error")
        with self._lock:
            part, self._out = self._out[:62], self._out[62:]
        if part:
            return list((bytes([1, len(part)]) + part).ljust(64, b"\0"))
        time.sleep(timeout_ms / 1000)
        return []

    def close(self):
        self.closed = True


def wait_for(ready, seconds=5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if ready():
            return True
        time.sleep(0.005)
    return False


class MessagesTest(unittest.TestCase):
    def test_every_message_fits_in_one_report(self):
        everything = {cmd: 255 for cmd in rim.PARAMS}
        lines = app_link.set_lines(everything)
        self.assertGreater(len(lines), 1)
        merged = {}
        for line in (*lines, *app_link.HELLO):
            data = app_link.report(line)
            self.assertEqual(len(data), 64)
            self.assertEqual(data[2:2 + data[1]], line.encode() + b"\n")
            merged.update(json.loads(line).get("set", {}))
        self.assertEqual(merged, everything)
        self.assertEqual(app_link.set_lines({}), [])
        with self.assertRaises(ValueError):
            app_link.report("x" * 62)

    def test_joins_pieces_and_skips_what_is_not_a_message(self):
        reader = app_link.LineReader()
        got = []
        for part in (b'btn":5}}\n{"state":{"b', b'tn":3}}\n[1]\n\n{"te', b'st":"ok"}\n'):
            got += reader.feed(bytes([1, len(part)]) + part.ljust(62, b"?"))
        self.assertEqual(got, [{"state": {"btn": 3}}, {"test": "ok"}])
        self.assertEqual(reader.feed(b""), [])

    def test_button_names_follow_the_firmware_numbering(self):
        names = rim.button_names(12, 2, "2.6.2")
        self.assertEqual(names[:4], ["Borboleta direita", "Borboleta esquerda", "Botão 3", "Botão 4"])
        self.assertEqual(names[6:], ["Encoder 1, clique", "Encoder 2, clique", "Encoder 1, anti-horário",
                                     "Encoder 1, horário", "Encoder 2, anti-horário", "Encoder 2, horário"])
        self.assertEqual(rim.button_names(12, 2, "2.6.1")[8:10], ["Encoder 1, horário", "Encoder 1, anti-horário"])
        for total, encoders in ((0, 0), (5, 0), (16, 2)):
            self.assertEqual(len(rim.button_names(total, encoders, "2.6.2")), total)


class RimDeviceTest(unittest.TestCase):
    def setUp(self):
        self.rim = FakeRim()
        self.opened = []
        self.device = rim.RimDevice(link=lambda parent: app_link.AppLink(parent, self.open))
        self.addCleanup(self.device.close)
        patch = mock.patch.object(hid_link, "RETRY_S", 0.02)
        patch.start()
        self.addCleanup(patch.stop)

    def open(self):
        if self.rim is None or self.rim.unplugged:
            return None
        self.opened.append(self.rim)
        return self.rim

    def connect(self):
        self.device.set_present(True)
        self.assertTrue(wait_for(lambda: self.device.state == CONNECTED))

    def test_connects_and_reads_everything(self):
        states = []
        # O cartão de ajuste só mostra o valor que chega com o equipamento já conectado
        self.device.value_changed.connect(lambda k, v: states.append(self.device.state))
        self.connect()
        self.assertEqual((self.device.level, self.device.status, self.device.detail), (ON, "Conectado", f"Firmware {NEWEST}"))
        self.assertEqual(self.device.values[rim.BRIGHT.key], 30)
        self.assertEqual(set(states), {CONNECTED})
        self.assertEqual(len(self.device.buttons), 12)

    def test_buttons_and_simhub_live(self):
        self.connect()
        pressed, simhub = [], []
        self.device.pressed_changed.connect(pressed.append)
        self.device.simhub_changed.connect(simhub.append)
        for btn in (5, 5, 0):
            self.rim.say({"state": {"btn": btn, "simhub": True}})
        self.assertTrue(wait_for(lambda: pressed == [5, 0]))
        self.assertEqual(simhub, [True])

    def test_dragging_a_slider_sends_the_last_value(self):
        self.connect()
        for v in range(31, 80):
            self.device.set_value(rim.BRIGHT.key, v)
        self.assertTrue(wait_for(lambda: self.rim.config["bright"] == 79))
        self.assertLessEqual(len([m for m in self.rim.got if "set" in m]), 3)
        self.assertEqual(self.device.values[rim.BRIGHT.key], 79)

    def test_late_answer_does_not_move_the_slider_being_dragged(self):
        self.connect()
        self.device.set_value(rim.BRIGHT.key, 60)
        self.device._on_message({"config": {**self.rim.config, "bright": 30, "encms": 90}})
        self.assertEqual(self.device.values[rim.BRIGHT.key], 60)
        self.assertEqual(self.device.values[rim.ENCMS.key], 90)

    def test_last_change_is_sent_even_when_the_app_closes_right_after(self):
        self.connect()
        self.device.set_value(rim.BRIGHT.key, 77)
        self.device.close()
        self.assertEqual(self.rim.config["bright"], 77)
        self.assertTrue(self.rim.closed)
        self.assertEqual(self.device.state, DISCONNECTED)

    def test_comes_back_after_the_cable_is_pulled(self):
        self.connect()
        self.rim.say({"state": {"btn": 4, "simhub": False}})
        self.assertTrue(wait_for(lambda: self.device.pressed == 4))
        self.rim.unplugged = True
        self.assertTrue(wait_for(lambda: self.device.state == CONNECTING))
        self.assertEqual((self.device.pressed, self.device.values), (0, {}))
        self.device.set_present(False)
        self.assertEqual((self.device.level, self.device.status), (OFF, "Desconectado"))
        self.rim = FakeRim(bright=55)
        self.connect()
        self.assertEqual(self.device.values[rim.BRIGHT.key], 55)
        self.assertEqual(len(self.opened), 2)

    def test_rim_that_stops_answering_is_opened_again(self):
        with mock.patch.object(app_link, "SILENCE_S", 0.1):
            self.connect()
            self.assertTrue(wait_for(lambda: len(self.opened) >= 2))

    def test_setting_the_firmware_does_not_have_is_marked(self):
        del self.rim.config["idlebr"]
        missing = []
        self.device.unsupported.connect(missing.append)
        self.connect()
        self.assertEqual(missing, [rim.IDLEBR.key])

    def test_every_animation_of_the_firmware_is_offered(self):
        for folder, device in (("aro-usb", rim.RimDevice), ("iflag", iflag.IFlagDevice)):
            with self.subTest(folder):
                with open(os.path.join(ROOT, "firmware", folder, "src", "idle.h"), encoding="utf-8") as f:
                    kinds = re.findall(r"IDLE_\w+", re.search(r"enum IdleKind[^{]*{(.*?)}", f.read(), re.S)[1])
                idle = device.PARAMS["idle"]
                self.assertEqual(kinds[-1], "IDLE_COUNT")
                self.assertEqual(sorted(v for _, v in idle.choices), list(range(len(kinds) - 1)))
                self.assertEqual((idle.min, idle.max), (0, len(kinds) - 2))

    def test_new_animations_need_the_new_firmware(self):
        for idle, fw, total in ((rim.IDLE, "", 4), (rim.IDLE, "2.7.0", 4), (rim.IDLE, "2.8.0", 14), (iflag.IDLE, "", 3),
                                (iflag.IDLE, "1.0.0", 3), (iflag.IDLE, "1.1.0", 13), (iflag.IDLE, "1.2.0", 14)):
            with self.subTest(idle.key, fw=fw):
                self.assertEqual(sorted(v for _, v in idle.choices if idle.choice_if(v, {"fw": fw})), list(range(total)))

    def test_demo_gives_way_to_the_real_rim(self):
        self.device.set_demo(True)
        self.assertEqual((self.device.state, self.device.status), (CONNECTED, "Demonstração"))
        self.device.set_value(rim.BRIGHT.key, 10)
        self.connect()
        self.assertTrue(wait_for(lambda: self.device.status == "Conectado"))
        self.assertEqual(self.device.values[rim.BRIGHT.key], 30)
        self.device.set_present(False)
        self.assertEqual(self.device.status, "Demonstração")
        self.device.set_demo(False)
        self.assertEqual(self.device.state, DISCONNECTED)


# A janela de verdade, com a base simulada. Num processo à parte, como em test_startup.py.
WINDOW = textwrap.dedent("""
    import json, os, tempfile
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QCoreApplication, QSettings, QStandardPaths, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    QStandardPaths.setTestModeEnabled(True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    QCoreApplication.setOrganizationName("OnTrackTest")
    QCoreApplication.setApplicationName("OnTrackTest")
    QSettings().setValue("page", 2)                      # a 0.2.4 fechou na aba Efeitos
    app = QApplication([])
    from ontrack.board import CONNECTED
    from ontrack.devices import app_link, openffboard, usb
    from tests.test_devices import FakeRim
    openffboard.list_ports = lambda: []                  # nunca a base ou o aro ligados neste PC
    usb.is_present = lambda *_: False
    from ontrack.ui.leds_page import ColorCard
    from ontrack.ui.window import MainWindow
    win = MainWindow()
    win.show()
    out = {}

    def wait(ready):
        for _ in range(300):
            if ready():
                return
            QTest.qWait(10)

    def snap(name):
        app.processEvents()
        view = win.base_view
        out[name] = {"title": win.title_lbl.text(), "actions": win.actions_bar.isVisible(),
                     "home": win.home.isVisible(), "connect": view.connect_page.isVisible(),
                     "page": view.page_list[view.pages.currentIndex()].title if view.pages.isVisible() else None,
                     "status": win.home.cards[0].status_lbl.text(), "disconnect": view.disconnect_btn.isVisible()}

    snap("start")
    QTest.mouseClick(win.home.cards[0], Qt.MouseButton.LeftButton)
    snap("card")
    win.base_view.tabs.button(4).click()
    snap("profiles")
    win.base_view.tabs.button(2).click()
    win.base_view.connect_page.start_demo.emit()
    wait(lambda: win.board.state == CONNECTED)
    snap("demo")
    win.nav_buttons["inicio"].click()
    snap("home")
    win.actions_bar.estop_btn.click()
    wait(lambda: win.board._tele.get("estop") == 1)
    out["estop"] = win.board._tele.get("estop")
    win.actions_bar.profile_clicked.emit()
    snap("chip")
    win.base_view.disconnect_btn.click()
    snap("end")
    fake = FakeRim(idle=3)
    app_link.open_channel = lambda known: fake
    gauge = win.base_view.dashboard.gauge
    out["gauge"] = [gauge.rim]
    for key, present in (("hypr", True), ("aro", True), ("hypr", False)):
        win._on_usb(key, present)
        out["gauge"].append(gauge.rim)
    QTest.mouseClick(win.home.cards[1], Qt.MouseButton.LeftButton)
    win.nav_buttons["aro"].click()
    view = win.rim_view
    out["waiting"] = view.offline.isVisible()
    wait(lambda: win.rim.state == CONNECTED)
    app.processEvents()
    out["rim"] = [win.title_lbl.text(), view.offline.isVisible(), view.pages.isVisible(), win.home.cards[1].status_lbl.text()]
    fake.say({"state": {"btn": 0b1001, "simhub": True}})
    glow = view.page_list[0].glow
    wait(lambda: glow.levels[3] == 1.0)
    out["glow"] = [i + 1 for i, level in enumerate(glow.levels) if level]
    view.tabs.button(1).click()
    leds = view.page_list[1]
    app.processEvents()
    out["leds"] = [leds.busy_lbl.isVisible(), leds.test_btn.isEnabled()]
    leds.findChildren(ColorCard)[0].buttons[1].click()       # #FF5000
    leds.test_btn.click()
    wait(lambda: fake.config["idler"] == 255 and {"test": "leds"} in fake.got)
    out["sent"] = [fake.config[c] for c in ("idler", "idleg", "idleb")], {"test": "leds"} in fake.got
    # Sai sem fechar a janela, com a thread do aro ainda rodando: o processo não pode cair
    print(json.dumps(out, ensure_ascii=False))
""")


class WindowTest(unittest.TestCase):
    def test_navigation_between_home_base_and_rim(self):
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-c", WINDOW], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout.strip().splitlines()[-1])
        base = devices.BASE.name

        def check(step, **want):
            self.assertEqual({k: got[step][k] for k in want}, want, step)

        check("start", title="Início", home=True, actions=False, status="Desconectada")
        check("card", title=base, home=False, connect=True, page=None, disconnect=False)
        check("profiles", connect=False, page="Perfis", actions=False)       # Perfis abre sem a base
        check("demo", connect=False, page="Efeitos", actions=True, disconnect=True)
        check("home", title="Início", home=True, actions=True, status="Demonstração")
        self.assertEqual(got["estop"], 1)                                    # Parar motor vale no Início
        check("chip", title=base, page="Perfis")
        check("end", actions=False, status="Desconectada", disconnect=False)
        self.assertEqual(got["gauge"], ["", "hypr", "aro", "aro"])           # o Painel mostra o aro que está ligado
        self.assertTrue(got["waiting"])
        self.assertEqual(got["rim"], [devices.RIM.name, False, True, "Conectado"])
        self.assertEqual(got["glow"], [1, 4])
        self.assertEqual(got["leds"], [True, True])
        self.assertEqual(got["sent"], [[255, 80, 0], True])


if __name__ == "__main__":
    unittest.main()
