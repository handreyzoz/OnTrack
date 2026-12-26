import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from ontrack import settings
from ontrack.board import CONNECTED, Board
from ontrack.demo import DemoTransport

app = QCoreApplication.instance() or QApplication([])


def wait(ms: int):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class BoardDemoTest(unittest.TestCase):
    def setUp(self):
        self.board = Board()
        self.fake = DemoTransport()
        self.board.connect_transport(self.fake, demo=True)
        wait(300)

    def tearDown(self):
        self.board.disconnect()

    def test_handshake_reads_everything(self):
        self.assertEqual(self.board.state, CONNECTED)
        self.assertEqual(self.board.info["swver"], "1.17.1")
        self.assertAlmostEqual(self.board.info["iscale"], 0.000848)
        for p in settings.ALL:
            self.assertIn(p.key, self.board.values, p.key)
        self.assertFalse(self.board.dirty)

    def test_drag_is_throttled_and_lands_on_last_value(self):
        writes = []
        orig = self.fake.write
        self.fake.write = lambda t: (writes.append(t), orig(t))
        for v in range(1000, 20000, 500):
            self.board.set_value("axis.0.power", v)
        wait(200)
        sent = "".join(writes).count("axis.0.power=")
        self.assertLessEqual(sent, 2)
        self.assertEqual(self.fake.values["axis.0.power"], 19500)
        self.assertEqual(self.board.values["axis.0.power"], 19500)
        self.assertTrue(self.board.dirty)

    def test_apply_profile_and_save(self):
        self.board.apply({"axis.0.power": 8000, "axis.0.degrees": 540, "fx.0.filterProfile_id": 1,
                          "fx.0.damper_f": 80})
        wait(200)
        self.assertEqual(self.fake.values["axis.0.degrees"], 540)
        self.assertEqual(self.fake.values["fx.0.damper_f"], 80)
        self.assertTrue(self.board.dirty)
        self.board.save_to_flash()
        wait(100)
        self.assertFalse(self.board.dirty)

    def test_profile_wins_over_slider_still_moving(self):
        self.board.set_value("axis.0.power", 20000)  # ainda esperando o agrupamento, não enviado
        self.board.set_value("axis.0.esgain", 200)   # fora do perfil: tem que chegar na placa mesmo assim
        self.board.apply({"axis.0.power": 8000})
        wait(200)
        self.assertEqual(self.fake.values["axis.0.power"], 8000)
        self.assertEqual(self.board.values["axis.0.power"], 8000)
        self.assertEqual(self.fake.values["axis.0.esgain"], 200)

    def test_save_failure_is_reported(self):
        handle = self.fake._handle
        self.fake._handle = lambda cmd: "[sys.0.save?|ERR]\n" if cmd == "sys.0.save?" else handle(cmd)
        results = []
        self.board.saved.connect(results.append)
        self.board.set_value("axis.0.power", 9000)
        self.board.save_to_flash()
        wait(150)
        self.assertEqual(results, [False])
        self.assertTrue(self.board.dirty)

        self.fake._handle = handle
        self.board.save_to_flash()
        wait(150)
        self.assertEqual(results, [False, True])
        self.assertFalse(self.board.dirty)

    def test_save_without_reply_times_out(self):
        handle = self.fake._handle
        self.fake._handle = lambda cmd: "" if cmd == "sys.0.save?" else handle(cmd)  # a resposta se perde
        self.board._save_timer.setInterval(150)
        results = []
        self.board.saved.connect(results.append)
        self.board.set_value("axis.0.power", 9000)
        self.board.save_to_flash()
        wait(400)
        self.assertEqual(results, [False])
        self.assertTrue(self.board.dirty)

    def test_late_reply_does_not_confirm_next_save(self):
        handle = self.fake._handle
        self.fake._handle = lambda cmd: "" if cmd == "sys.0.save?" else handle(cmd)  # a placa demora
        self.board._save_timer.setInterval(100)
        results = []
        self.board.saved.connect(results.append)
        self.board.set_value("axis.0.power", 9000)
        self.board.save_to_flash()
        wait(250)
        self.assertEqual(results, [False])  # 1ª gravação venceu

        self.board.set_value("axis.0.power", 9500)
        self.board.save_to_flash()                        # 2ª gravação, ainda sem resposta
        self.fake.data.emit("[sys.0.save?|OK]\n")         # chega a resposta atrasada da 1ª
        wait(50)
        self.assertEqual(results, [False])                # não pode confirmar a 2ª
        self.assertTrue(self.board.dirty)
        wait(200)
        self.assertEqual(results, [False, False])         # a 2ª vence sozinha
        self.assertNotIn("sys.0.save", self.board.missing)

    def test_disconnect_during_save_reports_failure(self):
        handle = self.fake._handle
        self.fake._handle = lambda cmd: "" if cmd == "sys.0.save?" else handle(cmd)
        results = []
        self.board.saved.connect(results.append)
        self.board.set_value("axis.0.power", 9000)
        self.board.save_to_flash()
        wait(50)
        self.board.disconnect()  # o cabo saiu no meio da gravação
        self.assertEqual(results, [False])

    def test_change_during_save_stays_unsaved(self):
        results = []
        self.board.saved.connect(results.append)
        self.board.set_value("axis.0.power", 9000)
        self.board.save_to_flash()
        self.board.set_value("axis.0.power", 9500)  # o slider continuou depois do Ctrl+S
        wait(200)
        self.assertEqual(results, [True])
        self.assertTrue(self.board.dirty)
        self.assertEqual(self.fake.values["axis.0.power"], 9500)

    def test_telemetry_and_estop(self):
        got = []
        self.board.telemetry.connect(got.append)
        wait(700)
        self.assertTrue(any("angle" in t and "amps" in t for t in got))
        self.board.set_estop(True)
        wait(700)
        self.assertEqual(got[-1]["estop"], 1)
        self.assertEqual(got[-1]["torque"], 0)

    def test_unknown_command_marks_missing(self):
        del self.fake.values["axis.0.expo"]
        self.board.missing.clear()
        self.board.refresh([settings.EXPO])
        wait(100)
        self.assertIn("axis.0.expo", self.board.missing)


if __name__ == "__main__":
    unittest.main()
