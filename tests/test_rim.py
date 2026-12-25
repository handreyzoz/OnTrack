import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from ontrack import rim


class RimTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QApplication([])

    def test_device_that_does_not_exist_is_not_found(self):
        self.assertFalse(rim.is_connected("USB\\VID_F055&PID_0000"))
        self.assertIsInstance(rim.is_connected(), bool)

    def test_warns_only_when_it_changes(self):
        answers = iter([False, True, True, False])
        watcher = rim.RimWatcher(check=lambda: next(answers))
        seen = []
        watcher.changed.connect(seen.append)
        for _ in range(4):
            watcher.refresh()
        self.assertEqual(seen, [True, False])
        self.assertFalse(watcher.connected)


if __name__ == "__main__":
    unittest.main()
