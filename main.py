"""OnTrack: configurador para volantes com OpenFFBoard.

Uso: python main.py            (procura o volante pela USB)
     python main.py --demo     (placa simulada, sem volante)
"""

import sys
import time

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

SPLASH_MIN_MS = 1600  # tempo mínimo da tela de abertura; o app em si abre em ~0,6 s


def main():
    QCoreApplication.setOrganizationName("OnTrack")
    QCoreApplication.setApplicationName("OnTrack")
    app = QApplication.instance() or QApplication(sys.argv)
    demo = "--demo" in sys.argv

    from ontrack.ui import theme
    from ontrack.ui.icons import pixmap
    from ontrack.ui.splash import Splash

    app.setStyle("Fusion")
    app.setFont(theme.app_font())
    app.setStyleSheet(theme.STYLE)
    app.setWindowIcon(QIcon(pixmap("wheel", theme.ACCENT, 64, 1.6)))

    # A tela de abertura entra antes de importar e montar a janela principal
    splash = Splash()
    splash.show()
    splash.status("Carregando a interface…", 0.2)
    t0 = time.monotonic()
    app.processEvents()

    from ontrack.ui.window import MainWindow
    splash.status("Preparando o painel…", 0.5)
    win = MainWindow(demo=demo)
    splash.status("Iniciando o modo demonstração…" if demo else "Procurando o volante…", 0.8)

    def ready():
        splash.status("Pronto", 1.0)
        splash.fade_into(win)

    QTimer.singleShot(max(0, SPLASH_MIN_MS - int((time.monotonic() - t0) * 1000)), ready)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
