"""List the chunks of every area's odd-sized A0xx.GAM container (the weapon TIM files) and anything nested in them.
Probe for the boomerang search (2026-12-08).   python -I probe_containers.py ["<Tomba! folder>"]"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tomba_disc import TombaDisc, gam_unpack   # noqa: E402

TOMBA = r"F:\Program Files (x86)\Steam\steamapps\common\Tomba!"


def describe(chunk):
    if chunk[:3] == b"GAM":
        inner = gam_unpack(chunk)
        return "GAM -> %d: %s" % (len(inner), describe(inner))
    if len(chunk) >= 8 and struct.unpack_from("<I", chunk, 0)[0] == 0x10:
        flags = struct.unpack_from("<I", chunk, 4)[0]
        pos = 8
        if flags & 8:
            pos += struct.unpack_from("<I", chunk, pos)[0]
        _, x, y, w, h = struct.unpack_from("<I4H", chunk, pos)
        return "TIM flags %d vram %d,%d w16 %d h %d" % (flags, x, y, w, h)
    return "raw %d: %s" % (len(chunk), chunk[:16].hex(" "))


def main(argv):
    disc = TombaDisc(argv[1] if len(argv) > 1 else TOMBA)
    for path in sorted(disc.files):
        name = path.rsplit("/", 1)[-1]
        if not (path.startswith("/AREA") and name.startswith("A") and name.endswith(".GAM")):
            continue
        data = disc.gam(path)
        if len(data) % 32768 == 0:
            continue    # a plain picture page
        table_len = struct.unpack_from("<I", data, 0)[0]
        print("%s %d bytes, first u32 %d" % (path, len(data), table_len))
        if table_len % 4 or not 4 <= table_len <= 256:
            print("   head: %s" % data[:32].hex(" "))
            continue
        offsets = list(struct.unpack_from("<%dI" % (table_len // 4), data, 0)) + [len(data)]
        for k, (a, b) in enumerate(zip(offsets, offsets[1:])):
            print("   %d @%x: %s" % (k, a, describe(data[a:b]) if a < b <= len(data) else "bad range"))


if __name__ == "__main__":
    main(sys.argv)
