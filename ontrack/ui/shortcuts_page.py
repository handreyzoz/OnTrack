"""Aba Atalhos: os botões ou a tecla de cada ação, e a lista de rotações."""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QPushButton, QToolButton, QVBoxLayout, QWidget

from .. import settings
from ..board import CONNECTED
from ..hotkeys import Key
from ..rotation import Rotation
from ..shortcuts import ROTATION_DOWN, ROTATION_UP, Shortcuts
from . import icons, theme
from .overlay import Overlay
from .pages import Page
from .widgets import card, label

_MODIFIERS = (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_AltGr, Qt.Key.Key_Meta)


class ShortcutRow(QWidget):
    """Uma ação: o atalho dela e os botões para definir e tirar."""

    def __init__(self, shortcuts: Shortcuts, action: str, title: str, help: str):
        super().__init__()
        self.shortcuts, self.action = shortcuts, action
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(title, "cardTitle"))
        self.help_lbl = label(help, "cardHelp", wrap=True)
        self._help = help
        texts.addWidget(self.help_lbl)
        lay.addLayout(texts, 1)
        self.trigger_lbl = label("", "chip")
        lay.addWidget(self.trigger_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        self.set_btn = QPushButton()
        self.set_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_btn.clicked.connect(self._toggle)
        lay.addWidget(self.set_btn)
        self.clear_btn = QPushButton("Tirar")
        self.clear_btn.setObjectName("ghost")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(lambda: shortcuts.bind(action, None))
        lay.addWidget(self.clear_btn)
        shortcuts.changed.connect(self.refresh)
        shortcuts.rim.info_changed.connect(self.refresh)       # o nome do botão vem do aro
        self.refresh()

    @property
    def capturing(self) -> bool:
        return self.shortcuts.capturing == self.action

    def _toggle(self):
        if self.capturing:
            self.shortcuts.cancel()
        else:
            self.shortcuts.capture(self.action)

    def refresh(self):
        trigger = self.shortcuts.bindings[self.action]
        refused = not self.capturing and self.shortcuts.refused(self.action)
        chord = self.capturing and self.shortcuts.name(self.shortcuts.chord)
        self.trigger_lbl.setText(f"{chord} + …" if chord else "Aperte um botão do aro ou uma tecla…" if self.capturing else
                                 self.shortcuts.name(trigger) or "Sem atalho")
        self.set_btn.setText("Cancelar" if self.capturing else "Trocar" if trigger else "Definir")
        self.clear_btn.setVisible(bool(trigger) and not self.capturing)
        self.warn("Outro programa já usa esta tecla. Escolha outra." if refused else "")

    def warn(self, text: str):
        usual = "Para combinar, segure um botão e aperte ou gire o outro." if self.capturing else self._help
        self.help_lbl.setText(text or usual)
        self.help_lbl.setStyleSheet(f"color: {theme.YELLOW};" if text else "")


class ShortcutsPage(Page):
    title = "Atalhos"
    subtitle = "Mude a rotação com o jogo aberto, por botões do aro ou uma tecla."

    def __init__(self, shortcuts: Shortcuts, rotation: Rotation, overlay: Overlay):
        super().__init__()
        self.shortcuts, self.rotation = shortcuts, rotation

        box = card()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(18, 16, 14, 16)
        lay.setSpacing(14)
        self.rows = [
            ShortcutRow(shortcuts, ROTATION_UP, "Mais rotação", "Vai para a próxima da lista."),
            ShortcutRow(shortcuts, ROTATION_DOWN, "Menos rotação", "Volta para a anterior da lista."),
        ]
        for row in self.rows:
            lay.addWidget(row)
        lay.addWidget(label("Com um atalho só, ele dá a volta na lista. Uma tecla fica só para o OnTrack enquanto ele estiver "
                            "aberto. Já os botões do aro também chegam ao jogo: use os que estejam livres nele.", "faint", wrap=True))
        self.hide_lbl = label("", "faint", wrap=True)
        lay.addWidget(self.hide_lbl)
        self.body.addWidget(box)

        box = card()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(18, 16, 14, 16)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.addWidget(label("Lista de rotações", "cardTitle"))
        top.addStretch()
        self.reset_btn = QToolButton()
        self.reset_btn.setObjectName("reset")
        self.reset_btn.setIcon(icons.icon("reset", theme.FAINT, 14))
        self.reset_btn.setIconSize(QSize(14, 14))
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.setToolTip("Voltar para a lista de fábrica")
        self.reset_btn.clicked.connect(lambda: rotation.set_steps([]))
        top.addWidget(self.reset_btn)
        lay.addLayout(top)
        lay.addWidget(label("O atalho anda por ela, da menor para a maior. Clique numa para tirar.", "cardHelp", wrap=True))
        lay.addSpacing(6)
        self.steps_row = QHBoxLayout()
        self.steps_row.setSpacing(6)
        lay.addLayout(self.steps_row)
        self.body.addWidget(box)

        box = card()
        row = QHBoxLayout(box)
        row.setContentsMargins(18, 16, 14, 16)
        row.setSpacing(14)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(label("Aviso por cima do jogo", "cardTitle"))
        texts.addWidget(label("Aparece no alto da tela por 2 segundos, no monitor do jogo. O jogo precisa estar em janela sem "
                              "borda: em tela cheia exclusiva e em óculos VR ele não aparece.", "cardHelp", wrap=True))
        row.addLayout(texts, 1)
        self.preview_btn = QPushButton("Ver o aviso")
        self.preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_btn.clicked.connect(lambda: overlay.show_notice(rotation.preview()))
        row.addWidget(self.preview_btn)
        self.body.addWidget(box)
        self.body.addWidget(label("A troca vale na hora. Para continuar depois de desligar a base, use Gravar na placa.", "faint", wrap=True))
        self.body.addStretch()

        shortcuts.rim.state_changed.connect(self._say_what_the_game_sees)
        shortcuts.rim.info_changed.connect(self._say_what_the_game_sees)
        self._say_what_the_game_sees()
        shortcuts.changed.connect(self._follow_capture)
        rotation.steps_changed.connect(self._fill_steps)
        self._fill_steps()

    def _say_what_the_game_sees(self):
        rim = self.shortcuts.rim
        self.hide_lbl.setText(
            "O aro OnTrack esconde as combinações do jogo. O botão que você segura só chega ao jogo quando é solto, e só se "
            "não virou combinação." if rim.hides else
            f"O aro OnTrack pode esconder as combinações do jogo com o firmware {rim.HIDE_SINCE}: atualize na aba Firmware dele."
            if rim.state == CONNECTED else "")
        self.hide_lbl.setVisible(bool(self.hide_lbl.text()))

    # ---------- a lista ----------

    def _fill_steps(self):
        while self.steps_row.count():
            w = self.steps_row.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        steps = self.rotation.steps
        for v in steps:
            b = QPushButton(f"{v}°  ×")
            b.setObjectName("preset")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(f"Tirar {v}° da lista")
            b.setEnabled(len(steps) > 1)
            b.clicked.connect(lambda _=False, v=v: self.rotation.set_steps([s for s in self.rotation.steps if s != v]))
            self.steps_row.addWidget(b)
        add = QPushButton(" Adicionar")
        add.setObjectName("preset")
        add.setIcon(icons.icon("plus", theme.MUTED, 12))
        add.setIconSize(QSize(12, 12))
        add.setCursor(Qt.CursorShape.PointingHandCursor)
        add.clicked.connect(self._add_step)
        self.steps_row.addWidget(add)
        self.steps_row.addStretch()

    def _add_step(self):
        p = settings.DEGREES
        value, ok = QInputDialog.getInt(self, "Lista de rotações", f"Rotação em graus ({p.min} a {p.max}):", 720, p.min, p.max, p.step)
        if ok:
            self.rotation.set_steps([*self.rotation.steps, value])

    # ---------- a escolha do atalho ----------

    def _follow_capture(self):
        """Enquanto espera, o teclado inteiro vem para cá."""
        if self.shortcuts.capturing and self.isVisible():
            self.grabKeyboard()
        else:
            self.releaseKeyboard()

    def event(self, e):
        if e.type() == QEvent.Type.ShortcutOverride and self.shortcuts.capturing:
            e.accept()                   # senão o Ctrl+S gravaria na placa em vez de virar atalho
            return True
        return super().event(e)

    def focusNextPrevChild(self, forward: bool) -> bool:
        return not self.shortcuts.capturing and super().focusNextPrevChild(forward)      # o Tab também pode ser atalho

    def keyPressEvent(self, e):
        action = self.shortcuts.capturing
        if not action:
            super().keyPressEvent(e)
        elif e.key() == Qt.Key.Key_Escape:
            self.shortcuts.cancel()
        elif e.key() not in _MODIFIERS and e.nativeVirtualKey():
            key = Key.from_event(e.nativeVirtualKey(), e.modifiers())
            if key.allowed:
                self.shortcuts.bind(action, key)
            else:
                next(r for r in self.rows if r.action == action).warn(
                    f"Segure Ctrl ou Alt junto: sozinha, a tecla {key.name} pararia de funcionar nos outros programas.")

    def hideEvent(self, e):
        super().hideEvent(e)
        self.shortcuts.cancel()
