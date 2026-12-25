"""OnTrack: central dos seus equipamentos de sim racing.

Uso: python main.py            (procura os equipamentos pela USB)
     python main.py --demo     (base simulada, sem volante)
"""

import sys

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtWidgets import QApplication

SPLASH_MIN_MS = 2400  # tempo mínimo da tela de início: dá umas três frases (uma a cada 0,8 s)


def main():
    QCoreApplication.setOrganizationName("OnTrack")
    QCoreApplication.setApplicationName("OnTrack")
    app = QApplication.instance() or QApplication(sys.argv)
    demo = "--demo" in sys.argv

    from ontrack.ui import brand, theme
    from ontrack.ui.splash import ENTRY_S, PHRASE_FADE_MS, PHRASE_MS, Splash

    app.setStyle("Fusion")
    app.setFont(theme.app_font())
    app.setStyleSheet(theme.STYLE)
    app.setWindowIcon(brand.app_icon())

    splash = Splash()
    splash.show()
    app.processEvents()
    windows = []  # a janela principal precisa de uma referência viva enquanto o app roda

    def build():
        from ontrack.ui.window import MainWindow
        win = MainWindow(demo=demo)
        windows.append(win)
        splash.finish(win, SPLASH_MIN_MS)

    # Montar a janela ocupa a interface por alguns décimos de segundo: só depois da entrada do
    # logo e da primeira troca de frase, para nenhuma animação engasgar.
    QTimer.singleShot(max(round(ENTRY_S * 1000), PHRASE_MS + PHRASE_FADE_MS) + 50, build)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
