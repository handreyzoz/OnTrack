"""Testa, ajusta e atualiza a button box pelo USB, sem precisar do OnTrack.

Instalar uma vez:  pip install hidapi

  python testar_box.py info                 versão e ajustes
  python testar_box.py botoes               mostra cada botão apertado
  python testar_box.py modo                 faz o papel do OnTrack: aperte MODO e veja quem recebe cada botão
  python testar_box.py teclas               lista as teclas da tela
  python testar_box.py ajustar back 20      muda um ajuste, que fica gravado nela (lista no PROTOCOLO.md)
  python testar_box.py usb [segundos]       conta quedas, perdas e atraso do USB (padrão: 60 s)
  python testar_box.py atualizar [arquivo]  grava o firmware novo (padrão: o que o "pio run" acabou de compilar)

Feche o OnTrack antes.
"""
import json
import statistics
import struct
import sys
import time
import zlib
from pathlib import Path

import hid

VID, PID = 0xF055, 0xA540  # iguais aos do config.h
PID_UPDATE = 0xA541         # a button box no modo de atualização (boot/boot.cpp)
GAME, APP = (0x0001, 0x05), (0xFF01, 0x01)      # página e uso de cada interface
REPORT_APP, CHUNK = 0x01, 62
CMD_INFO, CMD_START, CMD_DATA, CMD_FINISH, CMD_RUN = range(1, 6)
UPDATE_ERRORS = {1: "tamanho errado", 2: "fora de ordem", 3: "o arquivo não é um firmware inteiro da button box",
                 4: "a memória não gravou", 5: "comando desconhecido"}
BUILT = Path(__file__).resolve().parent.parent / ".pio" / "build" / "f407" / "firmware.bin"
NAMES = [*(f"botão {n}" for n in range(1, 13)), "clique do encoder 1", "clique do encoder 2",
         "encoder 1 anti-horário", "encoder 1 horário", "encoder 2 anti-horário", "encoder 2 horário"]
PHYSICAL = len(NAMES)
NAMES += [f"botão {n} (da tela)" for n in range(PHYSICAL + 1, 33)]
KEYS = 18


def names(buttons):
    return ", ".join(name for i, name in enumerate(NAMES) if buttons >> i & 1) or "nada"


class Box:
    def __init__(self):
        self.app = self.open(APP)
        self.pending = b""

    @staticmethod
    def open(usage):
        for info in hid.enumerate(VID, PID):
            if (info["usage_page"], info["usage"]) == usage:
                dev = hid.device()
                dev.open_path(info["path"])
                return dev
        raise OSError("button box não encontrada no USB")

    def close(self):
        self.app.close()

    def send(self, text):
        data = text.encode() + b"\n"
        for i in range(0, len(data), CHUNK):
            part = data[i:i + CHUNK]
            if self.app.write((bytes([REPORT_APP, len(part)]) + part).ljust(64, b"\0")) < 0:
                raise OSError("a button box não aceitou os dados")

    def read(self, timeout):
        """As mensagens que chegaram em até `timeout` segundos."""
        report = self.app.read(64, max(1, int(timeout * 1000)))
        if report:
            self.pending += bytes(report[2:2 + report[1]])
        *lines, self.pending = self.pending.split(b"\n")
        messages = []
        for line in lines:
            try:
                messages.append(json.loads(line))
            except ValueError:
                pass  # linha cortada: ela já estava mandando quando o programa abriu
        return messages

    def ask(self, text, key, timeout=0.3):
        """Manda e espera a resposta com essa chave. Devolve None se não vier."""
        self.send(text)
        end = time.perf_counter() + timeout
        while (left := end - time.perf_counter()) > 0:
            for message in self.read(left):
                if key in message:
                    return message[key]
        return None


def cmd_buttons(box, as_app):
    """`as_app`: avisa que o OnTrack está aberto, para o botão MODO funcionar."""
    print("Aperte os botões e gire os encoders. Ctrl+C para sair." + (" Aperte MODO para trocar de dono." if as_app else ""), flush=True)
    game = Box.open(GAME)
    game.set_nonblocking(True)
    seen, told, mode, for_game, own = 0, 0.0, 0, 0, 0
    try:
        while True:
            if as_app and time.perf_counter() - told > 5:
                told = time.perf_counter()
                box.send('{"app":1}')
            while report := game.read(64):
                buttons = struct.unpack_from("<I", bytes(report))[0]
                if buttons & ~for_game:
                    print("  jogo:   ", names(buttons & ~for_game), flush=True)
                for_game = buttons
                seen |= buttons
            for message in box.read(0.005):
                state = message.get("state")
                if not state:
                    continue
                if state["mode"] != mode:
                    mode = state["mode"]
                    print("modo", "ONTRACK" if mode else "JOGO", flush=True)
                if state["own"] & ~own:
                    print("  OnTrack:", names(state["own"] & ~own), flush=True)
                own = state["own"]
                seen |= own
    except KeyboardInterrupt:
        print("\nfaltou testar:", names(~seen & (1 << PHYSICAL) - 1))
    finally:
        if as_app:
            box.send('{"app":0}')
        game.close()


def cmd_keys(box):
    box.send('{"get":"keys"}')
    left, end = KEYS, time.perf_counter() + 2
    while left and time.perf_counter() < end:
        for message in box.read(0.05):
            if "key" in message:
                page, place, icon, kind, value, name = message["key"]
                what = ("nada", f"botão {value} do jogo", f"tecla 0x{value:04X}", f"mídia 0x{value:03X}", f"ajuste {value}",
                        f"tela {value} da transmissão")[kind]
                print(f"  {('Carro', 'Boxes', 'Atalhos')[page]} {place + 1}: {name or '(sem nome)'}, {what}, ícone {icon or 'nenhum'}")
                left -= 1
    if left:
        print(f"faltaram {left} teclas")


def cmd_usb(box, seconds):
    print(f"Testando o USB por {seconds:.0f} s. Ctrl+C para parar antes.", flush=True)
    times, asked, lost, drops = [], 0, 0, 0
    start = time.perf_counter()
    try:
        while (t := time.perf_counter() - start) < seconds:
            try:
                sent = time.perf_counter()
                asked += 1
                if box.ask('{"get":"config"}', "config") is None:
                    lost += 1
                    print(f"{t:7.1f}s  uma resposta não chegou", flush=True)
                else:
                    times.append((time.perf_counter() - sent) * 1000)
            except (OSError, ValueError):
                drops += 1
                asked -= 1
                print(f"{t:7.1f}s  a button box caiu do USB", flush=True)
                box.close()
                while time.perf_counter() - start < seconds:
                    time.sleep(0.2)
                    try:
                        box = Box()
                        break
                    except OSError:
                        pass
    except KeyboardInterrupt:
        pass
    print(f"\nquedas do USB: {drops}\nrespostas perdidas: {lost} de {asked}")
    if len(times) > 1:
        times.sort()
        print(f"atraso (ida e volta): normal {statistics.median(times):.1f} ms, pior {times[-1]:.1f} ms")
    print("PASSOU" if times and not drops and not lost else "FALHOU")
    return box


def version_text(version):
    return f"{version >> 16}.{version >> 8 & 255}.{version & 255}"


def read_firmware(path):
    """Confere o arquivo do mesmo jeito que a button box vai conferir."""
    image = Path(path).read_bytes()
    if len(image) > 0x2C:
        size, crc, magic, version = struct.unpack_from("<II4sI", image, 0x1C)
        if magic == b"OTX1" and size == len(image) and crc == zlib.crc32(image[:0x20] + image[0x24:]):
            return image, version
    raise ValueError(f"{path} não é um firmware inteiro da button box")


class Updater:
    """Fala com a button box no modo de atualização."""

    def __init__(self, wait=8.0):
        end = time.perf_counter() + wait
        while True:
            try:
                info = next(iter(hid.enumerate(VID, PID_UPDATE)), None)
                if info:
                    self.dev = hid.device()
                    self.dev.open_path(info["path"])
                    return
            except OSError:
                pass  # o Windows ainda está preparando o dispositivo
            if time.perf_counter() > end:
                raise OSError("a button box não apareceu no modo de atualização")
            time.sleep(0.1)

    def ask(self, command, body=b""):
        """Devolve o resultado e a próxima posição esperada."""
        if self.dev.write((bytes([1, command]) + body).ljust(64, b"\0")) < 0:
            raise OSError("a button box saiu do USB")
        end = time.perf_counter() + 5  # apagar um bloco grande para a placa por até 2 s
        while (left := end - time.perf_counter()) > 0:
            report = bytes(self.dev.read(64, max(1, int(left * 1000))))
            if len(report) >= 21 and report[1] == command:
                return report[2], struct.unpack_from("<I", report, 5)[0]
        raise OSError("a button box parou de responder")

    def do(self, command, body=b""):
        status, following = self.ask(command, body)
        if status and not (command == CMD_DATA and status == 2):  # fora de ordem: continua de onde ela disser
            raise ValueError(f"a button box recusou: {UPDATE_ERRORS.get(status, status)}")
        return following

    def write(self, image):
        self.do(CMD_START, struct.pack("<I", len(image)))
        at = shown = 0
        while at < len(image):
            part = image[at:at + 56]
            at = self.do(CMD_DATA, struct.pack("<IB", at, len(part)) + part)
            if at * 10 // len(image) > shown:
                shown = at * 10 // len(image)
                print(f"  {shown * 10}%", flush=True)
        self.do(CMD_FINISH)
        self.do(CMD_RUN)


def cmd_update(path):
    image, version = read_firmware(path)
    print(f"firmware {version_text(version)}, {len(image)} bytes")
    if not hid.enumerate(VID, PID_UPDATE):
        box = Box()
        try:
            print("button box:", box.ask('{"get":"info"}', "info"))
            if box.ask('{"update":1}', "update") != "ok":
                print("A button box não aceitou entrar no modo de atualização.")
                return 1
        finally:
            box.close()
    updater = Updater()
    try:
        updater.write(image)
        print("gravado e conferido")
    finally:
        updater.dev.close()
    end = time.perf_counter() + 10
    while time.perf_counter() < end:
        time.sleep(0.3)
        try:
            box = Box()
        except OSError:
            continue
        try:
            info = box.ask('{"get":"info"}', "info")
        finally:
            box.close()
        if info:
            print("button box:", info)
            return 0 if info["fw"] == version_text(version) else 1
    print("A button box não voltou. Tire e ponha o cabo.")
    return 1


def run(args):
    command = args[0]
    if command == "atualizar":
        return cmd_update(args[1] if len(args) > 1 else BUILT)
    box = Box()
    try:
        print("button box:", box.ask('{"get":"info"}', "info"))
        if command == "info":
            print("ajustes:", box.ask('{"get":"config"}', "config"))
        elif command in ("botoes", "modo"):
            cmd_buttons(box, command == "modo")
        elif command == "teclas":
            cmd_keys(box)
        elif command == "ajustar":
            print("ajustes:", box.ask(json.dumps({"set": {args[1]: int(args[2])}}), "config"))
        elif command == "usb":
            box = cmd_usb(box, float(args[1]) if len(args) > 1 else 60)
    finally:
        box.close()
    return 0


def main():
    args = sys.argv[1:]
    sizes = {"info": (1,), "botoes": (1,), "modo": (1,), "teclas": (1,), "ajustar": (3,), "usb": (1, 2), "atualizar": (1, 2)}
    if not args or len(args) not in sizes.get(args[0], ()):
        print(__doc__)
        return 2
    try:
        return run(args)
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError) as e:
        print(f"Não deu: {e}.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
