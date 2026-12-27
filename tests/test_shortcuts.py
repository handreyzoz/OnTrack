import ctypes
import os
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication

from ontrack import devices, hotkeys, shortcuts
from ontrack.board import Board
from ontrack.demo import DemoTransport
from ontrack.devices import app_link
from ontrack.devices.gamepad import GamepadDevice, GamepadLink
from ontrack.devices.rim import RimDevice
from ontrack.hotkeys import ALT, CTRL, SHIFT, Hotkeys, Key
from ontrack.rotation import KEY, Notice, Rotation
from ontrack.shortcuts import ROTATION_DOWN, ROTATION_UP, Buttons, Shortcuts
from tests.test_devices import FakeRim
from tests.test_gamepad import FakePad

F9, F10 = Key(0x78), Key(0x79)


def setUpModule():
    global app
    app = QCoreApplication.instance() or QApplication([])


def wait_for(ready, seconds=5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if ready():
            return True
        time.sleep(0.002)
    return False


def pause(seconds):
    wait_for(lambda: False, seconds)


class Prefs(dict):
    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value


class FakeHotkeys(QObject):
    """No lugar do Windows: nenhuma tecla do computador é registrada."""
    pressed = Signal(object)

    def __init__(self):
        super().__init__()
        self.keys, self.refused = set(), set()

    def set_keys(self, keys):
        self.keys = set(keys)

    def close(self):
        self.keys = set()


class Base(DemoTransport):
    """A base simulada, com o volante parado no ângulo que o teste quiser."""
    angle = 0.0

    def _angle(self):
        return self.angle


class RotationOnTheBoardTest(unittest.TestCase):
    def setUp(self):
        self.board, self.base = Board(), Base()
        self.addCleanup(self.board.disconnect)
        self.board.connect_transport(self.base, demo=True)
        self.assertTrue(wait_for(lambda: self.board.values.get(KEY) == 900 and "angle" in self.board._tele))
        self.shown, self.settled = [], []
        self.board.value_changed.connect(lambda k, v: k == KEY and self.shown.append(v))
        self.board.rotation_settled.connect(self.settled.append)

    def test_the_old_answer_right_after_the_change_does_not_move_the_slider_back(self):
        self.board.set_value(KEY, 540, immediate=True)
        self.assertTrue(wait_for(lambda: self.settled))
        self.assertEqual((self.shown, self.settled, self.base.values[KEY]), ([540], [540], 540))

    def test_waits_for_the_wheel_to_come_back_inside_the_new_rotation(self):
        self.base.angle = 400.0
        self.assertTrue(wait_for(lambda: self.board._tele["angle"] > 390))
        self.board.set_value(KEY, 540, immediate=True)
        pause(0.3)
        self.assertTrue(self.board.rotation_waiting)
        self.assertEqual((self.shown, self.base.values[KEY]), ([540], 900))
        self.assertAlmostEqual(self.board._tele["angle"], 400, delta=1)      # ainda na escala da rotação antiga
        self.base.angle = 100.0
        self.assertTrue(wait_for(lambda: self.settled == [540]))
        self.assertFalse(self.board.rotation_waiting)
        self.assertTrue(wait_for(lambda: abs(self.board._tele["angle"] - 100) < 1))

    def test_a_profile_with_another_rotation(self):
        self.board.apply({KEY: 360, "axis.0.power": 8000})
        self.assertTrue(wait_for(lambda: self.settled == [360]))
        self.assertEqual(self.shown, [360])

    def test_a_board_that_refuses_wins(self):
        with mock.patch.object(Board, "ROTATION_TRIES", 3), mock.patch.object(self.base, "write", self.stubborn):
            self.board.set_value(KEY, 540, immediate=True)
            self.assertTrue(wait_for(lambda: self.settled == [900]))
        self.assertEqual((self.shown, self.board.values[KEY]), ([540, 900], 900))

    def stubborn(self, text):
        Base.write(self.base, text)
        self.base._next_degrees = 900


class RotationTest(unittest.TestCase):
    def setUp(self):
        self.prefs, self.board, self.base = Prefs(), Board(), Base()
        self.shortcuts = Shortcuts(self.prefs, RimDevice(), [], hotkeys=FakeHotkeys())
        self.rotation = Rotation(self.board, self.shortcuts, self.prefs)
        self.addCleanup(self.board.disconnect)
        self.notices: list[Notice] = []
        self.rotation.notice.connect(self.notices.append)

    def connect(self):
        self.board.connect_transport(self.base, demo=True)
        self.assertTrue(wait_for(lambda: self.board.values.get(KEY) == 900 and self.rotation._angle is not None))

    def last(self):
        n = self.notices[-1]
        return n.before, n.value, n.waiting

    def test_walks_the_list_and_stops_at_the_ends(self):
        self.connect()
        self.rotation.step(up=True)
        self.assertEqual(self.last(), ("900°", "1080°", False))
        self.rotation.step(up=True)
        self.assertEqual(self.last(), ("", "1080°", False))
        self.assertIn("maior", self.notices[-1].note)
        for want in ("900°", "540°", "360°"):              # apertos seguidos, sem esperar a base
            self.rotation.step(up=False)
            self.assertEqual(self.last()[1], want)
        self.assertEqual(self.notices[-1].options, ("360°", "540°", "900°", "1080°"))
        self.assertTrue(wait_for(lambda: self.base.values[KEY] == 360))

    def test_starts_from_a_rotation_outside_the_list(self):
        self.connect()
        self.board.set_value(KEY, 720, immediate=True)
        self.rotation.step(up=True)
        self.assertEqual(self.last(), ("720°", "900°", False))

    def test_one_shortcut_goes_around_and_two_do_not(self):
        self.connect()
        self.shortcuts.bind(ROTATION_UP, F9)
        for want in ("1080°", "360°"):
            self.shortcuts._hotkeys.pressed.emit(F9)
            self.assertEqual(self.last()[1], want)
        self.shortcuts.bind(ROTATION_DOWN, F10)
        self.shortcuts._hotkeys.pressed.emit(F10)
        self.assertEqual(self.last(), ("", "360°", False))

    def test_says_when_it_waits_and_when_it_is_done(self):
        self.base.angle = 400.0
        self.connect()
        self.assertTrue(wait_for(lambda: self.rotation._angle > 390))
        self.rotation.step(up=False)
        self.assertEqual(self.last(), ("900°", "540°", True))
        self.base.angle = 0.0
        self.assertTrue(wait_for(lambda: len(self.notices) == 2))
        self.assertEqual(self.last(), ("900°", "540°", False))
        self.assertEqual(self.notices[-1].note, "")

    def test_without_the_base(self):
        self.rotation.step(up=True)
        self.assertEqual(self.notices[-1].value, "Base desconectada")

    def test_unplugging_while_it_waits_takes_the_notice_away(self):
        self.base.angle = 400.0
        self.connect()
        self.assertTrue(wait_for(lambda: self.rotation._angle > 390))
        self.rotation.step(up=False)
        self.board.disconnect()
        self.assertEqual((self.notices[-1].value, self.notices[-1].waiting), ("Base desconectada", False))

    def test_the_list_is_kept_sorted_and_saved(self):
        self.rotation.set_steps([900, 240, 900, 5, 99999])
        self.assertEqual(self.rotation.steps, [240, 900])
        self.assertEqual(Rotation(self.board, self.shortcuts, self.prefs).steps, [240, 900])
        self.rotation.set_steps([])
        self.assertEqual(self.rotation.steps, [360, 540, 900, 1080])


class ShortcutsTest(unittest.TestCase):
    def setUp(self):
        self.prefs, self.fake, self.pads = Prefs(), FakeRim(), []
        self.rim = RimDevice(link=lambda parent: app_link.AppLink(parent, lambda: self.fake))
        self.pad = GamepadDevice(devices.F499, link=lambda known, parent: GamepadLink(known, parent, self.open_pad))
        self.pad.set_present(True)
        self.addCleanup(self.rim.close)
        self.addCleanup(self.pad.close)
        self.make()

    def make(self):
        self.shortcuts = Shortcuts(self.prefs, self.rim, [self.pad], hotkeys=FakeHotkeys())
        self.fired = []
        self.shortcuts.fired.connect(self.fired.append)

    def open_pad(self):
        self.pads.append(FakePad())
        return self.pads[-1]

    def connect_rim(self):
        self.rim.set_present(True)
        self.assertTrue(wait_for(lambda: len(self.rim.buttons) == 12))
        pause(Shortcuts.SETTLE_S + 0.05)

    def test_button_of_the_rim_even_with_a_short_touch(self):
        self.connect_rim()
        self.shortcuts.capture(ROTATION_UP)
        self.press_rim((10,), ())
        self.assertTrue(wait_for(lambda: self.shortcuts.bindings[ROTATION_UP]))
        self.assertEqual(self.shortcuts.bindings[ROTATION_UP], Buttons.of("aro", 10))
        self.assertEqual(self.shortcuts.name(Buttons.of("aro", 10)), "Aro OnTrack  ·  Encoder 1, horário")
        self.assertEqual(self.fired, [])                   # o toque que define não troca nada
        for btn in (0, 1 << 9, 0, 1 << 9, 1 << 9 | 1, 0):
            self.fake.say({"state": {"btn": btn, "simhub": False}})
        self.assertTrue(wait_for(lambda: len(self.fired) == 2))
        pause(0.1)
        self.assertEqual(self.fired, [ROTATION_UP] * 2)    # segurar não repete

    def press_rim(self, *states: tuple[int, ...]):
        """Cada estado: os botões apertados. O 7 é o clique do encoder 1; 11 e 12, os giros do 2."""
        for numbers in states:
            self.fake.say({"state": {"btn": Buttons.of("aro", *numbers).mask, "simhub": False}})

    def test_hold_one_and_turn_the_other(self):
        self.connect_rim()
        seen = []
        self.shortcuts.changed.connect(lambda: seen.append(self.shortcuts.chord))
        self.shortcuts.capture(ROTATION_UP)
        self.press_rim((7,), (7, 12), (7,), (7, 12), (7,))       # continuou girando depois de definir
        self.assertTrue(wait_for(lambda: self.shortcuts.bindings[ROTATION_UP]))
        pause(0.15)
        combo = Buttons.of("aro", 7, 12)
        self.assertEqual((self.shortcuts.bindings[ROTATION_UP], self.fired), (combo, []))
        self.assertIn(Buttons.of("aro", 7), seen)          # a tela mostra o que já está apertado
        self.assertEqual(self.shortcuts.name(combo), "Aro OnTrack  ·  Encoder 1, clique + Encoder 2, horário")
        self.shortcuts.bind(ROTATION_DOWN, Buttons.of("aro", 7, 11))
        self.press_rim((), (12,), (), (7,), ())             # um sozinho não vale
        pause(0.15)
        self.assertEqual(self.fired, [])
        self.press_rim((7,), (7, 12), (7,), (7, 12), (7,), (7, 11), (7,), ())
        self.assertTrue(wait_for(lambda: len(self.fired) == 3))
        self.assertEqual(self.fired, [ROTATION_UP, ROTATION_UP, ROTATION_DOWN])

    def test_the_order_does_not_matter_and_the_combination_beats_the_button_alone(self):
        self.connect_rim()
        self.shortcuts.bind(ROTATION_UP, Buttons.of("aro", 3, 4))
        self.shortcuts.bind(ROTATION_DOWN, Buttons.of("aro", 12))
        self.press_rim((4,), (3, 4), (), (3,), (3, 4), ())
        self.assertTrue(wait_for(lambda: self.fired == [ROTATION_UP] * 2))
        self.press_rim((1, 12), ())                         # com a borboleta apertada, o botão sozinho ainda vale
        self.assertTrue(wait_for(lambda: self.fired[2:] == [ROTATION_DOWN]))
        self.shortcuts.bind(ROTATION_UP, Buttons.of("aro", 7, 12))
        self.press_rim((7,), (7, 12), ())
        self.assertTrue(wait_for(lambda: self.fired[3:] == [ROTATION_UP]))
        pause(0.1)
        self.assertEqual(len(self.fired), 4)

    def test_combination_on_a_rim_of_another_brand_with_a_touch_shorter_than_a_frame(self):
        self.shortcuts.capture(ROTATION_UP)
        self.assertTrue(wait_for(lambda: self.pad.layout))
        pause(Shortcuts.SETTLE_S + 0.05)
        self.pads[0].press(0b1, 0b101, 0b1)
        self.assertTrue(wait_for(lambda: self.shortcuts.bindings[ROTATION_UP] == Buttons.of("f499", 1, 3)))
        self.assertEqual(self.shortcuts.name(Buttons.of("f499", 1, 3)), "Pokornyi F499  ·  botões 1 + 3")
        self.pads[0].press(0, 0b1, 0b101, 0b1, 0)
        self.assertTrue(wait_for(lambda: self.fired == [ROTATION_UP]))

    def hides(self):
        return [m["hide"] for m in self.fake.got if "hide" in m]

    def test_the_rim_hides_only_combinations_from_the_game(self):
        up, down = Buttons.of("aro", 7, 12), Buttons.of("aro", 7, 11)
        self.shortcuts.bind(ROTATION_UP, up)                # antes de o aro conectar
        self.connect_rim()
        self.assertEqual(self.hides(), [[up.mask]])
        self.shortcuts.bind(ROTATION_DOWN, down)
        self.assertTrue(wait_for(lambda: self.hides()[-1] == [down.mask, up.mask]))
        self.rim._hide_timer.start(150)                     # o aro esquece se ninguém repetir
        self.assertTrue(wait_for(lambda: self.hides()[-2:] == [[down.mask, up.mask]] * 2))
        self.shortcuts.bind(ROTATION_UP, Buttons.of("aro", 5))
        self.assertTrue(wait_for(lambda: self.hides()[-1] == [down.mask]))
        self.shortcuts.close()
        self.rim.close()                                    # o app fechou logo depois: o aro fica sabendo
        self.assertEqual(self.hides()[-1], [])
        self.assertFalse(self.rim._hide_timer.isActive())

    def test_old_firmware_and_pokornyi_are_not_asked_to_hide(self):
        self.shortcuts.bind(ROTATION_UP, Buttons.of("aro", 7, 12))
        self.shortcuts.bind(ROTATION_DOWN, Buttons.of("f499", 1, 2))
        self.fake.info["fw"] = "2.6.2"
        self.connect_rim()
        self.rim._send_hidden()
        pause(0.2)
        self.assertFalse(self.rim.hides)
        self.assertEqual(self.hides(), [])

    def test_the_demo_rim_presses_buttons_by_itself_and_does_not_count(self):
        self.shortcuts.capture(ROTATION_UP)
        self.rim.set_demo(True)
        pause(Shortcuts.SETTLE_S + 0.8)
        self.assertEqual(self.shortcuts.capturing, ROTATION_UP)

    def test_rim_of_another_brand_is_opened_only_when_needed(self):
        pause(0.1)
        self.assertEqual(self.pads, [])
        self.shortcuts.capture(ROTATION_DOWN)
        self.assertTrue(wait_for(lambda: self.pad.layout))
        self.shortcuts.cancel()
        self.assertTrue(self.pads[0].closed)
        self.shortcuts.bind(ROTATION_DOWN, Buttons.of("f499", 3))
        self.assertTrue(wait_for(lambda: self.pad.layout))
        self.pad.watch(True)
        self.pad.watch(False)                              # sair da tela de botões não corta o atalho
        pause(Shortcuts.SETTLE_S + 0.05)
        self.pads[1].press(0b100, 0)
        self.assertTrue(wait_for(lambda: self.fired == [ROTATION_DOWN]))
        self.assertEqual(self.shortcuts.name(Buttons.of("f499", 3)), "Pokornyi F499  ·  botão 3")
        self.shortcuts.bind(ROTATION_DOWN, None)
        self.assertTrue(self.pads[1].closed)

    def test_a_switch_already_on_when_the_rim_opens_is_not_a_touch(self):
        self.shortcuts.bind(ROTATION_UP, Buttons.of("f499", 5))
        self.assertTrue(wait_for(lambda: self.pad.layout))
        self.pads[0].press(0b10000)
        pause(Shortcuts.SETTLE_S + 0.05)
        self.pads[0].press(0b10001, 0b10000)
        pause(0.1)
        self.assertEqual(self.fired, [])
        self.pads[0].press(0, 0b10000)
        self.assertTrue(wait_for(lambda: self.fired == [ROTATION_UP]))

    def test_one_trigger_one_action_and_it_is_remembered(self):
        self.shortcuts.bind(ROTATION_UP, F9)
        self.shortcuts.bind(ROTATION_DOWN, Buttons.of("aro", 9))
        self.make()
        self.assertEqual(self.shortcuts.bindings, {ROTATION_UP: F9, ROTATION_DOWN: Buttons.of("aro", 9)})
        self.assertEqual(self.shortcuts._hotkeys.keys, {F9})
        self.shortcuts.bind(ROTATION_DOWN, F9)
        self.assertEqual(self.shortcuts.bindings, {ROTATION_UP: None, ROTATION_DOWN: F9})
        self.make()
        self.assertEqual(self.shortcuts.bindings, {ROTATION_UP: None, ROTATION_DOWN: F9})
        self.shortcuts.bind(ROTATION_UP, Buttons.of("aro", 12, 7))
        self.assertEqual(self.prefs["shortcuts/rotation_up"], "aro:7+12")
        self.make()
        self.assertEqual(self.shortcuts.bindings[ROTATION_UP], Buttons.of("aro", 7, 12))

    def test_strange_preferences_mean_no_shortcut(self):
        for text in ("", None, "aro", "aro:x", "aro:", "aro:0", "aro:7+", "tecla:1", "tecla:1:x", ":"):
            self.assertIsNone(shortcuts.from_text(text), text)


class HotkeysTest(unittest.TestCase):
    def test_which_keys_work_alone(self):
        self.assertTrue(all(Key(k).allowed for k in (0x78, 0x61, 0x13)))
        self.assertFalse(Key(0x47).allowed or Key(0x47, SHIFT).allowed)
        self.assertTrue(Key(0x47, CTRL).allowed and Key(0x47, ALT).allowed)
        self.assertEqual([Key(0x78).name, Key(0x47, CTRL | ALT).name, Key(0x61).name], ["F9", "Ctrl+Alt+G", "Num 1"])

    def test_the_thread_delivers_the_key_and_stops(self):
        h, seen = Hotkeys(), []
        self.addCleanup(h.close)
        h.pressed.connect(seen.append)
        rare = {Key(0x87, CTRL | ALT | SHIFT), Key(0x86, CTRL | ALT | SHIFT)}      # F24 e F23
        h.set_keys(rare)
        self.assertEqual(set(h.keys), rare)
        # A mesma mensagem que o Windows manda, sem apertar tecla nenhuma no computador
        ctypes.windll.user32.PostThreadMessageW(h._thread_id, hotkeys._WM_HOTKEY, 1, 0)
        self.assertTrue(wait_for(lambda: seen == [h.keys[1]]))
        thread = h._thread
        h.set_keys(set())
        self.assertFalse(thread.is_alive())


class OverlayTest(unittest.TestCase):
    def setUp(self):
        from ontrack.ui.overlay import Overlay
        self.overlay = Overlay()
        self.addCleanup(self.overlay.close)
        for name, ms in (("SHOW_MS", 150), ("IN_MS", 20), ("OUT_MS", 30)):
            setattr(self.overlay, name, ms)

    def test_never_takes_focus_or_clicks_and_goes_away(self):
        flags = self.overlay.windowFlags()
        for f in ("WindowStaysOnTopHint", "WindowTransparentForInput", "WindowDoesNotAcceptFocus"):
            self.assertTrue(flags & getattr(Qt.WindowType, f), f)
        self.assertIsNone(self.overlay.parent())           # senão sumiria com o OnTrack minimizado
        self.overlay.show_notice(Notice("Rotação", "900°", "540°", ("540°", "900°")))
        self.assertTrue(self.overlay.isVisible())
        self.assertFalse(self.overlay.grab().isNull())
        self.assertTrue(wait_for(lambda: not self.overlay.isVisible(), 2))

    def test_a_waiting_notice_stays_until_the_next_one(self):
        self.overlay.show_notice(Notice("Rotação", "540°", "900°", ("540°", "900°"), "Vale quando…", True))
        pause(0.4)
        self.assertTrue(self.overlay.isVisible())
        self.overlay.show_notice(Notice("Rotação", "540°"))
        self.assertTrue(wait_for(lambda: not self.overlay.isVisible(), 2))


class PageTest(unittest.TestCase):
    def setUp(self):
        from ontrack.ui.overlay import Overlay
        from ontrack.ui.shortcuts_page import ShortcutsPage
        self.prefs, self.overlay = Prefs(), Overlay()
        self.shortcuts = Shortcuts(self.prefs, RimDevice(), [], hotkeys=FakeHotkeys())
        self.rotation = Rotation(Board(), self.shortcuts, self.prefs)
        self.page = ShortcutsPage(self.shortcuts, self.rotation, self.overlay)
        self.page.show()
        self.addCleanup(self.page.close)
        self.addCleanup(self.overlay.close)

    def press(self, key, code, mods=Qt.KeyboardModifier.NoModifier):
        QCoreApplication.sendEvent(self.page, QKeyEvent(QEvent.Type.KeyPress, key, mods, 0, code, 0))

    def test_choosing_a_key(self):
        up, down = self.page.rows
        up.set_btn.click()
        self.assertEqual(up.set_btn.text(), "Cancelar")
        self.press(Qt.Key.Key_Control, 0x11)
        self.press(Qt.Key.Key_G, 0x47)                     # sozinha, não pode
        self.assertIn("Segure Ctrl ou Alt", up.help_lbl.text())
        self.assertEqual(self.shortcuts.capturing, ROTATION_UP)
        self.press(Qt.Key.Key_G, 0x47, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(up.trigger_lbl.text(), "Ctrl+G")
        self.assertEqual(self.prefs["shortcuts/rotation_up"], "tecla:2:71")
        down.set_btn.click()
        self.press(Qt.Key.Key_Escape, 0x1B)
        self.assertEqual((self.shortcuts.capturing, down.trigger_lbl.text()), (None, "Sem atalho"))
        self.shortcuts._hotkeys.refused = {Key(0x47, CTRL)}
        up.refresh()
        self.assertIn("Outro programa", up.help_lbl.text())

    def test_leaving_the_page_gives_up(self):
        self.page.rows[0].set_btn.click()
        self.page.hide()
        self.assertIsNone(self.shortcuts.capturing)

    def test_the_list_follows_the_clicks(self):
        texts = lambda: [self.page.steps_row.itemAt(i).widget().text() for i in range(self.page.steps_row.count() - 2)]
        self.page.steps_row.itemAt(1).widget().click()
        self.assertEqual(texts(), ["360°  ×", "900°  ×", "1080°  ×"])
        self.page.reset_btn.click()
        self.assertEqual(len(texts()), 4)


if __name__ == "__main__":
    unittest.main()
