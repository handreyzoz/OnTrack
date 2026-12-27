"""Conexão com a placa: porta serial, fila de comandos, valores e telemetria."""

import codecs
import math
import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo

from . import protocol, settings
from .protocol import GET, SET, INFO, Reply

OFFICIAL_VID_PID = (0x1209, 0xFFB0)

DISCONNECTED, CONNECTING, CONNECTED = "disconnected", "connecting", "connected"

_SAVE_KEY = ("sys", 0, "save", GET, None)  # chave do callback da gravação em Board._callbacks


class Transport(QObject):
    data = Signal(str)
    closed = Signal(str)

    name = ""

    def open(self) -> bool: ...
    def write(self, text: str): ...
    def close(self): ...


class SerialTransport(Transport):
    def __init__(self, port_name: str):
        super().__init__()
        self.name = port_name
        self._port = QSerialPort()
        self._port.setPortName(port_name)
        self._port.setBaudRate(115200)
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._port.readyRead.connect(self._read)
        self._port.errorOccurred.connect(self._error)

    def open(self) -> bool:
        if not self._port.open(QSerialPort.OpenModeFlag.ReadWrite):
            return False
        self._port.setDataTerminalReady(True)
        return True

    def write(self, text: str):
        if self._port.isOpen():
            self._port.write(text.encode("utf-8"))

    def close(self):
        if self._port.isOpen():
            if self._port.bytesToWrite():
                self._port.waitForBytesWritten(300)  # deixa sair um "save" pendente
            self._port.close()

    def _read(self):
        self.data.emit(self._decoder.decode(bytes(self._port.readAll().data())))

    def _error(self, err):
        if err in (QSerialPort.SerialPortError.ResourceError, QSerialPort.SerialPortError.PermissionError):
            self.close()
            self.closed.emit("A conexão com o volante caiu.")


def list_ports() -> list[tuple[str, str, bool]]:
    """(porta, descrição, é OpenFFBoard)"""
    out = []
    for info in QSerialPortInfo.availablePorts():
        if info.portName().startswith("cu."):
            continue
        official = info.hasVendorIdentifier() and info.hasProductIdentifier() and \
            (info.vendorIdentifier(), info.productIdentifier()) == OFFICIAL_VID_PID
        desc = info.description() or info.manufacturer() or ""
        out.append((info.portName(), desc, official))
    out.sort(key=lambda p: not p[2])
    return out


class Board(QObject):
    state_changed = Signal(str)
    value_changed = Signal(str, int)      # chave do parâmetro, valor
    chosen = Signal(str, object, int)     # um ajuste que a pessoa mudou: chave, valor de antes (ou None) e o novo
    unsupported = Signal(str)             # chave que o firmware não reconhece
    telemetry = Signal(dict)
    dirty_changed = Signal(bool)          # há mudanças não gravadas na placa
    saved = Signal(bool)                  # resposta da placa ao "Gravar na placa"
    rotation_settled = Signal(int)        # a rotação pedida foi resolvida: a que ficou valendo
    message = Signal(str)

    SEND_INTERVAL_MS = 10
    THROTTLE_MS = 60
    FAST_POLL_MS = 40
    SLOW_POLL_MS = 500
    HANDSHAKE_TIMEOUT_MS = 2500
    SAVE_TIMEOUT_MS = 2000
    ROTATION_TRIES = 25  # com o volante já dentro da rotação pedida, quantas leituras esperar por ela
    LATE_SAVE_S = 10  # resposta de gravação que chega até aqui depois do prazo ainda é da gravação vencida

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = DISCONNECTED
        self.transport: Transport | None = None
        self.values: dict[str, int] = {}
        self.missing: set[str] = set()
        self.info: dict = {}
        self.dirty = False
        self.demo = False

        self._reader = protocol.FrameReader()
        self._out: list[str] = []
        self._callbacks: dict[tuple, list] = {}
        self._pending_set: dict[str, int] = {}
        self._tele: dict = {}
        self._rotation_asked: int | None = None  # pedida, e a placa ainda não aplicou
        self._rotation_now: int | None = None    # a que está valendo na placa
        self._rotation_tries = 0
        self._changes = 0  # conta as mudanças, para saber se uma gravação cobriu todas
        self._late_saves = 0  # gravações vencidas cuja resposta ainda pode chegar
        self._late_until = 0.0

        self._send_timer = QTimer(self, singleShot=True, interval=self.SEND_INTERVAL_MS, timeout=self._flush)
        self._throttle_timer = QTimer(self, singleShot=True, interval=self.THROTTLE_MS, timeout=self._send_pending)
        self._handshake_timer = QTimer(self, singleShot=True, interval=self.HANDSHAKE_TIMEOUT_MS,
                                       timeout=self._handshake_failed)
        self._save_timer = QTimer(self, singleShot=True, interval=self.SAVE_TIMEOUT_MS,
                                  timeout=self._save_timed_out)
        self._fast = QTimer(self, interval=self.FAST_POLL_MS, timeout=self._poll_fast)
        self._slow = QTimer(self, interval=self.SLOW_POLL_MS, timeout=self._poll_slow)

    # ---------- conexão ----------

    def connect_port(self, port_name: str):
        self.connect_transport(SerialTransport(port_name), demo=False)

    def connect_transport(self, transport: Transport, demo: bool = False):
        self.disconnect()
        self.transport = transport
        self.demo = demo
        transport.data.connect(self._on_data)
        transport.closed.connect(self._on_closed)
        if not transport.open():
            self.transport = None
            self.message.emit(f"Não foi possível abrir {transport.name}. Feche o configurador oficial se estiver aberto.")
            return
        self._set_state(CONNECTING)
        self._handshake_timer.start()
        self.request("sys", "swver", callback=self._on_version)

    def disconnect(self):
        self._fast.stop()
        self._slow.stop()
        self._handshake_timer.stop()
        self._save_timer.stop()
        save_pending = _SAVE_KEY in self._callbacks
        if self.transport:
            t, self.transport = self.transport, None
            t.data.disconnect(self._on_data)
            t.closed.disconnect(self._on_closed)
            t.close()
        self._reader.reset()
        self._out.clear()
        self._callbacks.clear()
        self._pending_set.clear()
        self.values.clear()
        self.missing.clear()
        self.info.clear()
        self._tele.clear()
        self._rotation_asked = self._rotation_now = None
        self._late_saves = 0
        self._set_dirty(False)
        self._set_state(DISCONNECTED)
        if save_pending:  # caiu no meio de uma gravação: ela não foi confirmada
            self.saved.emit(False)

    def _set_state(self, state: str):
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)

    def _on_closed(self, reason: str):
        self.disconnect()
        self.message.emit(reason)

    def _handshake_failed(self):
        name = self.transport.name if self.transport else ""
        self.disconnect()
        self.message.emit(f"{name} não respondeu. Verifique se é o volante e se o firmware está atualizado.")

    def _on_version(self, reply: Reply):
        self._handshake_timer.stop()
        self.info["swver"] = reply.value.strip()
        self.request("sys", "hwtype", callback=lambda r: self.info.__setitem__("hwtype", r.value.split(":")[0]))
        self.request("tmc", "iScale", callback=self._on_iscale)
        self.request("axis", "exposcale", callback=self._on_exposcale)
        self.refresh()
        self._set_state(CONNECTED)
        self._fast.start()
        self._slow.start()

    def _on_iscale(self, reply: Reply):
        try:
            self.info["iscale"] = float(reply.value)
        except ValueError:
            return
        if "axis.0.power" in self.values:
            self.value_changed.emit("axis.0.power", self.values["axis.0.power"])

    def _on_exposcale(self, reply: Reply):
        try:
            self.info["exposcale"] = protocol.parse_int(reply.value)
        except ValueError:
            pass

    # ---------- envio ----------

    def _write(self, cmd: str):
        if not self.transport:
            return
        self._out.append(cmd)
        if not self._send_timer.isActive():
            self._send_timer.start()

    def _flush(self):
        if not self.transport:
            self._out.clear()
            return
        chunk = ""
        for cmd in self._out:
            if len(chunk) + len(cmd) > 1000:
                self.transport.write(chunk)
                chunk = ""
            chunk += cmd
        if chunk:
            self.transport.write(chunk)
        self._out.clear()

    def flush(self):
        """Envia agora o que está na fila (antes de desconectar, por exemplo)."""
        self._send_timer.stop()
        self._flush()

    def request(self, cls: str, cmd: str, instance: int = 0, type: str = GET,
                adr: int | None = None, callback=None, error=None):
        """Lê um valor. `callback` recebe a resposta; `error`, a resposta ERR ou NOT_FOUND."""
        if callback or error:
            self._callbacks.setdefault((cls, instance, cmd, type, adr), []).append((callback, error))
        self._write(protocol.build(cls, cmd, instance, type, adr=adr))

    def send(self, cls: str, cmd: str, val: int, instance: int = 0, adr: int | None = None):
        self._write(protocol.build(cls, cmd, instance, SET, val=val, adr=adr))

    def command(self, cls: str, cmd: str, instance: int = 0):
        """Comando sem valor, como zeroenc ou save (enviados como leitura)."""
        self._write(protocol.build(cls, cmd, instance, GET))

    # ---------- parâmetros ----------

    def refresh(self, params=None):
        for p in params or settings.ALL:
            if p.key not in self.missing:
                self._write(protocol.build(p.cls, p.cmd, p.instance, GET))

    def set_value(self, key: str, value: int, immediate: bool = False):
        """Muda um parâmetro. Movimentos rápidos de slider são agrupados."""
        p = settings.BY_KEY[key]
        value, before = int(value), self.values.get(key)
        self.values[key] = value
        self.value_changed.emit(key, value)
        self._pending_set[key] = value
        self._changes += 1
        self._set_dirty(True)
        if immediate:
            self._throttle_timer.stop()
            self._send_pending()
        elif not self._throttle_timer.isActive():
            self._throttle_timer.start()
        self.chosen.emit(key, before, value)
        if p.cmd == "filterProfile_id":
            # As frequências mostradas dependem do perfil de filtro escolhido
            QTimer.singleShot(150, lambda: self.refresh(settings.COND_FILTER[1:]))

    def _send_pending(self):
        pending, self._pending_set = self._pending_set, {}
        for key, value in pending.items():
            p = settings.BY_KEY[key]
            self._note_rotation(key, value)
            self.send(p.cls, p.cmd, value, p.instance)
            self._write(protocol.build(p.cls, p.cmd, p.instance, GET))  # confirma o valor aceito

    def apply(self, values: dict[str, int], unsaved: bool = True):
        """Aplica um perfil inteiro, na ordem certa. `unsaved` falso: não pede para gravar na placa, porque o
        perfil entra de novo sozinho."""
        # O que um slider ainda esperava para enviar dá lugar ao perfil. Se ele continuar
        # sendo arrastado depois disso, o novo valor dele vale, como qualquer outra mudança.
        self._throttle_timer.stop()
        for key in values:
            self._pending_set.pop(key, None)
        self._send_pending()
        for p in settings.ALL:
            if p.key in values and p.key not in self.missing:
                self.values[p.key] = int(values[p.key])
                self.value_changed.emit(p.key, int(values[p.key]))
                self._note_rotation(p.key, int(values[p.key]))
                self.send(p.cls, p.cmd, int(values[p.key]), p.instance)
        self._changes += 1
        self._set_dirty(self.dirty or unsaved)
        self.refresh()

    # A placa só troca a rotação quando o volante está dentro da nova, para não bater no batente. Até lá
    # ela responde a antiga, e a tela continua mostrando a pedida.

    @property
    def rotation_waiting(self) -> bool:
        return self._rotation_asked is not None

    def _note_rotation(self, key: str, value: int):
        if key == settings.DEGREES.key:
            self._rotation_asked, self._rotation_tries = value, 0

    def _rotation_read(self, value: int) -> bool:
        """Falso enquanto a resposta ainda é a rotação antiga."""
        if self._rotation_asked is None:
            return True
        if value != self._rotation_asked:
            inside = abs(self._tele.get("angle", 0.0)) < self._rotation_asked / 2 - 1
            self._rotation_tries = self._rotation_tries + 1 if inside else 0
            if self._rotation_tries < self.ROTATION_TRIES:
                return False                     # depois disso, ela não aceitou: vale o que ela diz
        self._rotation_asked = None
        return True

    def save_to_flash(self):
        """Grava na memória da placa. `saved` avisa o resultado (falso também se ela não responder)."""
        self._throttle_timer.stop()
        self._send_pending()
        mark = self._changes
        self.request("sys", "save", callback=lambda r: self._on_saved(True, mark),
                     error=lambda r: self._on_saved(False, mark))
        self._save_timer.start()

    def _on_saved(self, ok: bool, mark: int):
        if _SAVE_KEY not in self._callbacks:  # nenhuma outra gravação esperando resposta
            self._save_timer.stop()
        if ok and mark == self._changes:  # mudou algo depois de pedir a gravação: continua pendente
            self._set_dirty(False)
        self.saved.emit(ok)

    def _save_timed_out(self):
        # Sem número de sequência no protocolo: se a placa responder atrasada, a resposta é
        # destas gravações vencidas e não pode confirmar uma gravação pedida depois.
        self._late_saves += len(self._callbacks.pop(_SAVE_KEY, []))
        self._late_until = time.monotonic() + self.LATE_SAVE_S
        self.saved.emit(False)

    def _set_dirty(self, dirty: bool):
        if dirty != self.dirty:
            self.dirty = dirty
            self.dirty_changed.emit(dirty)

    def center(self):
        self.command("axis", "zeroenc")

    def set_estop(self, on: bool):
        self.send("main", "estop", 1 if on else 0)
        self.request("main", "estop")

    # ---------- telemetria ----------

    def _poll_fast(self):
        if self._out:  # não empilha leituras se a fila ainda não saiu
            return
        if self.rotation_waiting:
            self.refresh([settings.DEGREES])
        for cls, cmd in (("axis", "curpos"), ("axis", "curtorque"), ("tmc", "acttrq")):
            if f"{cls}.0.{cmd}" not in self.missing:
                self._write(protocol.build(cls, cmd))

    def _poll_slow(self):
        for cls, cmd in (("tmc", "temp"), ("sys", "vext"), ("main", "ffbactive"),
                         ("main", "hidrate"), ("main", "estop")):
            if f"{cls}.0.{cmd}" not in self.missing:
                self._write(protocol.build(cls, cmd))

    def _telemetry(self, reply: Reply):
        v = reply.value
        try:
            if reply.cmd == "curpos":
                deg = self._rotation_now or self.values.get(settings.DEGREES.key, 900)
                self._tele["angle"] = protocol.parse_int(v) / 32767 * deg / 2
            elif reply.cmd == "curtorque":
                self._tele["torque"] = max(-1.0, min(1.0, protocol.parse_int(v) / 32767))
            elif reply.cmd == "acttrq":
                parts = [int(x) for x in v.split(":")]
                counts = math.hypot(*parts) if len(parts) == 2 else abs(parts[0])
                if self.info.get("iscale"):
                    self._tele["amps"] = counts * self.info["iscale"]
            elif reply.cmd == "temp":
                self._tele["temp"] = protocol.parse_int(v) / 100
            elif reply.cmd == "vext":
                self._tele["volts"] = protocol.parse_int(v) / 1000
            elif reply.cmd == "ffbactive":
                self._tele["ffb"] = protocol.parse_int(v)
            elif reply.cmd == "hidrate":
                self._tele["hidrate"] = protocol.parse_int(v)
            elif reply.cmd == "estop":
                self._tele["estop"] = protocol.parse_int(v)
            else:
                return False
        except (ValueError, TypeError):
            return True
        if reply.cmd in ("curtorque", "estop"):  # fim de cada rodada de leitura
            self.telemetry.emit(dict(self._tele))
        return True

    # ---------- recepção ----------

    def _on_data(self, text: str):
        for reply in self._reader.feed(text):
            self._dispatch(reply)

    def _dispatch(self, reply: Reply):
        key = f"{reply.cls}.{reply.instance}.{reply.cmd}"
        cb_key = (reply.cls, reply.instance, reply.cmd, reply.type, reply.adr)
        if cb_key == _SAVE_KEY and self._late_saves:
            if time.monotonic() < self._late_until:
                self._late_saves -= 1  # resposta atrasada de uma gravação que já venceu
                return
            self._late_saves = 0
        cbs = self._callbacks.get(cb_key)
        if cbs:
            on_ok, on_error = cbs.pop(0)
            if not cbs:
                del self._callbacks[cb_key]
            handler = on_ok if reply.ok else on_error
            if handler:
                handler(reply)
            return
        if cb_key == _SAVE_KEY:
            return  # resposta de gravação que ninguém espera mais: não é comando desconhecido

        if not reply.ok:
            if key == settings.DEGREES.key:
                self._rotation_asked = None
            if reply.type == GET and key not in self.missing:
                self.missing.add(key)
                self.unsupported.emit(key)
            return

        if reply.type != GET:
            return
        if key in settings.BY_KEY:
            try:
                value = protocol.parse_int(reply.value)
            except ValueError:
                return
            rotation = key == settings.DEGREES.key
            if rotation:
                self._rotation_now = value
            if key in self._pending_set:
                return  # o usuário ainda está mexendo; a leitura chegou atrasada
            settled = rotation and self.rotation_waiting
            if rotation and not self._rotation_read(value):
                return
            if self.values.get(key) != value or key not in self.values:
                self.values[key] = value
                self.value_changed.emit(key, value)
            if settled:
                self.rotation_settled.emit(value)
        else:
            self._telemetry(reply)
