"""O que todo equipamento tem em comum: o que a barra lateral e o Início mostram dele."""

from PySide6.QtCore import QObject, Signal

from . import Known

OFF, BUSY, ON = "off", "busy", "on"


class Device(QObject):
    changed = Signal()               # mudou o estado ou algum dos textos

    def __init__(self, known: Known, parent: QObject | None = None):
        super().__init__(parent)
        self.known = known
        self.present = False         # está no USB, mesmo sem o app conversar com ele

    def set_present(self, present: bool):
        if present != self.present:
            self.present = present
            self.changed.emit()

    @property
    def level(self) -> str:
        """OFF, BUSY ou ON: a cor da bolinha."""
        return ON if self.present else OFF

    @property
    def status(self) -> str:
        return "Conectado" if self.present else "Desconectado"

    @property
    def detail(self) -> str:
        return ""
