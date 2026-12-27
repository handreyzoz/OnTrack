"""Aba Tela da button box: o que cada tecla da tela mostra e faz."""

from dataclasses import replace

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget

from .. import box_keys
from ..board import CONNECTED
from ..box_control import BoxControl
from ..box_keys import GAME, GAME_BUTTONS, KEYBOARD, KEYS_IN_PAGE, MEDIA, NOTHING, PAGES, SCENE, SCENE_KEYS, TUNE, ScreenKey
from ..devices import box
from ..devices.box import BoxDevice
from . import box_icons, icons, theme
from .box_icons import ICONS
from .games_page import ProfileCombo
from .pages import Page, grid_of
from .screen_picture import TUNES_TAB, ScreenPicture
from .shortcuts_page import MODIFIERS
from .widgets import FlowLayout, SettingCard, card, label

KINDS = ((GAME, "Botão do jogo"), (KEYBOARD, "Tecla do teclado"), (MEDIA, "Música e volume"), (TUNE, "Ajuste do OnTrack"),
         (SCENE, "Tela da transmissão"), (NOTHING, "Nada"))
HELP = {
    GAME: "No jogo, abra a configuração dos controles, escolha a função e toque nesta tecla.",
    KEYBOARD: "Chega como se fosse do seu teclado: ao jogo e a quem tem atalho global, como o OBS e o Discord.",
    MEDIA: "Vale para o programa que estiver tocando e para o volume do Windows.",
    TUNE: "Abre este ajuste na tela, na aba Ajustes. Só funciona com o OnTrack aberto.",
    SCENE: "Põe esta tela no ar no OBS, também com o carro na pista, e fica acesa enquanto ela estiver. Precisa do OnTrack aberto e das "
            "cenas montadas em Transmissão.",
    NOTHING: "O lugar dela fica vazio na tela.",
}


class ScreenPage(Page):
    title = "Tela"
    subtitle = "Clique numa tecla para escolher o nome, o ícone e o que ela faz. As mudanças ficam gravadas na button box."

    def __init__(self, device: BoxDevice, control: BoxControl):
        super().__init__()
        self.device, self.control = device, control
        self.tab = self.place = 0
        self.capturing = False

        self.missing_lbl = label("", "cardTitle", wrap=True)
        self.missing = card()
        lay = QVBoxLayout(self.missing)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.addWidget(self.missing_lbl)
        self.body.addWidget(self.missing)

        self.top = QWidget()
        row = QHBoxLayout(self.top)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        frame = card()
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(18, 18, 18, 18)
        self.picture = ScreenPicture(device, control)
        lay.addWidget(self.picture)
        row.addWidget(frame, 6)
        row.addWidget(self._make_editor(), 5)
        self.body.addWidget(self.top)
        self.body.addWidget(self._make_icons())
        self.bright = SettingCard(box.BRIGHT, device)
        self.body.addLayout(grid_of([self.bright]))
        self.body.addStretch()

        self.picture.tab_picked.connect(lambda tab: self.pick(tab, self.place))
        self.picture.key_picked.connect(lambda place: self.pick(self.tab, place))
        device.key_changed.connect(lambda _: self.refresh())
        device.changed.connect(self._on_device)
        device.info_changed.connect(self.refresh)
        self.refresh()

    def _make_editor(self) -> QWidget:
        frame = card()
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(6)
        self.title_lbl = label("", "cardTitle")
        lay.addWidget(self.title_lbl)
        self.tunes_lbl = label("Mostra os ajustes do OnTrack, e estas posições não mudam. Na button box, toque num deles e use − e +. Com o "
                               "carro na pista, o toque só mostra o valor, para um esbarrão não mudar a força: aperte MODO para liberar.",
                               "cardHelp", wrap=True)
        lay.addWidget(self.tunes_lbl)

        self.fields = QWidget()
        form = QVBoxLayout(self.fields)
        form.setContentsMargins(0, 6, 0, 0)
        form.setSpacing(6)
        form.addWidget(label("Nome", "muted"))
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(box_keys.NAME_MAX)
        self.name_edit.setAccessibleName("Nome da tecla")
        self.name_edit.textEdited.connect(lambda text: self._change(name=box_keys.clean_name(text)))
        form.addWidget(self.name_edit)
        form.addSpacing(6)
        form.addWidget(label("O que ela faz", "muted"))
        self.kind_combo = self._make_combo("O que a tecla faz")
        for kind, text in KINDS:
            self.kind_combo.addItem(text, kind)
        self.kind_combo.activated.connect(lambda _: self._choose_kind(self.kind_combo.currentData()))
        form.addWidget(self.kind_combo)
        self.value_combo = self._make_combo("Qual")
        self.value_combo.activated.connect(lambda _: self._choose_value(self.value_combo.currentData()))
        form.addWidget(self.value_combo)
        self.keyboard = QWidget()
        row = QHBoxLayout(self.keyboard)
        row.setContentsMargins(0, 0, 0, 0)
        self.keyboard_lbl = label("", "chip")
        row.addWidget(self.keyboard_lbl)
        row.addStretch()
        self.capture_btn = QPushButton()
        self.capture_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.capture_btn.clicked.connect(lambda: self.capture(not self.capturing))
        row.addWidget(self.capture_btn)
        form.addWidget(self.keyboard)
        self.help_lbl = label("", "cardHelp", wrap=True)
        form.addWidget(self.help_lbl)
        lay.addWidget(self.fields)
        lay.addStretch()
        self.reset_btn = QPushButton("Restaurar todas as teclas")
        self.reset_btn.setObjectName("ghost")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.clicked.connect(self._reset)
        lay.addWidget(self.reset_btn, 0, Qt.AlignmentFlag.AlignRight)
        return frame

    @staticmethod
    def _make_combo(name: str) -> ProfileCombo:
        combo = ProfileCombo()
        combo.setMaximumWidth(16777215)
        combo.setAccessibleName(name)
        return combo

    def _make_icons(self) -> QWidget:
        self.icons = card()
        lay = QVBoxLayout(self.icons)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(label("Ícone", "cardTitle"))
        flow = FlowLayout(6)
        self.icon_group = QButtonGroup(self)
        self.icon_btns: dict[str, QPushButton] = {}
        for name in ("", *ICONS):
            b = QPushButton("" if name else "Só o nome")
            b.setObjectName("icon")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if name:
                b.setIcon(QIcon(icons.render(box_icons.svg(name, theme.TEXT), 24)))
                b.setIconSize(QSize(24, 24))
                b.setFixedWidth(42)
            b.setFixedHeight(40)
            b.clicked.connect(lambda _=False, name=name: self._change(icon=name))
            self.icon_group.addButton(b)
            self.icon_btns[name] = b
            flow.addWidget(b)
        lay.addLayout(flow)
        return self.icons

    # ---------- a tecla escolhida ----------

    @property
    def index(self) -> int:
        return self.tab * KEYS_IN_PAGE + self.place

    @property
    def key(self) -> ScreenKey | None:
        return self.device.keys.get(self.index) if self.tab != TUNES_TAB else None

    def pick(self, tab: int, place: int):
        self.capture(False)
        self.tab, self.place = tab, place
        self.refresh()

    def _change(self, **values):
        if self.key:
            self.device.set_key(self.index, replace(self.key, **values))

    def _choose_kind(self, kind: int):
        self.capture(False)
        if not self.key or kind == self.key.kind:
            self.refresh()
        elif kind == KEYBOARD:
            self.capture(True)           # só muda quando a tecla for apertada
        elif kind == SCENE:
            used = {k.value for k in self.device.keys.values() if k.kind == SCENE}
            self._put(next((k for k in SCENE_KEYS if k.value not in used), SCENE_KEYS[0]))
        else:
            self._change(kind=kind, value={GAME: self._free_button(), MEDIA: 0xCD}.get(kind, 0))

    def _choose_value(self, value: int):
        old = self.key
        if old and old.kind == SCENE and old == SCENE_KEYS[old.value]:       # o nome e o ícone ainda são os da tela
            self._put(SCENE_KEYS[value])
        else:
            self._change(value=value)

    def _put(self, key: ScreenKey):
        self.device.set_key(self.index, key)

    # ---------- botões do jogo ----------

    def _game_buttons(self) -> range:
        return range(self.device.info.get("buttons", 0) + 1, GAME_BUTTONS + 1)      # antes deles vêm os botões de verdade

    def _users(self) -> dict[int, str]:
        """O nome da outra tecla que já usa cada botão do jogo."""
        return {k.value: k.name or "outra tecla" for i, k in self.device.keys.items() if k.kind == GAME and i != self.index}

    def _free_button(self) -> int:
        used = self._users()
        return next((n for n in self._game_buttons() if n not in used), GAME_BUTTONS)

    def _values(self, key: ScreenKey) -> list[tuple[str, int]]:
        if key.kind == GAME:
            used = self._users()
            return [(f"Botão {n}" + (f" (também em {used[n]})" if n in used else ""), n)
                    for n in sorted({*self._game_buttons(), key.value})]
        if key.kind == MEDIA:
            return [(text, value) for value, text in box_keys.MEDIA_NAMES.items()]
        if key.kind == TUNE:
            return [(tune.name, i) for i, tune in enumerate(self.control.tunes)]
        if key.kind == SCENE:
            return [(k.name, k.value) for k in SCENE_KEYS]
        return []

    # ---------- o que aparece ----------

    def _on_device(self):
        if self.device.state != CONNECTED:
            self.capture(False)
        self.refresh()

    def refresh(self):
        ready = self.device.has_keys
        self.missing.setVisible(not ready)
        self.missing_lbl.setText("Para escolher as teclas da tela, atualize a button box na aba Firmware." if self.device.screen else
                                 "Esta button box está sem tela.")
        self.top.setVisible(ready)
        self.bright.setVisible(self.device.screen)
        self.picture.show_key(self.tab, self.place)
        key, tunes = self.key, self.tab == TUNES_TAB
        self.title_lbl.setText("Ajustes" if tunes else f"{PAGES[self.tab]}, tecla {self.place + 1}")
        self.tunes_lbl.setVisible(tunes)
        self.fields.setVisible(key is not None)
        self.reset_btn.setVisible(not tunes)
        self.icons.setVisible(ready and key is not None)
        if not key:
            return
        if box_keys.clean_name(self.name_edit.text()) != key.name:       # sem mexer no que está sendo escrito
            self.name_edit.setText(key.name)
        at, able = self.kind_combo.findData(SCENE), self.device.has_scene_keys
        self.kind_combo.setItemText(at, dict(KINDS)[SCENE] + ("" if able else " (atualize o firmware)"))
        self.kind_combo.model().item(at).setEnabled(able)
        kind = KEYBOARD if self.capturing else key.kind
        self.kind_combo.setCurrentIndex(self.kind_combo.findData(kind))
        values = [] if self.capturing else self._values(key)
        self.value_combo.setVisible(bool(values))
        self.value_combo.clear()
        for text, value in values:
            self.value_combo.addItem(text, value)
        self.value_combo.setCurrentIndex(self.value_combo.findData(key.value))
        self.keyboard.setVisible(kind == KEYBOARD)
        if kind == KEYBOARD:
            self.keyboard_lbl.setText("Aperte a tecla…" if self.capturing else box_keys.keyboard_name(key.value))
            self.capture_btn.setText("Cancelar" if self.capturing else "Trocar")
        self.help_lbl.setText("Para combinar, segure Ctrl, Alt, Shift ou Windows e aperte a outra." if self.capturing else HELP[key.kind])
        if button := self.icon_btns.get(key.icon if key.icon in ICONS else ""):
            button.setChecked(True)

    def _reset(self):
        if QMessageBox.question(self, "Teclas da tela", "Voltar todas as teclas para as de fábrica? Os nomes, ícones e funções que você "
                                "escolheu se perdem.") == QMessageBox.StandardButton.Yes:
            self.device.reset_keys()

    # ---------- a escolha de uma tecla do teclado ----------

    def capture(self, on: bool):
        """Enquanto espera, o teclado inteiro vem para cá."""
        if on == self.capturing:
            return
        self.capturing = on
        if on:
            self.grabKeyboard()
        else:
            self.releaseKeyboard()
        self.refresh()

    def _take(self, e):
        M = Qt.KeyboardModifier
        mods = sum(bit for m, bit in ((M.ControlModifier, box_keys.CTRL), (M.ShiftModifier, box_keys.SHIFT), (M.AltModifier, box_keys.ALT),
                                      (M.MetaModifier, box_keys.WIN)) if e.modifiers() & m)
        value = box_keys.keyboard_value(e.nativeScanCode(), mods)
        if value is None:
            self.help_lbl.setText("Esta tecla não dá para usar. Escolha outra.")
            return
        self.capture(False)
        self._change(kind=KEYBOARD, value=value)

    def event(self, e):
        if e.type() == QEvent.Type.ShortcutOverride and self.capturing:
            e.accept()                   # senão o Ctrl+S gravaria na placa em vez de vir para cá
            return True
        return super().event(e)

    def focusNextPrevChild(self, forward: bool) -> bool:
        return not self.capturing and super().focusNextPrevChild(forward)

    def keyPressEvent(self, e):
        if not self.capturing:
            super().keyPressEvent(e)
        elif e.key() not in MODIFIERS and not e.isAutoRepeat():
            self._take(e)

    def keyReleaseEvent(self, e):
        if self.capturing and e.key() == Qt.Key.Key_Print:       # desta, o Windows só avisa quando ela solta
            self._take(e)
        else:
            super().keyReleaseEvent(e)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.capture(False)
