import os
import subprocess
import sys
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Roda num processo à parte: os outros testes já criaram uma QCoreApplication,
# e montar a janela precisa de uma QApplication.
CHILD = textwrap.dedent("""
    import os, sys
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QCoreApplication, QEvent, QObject, QStandardPaths
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    QCoreApplication.setOrganizationName("OnTrackTest")
    QCoreApplication.setApplicationName("OnTrackTest")
    app = QApplication([])
    from ontrack.ui.window import MainWindow

    class Windows(QObject):
        shown = []
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Type.Show and obj.isWidgetType() and obj.isWindow():
                self.shown.append(type(obj).__name__ + ":" + (obj.objectName() or "-"))
            return False

    spy = Windows()
    app.installEventFilter(spy)
    win = MainWindow()
    win.show()
    app.processEvents()
    print("|".join(spy.shown))
""")


class StartupTest(unittest.TestCase):
    def test_only_the_main_window_shows_while_the_app_opens(self):
        env = dict(os.environ, PYTHONPATH=ROOT)
        out = subprocess.run([sys.executable, "-c", CHILD], cwd=ROOT, env=env, capture_output=True,
                             text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        shown = out.stdout.strip().splitlines()[-1].split("|")
        # Qualquer outra janela aqui pisca na tela antes da principal abrir
        self.assertEqual(shown, ["MainWindow:-"])


if __name__ == "__main__":
    unittest.main()
