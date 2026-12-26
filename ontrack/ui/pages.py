"""Telas do app."""

from datetime import datetime

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QMenu,
                               QMessageBox, QPushButton, QScrollArea, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from .. import settings
from ..board import CONNECTED, Board
from ..devices import rim as rim_params
from ..devices.rim import RimDevice
from ..profiles import Profile, ProfileStore
from . import icons, theme
from .widgets import (LiveChart, SettingCard, StatTile, TorqueBar, WheelGauge, card, label, section)


def scroll(content: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    sa.setWidget(content)
    sa.viewport().setAutoFillBackground(False)
    content.setAutoFillBackground(False)
    return sa


def grid_of(cards: list[QWidget], cols: int = 2) -> QGridLayout:
    g = QGridLayout()
    g.setHorizontalSpacing(14)
    g.setVerticalSpacing(14)
    row = col = 0
    for w in cards:
        if getattr(w, "full_row", False):  # escolhas ocupam a linha toda
            if col:
                row, col = row + 1, 0
            g.addWidget(w, row, 0, 1, cols)
            row += 1
            continue
        g.addWidget(w, row, col)
        col += 1
        if col == cols:
            row, col = row + 1, 0
    for c in range(cols):
        g.setColumnStretch(c, 1)
    return g


class Page(QWidget):
    title = ""
    subtitle = ""

    def __init__(self):
        super().__init__()
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(32, 8, 32, 32)
        self.body.setSpacing(14)


class DashboardPage(Page):
    title = "Painel"
    subtitle = "Posição, torque e estado da base em tempo real."

    def __init__(self, board: Board):
        super().__init__()
        self.board = board

        top = QHBoxLayout()
        top.setSpacing(14)

        # volante
        wheel = card()
        wl = QVBoxLayout(wheel)
        wl.setContentsMargins(18, 16, 18, 16)
        head = QHBoxLayout()
        head.addWidget(label("Volante", "cardTitle"))
        head.addStretch()
        self.range_lbl = label("", "chip")
        head.addWidget(self.range_lbl)
        wl.addLayout(head)
        self.gauge = WheelGauge()
        wl.addWidget(self.gauge, 1)
        self.center_btn = QPushButton("  Centralizar aqui")
        self.center_btn.setIcon(icons.icon("center", theme.TEXT, 16))
        self.center_btn.setToolTip("Define a posição atual do volante como o centro")
        self.center_btn.clicked.connect(self._center)
        wl.addWidget(self.center_btn)
        wheel.setMinimumWidth(320)
        top.addWidget(wheel, 4)

        # torque + gráfico
        right = QVBoxLayout()
        right.setSpacing(14)
        tq = card()
        tl = QVBoxLayout(tq)
        tl.setContentsMargins(18, 16, 18, 16)
        tl.setSpacing(10)
        th = QHBoxLayout()
        th.addWidget(label("Torque", "cardTitle"))
        th.addStretch()
        self.torque_lbl = label("—", "value")
        th.addWidget(self.torque_lbl)
        tl.addLayout(th)
        self.torque_bar = TorqueBar()
        tl.addWidget(self.torque_bar)
        self.chart = LiveChart()
        tl.addWidget(self.chart, 1)
        right.addWidget(tq, 1)
        top.addLayout(right, 6)
        self.body.addLayout(top, 1)

        tiles = QHBoxLayout()
        tiles.setSpacing(14)
        self.t_amps = StatTile("Corrente", "A")
        self.t_temp = StatTile("Temperatura", "°C")
        self.t_volts = StatTile("Alimentação", "V")
        self.t_ffb = StatTile("Force feedback")
        self.t_rate = StatTile("Taxa do jogo", "Hz")
        for t in (self.t_amps, self.t_temp, self.t_volts, self.t_ffb, self.t_rate):
            tiles.addWidget(t)
        self.body.addLayout(tiles)

        self.body.addWidget(section("Ajuste rápido"))
        self.body.addLayout(grid_of([SettingCard(settings.POWER, board, compact=True),
                                     SettingCard(settings.DEGREES, board, compact=True)]))

        board.telemetry.connect(self._on_tele)
        board.state_changed.connect(self._on_state)
        board.value_changed.connect(lambda k, v: k == settings.DEGREES.key and self._on_range(v))
        self._on_state(board.state)

    def _center(self):
        self.board.center()
        self.chart.clear()

    def _on_range(self, v: int):
        self.range_lbl.setText(f"{v}° de rotação")

    def _on_state(self, state: str):
        on = state == CONNECTED
        self.center_btn.setEnabled(on)
        if not on:
            self.chart.clear()
            self.gauge.set_angle(0, 900, 0, False)
            self.torque_bar.set_value(0)
            self.torque_lbl.setText("—")
            for t in (self.t_amps, self.t_temp, self.t_volts, self.t_ffb, self.t_rate):
                t.set("—")

    def _on_tele(self, t: dict):
        rng = self.board.values.get(settings.DEGREES.key, 900)
        angle = t.get("angle", 0.0)
        torque = t.get("torque", 0.0)
        self.gauge.set_angle(angle, rng, torque, t.get("estop") != 1, t)
        self.torque_bar.set_value(torque)
        self.torque_lbl.setText(f"{torque * 100:+.0f}%")
        self.chart.push(angle / (rng / 2), torque)
        if "amps" in t:
            self.t_amps.set(f"{t['amps']:.1f}")
        if "temp" in t:
            temp = t["temp"]
            self.t_temp.set(f"{temp:.0f}", theme.RED if temp > 80 else theme.YELLOW if temp > 65 else None)
        if "volts" in t:
            self.t_volts.set(f"{t['volts']:.1f}")
        if "ffb" in t:
            ffb = t["ffb"]
            self.t_ffb.set(*{1: ("Ativo", theme.GREEN), -1: ("Parado", theme.RED)}.get(ffb, ("Ocioso", theme.MUTED)))
        if "hidrate" in t:
            self.t_rate.set(str(t["hidrate"]) if t["hidrate"] else "—")


class SettingsPage(Page):
    """Página feita de seções com cartões de ajuste."""

    def __init__(self, board: Board, title: str, subtitle: str,
                 sections: list[tuple[str, str, list[settings.Param]]]):
        super().__init__()
        self.title, self.subtitle = title, subtitle
        self.cards: list[SettingCard] = []
        for i, (name, hint, params) in enumerate(sections):
            if i:
                self.body.addSpacing(10)
            box = QVBoxLayout()
            box.setSpacing(4)
            box.addWidget(section(name))
            if hint:
                box.addWidget(label(hint, "muted", wrap=True))
            self.body.addLayout(box)
            cards = [SettingCard(p, board) for p in params]
            self.cards += cards
            self.body.addLayout(grid_of(cards))
        self.body.addStretch()
        board.unsupported.connect(self._hide_missing_sections)

    def _hide_missing_sections(self, key: str):
        # Um driver sem filtro TMC, por exemplo, não precisa mostrar cartões vazios
        for c in self.cards:
            if c.p.key == key and c.p.cls == "tmc":
                c.hide()


class ProfileCard(QFrame):
    apply = Signal(str)
    overwrite = Signal(str)
    rename = Signal(str)
    delete = Signal(str)
    export = Signal(str)

    def __init__(self, profile: Profile, active: bool):
        super().__init__()
        name, values, rim = profile.name, profile.values, profile.rim
        self.setObjectName("card")
        self.setProperty("active", active)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 14, 16)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.addWidget(label(name, "cardTitle"))
        if active:
            top.addWidget(label("ATIVO", "badge"))
        top.addStretch()
        more = QToolButton()
        more.setObjectName("more")
        more.setIcon(icons.icon("more", theme.MUTED, 18))
        more.setIconSize(QSize(18, 18))
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(more)
        menu.addAction("Atualizar com os ajustes atuais", lambda: self.overwrite.emit(name))
        menu.addAction("Renomear", lambda: self.rename.emit(name))
        menu.addAction("Exportar…", lambda: self.export.emit(name))
        menu.addSeparator()
        menu.addAction("Excluir", lambda: self.delete.emit(name))
        more.setMenu(menu)
        top.addWidget(more)
        lay.addLayout(top)

        for texts in (
                [f"{short} {p.text(values[p.key], {})}" for p, short in (
                    (settings.POWER, "Força"), (settings.DEGREES, "Rotação"),
                    (settings.FXRATIO, "Efeitos"), (settings.AXISDAMPER, "Amortecimento")) if p.key in values],
                [f"{short} {p.text(rim[p.cmd], {}).lower()}" for p, short in (
                    (rim_params.BRIGHT, "Aro: brilho"), (rim_params.IDLE, "Aro: espera")) if p.cmd in rim]):
            if texts:
                chips = QHBoxLayout()
                chips.setSpacing(6)
                for text in texts:
                    chips.addWidget(label(text, "chip"))
                chips.addStretch()
                lay.addLayout(chips)
        lay.addStretch()

        bottom = QHBoxLayout()
        when = ""
        try:
            when = "Atualizado em " + datetime.fromisoformat(profile.updated).strftime("%d/%m/%Y %H:%M")
        except ValueError:
            pass
        count = f"{len(values) + len(rim)} ajustes"
        bottom.addWidget(label(f"{count} · {when}" if when else count, "faint"))
        bottom.addStretch()
        btn = QPushButton("Aplicar")
        btn.setObjectName("primary" if not active else "")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self.apply.emit(name))
        self.apply_btn = btn
        bottom.addWidget(btn)
        lay.addLayout(bottom)


class ProfilesPage(Page):
    title = "Perfis"
    subtitle = "Guarde os ajustes da base e do aro OnTrack para cada jogo e troque com um clique."

    profile_applied = Signal(str)

    TWO_COLUMNS = 920        # largura a partir da qual cabem dois cartões lado a lado

    def __init__(self, board: Board, rim: RimDevice, store: ProfileStore):
        super().__init__()
        self.board, self.rim, self.store = board, rim, store

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.new_btn = QPushButton("  Salvar ajustes atuais como perfil")
        self.new_btn.setObjectName("primary")
        self.new_btn.setIcon(icons.icon("plus", "#FFFFFF", 16))
        self.new_btn.clicked.connect(self._new)
        actions.addWidget(self.new_btn)
        actions.addStretch()
        imp = QPushButton("  Importar")
        imp.setIcon(icons.icon("import", theme.TEXT, 16))
        imp.setToolTip("Importa perfis deste app ou o profiles.json do configurador oficial")
        imp.clicked.connect(self._import)
        actions.addWidget(imp)
        self.body.addLayout(actions)

        self.empty = card()
        el = QVBoxLayout(self.empty)
        el.setContentsMargins(24, 30, 24, 30)
        el.setSpacing(6)
        e1 = label("Nenhum perfil ainda", "cardTitle")
        e1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        e2 = label("Ajuste o volante do jeito que gosta para um jogo e clique em "
                   "\"Salvar ajustes atuais como perfil\". Também dá para importar o profiles.json do configurador oficial.",
                   "muted", wrap=True)
        e2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        el.addWidget(e1)
        el.addWidget(e2)
        self.body.addWidget(self.empty)

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(14)
        self._columns = 2
        self.body.addWidget(self.grid_host)
        self.body.addStretch()

        board.state_changed.connect(lambda _: self.rebuild())
        rim.state_changed.connect(lambda _: self.rebuild())
        self.rebuild()

    def rebuild(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.cards: list[ProfileCard] = []
        base, rim = self.board.state == CONNECTED, self.rim.state == CONNECTED
        self.new_btn.setEnabled(base or rim)
        self.empty.setVisible(not self.store.profiles)
        for i, p in enumerate(self.store.profiles):
            c = ProfileCard(p, p.name == self.store.active)
            c.apply_btn.setEnabled(bool(base and p.values or rim and p.rim))
            c.apply.connect(self._apply)
            c.overwrite.connect(self._overwrite)
            c.rename.connect(self._rename)
            c.delete.connect(self._delete)
            c.export.connect(self._export)
            self.cards.append(c)
        self._place()

    def _place(self):
        for i, c in enumerate(self.cards):
            self.grid.addWidget(c, i // self._columns, i % self._columns)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, self._columns - 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        columns = 2 if self.width() >= self.TWO_COLUMNS else 1
        if columns != self._columns:
            self._columns = columns
            self._place()

    def _save(self, name: str):
        """Guarda no perfil os ajustes de agora. Equipamento desligado não tem nenhum."""
        base = {k: v for k, v in self.board.values.items() if k in settings.BY_KEY} if self.board.state == CONNECTED else {}
        self.store.put(name, base, self.rim.profile_values() if self.rim.state == CONNECTED else {})

    def _ask_name(self, title: str, default: str = "") -> str | None:
        name, ok = QInputDialog.getText(self, title, "Nome do perfil (ex.: o jogo):", text=default)
        name = name.strip()
        return name if ok and name else None

    def _new(self):
        name = self._ask_name("Novo perfil")
        if not name:
            return
        if self.store.get(name) and QMessageBox.question(
                self, "Perfil já existe", f"Já existe um perfil \"{name}\". Substituir?") != QMessageBox.StandardButton.Yes:
            return
        self._save(name)
        self.store.set_active(name)
        self.rebuild()
        self.profile_applied.emit(name)

    def _apply(self, name: str):
        p = self.store.get(name)
        if not p:
            return
        if self.board.state == CONNECTED and p.values:
            self.board.apply(p.values)
        self.rim.apply(p.rim)
        self.store.set_active(name)
        self.rebuild()
        self.profile_applied.emit(name)

    def _overwrite(self, name: str):
        if CONNECTED not in (self.board.state, self.rim.state):
            return
        self._save(name)
        self.rebuild()

    def _rename(self, name: str):
        new = self._ask_name("Renomear perfil", name)
        if new and new != name and not self.store.rename(name, new):
            QMessageBox.warning(self, "Renomear", f"Já existe um perfil \"{new}\".")
        self.rebuild()
        self.profile_applied.emit(self.store.active or "")

    def _delete(self, name: str):
        if QMessageBox.question(self, "Excluir perfil", f"Excluir o perfil \"{name}\"?") == QMessageBox.StandardButton.Yes:
            self.store.delete(name)
            self.rebuild()
            self.profile_applied.emit(self.store.active or "")

    def _export(self, name: str):
        path, _ = QFileDialog.getSaveFileName(self, "Exportar perfil", f"{name}.json", "Perfil (*.json)")
        if path:
            self.store.export_file([name], path)

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importar perfis", "", "Perfis (*.json)")
        if not path:
            return
        try:
            added = self.store.import_file(path)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Importar", f"Não foi possível ler o arquivo:\n{e}")
            return
        if not added:
            QMessageBox.information(self, "Importar", "Nenhum perfil com ajustes reconhecidos foi encontrado.")
        self.rebuild()


class ConnectPage(QWidget):
    """Aparece quando a base não está conectada."""

    connect_port = Signal(str)
    start_demo = Signal()

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 32, 32, 32)
        outer.addStretch(1)
        box = QWidget()
        box.setMaximumWidth(520)
        lay = QVBoxLayout(box)
        lay.setSpacing(10)

        art = label()
        art.setPixmap(icons.pixmap("wheel", theme.ACCENT, 72, 1.4))
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(art)
        t = label("Conecte a sua base", "pageTitle")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)
        s = label("Ligue a placa OpenFFBoard pela USB. Ela é encontrada sozinha; se aparecer mais de uma porta, escolha abaixo.",
                  "pageSub", wrap=True)
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(s)
        lay.addSpacing(10)

        self.ports_box = QVBoxLayout()
        self.ports_box.setSpacing(8)
        lay.addLayout(self.ports_box)
        self.status = label("Procurando…", "faint")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.status)
        lay.addSpacing(8)

        row = QHBoxLayout()
        row.addStretch()
        demo = QPushButton("  Ver em modo demonstração")
        demo.setObjectName("ghost")
        demo.setIcon(icons.icon("play", theme.MUTED, 14))
        demo.clicked.connect(self.start_demo)
        row.addWidget(demo)
        row.addStretch()
        lay.addLayout(row)

        h = QHBoxLayout()
        h.addStretch()
        h.addWidget(box, 1)
        h.addStretch()
        outer.addLayout(h)
        outer.addStretch(2)
        self._shown: tuple | None = None

    def set_ports(self, ports: list[tuple[str, str, bool]], busy: str = ""):
        if (ports, busy) == self._shown:
            return
        self._shown = (ports, busy)
        while self.ports_box.count():
            w = self.ports_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        for name, desc, official in ports:
            c = card("portCard")
            cl = QHBoxLayout(c)
            cl.setContentsMargins(14, 10, 10, 10)
            ic = label()
            ic.setPixmap(icons.pixmap("usb", theme.ACCENT if official else theme.FAINT, 20))
            cl.addWidget(ic)
            txt = QVBoxLayout()
            txt.setSpacing(0)
            txt.addWidget(label(f"{name}" + ("  ·  OpenFFBoard" if official else ""), "cardTitle"))
            txt.addWidget(label(desc or "Porta serial", "faint"))
            cl.addLayout(txt, 1)
            b = QPushButton("Conectar")
            b.setObjectName("primary" if official else "")
            b.clicked.connect(lambda _=False, n=name: self.connect_port.emit(n))
            cl.addWidget(b)
            self.ports_box.addWidget(c)
        if busy:
            self.status.setText(f"Conectando em {busy}…")
        elif not ports:
            self.status.setText("Nenhuma porta encontrada. Procurando…")
        else:
            self.status.setText("")
