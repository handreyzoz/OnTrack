import itertools
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
import zlib
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from ontrack import devices, settings
from ontrack.board import CONNECTED
from ontrack.devices import firmware, hid_link, rim
from ontrack.devices.app_link import AppLink
from ontrack.devices.device import BUSY, ON
from ontrack.devices.firmware import Firmware, UpdateLink
from ontrack.devices.firmware_update import IDLE, RETURNING, WRITING, FirmwareUpdate
from ontrack.profiles import ProfileStore
from tests.test_devices import FakeRim, wait_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


def make_image(version="2.7.0", size=6000, magic=devices.RIM.magic) -> bytes:
    """Um firmware que o equipamento aceitaria, com o cabeçalho do src/image.h."""
    major, minor, patch = map(int, version.split("."))
    image = bytearray(i * 7 & 255 for i in range(size))
    struct.pack_into("<II", image, 0, 0x20005000, 0x08002901)
    struct.pack_into("<II4sI", image, 0x1C, size, 0, magic, major << 16 | minor << 8 | patch)
    struct.pack_into("<I", image, 0x20, zlib.crc32(image[:0x20] + image[0x24:]))
    return bytes(image)


class FakeUpdater:
    """O programa de atualização do aro (boot/receiver.cpp), com as mesmas regras."""

    def __init__(self, usb: "FakeUsb"):
        self.usb = usb
        self.size = self.next = 0
        self.data = bytearray()
        self.answers: list[bytes] = []
        self.gone = self.closed = False

    def write(self, report: bytes) -> int:
        if self.gone:
            return -1
        assert len(report) == 64 and report[0] == 1
        time.sleep(self.usb.delay_s)
        command = report[1]
        status = {2: self._start, 3: self._store, 4: self._finish, 5: self._run}[command](report[2:])
        self.answers.append(struct.pack("<BBBBBIIII", 1, command, status, 1, 0, self.next, self.size, 53 * 1024, 0).ljust(64, b"\0"))
        return 64

    def read(self, size, timeout_ms):
        if self.gone:
            raise OSError("read error")
        if self.answers:
            return list(self.answers.pop(0))
        time.sleep(min(timeout_ms, 50) / 1000)
        return []

    def _start(self, body) -> int:
        size, = struct.unpack_from("<I", body)
        self.size = self.next = 0
        self.data.clear()
        if size <= 1024 or size > 53 * 1024 or size % 4:
            return 1
        self.size = size
        return 0

    def _store(self, body) -> int:
        at, n = struct.unpack_from("<IB", body)
        if self.usb.lose_next:                     # um pedaço que não chegou: o seguinte vem fora de ordem
            self.usb.lose_next = False
            self.next -= 56
            del self.data[-56:]
        if self.usb.drop_at is not None and at >= self.usb.drop_at:
            self.usb.drop()
        if not self.size or at != self.next:
            return 2
        if not n or n > 56 or n % 4 or at + n > self.size:
            return 1
        if at == 0 and self.usb.refuse:
            self.size = 0
            return 3
        self.data += body[5:5 + n]
        self.next += n
        self.usb.intact = self.usb.intact and self.next <= 1024
        return 0

    def _finish(self, body) -> int:
        if not self.size or self.next != self.size:
            return 2
        self.size = 0
        got = firmware.parse(bytes(self.data), self.usb.magic)
        if not got:
            return 3
        self.usb.rim.info["fw"], self.usb.intact, self.usb.written = got.version, True, got.image
        return 0

    def _run(self, body) -> int:
        self.gone = True
        self.usb.come_back()
        return 0

    def close(self):
        self.closed = True


class FakeUsb:
    """Um aro (ou iFlag) inteiro: o firmware normal, o modo de atualização e a passagem de um para o outro."""

    def __init__(self, fw="2.6.1", boot=1, make=FakeRim, magic=devices.RIM.magic):
        self.make, self.magic = make, magic
        self.rim = make(fw)
        if boot:
            self.rim.info["boot"] = boot
        self.updating = self.refuse = self.lose_next = self.stuck = False
        self.intact = True               # há um firmware inteiro gravado
        self.drop_at: int | None = None
        self.drops_left = 0
        self.delay_s = 0.0
        self.written = b""
        self.updaters: list[FakeUpdater] = []

    def open_rim(self):
        if self.updating or self.stuck:
            return None
        if self.rim.unplugged:
            self.rim, old = self.make(), self.rim
            self.rim.info, self.rim.config = old.info, old.config
        write = self.rim.write

        def listen(data, rim=self.rim):
            sent = write(data)
            if any("update" in m for m in rim.got):
                rim.unplugged = self.updating = True
            return sent
        self.rim.write = listen
        return self.rim

    def open_updater(self):
        if not self.updating:
            return None
        self.updaters.append(FakeUpdater(self))
        return self.updaters[-1]

    def drop(self):
        self.drops_left -= 1
        if self.drops_left <= 0:
            self.drop_at = None
        self.updaters[-1].gone = True
        raise OSError("o cabo soltou")

    def come_back(self):
        self.updating = False


class FirmwareFileTest(unittest.TestCase):
    def test_bundled_firmware_is_whole_and_is_the_one_in_the_repository(self):
        for known, folder, built in ((devices.RIM, "aro-usb", "simhub/firmware/aro.bin"),
                                     (devices.IFLAG, "iflag", ".pio/build/bluepill/firmware.bin"),
                                     (devices.BOX, "button-box", ".pio/build/f407/firmware.bin")):
            bundled = firmware.read(firmware.bundled_path(known), known.magic)
            self.assertIsNotNone(bundled, folder)
            with open(os.path.join(ROOT, "firmware", folder, "src", "config.h"), encoding="utf-8") as f:
                version = re.search(r'FW_VERSION "([\d.]+)"', f.read()).group(1)
            self.assertEqual(bundled.version, version, f"Compile (pio run) e copie firmware/{folder}/{built} "
                                                       f"para ontrack/ui/assets/{known.key}-firmware.bin")

    def test_refuses_what_is_not_a_whole_firmware(self):
        good = make_image("2.7.1")
        self.assertEqual(firmware.parse(good, devices.RIM.magic).version, "2.7.1")
        flipped = bytearray(good)
        flipped[3000] ^= 1
        bootloader = good[:0x24] + b"OTB1" + good[0x28:]
        for bad in (b"", b"OTA1", bytes(flipped), good[:-4], good + b"\0" * 4, bootloader, bytes(5000)):
            self.assertIsNone(firmware.parse(bad, devices.RIM.magic))
        self.assertIsNone(firmware.read("nao-existe.bin", devices.RIM.magic))
        for own, other in itertools.permutations(devices.OWN, 2):  # o firmware de um não serve no outro
            self.assertIsNone(firmware.read(firmware.bundled_path(own), other.magic))


class RimUpdateTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(hid_link, "RETRY_S", 0.02)
        patch.start()
        self.addCleanup(patch.stop)

    def connect(self, usb: FakeUsb, bundled="2.7.0"):
        self.usb = usb
        self.device = rim.RimDevice(
            link=lambda parent: AppLink(parent, usb.open_rim),
            update_link=lambda firmware, parent: UpdateLink(firmware, parent, usb.open_updater))
        self.addCleanup(self.device.close)
        self.update = self.device.update
        self.update.bundled = Firmware(make_image(bundled), bundled)
        self.seen = []
        self.device.changed.connect(lambda: self.seen.append((self.update.phase, self.update.percent)))
        self.device.set_present(True)
        self.assertTrue(wait_for(lambda: self.device.state == CONNECTED))

    def test_updates_and_comes_back_with_the_new_version(self):
        self.connect(FakeUsb("2.6.1"))
        self.assertEqual(self.device.detail, "Firmware 2.6.1  ·  2.7.0 disponível")
        self.device.set_value(rim.BRIGHT.key, 64)         # mudou logo antes: o ajuste não se perde
        self.assertTrue(self.update.offered)
        self.update.start(self.update.bundled)
        self.assertEqual((self.device.level, self.device.status), (BUSY, "Atualizando, 0%"))
        self.assertFalse(self.update.allowed)
        self.assertTrue(wait_for(lambda: self.update.phase == IDLE))
        self.assertEqual((self.update.result, self.update.failed), ("Pronto: o aro está com o firmware 2.7.0.", False))
        self.assertEqual(self.usb.written, self.update.bundled.image)
        self.assertEqual((self.device.level, self.device.detail), (ON, "Firmware 2.7.0"))
        self.assertEqual(self.device.values[rim.BRIGHT.key], 64)
        self.assertFalse(self.update.offered)
        percents = [p for phase, p in self.seen if phase == WRITING]
        self.assertEqual(percents, sorted(percents))
        self.assertGreater(len(set(percents)), 50)
        self.assertIn((RETURNING, 100), self.seen)
        self.assertTrue(all(u.closed for u in self.usb.updaters))

    def test_offers_only_what_makes_sense(self):
        self.connect(FakeUsb("2.7.0"))
        self.assertEqual((self.update.allowed, self.update.offered), (True, False))
        for fw, boot, bundled, offered in (("2.10.0", 1, "2.7.0", False), ("2.5.1", 0, "2.7.0", False), ("2.6.9", 1, "2.6.10", True)):
            self.device.close()
            self.connect(FakeUsb(fw, boot), bundled)
            self.assertEqual(self.update.offered, offered, fw)
        self.device.close()
        demo = rim.RimDevice()
        self.addCleanup(demo.close)
        demo.set_demo(True)
        self.assertEqual((demo.state, demo.update.allowed, demo.update.newer), (CONNECTED, False, False))
        demo.update.start(demo.update.bundled)
        self.assertEqual(demo.update.phase, IDLE)

    def test_lost_piece_is_sent_again(self):
        self.connect(FakeUsb())
        self.update.start(self.update.bundled)
        self.assertTrue(wait_for(lambda: self.update.percent > 10))
        self.usb.lose_next = True
        self.assertTrue(wait_for(lambda: self.update.phase == IDLE))
        self.assertEqual((self.update.failed, self.usb.written), (False, self.update.bundled.image))

    def test_loose_cable_starts_again_by_itself(self):
        self.connect(FakeUsb())
        self.usb.drop_at, self.usb.drops_left = 3000, 2
        self.update.start(self.update.bundled)
        self.assertTrue(wait_for(lambda: self.update.phase == IDLE))
        self.assertEqual((self.update.failed, self.usb.written), (False, self.update.bundled.image))
        self.assertEqual(len(self.usb.updaters), 3)

    def test_gives_up_and_can_be_finished_later(self):
        self.connect(FakeUsb())
        self.usb.drop_at, self.usb.drops_left = 3000, 99
        self.update.start(self.update.bundled)
        self.assertTrue(wait_for(lambda: self.update.phase == IDLE))
        self.assertTrue(self.update.failed)
        self.assertIn("caiu várias vezes", self.update.result)
        self.assertFalse(self.usb.intact)
        # O Windows mostra o aro no modo de atualização
        self.device.set_present(False)
        self.device.set_waiting(True)
        self.assertEqual((self.device.level, self.device.status), (BUSY, "Esperando firmware"))
        self.assertTrue(self.update.offered)
        self.usb.drop_at = None
        self.update.start(self.update.bundled)
        self.assertTrue(wait_for(lambda: self.update.phase == RETURNING))
        self.device.set_waiting(False)
        self.device.set_present(True)
        self.assertTrue(wait_for(lambda: self.update.phase == IDLE))
        self.assertEqual((self.update.failed, self.device.detail), (False, "Firmware 2.7.0"))

    def test_refusal_is_explained_and_keeps_the_old_firmware(self):
        self.connect(FakeUsb())
        self.usb.refuse = True
        self.update.start(self.update.bundled)
        self.assertTrue(wait_for(lambda: self.update.phase == IDLE))
        self.assertIn("o aro não reconheceu o firmware", self.update.result)
        self.assertTrue(self.usb.intact)
        self.assertEqual(len(self.usb.updaters), 1)        # não insiste

    def test_rim_that_never_shows_up_or_never_comes_back(self):
        self.connect(FakeUsb())
        with mock.patch.object(FirmwareUpdate, "QUIET_MS", 150), mock.patch.object(FirmwareUpdate, "RETURN_MS", 150):
            with mock.patch.object(self.usb, "open_updater", lambda: None):
                self.update._make_link = lambda firmware, parent: UpdateLink(firmware, parent, lambda: None)
                self.update.start(self.update.bundled)
                self.assertTrue(wait_for(lambda: self.update.phase == IDLE))
                self.assertIn("não entrou no modo de atualização", self.update.result)
            self.device.set_waiting(True)
            self.update._make_link = lambda firmware, parent: UpdateLink(firmware, parent, self.usb.open_updater)
            self.usb.stuck = True
            self.update.start(self.update.bundled)
            self.assertTrue(wait_for(lambda: self.update.phase == IDLE))
            self.assertIn("foi gravado, mas o aro não voltou", self.update.result)

    def test_closing_the_app_stops_the_thread(self):
        self.connect(FakeUsb())
        self.update.start(self.update.bundled)
        self.assertTrue(wait_for(lambda: self.update.percent > 5))
        self.device.close()
        self.assertTrue(self.usb.updaters[-1].closed)
        self.assertFalse([t for t in threading.enumerate() if t.name == "hid"])


class RimProfileTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "p.json")
        self.store = ProfileStore(self.path)

    def test_keeps_the_part_of_the_device_that_is_off(self):
        power = settings.POWER.key
        self.store.put("ACC", {power: 1000}, {"bright": 40, "idle": 2})
        self.store.put("ACC", {power: 2000}, {})
        self.store.put("ACC", {}, {"bright": 55})
        saved = ProfileStore(self.path).get("ACC")
        self.assertEqual((saved.values, saved.rim), ({power: 2000}, {"bright": 55}))

    def test_reads_old_files_and_ignores_what_is_strange(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "active": "Velho", "profiles": [
                {"name": "Velho", "values": {settings.POWER.key: 5}},
                {"name": "Novo", "aro": {"bright": 900, "idle": "x", "ledrev": 1, "debounce": 9, "nada": 1}},
                {"name": "Torto", "aro": [1, 2]}]}, f)
        old, new, odd = ProfileStore(self.path).profiles
        self.assertEqual((old.rim, new.rim, odd.rim), ({}, {"bright": 100}, {}))       # montagem do aro não entra
        self.assertEqual(ProfileStore(os.path.join(os.path.dirname(self.path), "outro.json")).import_file(self.path), ["Velho", "Novo"])

    def test_applies_to_the_rim_and_leaves_its_assembly_alone(self):
        fake = FakeRim(ledrev=1, debounce=8)
        device = rim.RimDevice(link=lambda parent: AppLink(parent, lambda: fake))
        self.addCleanup(device.close)
        device.apply({"bright": 10})                 # desligado: nada acontece
        device.set_present(True)
        self.assertTrue(wait_for(lambda: device.state == CONNECTED))
        self.assertEqual(set(device.profile_values()), {"bright", "idle", "idler", "idleg", "idleb", "idlebr", "encms"})
        device.apply({"bright": 44, "idle": 3, "ledrev": 0, "debounce": 1, "encms": 5})
        self.assertTrue(wait_for(lambda: fake.config["bright"] == 44 and fake.config["idle"] == 3))
        self.assertEqual((fake.config["ledrev"], fake.config["debounce"], fake.config["encms"]), (1, 8, 10))


# As telas de verdade, com o aro falso. Num processo à parte, como em test_startup.py.
WINDOW = textwrap.dedent("""
    import json, os, tempfile, time
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from unittest import mock
    from PySide6.QtCore import QCoreApplication, QSettings, QStandardPaths
    from PySide6.QtWidgets import QApplication, QInputDialog
    QStandardPaths.setTestModeEnabled(True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    QCoreApplication.setOrganizationName("OnTrackTest")
    QCoreApplication.setApplicationName("OnTrackTest")
    app = QApplication([])
    from ontrack import devices
    from ontrack.devices import hid_link, openffboard, rim, usb
    from ontrack.devices.app_link import AppLink
    from ontrack.devices.firmware import Firmware, UpdateLink
    from tests.test_rim_update import FakeUsb, make_image
    openffboard.list_ports = lambda: []                  # sem tocar no que estiver ligado neste PC
    usb.is_present = lambda *_: False
    hid_link.open_channel = lambda *_: None
    hid_link.RETRY_S = 0.02
    from ontrack.ui import window
    window.data_dir = lambda folder=tempfile.mkdtemp(): folder
    win = window.MainWindow()
    fake = FakeUsb("2.6.1")
    win.rim._make_link = lambda parent: AppLink(parent, fake.open_rim)
    win.rim.update._make_link = lambda firmware, parent: UpdateLink(firmware, parent, fake.open_updater)
    win.rim.update.bundled = Firmware(make_image("2.7.0", 8000), "2.7.0")
    fake.delay_s = 0.003
    win.show()

    def wait(ready):
        end = time.monotonic() + 8
        while time.monotonic() < end and not ready():
            app.processEvents()
            time.sleep(0.005)

    out = {}
    page, profiles = win.rim_view.page_list[2], win.base_view.page_list[4]
    out["off"] = [page.title_lbl.text(), page.update_btn.isHidden(), page.file_btn.isHidden()]
    out["new_off"] = profiles.new_btn.isEnabled()
    win._on_usb("aro", True)
    wait(lambda: win.rim.state == "connected")

    # Perfil só com o aro ligado
    with mock.patch.object(QInputDialog, "getText", return_value=("ACC", True)):
        profiles.new_btn.click()
    out["profile"] = win.store.get("ACC").rim["bright"]
    win.rim.set_value(rim.BRIGHT.key, 90)
    wait(lambda: fake.rim.config["bright"] == 90)
    card = profiles.grid.itemAt(0).widget()
    out["apply"] = card.apply_btn.isEnabled()
    card.apply_btn.click()
    wait(lambda: fake.rim.config["bright"] == 30)
    out["applied"] = [fake.rim.config["bright"], win.toast.text()]

    win.nav_buttons["aro"].click()
    out["old"] = [page.title_lbl.text(), page.now_tile.value.text(), page.new_tile.value.text(), page.update_btn.text(), page.update_btn.isHidden()]
    page.update_btn.click()
    app.processEvents()
    out["during"] = [win.rim_view.pages.currentIndex(), page.isVisible(), page.bar.isVisible(), page.update_btn.isHidden()]
    wait(lambda: win.rim.update.percent > 3)
    win.close()
    out["still_open"] = win.isVisible()
    wait(lambda: win.rim.update.phase == "idle")
    out["done"] = [page.title_lbl.text(), page.result_lbl.text(), page.now_tile.value.text(), page.bar.isVisible()]

    win._on_usb("aro", False)
    win.rim_view.go(0)
    win._on_usb(devices.RIM.updating.key, True)
    out["waiting"] = [win.rim_view.pages.currentIndex(), page.title_lbl.text(), page.update_btn.isVisible(), page.result_lbl.text(), win.home.cards[1].status_lbl.text()]
    win.rim_view.go(0)
    out["other_tab"] = win.rim_view.offline.title_lbl.text()
    win.close()
    out["closed"] = not win.isVisible()
    print(json.dumps(out, ensure_ascii=False))
""")


class WindowTest(unittest.TestCase):
    def test_firmware_tab_and_profiles_with_only_the_rim(self):
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-c", WINDOW], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.strip().splitlines()[-1]), {
            "off": ["Aro desligado", True, True],
            "new_off": False,
            "profile": 30,
            "apply": True,
            "applied": [30, "Perfil \"ACC\" aplicado no aro."],
            "old": ["Há uma versão mais nova", "2.6.1", "2.7.0", "Atualizar para a 2.7.0", False],
            "during": [2, True, True, True],
            "still_open": True,
            "done": ["O aro está em dia", "Pronto: o aro está com o firmware 2.7.0.", "2.7.0", False],
            "waiting": [2, "O aro está esperando um firmware", True, "", "Esperando firmware"],
            "other_tab": "O aro está em atualização",
            "closed": True,
        })


if __name__ == "__main__":
    unittest.main()
