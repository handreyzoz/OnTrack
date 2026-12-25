"""Roda depois de compilar (platformio.ini): grava no .bin o tamanho, a conferência e a versão. Veja o src/image.h."""
import re
import struct
import zlib
from pathlib import Path

Import("env")  # noqa: F821 - vem do PlatformIO

ROOT = Path(env.subst("$PROJECT_DIR"))  # noqa: F821
IS_BOOT = env.subst("$PIOENV") == "atualizador"  # noqa: F821


def find(path, pattern):
    return re.search(pattern, (ROOT / path).read_text(encoding="utf-8")).group(1)


def stamp(target, source, env):
    path = Path(str(target[0]))
    image = bytearray(path.read_bytes())
    image += b"\xff" * (-len(image) % 4)
    if IS_BOOT:
        magic, version = b"OTB1", int(find("boot/receiver.h", r"BOOT_VERSION = (\d+)"))
    else:
        major, minor, patch = map(int, find("src/config.h", r'FW_VERSION "(\d+\.\d+\.\d+)"').split("."))
        magic, version = b"OTA1", major << 16 | minor << 8 | patch
    struct.pack_into("<II4sI", image, 0x1C, len(image), 0, magic, version)
    struct.pack_into("<I", image, 0x20, zlib.crc32(image[:0x20] + image[0x24:]))
    path.write_bytes(image)
    print(f"{path.name}: {len(image)} bytes, com cabeçalho")
    if not IS_BOOT:
        # A aba do SimHub leva este arquivo dentro dela
        copy = ROOT / "simhub" / "firmware"
        copy.mkdir(exist_ok=True)
        (copy / "aro.bin").write_bytes(image)


env.AddPostAction("$BUILD_DIR/${PROGNAME}.bin", stamp)  # noqa: F821
