"""Find every PS1 TIM image on the Tomba! disc, also inside GAM-packed files and GAM streams nested in containers,
and save each distinct one as a PNG in its own palette (row 0). Probe for the boomerang search (2026-12-08).

  python -I find_tims.py <out folder> ["<Tomba! folder>"]

A TIM: u32 0x10, u32 flags (bits 0-1 = 0/1/2 for 4/8/16 bpp, bit 3 = has CLUT), then [CLUT block] image block;
each block = u32 length (incl. its 12-byte header), u16 x, y, w, h (w in 16-bit VRAM units)."""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tomba_disc import TombaDisc, gam_unpack   # noqa: E402
import tomba_bank   # noqa: E402

TOMBA = r"F:\Program Files (x86)\Steam\steamapps\common\Tomba!"
TIM_MAGIC = b"\x10\x00\x00\x00"
GAM_MAGIC = b"GAM\x00"
VRAM_W, VRAM_H = 1024, 512      # PS1 VRAM in 16-bit units: a real block fits inside it


def parse_tim(data, at):
    """(bpp, clut colours or None, pixel stride bytes, h, pixels, vram x, y) of a TIM at `at`, or None."""
    if data[at:at + 4] != TIM_MAGIC or at + 28 > len(data):
        return None
    flags = struct.unpack_from("<I", data, at + 4)[0]
    if flags not in (0, 1, 2, 8, 9):
        return None
    pos, colours = at + 8, None
    if flags & 8:
        length, x, y, w, h = struct.unpack_from("<I4H", data, pos)
        if length != 12 + w * h * 2 or not 0 < w <= 256 or not 0 < h <= 256 or x >= VRAM_W or y >= VRAM_H:
            return None
        colours = list(struct.unpack_from("<%dH" % (w * h), data, pos + 12))
        pos += length
    if pos + 12 > len(data):
        return None
    length, x, y, w, h = struct.unpack_from("<I4H", data, pos)
    if length != 12 + w * h * 2 or not 0 < w <= VRAM_W or not 0 < h <= VRAM_H or pos + length > len(data):
        return None
    bpp = {0: 4, 1: 8, 2: 16}[flags & 3]
    return bpp, colours, w * 2, h, data[pos + 12:pos + length], x, y


def tim_png(bpp, colours, stride, h, pixels):
    from PIL import Image
    if bpp == 16:
        img = Image.new("RGBA", (stride // 2, h))
        img.putdata([tomba_bank.rgba(c) for c in struct.unpack("<%dH" % (len(pixels) // 2), pixels)])
        return img
    rgb = [(40, 40, 60, 255)] + [tomba_bank.rgba(c) for c in (colours or [0] * 256)[1:256]]
    rgb += [(255, 0, 255, 255)] * (256 - len(rgb))
    if bpp == 8:
        img = Image.new("RGBA", (stride, h))
        img.putdata([rgb[b] for b in pixels])
        return img
    img = Image.new("RGBA", (stride * 2, h))
    pix = []
    for b in pixels:
        pix += (rgb[b & 15], rgb[b >> 4])
    img.putdata(pix)
    return img


def blobs(path, data):
    """`data` itself plus every GAM stream nested anywhere inside it (unpacked), as (label, bytes)."""
    yield path, data
    at = data.find(GAM_MAGIC, 1)
    while at != -1:
        try:
            yield "%s@%x" % (path, at), gam_unpack(data[at:])
        except Exception:   # noqa: BLE001 - "GAM\0" inside other data by chance
            pass
        at = data.find(GAM_MAGIC, at + 4)


def main(argv):
    out = argv[1]
    disc = TombaDisc(argv[2] if len(argv) > 2 else TOMBA)
    os.makedirs(out, exist_ok=True)
    seen = set()
    for path in sorted(disc.files):
        if path.endswith((".STR", ".XA", ".WVD", ".SEQ")) or not path.startswith(("/AREA", "/SYSTEM")):
            continue
        raw = disc.read(path)
        data = gam_unpack(raw) if raw[:4] == GAM_MAGIC else raw
        for label, blob in blobs(path, data):
            at = blob.find(TIM_MAGIC)
            while at != -1:
                tim = parse_tim(blob, at)
                if tim:
                    digest = hashlib.sha1(tim[4]).hexdigest()
                    if digest not in seen:
                        seen.add(digest)
                        bpp, colours, stride, h, pixels, x, y = tim
                        name = "%s_%x_%dbpp_vram%d-%d.png" % (label.strip("/").replace("/", "_").replace("@", "_at"),
                                                            at, bpp, x, y)
                        tim_png(bpp, colours, stride, h, pixels).save(os.path.join(out, name))
                        print(name, "%dx%d" % (stride * 2 if bpp == 4 else stride, h))
                at = blob.find(TIM_MAGIC, at + 4)


if __name__ == "__main__":
    main(sys.argv)
