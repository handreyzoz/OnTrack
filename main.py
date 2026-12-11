"""OnTrack: configurador para volantes com OpenFFBoard.

Uso: python main.py            (procura o volante pela USB)
     python main.py --demo     (placa simulada, sem volante)
"""

import sys
import time

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtWidgets import QApplication

SPLASH_MIN_MS = 1800  # tempo mínimo da tela de início: a animação do logo termina em ~0,8 s


def main():
    QCoreApplication.setOrganizationName("OnTrack")
    QCoreApplication.setApplicationName("OnTrack")
    app = QApplication.instance() or QApplication(sys.argv)
    demo = "--demo" in sys.argv

    from ontrack.ui import brand, theme
    from ontrack.ui.splash import ENTRY_S, Splash

    app.setStyle("Fusion")
    app.setFont(theme.app_font())
    app.setStyleSheet(theme.STYLE)
    app.setWindowIcon(brand.app_icon())

    splash = Splash()
    splash.show()
    app.processEvents()
    started = time.monotonic()
    windows = []  # a janela principal precisa de uma referência viva enquanto o app roda

    def build():
        # Montar a janela ocupa a interface por alguns décimos de segundo; por isso só depois
        # da entrada do logo, para a animação não engasgar.
        splash.set_status("Carregando configurações…")
        from ontrack.ui.window import MainWindow
        win = MainWindow(demo=demo)
        windows.append(win)
        splash.set_status("Iniciando a placa de demonstração…" if demo else "Procurando a placa…")
        elapsed = int((time.monotonic() - started) * 1000)
        QTimer.singleShot(max(0, SPLASH_MIN_MS - elapsed), lambda: splash.finish(win))

    QTimer.singleShot(round(ENTRY_S * 1000), build)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
