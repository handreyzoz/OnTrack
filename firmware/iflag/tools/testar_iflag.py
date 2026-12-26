"""Testa, ajusta e atualiza o iFlag pelo USB, sem precisar do OnTrack nem do SimHub.

Instalar uma vez:  pip install hidapi

  python testar_iflag.py info                 versão e ajustes
  python testar_iflag.py leds                 ponto por ponto, um F verde de pé e vermelho 1 vez, verde 2, azul 3
  python testar_iflag.py ajustar rot 1        muda um ajuste, que fica gravado no iFlag (lista no PROTOCOLO.md)
  python testar_iflag.py simhub               mostra marchas e bandeiras, mandadas como o SimHub manda
  python testar_iflag.py usb [segundos]       conta quedas, perdas e atraso do USB (padrão: 60 s)
  python testar_iflag.py atualizar [arquivo]  grava o firmware novo (padrão: o que o "pio run" acabou de compilar)

Feche o SimHub antes dos testes "simhub" e "usb", para os dois não mandarem cores ao mesmo tempo.
"""
import json
import statistics
import struct
import sys
import time
import zlib
from pathlib import Path

import hid

VID, PID = 0xF055, 0xA530  # iguais aos do config.h
PID_UPDATE = 0xA531         # o iFlag no modo de atualização (boot/boot.cpp)
PAGE_LEDS, PAGE_APP = 0xFF00, 0xFF01
REPORT_LEDS, REPORT_APP = 0x68, 0x01
CHUNK, LEDS, LEDS_PER_REPORT = 62, 64, 20
CMD_INFO, CMD_START, CMD_DATA, CMD_FINISH, CMD_RUN = range(1, 6)
UPDATE_ERRORS = {1: "tamanho errado", 2: "fora de ordem", 3: "o arquivo não é um firmware inteiro do iFlag",
                 4: "a memória não gravou", 5: "comando desconhecido"}
BUILT = Path(__file__).resolve().parent.parent / ".pio" / "build" / "bluepill" / "firmware.bin"


class Flag:
    def __init__(self):
        self.app = self._open(PAGE_APP)
        self.leds = self._open(PAGE_LEDS)
        self.pending = b""

    @staticmethod
    def _open(page):
        for info in hid.enumerate(VID, PID):
            if info["usage_page"] == page:
                dev = hid.device()
                dev.open_path(info["path"])
                return dev
        raise OSError("iFlag não encontrado no USB")

    def close(self):
        self.app.close()
        self.leds.close()

    def send(self, text):
        data = text.encode() + b"\n"
        for i in range(0, len(data), CHUNK):
            part = data[i:i + CHUNK]
            self._write(self.app, bytes([REPORT_APP, len(part)]) + part)

    def show(self, colors):
        """Uma imagem no protocolo HID padrão do SimHub: 64 cores, linha por linha, em 4 relatórios."""
        for start in range(0, LEDS, LEDS_PER_REPORT):
            part = colors[start:start + LEDS_PER_REPORT]
            last = start + len(part) == LEDS
            self._write(self.leds, bytes([REPORT_LEDS, start, len(part), last]) + b"".join(map(bytes, part)))

    @staticmethod
    def _write(dev, report):
        if dev.write(report.ljust(64, b"\0")) < 0:
            raise OSError("o iFlag não aceitou os dados")

    def ask(self, text, key, timeout=0.3):
        """Manda e espera a resposta com essa chave. Devolve None se não vier."""
        self.send(text)
        end = time.perf_counter() + timeout
        while (left := end - time.perf_counter()) > 0:
            report = self.app.read(64, max(1, int(left * 1000)))
            if report:
                self.pending += bytes(report[2:2 + report[1]])
            *lines, self.pending = self.pending.split(b"\n")
            for line in lines:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue  # linha cortada: o iFlag já estava mandando quando o programa abriu
                if key in message:
                    return message[key]
        return None


OFF, RED, GREEN, BLUE = (0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255)
YELLOW, WHITE = (255, 200, 0), (255, 255, 255)
# Uma linha por byte, com o ponto da esquerda no bit mais alto
GEARS = {"N": (0x00, 0x66, 0x76, 0x7E, 0x7E, 0x6E, 0x66, 0x00), "1": (0x00, 0x18, 0x38, 0x18, 0x18, 0x18, 0x3C, 0x00),
         "2": (0x00, 0x3C, 0x66, 0x0C, 0x18, 0x30, 0x7E, 0x00), "3": (0x00, 0x7C, 0x06, 0x3C, 0x06, 0x06, 0x7C, 0x00)}
FLAGS = {"amarela": lambda x, y: YELLOW, "azul": lambda x, y: BLUE, "verde": lambda x, y: GREEN,
         "vermelha": lambda x, y: RED, "quadriculada": lambda x, y: WHITE if (x // 2 + y // 2) % 2 else OFF}


def picture(color):
    return [color(x, y) for y in range(8) for x in range(8)]


def cmd_simhub(flag):
    for gear, rows in GEARS.items():
        print("marcha", gear, flush=True)
        flag.show(picture(lambda x, y: BLUE if rows[y] >> (7 - x) & 1 else OFF))
        time.sleep(1.2)
    for name, color in FLAGS.items():
        print("bandeira", name, flush=True)
        for i in range(6):
            flag.show(picture(color if i % 2 == 0 else lambda x, y: OFF))
            time.sleep(0.25)
    flag.show([OFF] * LEDS)


def cmd_usb(flag, seconds):
    print(f"Testando o USB por {seconds:.0f} s, com o painel acendendo. Ctrl+C para parar antes.", flush=True)
    times, asked, lost, drops = [], 0, 0, 0
    start, next_frame = time.perf_counter(), 0.0
    try:
        while (t := time.perf_counter() - start) < seconds:
            try:
                if t >= next_frame:
                    next_frame = t + 1 / 60
                    on = int(t * 20) % LEDS
                    flag.show([GREEN if i <= on else OFF for i in range(LEDS)])
                sent = time.perf_counter()
                asked += 1
                if flag.ask('{"get":"config"}', "config") is None:
                    lost += 1
                    print(f"{t:7.1f}s  uma resposta não chegou", flush=True)
                else:
                    times.append((time.perf_counter() - sent) * 1000)
            except (OSError, ValueError):
                drops += 1
                asked -= 1
                print(f"{t:7.1f}s  o iFlag caiu do USB", flush=True)
                flag.close()
                while time.perf_counter() - start < seconds:
                    time.sleep(0.2)
                    try:
                        flag = Flag()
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
    return flag


def version_text(version):
    return f"{version >> 16}.{version >> 8 & 255}.{version & 255}"


def read_firmware(path):
    """Confere o arquivo do mesmo jeito que o iFlag vai conferir."""
    image = Path(path).read_bytes()
    if len(image) > 0x2C:
        size, crc, magic, version = struct.unpack_from("<II4sI", image, 0x1C)
        if magic == b"OTF1" and size == len(image) and crc == zlib.crc32(image[:0x20] + image[0x24:]):
            return image, version
    raise ValueError(f"{path} não é um firmware inteiro do iFlag")


class Updater:
    """Fala com o iFlag no modo de atualização."""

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
                raise OSError("o iFlag não apareceu no modo de atualização")
            time.sleep(0.1)

    def ask(self, command, body=b""):
        """Devolve o resultado e a próxima posição esperada."""
        if self.dev.write((bytes([1, command]) + body).ljust(64, b"\0")) < 0:
            raise OSError("o iFlag saiu do USB")
        end = time.perf_counter() + 2
        while (left := end - time.perf_counter()) > 0:
            report = bytes(self.dev.read(64, max(1, int(left * 1000))))
            if len(report) >= 21 and report[1] == command:
                return report[2], struct.unpack_from("<I", report, 5)[0]
        raise OSError("o iFlag parou de responder")

    def do(self, command, body=b""):
        status, following = self.ask(command, body)
        if status and not (command == CMD_DATA and status == 2):  # fora de ordem: continua de onde ele disser
            raise ValueError(f"o iFlag recusou: {UPDATE_ERRORS.get(status, status)}")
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
        flag = Flag()
        try:
            print("iFlag:", flag.ask('{"get":"info"}', "info"))
            if flag.ask('{"update":1}', "update") != "ok":
                print("O iFlag não aceitou entrar no modo de atualização.")
                return 1
        finally:
            flag.close()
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
            flag = Flag()
        except OSError:
            continue
        try:
            info = flag.ask('{"get":"info"}', "info")
        finally:
            flag.close()
        if info:
            print("iFlag:", info)
            return 0 if info["fw"] == version_text(version) else 1
    print("O iFlag não voltou. Tire e ponha o cabo.")
    return 1


def run(args):
    command = args[0]
    if command == "atualizar":
        return cmd_update(args[1] if len(args) > 1 else BUILT)
    flag = Flag()
    try:
        print("iFlag:", flag.ask('{"get":"info"}', "info"))
        if command == "info":
            print("ajustes:", flag.ask('{"get":"config"}', "config"))
        elif command == "leds":
            print("resposta:", flag.ask('{"test":"leds"}', "test"))
        elif command == "ajustar":
            print("ajustes:", flag.ask(json.dumps({"set": {args[1]: int(args[2])}}), "config"))
        elif command == "simhub":
            cmd_simhub(flag)
        elif command == "usb":
            flag = cmd_usb(flag, float(args[1]) if len(args) > 1 else 60)
    finally:
        flag.close()
    return 0


def main():
    args = sys.argv[1:]
    sizes = {"info": (1,), "leds": (1,), "ajustar": (3,), "simhub": (1,), "usb": (1, 2), "atualizar": (1, 2)}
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
