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
    from ontrack.devices import openffboard, usb
    openffboard.list_ports = lambda: []                  # sem tocar na base ou no aro ligados neste PC
    usb.is_present = lambda vid, pid: False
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


# O app inteiro (main.py --demo), com a tela de abertura; preferências numa pasta temporária
APP = textwrap.dedent("""
    import os, sys, tempfile
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QEvent, QObject, QSettings, QStandardPaths, QTimer
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tempfile.mkdtemp())
    sys.argv = ["main.py", "--demo"]
    app = QApplication(sys.argv)

    class Windows(QObject):
        shown = []
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Type.Show and obj.isWidgetType() and obj.isWindow():
                self.shown.append(type(obj).__name__)
                if type(obj).__name__ == "MainWindow":
                    QTimer.singleShot(300, app.quit)  # o bastante para outra janela aparecer
            return False

    spy = Windows()
    app.installEventFilter(spy)
    QTimer.singleShot(8000, app.quit)  # limite, caso a janela principal nunca apareça
    from ontrack.devices import openffboard, usb
    openffboard.list_ports = lambda: []                  # sem tocar na base ou no aro ligados neste PC
    usb.is_present = lambda vid, pid: False
    import main
    try:
        main.main()
    except SystemExit:
        pass
    print("|".join(spy.shown))
""")


def run(code: str) -> list[str]:
    env = dict(os.environ, PYTHONPATH=ROOT)
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise AssertionError(out.stderr)
    return out.stdout.strip().splitlines()[-1].split("|")


class StartupTest(unittest.TestCase):
    def test_only_the_main_window_shows_while_the_app_opens(self):
        # Qualquer outra janela aqui pisca na tela antes da principal abrir
        self.assertEqual(run(CHILD), ["MainWindow:-"])

    def test_app_opens_with_the_splash_then_the_main_window(self):
        self.assertEqual(run(APP), ["Splash", "MainWindow"])


if __name__ == "__main__":
    unittest.main()
