"""Janela principal: barra lateral, topo com ações e as telas."""

import html
import os

from PySide6.QtCore import QEventLoop, QObject, QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QProgressDialog, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import __version__, settings, updater
from ..board import CONNECTED, CONNECTING, DISCONNECTED, Board, list_ports
from ..demo import DemoTransport
from ..profiles import ProfileStore
from ..updater import Release, Updater
from . import icons, theme
from .pages import ConnectPage, DashboardPage, ProfilesPage, SettingsPage, scroll
from .widgets import Toast, label


def data_dir() -> str:
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)


class StatusDot(QLabel):
    def __init__(self):
        super().__init__()
        self.setFixedSize(10, 10)
        self.set(theme.FAINT)

    def set(self, color: str):
        self.setStyleSheet(f"background: {color}; border-radius: 5px;")


class MainWindow(QMainWindow):
    SCAN_MS = 1500

    def __init__(self, demo: bool = False):
        super().__init__()
        self.setWindowTitle("OnTrack")
        self.resize(1240, 820)
        self.setMinimumSize(980, 640)
        self.prefs = QSettings()
        self.board = Board(self)
        self.store = ProfileStore(os.path.join(data_dir(), "profiles.json"))
        self._busy_port: str | None = None
        self._failed_ports: set[str] = set()
        self._updating = False
        self._waiting_save = False
        self._progress: QProgressDialog | None = None
        self.updater = Updater(parent=self)
        self.updater.checked.connect(self._on_update_checked)
        self.updater.progress.connect(self._on_update_progress)
        self.updater.downloaded.connect(self._on_update_downloaded)
        self.updater.failed.connect(self._on_update_failed)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._build_sidebar())

        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        main.addWidget(self._build_topbar())
        self.outer = QStackedWidget()
        main.addWidget(self.outer, 1)
        h.addLayout(main, 1)

        self.connect_page = ConnectPage()
        self.connect_page.connect_port.connect(self._connect_port)
        self.connect_page.start_demo.connect(self._start_demo)
        self.outer.addWidget(self.connect_page)

        self.pages = QStackedWidget()
        self.outer.addWidget(self.pages)
        self.page_list = [
            DashboardPage(self.board),
            SettingsPage(self.board, "Força e rotação", "Quanto o volante empurra e até onde ele gira.", [
                ("Força", "", [settings.POWER, settings.FXRATIO, settings.EXPO, settings.MAXSPEED]),
                ("Rotação e batente", "", [settings.DEGREES, settings.ESGAIN, settings.INVERT]),
            ]),
            SettingsPage(self.board, "Efeitos", "Sensação do volante: peso, atrito e o quanto cada efeito do jogo chega até você.", [
                ("Efeitos do volante", "Sempre ativos, mesmo sem jogo. Somam com o que o jogo manda.", settings.WHEEL_FX),
                ("Efeitos do jogo", "Ganho de cada tipo de efeito que o jogo envia.", settings.GAME_FX),
            ]),
            SettingsPage(self.board, "Filtros", "Suavizam a força para tirar ruído e vibração.", [
                ("Força constante", "A força principal dos jogos de corrida (o \"peso\" do carro).", settings.CF_FILTER),
                ("Efeitos condicionais", "Filtros do amortecimento, atrito e inércia.", settings.COND_FILTER),
                ("Driver do motor", "", settings.TMC_FILTER),
            ]),
            ProfilesPage(self.board, self.store),
        ]
        for p in self.page_list:
            self.pages.addWidget(scroll(p))
        self.page_list[-1].profile_applied.connect(self._on_profile_applied)

        self.toast = Toast(root)

        self.board.state_changed.connect(self._on_state)
        self.board.dirty_changed.connect(self._on_dirty)
        self.board.saved.connect(self._on_saved)
        self.board.telemetry.connect(self._on_tele)
        self.board.message.connect(lambda m: self.toast.show_message(m, 5000))

        save = QAction(self, shortcut=QKeySequence.StandardKey.Save, triggered=self._save)
        self.addAction(save)

        self._scan_timer = QTimer(self, interval=self.SCAN_MS, timeout=self._scan)
        self._go(int(self.prefs.value("page", 0)))
        geo = self.prefs.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        self._on_state(DISCONNECTED)
        self._on_profile_applied(self.store.active or "")
        if demo:
            QTimer.singleShot(0, self._start_demo)

    # ---------- montagem ----------

    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(14, 22, 14, 16)
        lay.setSpacing(4)

        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 0)
        logo = QLabel()
        logo.setPixmap(icons.pixmap("wheel", theme.ACCENT, 28, 2.0))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label("OnTrack", "brand"))
        names.addWidget(label("para OpenFFBoard", "brandSub"))
        brand.addLayout(names)
        brand.addStretch()
        lay.addLayout(brand)
        lay.addSpacing(26)

        self.nav = QButtonGroup(self)
        for i, (text, ic) in enumerate([("Painel", "dashboard"), ("Força e rotação", "wheel"),
                                        ("Efeitos", "effects"), ("Filtros", "filter"), ("Perfis", "profiles")]):
            b = QPushButton("   " + text)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setIcon(icons.icon(ic, theme.MUTED, 18, active=theme.ACCENT_HI))
            b.setIconSize(QSize(18, 18))
            self.nav.addButton(b, i)
            lay.addWidget(b)
        self.nav.idClicked.connect(self._go)
        lay.addStretch()

        box = QWidget()
        box.setObjectName("connectBox")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.dot = StatusDot()
        row.addWidget(self.dot)
        self.conn_lbl = label("Desconectado", "cardTitle")
        row.addWidget(self.conn_lbl, 1)
        bl.addLayout(row)
        self.conn_sub = label("", "faint")
        bl.addWidget(self.conn_sub)
        self.disconnect_btn = QPushButton("Desconectar")
        self.disconnect_btn.setObjectName("ghost")
        self.disconnect_btn.clicked.connect(self._disconnect)
        bl.addWidget(self.disconnect_btn)
        lay.addWidget(box)
        lay.addSpacing(6)
        foot = QHBoxLayout()
        foot.setContentsMargins(8, 0, 0, 0)
        foot.addWidget(label(f"v{__version__}", "faint"))
        foot.addStretch()
        self.update_btn = QPushButton()
        self.update_btn.setObjectName("update")
        self.update_btn.setIcon(icons.icon("refresh", theme.MUTED, 12))
        self.update_btn.setIconSize(QSize(12, 12))
        self.update_btn.setToolTip("Procura uma versão nova do OnTrack e instala")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.clicked.connect(self._check_update)
        foot.addWidget(self.update_btn)
        lay.addLayout(foot)
        self._update_idle()
        return side

    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(32, 24, 32, 14)
        lay.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.title_lbl = label("", "pageTitle")
        self.sub_lbl = label("", "pageSub")
        titles.addWidget(self.title_lbl)
        titles.addWidget(self.sub_lbl)
        lay.addLayout(titles, 1)

        self.profile_lbl = label("", "chip")
        self.profile_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.profile_lbl.mousePressEvent = lambda e: self._go(4)
        lay.addWidget(self.profile_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self.save_btn = QPushButton("  Gravar na placa")
        self.save_btn.setIcon(icons.icon("save", theme.TEXT, 16))
        self.save_btn.setToolTip("Grava os ajustes na memória da placa para valerem depois de desligar (Ctrl+S)")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._save)
        lay.addWidget(self.save_btn)

        self.estop_btn = QPushButton("  Parar motor")
        self.estop_btn.setObjectName("estop")
        self.estop_btn.setCheckable(True)
        self.estop_btn.setIcon(icons.icon("stop", theme.RED, 16, active="#FFFFFF"))
        self.estop_btn.setToolTip("Parada de emergência: corta a força do motor na hora")
        self.estop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.estop_btn.clicked.connect(self._estop)
        lay.addWidget(self.estop_btn)
        return bar

    # ---------- navegação ----------

    def _go(self, i: int):
        i = max(0, min(i, len(self.page_list) - 1))
        self.nav.button(i).setChecked(True)
        self.pages.setCurrentIndex(i)
        page = self.page_list[i]
        self.title_lbl.setText(page.title)
        self.sub_lbl.setText(page.subtitle)
        self.prefs.setValue("page", i)
        if self.board.state != CONNECTED and i != 4:
            self.outer.setCurrentWidget(self.connect_page)
        else:
            self.outer.setCurrentWidget(self.pages)

    # ---------- conexão ----------

    def _scan(self):
        if self.board.state != DISCONNECTED:
            return
        ports = list_ports()
        self.connect_page.set_ports(ports)
        names = {p[0] for p in ports}
        self._failed_ports &= names  # porta que sumiu e voltou pode ser tentada de novo
        official = [p[0] for p in ports if p[2] and p[0] not in self._failed_ports]
        last = self.prefs.value("port")
        if official:
            self._connect_port(last if last in official else official[0])

    def _connect_port(self, name: str):
        self._busy_port = name
        self.connect_page.set_ports(list_ports(), busy=name)
        self.board.connect_port(name)
        if self.board.state == DISCONNECTED:
            self._failed_ports.add(name)

    def _start_demo(self):
        self._busy_port = None
        self.board.connect_transport(DemoTransport(), demo=True)

    def _disconnect(self):
        if not self._confirm_unsaved("desconectar"):
            return
        if self._busy_port:
            self._failed_ports.add(self._busy_port)  # não reconecta sozinho logo em seguida
        self.board.disconnect()

    def _on_state(self, state: str):
        connected = state == CONNECTED
        if state == CONNECTED:
            self.dot.set(theme.GREEN)
            if self.board.demo:
                self.conn_lbl.setText("Demonstração")
                self.conn_sub.setText("Placa simulada")
            else:
                self.conn_lbl.setText("Conectado")
                self.prefs.setValue("port", self._busy_port)
                self._failed_ports.discard(self._busy_port)
                self.conn_sub.setText(f"{self._busy_port}  ·  firmware {self.board.info.get('swver', '?')}")
                self.toast.show_message("Volante conectado")
            self._scan_timer.stop()
        elif state == CONNECTING:
            self.dot.set(theme.YELLOW)
            self.conn_lbl.setText("Conectando…")
            self.conn_sub.setText(self._busy_port or "")
        else:
            self.dot.set(theme.RED)
            self.conn_lbl.setText("Desconectado")
            self.conn_sub.setText("Procurando o volante…")
            if self._busy_port:
                self._failed_ports.add(self._busy_port)
            self._busy_port = None
            self.connect_page.set_ports(list_ports())
            self._scan_timer.start()
        self.disconnect_btn.setVisible(state != DISCONNECTED)
        self.save_btn.setEnabled(connected)
        self.estop_btn.setEnabled(connected)
        self.estop_btn.setIcon(icons.icon("stop", theme.RED if connected else theme.FAINT, 16, active="#FFFFFF"))
        if not connected:
            self.estop_btn.setChecked(False)
            self._on_dirty(False)
        self._go(self.pages.currentIndex())

    def _on_tele(self, t: dict):
        stopped = t.get("estop") == 1
        if stopped != self.estop_btn.isChecked():
            self.estop_btn.setChecked(stopped)
        self.estop_btn.setText("  Motor parado · liberar" if stopped else "  Parar motor")

    def _estop(self):
        on = self.estop_btn.isChecked()
        self.board.set_estop(on)
        self.estop_btn.setText("  Motor parado · liberar" if on else "  Parar motor")

    def _on_dirty(self, dirty: bool):
        self.save_btn.setObjectName("primary" if dirty else "")
        self.save_btn.setIcon(icons.icon("save", "#1A0E07" if dirty else theme.TEXT, 16))
        self.save_btn.setText("  Gravar na placa •" if dirty else "  Gravar na placa")
        self.save_btn.style().unpolish(self.save_btn)
        self.save_btn.style().polish(self.save_btn)

    def _save(self):
        if self.board.state != CONNECTED:
            return
        self.board.save_to_flash()

    def _on_saved(self, ok: bool):
        if ok:
            self.toast.show_message("Ajustes gravados na placa")
        else:
            if not self._waiting_save:  # ao fechar/desconectar, quem avisa é a caixa de mensagem
                self.toast.show_message("A placa não confirmou a gravação. Tente de novo.", 5000)

    def _on_profile_applied(self, name: str):
        self.profile_lbl.setText(f"Perfil: {name}" if name else "Sem perfil")
        if name and self.board.state == CONNECTED and self.sender() is not None:
            self.toast.show_message(f"Perfil \"{name}\" aplicado. Grave na placa para manter ao desligar.")

    # ---------- ajustes não gravados ----------

    def _confirm_unsaved(self, action: str) -> bool:
        if not self.board.dirty or self.board.demo:
            return True
        r = QMessageBox.question(
            self, "Ajustes não gravados",
            f"Há ajustes que ainda não foram gravados na placa. Gravar antes de {action}?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        if r == QMessageBox.StandardButton.Cancel:
            return False
        if r == QMessageBox.StandardButton.Save and not self._save_and_wait():
            QMessageBox.warning(
                self, "Ajustes não gravados",
                "A placa não confirmou a gravação. Tente gravar de novo, ou escolha Descartar para seguir sem gravar.")
            return False
        return True

    def _save_and_wait(self) -> bool:
        """Grava e espera a resposta da placa antes de a porta fechar.

        Durante a espera a janela fica bloqueada: outro clique em fechar, desconectar ou
        num ajuste não pode entrar no meio da gravação.
        """
        if self._waiting_save:
            return False
        result: list[bool] = []
        loop = QEventLoop()

        def done(ok: bool):
            result.append(ok)
            loop.quit()

        # A placa avisa em até SAVE_TIMEOUT_MS; o limite aqui é só uma rede de segurança
        limit = QTimer(singleShot=True, interval=self.board.SAVE_TIMEOUT_MS + 1000)
        limit.timeout.connect(loop.quit)
        conn = self.board.saved.connect(done)
        self._waiting_save = True
        self.setEnabled(False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.board.save_to_flash()
            self.board.flush()
            if not result:
                limit.start()
                loop.exec()
        finally:
            limit.stop()
            QApplication.restoreOverrideCursor()
            self.setEnabled(True)
            self._waiting_save = False
            # Pela conexão: board.saved.disconnect(done) cai no Board.disconnect() quando o PySide falha
            QObject.disconnect(conn)
        return bool(result) and result[0]

    # ---------- atualização ----------

    def _update_idle(self):
        self.update_btn.setEnabled(True)
        self.update_btn.setText(" Atualizar app")

    def _check_update(self):
        if self.updater.busy:  # um download cancelado ainda terminando
            self.toast.show_message("Só um instante, terminando a operação anterior…")
            return
        self.update_btn.setEnabled(False)
        self.update_btn.setText(" Procurando…")
        self.updater.check()

    def _on_update_checked(self, release: Release | None):
        self._update_idle()
        if release is None:
            self.toast.show_message(f"Você já está na versão mais recente (v{__version__}).")
            return
        notes = release.notes if len(release.notes) <= 700 else release.notes[:700] + "…"
        text = (f"<b>OnTrack v{html.escape(release.version)} disponível</b><br>"
                f"Você está na v{__version__}.")
        if notes:
            text += "<br><br>" + html.escape(notes).replace("\n", "<br>")
        box = QMessageBox(self)
        box.setWindowTitle("Atualizar OnTrack")
        box.setTextFormat(Qt.TextFormat.RichText)
        if not updater.can_install():
            box.setText(text + "<br><br>Você está rodando pelo código: atualize com <b>git pull</b>.")
            box.exec()
            return
        box.setText(text + "<br><br>O OnTrack fecha, instala a versão nova e abre de novo sozinho.")
        go = box.addButton("Atualizar agora", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Depois", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not go or not self._confirm_unsaved("atualizar"):
            return
        self._download_update(release)

    def _download_update(self, release: Release):
        dlg = QProgressDialog(f"Baixando o OnTrack v{release.version}…", "Cancelar", 0, 100, self)
        dlg.setWindowTitle("Atualizar OnTrack")
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.canceled.connect(self._cancel_update)
        dlg.setValue(0)
        dlg.show()
        self._progress = dlg
        self.update_btn.setEnabled(False)
        self.update_btn.setText(" Baixando…")
        self.updater.download(release)

    def _close_progress(self):
        if self._progress:
            dlg, self._progress = self._progress, None
            dlg.hide()  # hide(), não close(): close() emitiria canceled
            dlg.deleteLater()

    def _cancel_update(self):
        self.updater.cancel()
        self._close_progress()
        self._update_idle()

    def _on_update_progress(self, received: int, total: int):
        if self._progress and total > 0:
            self._progress.setValue(min(100, received * 100 // total))

    def _on_update_downloaded(self, path: str):
        self._close_progress()
        try:
            updater.launch_installer(path)
        except OSError:
            self._update_idle()
            QMessageBox.warning(self, "Atualizar OnTrack",
                                "O instalador não abriu. Se o Windows pedir permissão, aceite para atualizar.")
            return
        self._updating = True  # os ajustes já foram tratados antes de baixar
        self.close()

    def _on_update_failed(self, message: str):
        self._close_progress()
        self._update_idle()
        self.toast.show_message(message, 5000)

    # ---------- saída ----------

    def closeEvent(self, e):
        if self._waiting_save:  # já está fechando/desconectando e esperando a placa
            e.ignore()
            return
        if not self._updating and not self._confirm_unsaved("sair"):
            e.ignore()
            return
        self.prefs.setValue("geometry", self.saveGeometry())
        self.board.disconnect()
        super().closeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            self.toast.move((self.centralWidget().width() - self.toast.width()) // 2,
                            self.centralWidget().height() - self.toast.height() - 28)
