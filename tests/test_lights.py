import os
import re
import tempfile
import threading
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication

from ontrack import light_art, lights
from ontrack.board import CONNECTED
from ontrack.devices import light_link
from ontrack.devices.app_link import AppLink
from ontrack.devices.iflag import IFlagDevice
from ontrack.devices.light_link import LightLink
from ontrack.devices.rim import RimDevice
from ontrack.games import readers
from ontrack.games.readers import Telemetry
from ontrack.games.watcher import GameWatcher
from ontrack.lights import AUTO, FIRST, ONTRACK, SHIFT, SIMHUB, SOURCE, SPOTTER, Lights
from tests.test_devices import FakeRim
from tests.test_games import Pc, lmu, LMU_CAR
from tests.test_iflag import FakeIFlag
from tests.test_shortcuts import wait_for

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RED, BLUE, OFF = light_art.RED, light_art.BLUE, light_art.BLACK


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


class Leds:
    """Os LEDs de um equipamento, com as regras do ledsSimHubReport do firmware (leds.cpp)."""

    def __init__(self, count: int, app_channel=None):
        self.count, self.app = count, app_channel
        self.incoming, self.shown = bytearray(3 * count), bytes(3 * count)
        self.active = self.unplugged = False
        self.frames: list[bytes] = []
        self.opened = self.closed = 0

    def open(self):
        if self.unplugged:
            return None
        self.opened += 1
        return self

    def close(self):
        self.closed += 1

    def write(self, data: bytes) -> int:
        if self.unplugged:
            return -1
        assert len(data) == 64 and data[0] == 0x68
        self.receive(*data[1:4], data[4:])
        return len(data)

    def receive(self, start, count, draw, rgb):
        self.set_active(draw != 3)
        if draw >= 2:
            self.incoming, self.shown = bytearray(3 * self.count), bytes(3 * self.count)
            return
        assert 3 * count <= len(rgb) and start + count <= self.count
        self.incoming[3 * start:3 * (start + count)] = rgb[:3 * count]
        if draw == 1:
            self.shown = bytes(self.incoming)
            self.frames.append(self.shown)

    def set_active(self, on):
        """Quem manda cores, seja quem for, aparece no `state` do canal do OnTrack."""
        if on != self.active:
            self.active = on
            if self.app:
                self.app.say({"state": {"btn": 0, "simhub": on}})


class LinkTest(unittest.TestCase):
    def test_reports_are_the_ones_the_firmware_reads(self):
        for folder, count in (("aro-usb", 10), ("iflag", 64)):
            with open(os.path.join(ROOT, "firmware", folder, "src", "usb_device.cpp"), encoding="utf-8") as f:
                self.assertEqual(int(re.search(r"REPORT_SIMHUB_LEDS = (0x\w+)", f.read())[1], 16), light_link.REPORT_ID)
            picture = bytes(i % 251 for i in range(3 * count))
            leds = Leds(count)
            parts = light_link.reports(picture)
            self.assertEqual(len(parts), {10: 1, 64: 4}[count])
            for part in parts[:-1]:
                leds.write(part)
            self.assertEqual(leds.frames, [])              # só desenha com o quadro inteiro
            leds.write(parts[-1])
            self.assertEqual((leds.shown, leds.active), (picture, True))
            leds.write(light_link.reports(None)[0])
            self.assertEqual((any(leds.shown), leds.active), (False, False))

    def link(self, leds):
        link = LightLink(None, leds.open)
        self.addCleanup(link.stop)
        link.start()
        return link

    def test_shows_repeats_and_lets_go(self):
        old, light_link.REPEAT_S = light_link.REPEAT_S, 0.05
        self.addCleanup(setattr, light_link, "REPEAT_S", old)
        leds = Leds(10)
        link = self.link(leds)
        self.assertTrue(wait_for(lambda: leds.opened))
        self.assertEqual((leds.frames, leds.active), ([], False))      # nada para mostrar: não toma os LEDs
        link.show(RED * 10)
        self.assertTrue(wait_for(lambda: len(leds.frames) > 3))        # repete, para o equipamento não achar que fechou
        link.show(None)
        self.assertTrue(wait_for(lambda: not leds.active))
        link.show(BLUE * 10)
        self.assertTrue(wait_for(lambda: leds.shown == BLUE * 10))
        link.stop()
        self.assertEqual((leds.active, leds.closed), (False, 1))       # ao fechar, a espera volta na hora
        self.assertFalse([t for t in threading.enumerate() if t.name == "hid" and t.is_alive()])

    def test_cable_out_and_back(self):
        leds = Leds(10)
        link = self.link(leds)
        link.show(RED * 10)
        self.assertTrue(wait_for(lambda: leds.frames))
        leds.unplugged = True
        link.show(BLUE * 10)
        self.assertTrue(wait_for(lambda: leds.closed))
        leds.unplugged = False
        self.assertTrue(wait_for(lambda: leds.shown == BLUE * 10))


class ArtTest(unittest.TestCase):
    def test_bar_is_the_one_from_the_simhub_profile(self):
        path = os.path.join(ROOT, "firmware", "aro-usb", "simhub", "perfis", "OnTrack Aro - RPM.ledsprofile")
        with open(path, encoding="utf-8-sig") as f:
            segments = re.findall(r'"1;(\d+);#(\w{6});1;#0000FF"', f.read())
        self.assertEqual([color.hex().upper() for color in light_art.BAR], [color for _, color in segments])
        for i, (at, _) in enumerate(segments):
            count = lambda rpm: sum(any(c) for c in self.lit(rpm))
            self.assertEqual((count(100 * int(at) - 1), count(100 * int(at))), (i, i + 1))

    def lit(self, rpm, shift=100, now=0.0, max_rpm=10000, first=FIRST.default):
        colors = light_art.bar(Telemetry(rpm=rpm, max_rpm=max_rpm), first, shift, now)
        return [colors[i:i + 3] for i in range(0, 30, 3)]

    def test_bar(self):
        count = lambda leds: sum(any(c) for c in leds)
        self.assertEqual([count(self.lit(r)) for r in (0, 6999, 7000, 8200, 9699, 9700, 9999)], [0, 0, 1, 5, 9, 10, 10])
        self.assertEqual([count(self.lit(r, first=30)) for r in (2999, 3000, 6000, 9699, 9700)], [0, 1, 5, 9, 10])
        self.assertEqual(count(self.lit(8000, 80)), 10)                # o ponto de troca puxa a barra inteira
        self.assertEqual({tuple(self.lit(10000, now=n)) for n in (0.0, 0.05, 0.13)}, {(BLUE,) * 10})
        self.assertEqual(count(self.lit(10000, now=0.07)), 0)
        self.assertEqual(count(self.lit(5000, max_rpm=0)), 0)          # jogo que ainda não disse o giro máximo

    def test_every_picture_fills_the_panel(self):
        flags = [v for k, v in vars(readers).items() if k.isupper() and isinstance(v, str)]
        self.assertEqual(len(flags), 10)
        seen = set()
        for flag in ("", *flags):
            for age in (0.0, 0.2, 0.35, 0.7, 0.9, 4.9, 60.0):
                picture = light_art.panel(Telemetry(rpm=1, max_rpm=9000, flag=flag), 3, age, 95, 0.0)
                self.assertEqual(len(picture), 192, flag)
                seen.add((flag, picture))
        self.assertTrue(all(any(any(p) for f, p in seen if f == flag) for flag in flags))
        three = light_art.panel(Telemetry(rpm=1, max_rpm=9000), 3, 0, 95, 0)
        for flag in flags:                                             # só a verde e a branca devolvem a marcha
            self.assertEqual(light_art.panel(Telemetry(flag=flag), 3, 6.0, 95, 0) == three, flag in (readers.GREEN, readers.WHITE), flag)

    def test_gears(self):
        gear = lambda n, rpm=0, now=0.0: light_art.panel(Telemetry(rpm=rpm, max_rpm=1000), n, 0, 95, now)
        self.assertEqual(len({gear(n) for n in range(-1, 20)}), 21)
        self.assertEqual(gear(-3), gear(-1))
        self.assertEqual(gear(4, 960).replace(RED, BLUE), gear(4))     # na hora de trocar, em vermelho
        self.assertFalse(any(gear(4, 960, 0.15)))                      # e piscando


class LightsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "prefs.ini")
        old, lights.GRACE_S = lights.GRACE_S, 0.15
        self.addCleanup(setattr, lights, "GRACE_S", old)
        self.pc = Pc()
        self.watcher = GameWatcher(None, self.pc.running, self.pc.open)
        rim, flag = FakeRim(), FakeIFlag()
        self.leds = {"aro": Leds(10, rim), "iflag": Leds(64, flag)}
        self.rim = RimDevice(link=lambda parent: AppLink(parent, lambda: rim))
        self.iflag = IFlagDevice(link=lambda parent: AppLink(parent, lambda: flag))
        self.lights = self.make()
        for thing in (self.watcher, self.iflag, self.rim):             # na ordem contrária, como a janela
            self.addCleanup(thing.close)

    def make(self):
        return Lights(self.watcher, self.rim, self.iflag, QSettings(self.path, QSettings.Format.IniFormat),
                      make_link=lambda device, parent: LightLink(parent, self.leds[device.known.key].open))

    def plug(self):
        for d in (self.rim, self.iflag):
            d.set_present(True)
        self.assertTrue(wait_for(lambda: self.rim.state == self.iflag.state == CONNECTED))

    def play(self):
        self.pc.names.add("le mans ultimate.exe")
        self.pc.maps = lmu()
        self.game = self.pc.maps["LMU_Data"]
        self.watcher.scan()

    def scan(self, *names):
        self.pc.names = {"le mans ultimate.exe", *names}
        self.watcher.scan()

    def lit(self, on=True):
        return wait_for(lambda: all(bool(leds.active) == on and (not on or any(leds.shown)) for leds in self.leds.values()))

    def status(self):
        return [lamp.status for lamp in self.lights.lamps]

    def test_dark_on_purpose_until_the_game_closes(self):
        self.plug()
        self.play()
        self.assertTrue(self.lit())
        self.lights.set_dark(True)
        self.assertTrue(wait_for(lambda: not any(any(leds.shown) for leds in self.leds.values())))
        self.assertTrue(all(leds.active for leds in self.leds.values()))     # largados, mostrariam a animação de espera
        self.lights.set_dark(False)
        self.assertTrue(self.lit())
        self.lights.set_dark(True)
        self.pc.names.clear()
        self.watcher.scan()
        self.assertTrue(wait_for(lambda: not self.lights.dark))

    def test_from_the_track_to_closing_the_game(self):
        self.assertEqual(self.status(), ["Desconectado"] * 2)
        self.plug()
        self.assertEqual(self.status(), ["Com o OnTrack, esperando você entrar na pista"] * 2)
        self.assertEqual([leds.opened for leds in self.leds.values()], [0, 0])     # sem jogo, nem abre o canal
        self.play()
        self.assertTrue(self.lit())
        self.assertTrue(wait_for(lambda: self.status() == ["Com o OnTrack"] * 2))
        self.assertEqual((self.leds["aro"].shown, self.leds["iflag"].shown), (self.lights.bar, self.lights.panel))
        seven = light_art.panel(Telemetry(rpm=1, max_rpm=9000), 7, 0, 95, 0)
        self.assertEqual(self.leds["iflag"].shown, seven)
        self.game.put(1632 + 115, "?", False)                          # voltou para o menu
        self.assertTrue(self.lit(False))
        self.game.put(1632 + 115, "?", True)
        self.assertTrue(self.lit())
        self.pc.names.clear()
        self.watcher.scan()
        self.assertEqual([(leds.active, leds.closed) for leds in self.leds.values()], [(False, 1)] * 2)
        self.assertEqual((self.lights.bar, self.lights.panel), (None, None))

    def test_neutral_between_gears_does_not_show(self):
        old, lights.NEUTRAL_S = lights.NEUTRAL_S, 0.25
        self.addCleanup(setattr, lights, "NEUTRAL_S", old)
        self.plug()
        self.play()
        self.assertTrue(self.lit())
        self.game.put(LMU_CAR + 352, "id", 0, 3000.0)
        self.assertTrue(wait_for(lambda: self.watcher.telemetry.gear == 0))
        gear = lambda n: light_art.panel(Telemetry(rpm=3000, max_rpm=8200), n, 0, 95, 0)
        self.assertEqual(self.lights.panel, gear(7))
        self.assertTrue(wait_for(lambda: self.lights.panel == gear(0)))      # parou no neutro de verdade
        self.game.put(LMU_CAR + 352, "id", 6, 3000.0)
        self.assertTrue(wait_for(lambda: self.lights.panel == gear(6)))      # a marcha aparece na hora

    def test_simhub_opening_and_closing(self):
        self.plug()
        self.play()
        self.assertTrue(self.lit())
        self.scan("simhubwpf.exe")
        self.assertEqual(self.status(), ["Com o SimHub, que está aberto"] * 2)
        self.assertEqual([leds.active for leds in self.leds.values()], [False] * 2)
        self.scan()
        self.assertTrue(self.lit())

    def test_the_choice_is_saved(self):
        self.plug()
        self.play()
        self.scan("simhubwpf.exe")
        self.lights.set_value(SOURCE.key, ONTRACK)                     # o SimHub aberto para outras coisas
        self.assertTrue(self.lit())
        self.lights.set_value(SOURCE.key, SIMHUB)
        self.assertEqual((self.status(), self.leds["aro"].active), (["Com o SimHub"] * 2, False))
        self.lights.set_value(SHIFT.key, 80)
        self.lights.prefs.sync()
        self.assertEqual(self.make().values, {SOURCE.key: SIMHUB, FIRST.key: 70, SHIFT.key: 80, SPOTTER.key: 1})
        for strange in ("abc", 999, None):
            self.lights.prefs.setValue(SOURCE.key, strange)
            self.lights.prefs.sync()
            self.assertEqual(self.make().values[SOURCE.key], AUTO)

    def test_never_two_programs_at_once(self):
        self.plug()
        self.lights.set_value(SOURCE.key, ONTRACK)
        other = self.leds["aro"]
        other.receive(0, 1, 1, RED + bytes(57))                        # o SimHub já estava mandando no aro
        self.assertTrue(wait_for(lambda: self.rim.simhub))
        self.assertIn("desligue o aro nele", self.status()[0])
        self.play()
        self.assertTrue(wait_for(lambda: self.leds["iflag"].active))
        self.assertEqual((other.opened, len(other.frames)), (0, 1))
        other.receive(0, 0, 3, b"")                                    # desligaram o aro lá
        self.assertTrue(self.lit())
        self.assertTrue(wait_for(lambda: self.status() == ["Com o OnTrack"] * 2))

    def test_simulated_devices_have_no_lights(self):
        self.rim.set_demo(True)
        self.play()
        self.assertTrue(wait_for(lambda: self.lights.bar))             # a prévia na tela funciona do mesmo jeito
        self.assertEqual((self.status()[0], self.lights.rim.link), ("Demonstração", None))

    def test_device_leaving_and_closing_the_app(self):
        self.plug()
        self.play()
        self.assertTrue(self.lit())
        self.rim.hold(True)                                            # vai gravar o firmware dele
        self.assertEqual((self.lights.rim.link, self.leds["aro"].active, bool(self.lights.iflag.link)), (None, False, True))
        self.rim.hold(False)
        self.assertTrue(self.lit())
        self.watcher.close()
        self.rim.close()
        self.iflag.close()
        wait_for(lambda: False, 0.4)                                   # nada volta a abrir depois
        self.assertEqual([(lamp.link, leds.active) for lamp, leds in zip(self.lights.lamps, self.leds.values())], [(None, False)] * 2)


if __name__ == "__main__":
    unittest.main()
