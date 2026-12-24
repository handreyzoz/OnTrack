"""Testa e atualiza o aro pelo USB, sem precisar do OnTrack nem do SimHub.

Instalar uma vez:  pip install hidapi

  python testar_aro.py botoes            mostra os botões apertados (Ctrl+C para sair)
  python testar_aro.py leds              acende a barra de RPM, como o SimHub faria
  python testar_aro.py cores             confere a ordem e as cores dos LEDs, 4 vezes
  python testar_aro.py animacao [seg.]   mostra animações em todos os LEDs (padrão: duas voltas, 1 minuto)
  python testar_aro.py usb [segundos]    conta quedas, perdas e atraso do USB (padrão: 60 s)
  python testar_aro.py falar '{"get":"info"}'
  python testar_aro.py atualizar [arq.]  grava o firmware novo (padrão: o que o "pio run" acabou de compilar)

No teste "usb", rode com o cabo direto e depois pelo anel e pelo engate, e compare os números.
Feche o SimHub antes dos testes "leds", "cores", "animacao" e "usb", para os dois não mandarem cores ao mesmo tempo.
"""
import json
import statistics
import struct
import sys
import time
import zlib
from pathlib import Path

import hid

VID, PID = 0xF055, 0xA520  # iguais aos do config.h
PID_UPDATE = 0xA521         # o aro no modo de atualização (boot/boot.cpp)
PAGE_LEDS, PAGE_APP = 0xFF00, 0xFF01
REPORT_LEDS, REPORT_APP = 0x68, 0x01
CHUNK = 62
LEDS = 10
CMD_INFO, CMD_START, CMD_DATA, CMD_FINISH, CMD_RUN = range(1, 6)
UPDATE_ERRORS = {1: "tamanho errado", 2: "fora de ordem", 3: "o arquivo não é um firmware inteiro deste aro",
                 4: "a memória do aro não gravou", 5: "comando desconhecido"}
BUILT = Path(__file__).resolve().parent.parent / "simhub" / "firmware" / "aro.bin"


def open_page(page):
    for info in hid.enumerate(VID, PID):
        if info["usage_page"] == page:
            dev = hid.device()
            dev.open_path(info["path"])
            return dev
    raise OSError("aro não encontrado no USB")


class Rim:
    def __init__(self):
        self.app = open_page(PAGE_APP)
        self.leds = open_page(PAGE_LEDS)
        self.pending = b""

    def close(self):
        self.app.close()
        self.leds.close()

    def send(self, text):
        data = text.encode() + b"\n"
        for i in range(0, len(data), CHUNK):
            part = data[i:i + CHUNK]
            self._write(self.app, bytes([REPORT_APP, len(part)]) + part)

    def show(self, colors):
        """Um quadro no protocolo HID padrão do SimHub."""
        body = b"".join(bytes(c) for c in colors)
        self._write(self.leds, bytes([REPORT_LEDS, 0, len(colors), 1]) + body)

    @staticmethod
    def _write(dev, report):
        if dev.write(report.ljust(64, b"\0")) < 0:
            raise OSError("o aro não aceitou os dados")

    def messages(self, timeout_ms):
        """Mensagens que chegaram; espera até timeout_ms pela primeira."""
        report = self.app.read(64, timeout_ms)
        if report:
            self.pending += bytes(report[2:2 + report[1]])
        *lines, self.pending = self.pending.split(b"\n")
        out = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass  # linha cortada: o aro já estava mandando quando o programa abriu
        return out

    def ask(self, text, key, timeout=0.2):
        """Manda e espera a resposta com essa chave. Devolve None se não vier."""
        self.send(text)
        end = time.perf_counter() + timeout
        while (left := end - time.perf_counter()) > 0:
            for msg in self.messages(max(1, int(left * 1000))):
                if key in msg:
                    return msg[key]
        return None


def rpm_bar(level):
    """Verde, amarelo e vermelho até o nível (0 a 1); tudo azul no fim, na hora de trocar a marcha."""
    if level >= 0.97:
        return [(0, 0, 255)] * LEDS
    on = round(level * LEDS)
    colors = [(0, 255, 0)] * 4 + [(255, 160, 0)] * 3 + [(255, 0, 0)] * 3
    return [colors[i] if i < on else (0, 0, 0) for i in range(LEDS)]


def rpm_level(t):
    return (t % 2.0) / 2.0


OFF, WHITE = (0, 0, 0), (255, 255, 255)
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)


def anim_check(t):
    """Enche de branco a partir da esquerda. Depois pisca vermelho 1 vez, verde 2 e azul 3."""
    if t < 2.5:
        return [WHITE if i <= t / 0.18 else OFF for i in range(LEDS)]
    t -= 3.0  # meio segundo apagado
    for times, color in ((1, RED), (2, GREEN), (3, BLUE)):
        if 0 <= t < times * 0.7:
            return [color if t % 0.7 < 0.4 else OFF] * LEDS
        t -= times * 0.7 + 0.5
    return [OFF] * LEDS


def anim_start(t):
    """Largada: acende o vermelho de dois em dois, apaga tudo e pisca verde."""
    if t < 3.8:
        return [RED if i < 2 * (int(t / 0.6) + 1) else OFF for i in range(LEDS)]
    return [GREEN if t >= 4.2 and int((t - 4.2) / 0.15) % 2 == 0 else OFF] * LEDS


def anim_comet(t):
    """Um ponto com rastro, indo e voltando."""
    def head(at):
        x = at * 12 % (2 * (LEDS - 1))
        return min(x, 2 * (LEDS - 1) - x)
    glow = [0.0] * LEDS
    for age in range(16):  # o rastro são as posições de até 0,3 s atrás
        for i in range(LEDS):
            glow[i] = max(glow[i], (1 - abs(i - head(t - age * 0.02))) * (1 - age / 16) ** 2)
    return [(int(255 * g), int(60 * g), 0) for g in glow]


def anim_rpm(t):
    """Cinco marchas: o RPM sobe, pisca azul na troca e volta para o meio."""
    gear, at = divmod(t, 1.6)
    if at >= 1.3:
        return [BLUE if int((at - 1.3) / 0.05) % 2 == 0 else OFF] * LEDS
    low = 0.4 if gear else 0.0
    return rpm_bar(min(0.96, low + (1 - low) * at / 1.3))


def anim_rainbow(t):
    def color(hue):
        part, mix = divmod(hue % 1 * 3, 1)
        rgb = [0, 0, 0]
        rgb[int(part)], rgb[(int(part) + 1) % 3] = int(255 * (1 - mix)), int(255 * mix)
        return tuple(rgb)
    return [color(t / 2 + i / LEDS) for i in range(LEDS)]


CHECK_S = 9.0
ANIMATIONS = [("conferência das cores", CHECK_S, anim_check), ("largada", 5.5, anim_start), ("cometa", 4.0, anim_comet),
              ("RPM e troca de marcha", 8.0, anim_rpm), ("arco-íris", 4.0, anim_rainbow)]


def animation(t):
    """Nome da animação e as cores no instante t. Uma volta por todas leva 30,5 s."""
    t %= sum(length for _, length, _ in ANIMATIONS)
    for name, length, draw in ANIMATIONS:
        if t < length:
            return name, draw(t)
        t -= length
    return name, draw(length)


def cmd_colors(rim):
    print("Branco enchendo da esquerda para a direita. Depois vermelho pisca 1 vez, verde 2 e azul 3.")
    start = time.perf_counter()
    while (t := time.perf_counter() - start) < 4 * CHECK_S:
        rim.show(anim_check(t % CHECK_S))
        time.sleep(1 / 60)
    rim.show([OFF] * LEDS)


def cmd_animation(rim, seconds):
    start, last = time.perf_counter(), None
    while (t := time.perf_counter() - start) < seconds:
        name, colors = animation(t)
        if name != last:
            last = name
            print(f"{t:6.1f}s  {name}", flush=True)
        rim.show(colors)
        time.sleep(1 / 60)
    rim.show([OFF] * LEDS)


def cmd_buttons(rim):
    print("Aperte os botões e gire os encoders. Ctrl+C para sair.")
    start, last = time.perf_counter(), None
    rim.send('{"get":"state"}')
    while True:
        for msg in rim.messages(200):
            btn = msg.get("state", {}).get("btn")
            if btn is None or btn == last:
                continue
            last = btn
            pressed = [i + 1 for i in range(32) if btn >> i & 1]
            print(f"{time.perf_counter() - start:7.2f}s  {pressed or '-'}", flush=True)


def cmd_leds(rim):
    print("Teste do próprio aro: enche de branco e pisca vermelho 1 vez, verde 2 e azul 3.")
    print("resposta do aro:", rim.ask('{"test":"leds"}', "test"))
    time.sleep(9)
    print("Barra de RPM por 10 s.")
    start = time.perf_counter()
    while (t := time.perf_counter() - start) < 10:
        rim.show(rpm_bar(rpm_level(t)))
        time.sleep(1 / 60)
    rim.show([(0, 0, 0)] * LEDS)


def cmd_usb(rim, seconds):
    print(f"Testando o USB por {seconds:.0f} s, com os LEDs acendendo. Ctrl+C para parar antes.", flush=True)
    times, asked, lost, drops, down = [], 0, 0, 0, 0.0
    start = time.perf_counter()
    next_leds = 0.0
    try:
        while (t := time.perf_counter() - start) < seconds:
            try:
                if t >= next_leds:
                    next_leds = t + 1 / 60
                    rim.show(rpm_bar(rpm_level(t)))
                sent = time.perf_counter()
                asked += 1
                if rim.ask('{"get":"config"}', "config") is None:
                    lost += 1
                    print(f"{t:7.1f}s  uma resposta não chegou", flush=True)
                    while rim.messages(50):  # joga fora uma resposta atrasada
                        pass
                else:
                    times.append((time.perf_counter() - sent) * 1000)
            except (OSError, ValueError):
                drops += 1
                asked -= 1
                print(f"{t:7.1f}s  o aro caiu do USB", flush=True)
                rim.close()
                fell = time.perf_counter()
                while time.perf_counter() - start < seconds:
                    time.sleep(0.2)
                    try:
                        rim = Rim()
                        break
                    except OSError:
                        pass
                down += time.perf_counter() - fell
    except KeyboardInterrupt:
        pass
    print(f"\nquedas do USB:       {drops}" + (f" ({down:.1f} s fora)" if drops else ""))
    print(f"respostas perdidas:  {lost} de {asked}")
    if len(times) > 1:
        times.sort()
        print(f"atraso (ida e volta): normal {statistics.median(times):.1f} ms, "
              f"99% até {times[int(len(times) * 0.99)]:.1f} ms, pior {times[-1]:.1f} ms")
    print("PASSOU" if times and not drops and not lost else "FALHOU")
    return rim


def version_text(version):
    return f"{version >> 16}.{version >> 8 & 255}.{version & 255}"


def read_firmware(path):
    """Confere o arquivo do mesmo jeito que o aro vai conferir."""
    image = Path(path).read_bytes()
    if len(image) > 0x2C:
        size, crc, magic, version = struct.unpack_from("<II4sI", image, 0x1C)
        if magic == b"OTA1" and size == len(image) and crc == zlib.crc32(image[:0x20] + image[0x24:]):
            return image, version
    raise ValueError(f"{path} não é um firmware inteiro deste aro")


class Updater:
    """Fala com o aro no modo de atualização."""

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
                raise OSError("o aro não apareceu no modo de atualização")
            time.sleep(0.1)

    def close(self):
        self.dev.close()

    def ask(self, command, body=b"", timeout=2.0):
        """Devolve status, há firmware inteiro, próxima posição e versão gravada."""
        if self.dev.write((bytes([1, command]) + body).ljust(64, b"\0")) < 0:
            raise OSError("o aro saiu do USB")
        end = time.perf_counter() + timeout
        while (left := end - time.perf_counter()) > 0:
            report = bytes(self.dev.read(64, max(1, int(left * 1000))))
            if len(report) >= 21 and report[1] == command:
                _, status, _, valid, following, _, _, version = struct.unpack_from("<BBBBIIII", report, 1)
                return status, valid, following, version
        raise OSError("o aro parou de responder")


def cmd_update(path):
    image, version = read_firmware(path)
    print(f"firmware {version_text(version)}, {len(image)} bytes")
    if not hid.enumerate(VID, PID_UPDATE):
        rim = Rim()
        try:
            info = rim.ask('{"get":"info"}', "info")
            print("aro:", info)
            if not (info or {}).get("boot"):
                print("Este aro ainda não tem o programa de atualização. Grave uma vez com o ST-Link: pio run -t upload")
                return 1
            if rim.ask('{"update":1}', "update") != "ok":
                print("O aro não aceitou entrar no modo de atualização.")
                return 1
        finally:
            rim.close()
    updater = Updater()
    try:
        start = time.perf_counter()

        def check(answer):
            if answer[0]:
                raise ValueError(f"o aro recusou: {UPDATE_ERRORS.get(answer[0], answer[0])}")
            return answer

        check(updater.ask(CMD_START, struct.pack("<I", len(image))))
        at = shown = 0
        while at < len(image):
            part = image[at:at + 56]
            answer = updater.ask(CMD_DATA, struct.pack("<IB", at, len(part)) + part)
            if answer[0] != 2:  # fora de ordem: continua de onde o aro disser
                check(answer)
            at = answer[2]
            if at * 10 // len(image) > shown:
                shown = at * 10 // len(image)
                print(f"  {shown * 10}%", flush=True)
        check(updater.ask(CMD_FINISH))
        check(updater.ask(CMD_RUN))
        print(f"gravado e conferido em {time.perf_counter() - start:.1f} s")
    finally:
        updater.close()
    end = time.perf_counter() + 10
    while time.perf_counter() < end:
        time.sleep(0.3)
        try:
            rim = Rim()
        except OSError:
            continue
        try:
            info = rim.ask('{"get":"info"}', "info")
            if info:
                print("aro:", info)
                return 0 if info["fw"] == version_text(version) else 1
        finally:
            rim.close()
    print("O aro não voltou. Tire e ponha o cabo.")
    return 1


def main():
    args = sys.argv[1:]
    if not args or args[0] not in ("botoes", "leds", "cores", "animacao", "usb", "falar", "atualizar") or (args[0] == "falar" and len(args) < 2):
        print(__doc__)
        return 2
    if args[0] == "atualizar":
        try:
            return cmd_update(args[1] if len(args) > 1 else BUILT)
        except (OSError, ValueError) as e:
            print(f"Não deu: {e}.")
            return 1
    try:
        rim = Rim()
    except OSError as e:
        print(f"{e}. Confira o cabo e se o LED da placa está aceso.")
        return 1
    try:
        info = rim.ask('{"get":"info"}', "info")
        print("aro:", info)
        if args[0] == "botoes":
            cmd_buttons(rim)
        elif args[0] == "leds":
            cmd_leds(rim)
        elif args[0] == "cores":
            cmd_colors(rim)
        elif args[0] == "animacao":
            cmd_animation(rim, float(args[1]) if len(args) > 1 else 61)
        elif args[0] == "usb":
            rim = cmd_usb(rim, float(args[1]) if len(args) > 1 else 60)
        else:
            rim.send(args[1])
            for _ in range(5):
                for msg in rim.messages(100):
                    print(json.dumps(msg, ensure_ascii=False))
    except KeyboardInterrupt:
        pass
    except OSError as e:
        print(f"A conexão com o aro caiu ({e}).")
        return 1
    finally:
        rim.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
