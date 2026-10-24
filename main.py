"""OnTrack: configurador para volantes com OpenFFBoard.

Uso: python main.py            (procura o volante pela USB)
     python main.py --demo     (placa simulada, sem volante)
"""

import sys

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ontrack.ui import theme
from ontrack.ui.icons import pixmap
from ontrack.ui.window import MainWindow


def main():
    QCoreApplication.setOrganizationName("OnTrack")
    QCoreApplication.setApplicationName("OnTrack")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(theme.app_font())
    app.setStyleSheet(theme.STYLE)
    app.setWindowIcon(QIcon(pixmap("wheel", theme.ACCENT, 64, 1.6)))
    win = MainWindow(demo="--demo" in sys.argv)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
