"""Janela principal: barra lateral com os equipamentos, topo com ações e as telas."""

import html
import os

from PySide6.QtCore import QEventLoop, QObject, QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QMessageBox,
                               QProgressDialog, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from .. import __version__, devices, updater
from ..board import CONNECTED
from ..box_control import BoxControl
from ..box_screen import BoxScreen
from ..broadcast import Broadcast
from ..car_rotation import CarRotation
from ..devices.box import BoxDevice
from ..devices.firmware_update import WRITING
from ..devices.gamepad import GamepadDevice
from ..devices.iflag import IFlagDevice
from ..devices.openffboard import BaseDevice
from ..devices.rim import RimDevice
from ..devices.usb import UsbWatcher
from ..game_profiles import GameProfiles
from ..games.watcher import GameWatcher
from ..lights import Lights
from ..profiles import ProfileStore
from ..rotation import Rotation
from ..shortcuts import Shortcuts
from ..updater import Release, Updater
from . import brand, icons, theme
from .base_view import PROFILES, BaseActions, BaseView
from .box_view import BoxView
from .broadcast_page import BroadcastPage
from .gamepad_view import GamepadView
from .games_page import GamesPage
from .home import DeviceButton, HomePage
from .iflag_view import IFlagView
from .overlay import Overlay
from .pages import scroll
from .rim_view import RimView
from .widgets import Toast, label, section

HOME, GAMES, LIVE = "inicio", "jogos", "transmissao"      # as outras telas têm o nome do equipamento (Known.key)


def data_dir() -> str:
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)


class MainWindow(QMainWindow):
    def __init__(self, demo: bool = False):
        super().__init__()
        self.setWindowTitle("OnTrack")
        self.resize(1240, 820)
        self.setMinimumSize(980, 640)
        self.prefs = QSettings()
        self.base = BaseDevice(self.prefs, self)
        self.board = self.base.board
        self.rim = RimDevice(self)
        self.iflag = IFlagDevice(self)
        self.box = BoxDevice(self)
        self.own = [self.rim, self.iflag, self.box]        # os que têm o firmware deste repositório
        self.gamepads = [GamepadDevice(k, self) for k in devices.GAMEPADS]
        self.devices = [self.base, self.rim, *self.gamepads, self.iflag, self.box]
        self.store = ProfileStore(os.path.join(data_dir(), "profiles.json"))
        self.shortcuts = Shortcuts(self.prefs, self.rim, self.gamepads, self)
        self.rotation = Rotation(self.board, self.shortcuts, self.prefs, self)
        self.overlay = Overlay()
        self.rotation.notice.connect(self.overlay.show_notice)
        self.games = GameWatcher(self)
        self.game_profiles = GameProfiles(self.games, self.store, self.board, self.rim, self)
        self.game_profiles.notice.connect(self.overlay.show_notice)
        self.car_rotation = CarRotation(self.game_profiles, self.prefs, self)
        self.car_rotation.notice.connect(self.overlay.show_notice)
        self.lights = Lights(self.games, self.rim, self.iflag, self.prefs, self)
        self.box_control = BoxControl(self.box, self.rotation, self.rim, self.iflag, self.store, self.lights, self)
        self.box_control.notice.connect(self.overlay.show_notice)
        self.box_screen = BoxScreen(self.box_control, self)
        self.broadcast = Broadcast(self.games, self.prefs, os.path.join(data_dir(), "transmissao"), self)
        self.broadcast.notice.connect(self.overlay.show_notice)
        self.broadcast.changed.connect(lambda: self.box_screen.show_on_air(self.broadcast.screen))
        self.box_control.scene_asked.connect(self.broadcast.show)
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
        self.screens = QStackedWidget()
        main.addWidget(self.screens, 1)
        h.addLayout(main, 1)

        self.home = HomePage(self.devices)
        self.home.opened.connect(self._show)
        self.games_page = GamesPage(self.game_profiles, self.car_rotation, self.lights)
        self.broadcast_page = BroadcastPage(self.broadcast)
        self._pages = {key: (page, scroll(page)) for key, page in
                       ((HOME, self.home), (GAMES, self.games_page), (LIVE, self.broadcast_page))}
        for _, area in self._pages.values():
            self.screens.addWidget(area)
        self.base_view = BaseView(self.base, self.rim, self.store, self.shortcuts, self.rotation, self.overlay, self.prefs)
        self.base_view.disconnect_clicked.connect(self._disconnect)
        self.base_view.profile_applied.connect(self._on_profile_applied)
        self.game_profiles.applied.connect(self._on_game_profile)
        self.games_page.links_changed.connect(self.base_view.profiles.rebuild)
        self.rim_view = RimView(self.rim, self.prefs)
        self.iflag_view = IFlagView(self.iflag, self.prefs)
        self.box_view = BoxView(self.box, self.box_control, self.overlay, self.prefs)
        self.box_control.applied.connect(self._on_box_profile)
        self.views = {self.base.known.key: self.base_view, self.rim.known.key: self.rim_view, self.iflag.known.key: self.iflag_view,
                      self.box.known.key: self.box_view,
                      **{g.known.key: GamepadView(g, self.prefs) for g in self.gamepads}}
        for view in self.views.values():
            view.page_changed.connect(self._refresh_titles)
            self.screens.addWidget(view)

        self.toast = Toast(root)

        self.board.state_changed.connect(self._on_state)
        self.board.saved.connect(self._on_saved)
        self.board.message.connect(lambda m: self.toast.show_message(m, 5000))
        self.broadcast.message.connect(lambda m: self.toast.show_message(m, 5000))

        save = QAction(self, shortcut=QKeySequence.StandardKey.Save, triggered=self._save)
        self.addAction(save)

        geo = self.prefs.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        self.actions_bar.set_profile(self.store.active or "")
        self._show(HOME)
        self.usb = UsbWatcher(self)
        self.usb.changed.connect(self._on_usb)
        self.usb.refresh()
        self.base.start()
        self.games.start()
        if demo:
            QTimer.singleShot(0, self.base.start_demo)

    # ---------- montagem ----------

    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(14, 22, 14, 16)
        lay.setSpacing(4)

        names = QVBoxLayout()
        names.setContentsMargins(8, 0, 0, 0)
        names.setSpacing(6)
        names.addWidget(brand.SvgLogo(brand.LOGO_SVG, 180))
        lay.addLayout(names)
        lay.addSpacing(26)

        self.nav = QButtonGroup(self)
        self.nav_buttons: dict[str, QPushButton] = {}
        for key, text, icon in ((HOME, "Início", "home"), (GAMES, "Jogos", "flag"), (LIVE, "Transmissão", "live")):
            button = QPushButton(f"   {text}")
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setIcon(icons.icon(icon, theme.MUTED, 18, active=theme.ACCENT_HI))
            button.setIconSize(QSize(18, 18))
            self._add_nav(lay, key, button)
        lay.addSpacing(10)
        line = QFrame()
        line.setObjectName("line")
        line.setFixedHeight(1)
        lay.addWidget(line)
        lay.addSpacing(12)
        names = QHBoxLayout()
        names.setContentsMargins(8, 0, 0, 0)
        names.addWidget(section("Equipamentos"))
        lay.addLayout(names)
        lay.addSpacing(4)
        for d in self.devices:
            self._add_nav(lay, d.known.key, DeviceButton(d))
        lay.addStretch()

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

    def _add_nav(self, lay: QVBoxLayout, key: str, button: QPushButton):
        self.nav.addButton(button)
        self.nav_buttons[key] = button
        button.clicked.connect(lambda: self._show(key))
        lay.addWidget(button)

    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(32, 24, 32, 14)
        lay.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.title_lbl = label("", "pageTitle")
        self.sub_lbl = label("", "pageSub", wrap=True)   # quebra a linha em vez de espremer os botões do lado
        titles.addWidget(self.title_lbl)
        titles.addWidget(self.sub_lbl)
        lay.addLayout(titles, 1)

        self.actions_bar = BaseActions(self.board)
        lay.addWidget(self.actions_bar)
        self.actions_bar.setVisible(False)   # depois de entrar no topo: solta, ela abriria uma janela
        self.actions_bar.save_clicked.connect(self._save)
        self.actions_bar.profile_clicked.connect(self._open_profiles)
        return bar

    # ---------- navegação ----------

    def _show(self, key: str):
        self.screen = key
        self.nav_buttons[key].setChecked(True)
        self.screens.setCurrentWidget(self._pages[key][1] if key in self._pages else self.views[key])
        self._refresh_titles()

    def _refresh_titles(self):
        if self.screen in self._pages:
            page = self._pages[self.screen][0]
            title, sub = page.title, page.subtitle
        else:
            view = self.views[self.screen]
            title, sub = view.device.known.name, view.subtitle
        self.title_lbl.setText(title)
        self.sub_lbl.setText(sub)

    def _open_profiles(self):
        self.base_view.go(PROFILES)
        self._show(self.base.known.key)

    # ---------- equipamentos ----------

    def _on_usb(self, key: str, present: bool):
        for d in self.own:
            if d.known.updating.key == key:
                d.set_waiting(present)
        for d in self.devices:
            if d.known.key == key:
                d.set_present(present)
        # O Painel da base mostra o aro que está nela
        self.base_view.dashboard.gauge.set_rim(next((d.known.key for d in (self.rim, *self.gamepads) if d.present), ""))

    def _disconnect(self):
        if self._confirm_unsaved("desconectar"):
            self.base.disconnect_base()

    def _on_state(self, state: str):
        for d in self.own:
            d.set_demo(state == CONNECTED and self.board.demo)
        if state == CONNECTED and not self.board.demo:
            self.toast.show_message("Base conectada")

    def _save(self):
        if self.board.state != CONNECTED:
            return
        self.board.save_to_flash()

    def _on_saved(self, ok: bool):
        if ok:
            self.toast.show_message("Ajustes gravados na placa")
        elif not self._waiting_save:  # ao fechar/desconectar, quem avisa é a caixa de mensagem
            self.toast.show_message("A placa não confirmou a gravação. Tente de novo.", 5000)

    def _on_profile_applied(self, name: str):
        self.actions_bar.set_profile(name)
        if name and self.board.state == CONNECTED:
            self.toast.show_message(f"Perfil \"{name}\" aplicado. Grave na placa para manter ao desligar.")
        elif name and self.rim.state == CONNECTED:       # o aro grava sozinho
            self.toast.show_message(f"Perfil \"{name}\" aplicado no aro.")

    def _on_box_profile(self, name: str):
        self.base_view.profiles.rebuild()
        self._on_profile_applied(name)

    def _on_game_profile(self, name: str):
        self.base_view.profiles.rebuild()
        self.actions_bar.set_profile(name)
        self.toast.show_message(f"Perfil \"{name}\" aplicado para o {self.games.game.name}.")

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
        for d in self.own:
            if d.update.phase == WRITING:        # leva poucos segundos, e ele ficaria sem firmware
                self.toast.show_message(f"Espere o {d.known.noun} terminar de atualizar.")
                e.ignore()
                return
        if not self._updating and not self._confirm_unsaved("sair"):
            e.ignore()
            return
        self.prefs.setValue("geometry", self.saveGeometry())
        self.shortcuts.close()
        self.car_rotation.close()
        self.broadcast.close()
        self.games.close()
        self.board.disconnect()
        self.overlay.close()
        for d in (*self.own, *self.gamepads):
            d.close()
        super().closeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            self.toast.move((self.centralWidget().width() - self.toast.width()) // 2,
                            self.centralWidget().height() - self.toast.height() - 28)
