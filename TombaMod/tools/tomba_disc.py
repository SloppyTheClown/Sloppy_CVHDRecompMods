"""Read Tomba! (PS1, Steam release) art straight from the player's own install: no extracted copy needed.

The Steam release keeps the US disc as assets/data/t_data_u.car, a raw PS1 image (2352-byte sectors, Mode 2 Form 1,
ISO9660); the PS1 disc itself (.bin/.cue/.chd/.iso, or a .zip of one) reads the same (HoD Tools' reader, below). The
_e and _j images hold byte-identical data files (checked 2026-12-11). Its art is in GAM files (LZ, decoder after hansbonini/tombatools pkg/decoders.go, MIT).
Format notes: .LLM_workspace/NOTES/tomba-mod.md "Disc formats".

  disc = TombaDisc(r"F:/.../Tomba!")       # the game folder (or the .car itself)
  data = disc.gam("/AREA00/B400.GAM")      # unpacked bytes
  w, h, pixels, palette = leap_frame(disc) # the one frame the first test mod uses

Only reads the image; writes nothing.
"""
import os
import struct

SECTOR = 2352
DATA_OFFSET = 24          # 12 sync + 4 header + 8 XA subheader before the 2048 user bytes (Mode 2 Form 1)
US_IMAGE = os.path.join("assets", "data", "t_data_u.car")


# Other disc formats (.chd, .cue, a 2048-byte .iso, a .zip of any of them) are read through HoD Tools' own PS1 disc
# reader (hodlib.dumps, GPL-3, the same one the Mod Loader uses for SotN). In the workspace hodlib is the read-only
# clone; the handout builder bundles it.
HOD_TOOLS_CLONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "_references", "_clones",
                               "HoD-Tools", "tools")
_OPENED = {}    # normalised image path -> (files, reader): a build opens the disc about ten times, walked once
READS = set()   # every disc path read this run (tomba_handout's fingerprint check lists them)


def _raw_image(image):
    """True when image is a raw 2352-byte-sector PS1 image (the SE's .car, a .bin) with ISO9660 at sector 16."""
    with open(image, "rb") as f:
        f.seek(16 * SECTOR + DATA_OFFSET)
        return f.read(6)[1:6] == b"CD001"


def _open_with_hodlib(image):
    """(files, reader) for any format hodlib.dumps reads as a "ps1-disc"."""
    import atexit
    import shutil
    import sys
    import tempfile
    try:
        from hodlib import dumps
    except ImportError:
        sys.path.insert(0, HOD_TOOLS_CLONE)
        from hodlib import dumps
    temp = tempfile.mkdtemp(prefix="tomba_disc_")   # (a zipped image is copied here while it is read)
    atexit.register(shutil.rmtree, temp, True)
    try:
        disc = dumps.open_dump(image, "ps1-disc", temp_dir=temp)
    except dumps.DumpError as e:
        raise SystemExit("%s: %s" % (image, e))
    atexit.register(disc.close)
    files = {}

    def walk(rec, path):
        for entry in disc._list(rec).values():
            if entry["name"] in ("", ".", ".."):
                continue
            full = path + "/" + entry["name"]
            if entry["dir"]:
                if entry["lba"] != rec["lba"]:
                    walk(entry, full)
            else:
                files[full.upper()] = (entry["lba"], entry["size"])
    walk(disc.root, "")
    return files, disc.read_file


class TombaDisc:
    def __init__(self, path):
        image = path if os.path.isfile(path) else os.path.join(path, US_IMAGE)
        if not os.path.isfile(image):
            raise SystemExit("Tomba! disc image not found: %s" % image)
        self.image = image
        key = os.path.normcase(os.path.abspath(image))
        if key not in _OPENED:
            _OPENED[key] = self._open_raw(image) if _raw_image(image) else _open_with_hodlib(image)
        self.files, self._reader = _OPENED[key]

    def _open_raw(self, image):
        self.files = {}
        with open(image, "rb") as f:
            root = self._sectors(f, 16, 1)[156:190]
            self._walk(f, struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0], "")
        return self.files, self._read_raw

    @staticmethod
    def _sectors(f, lba, count):
        out = bytearray()
        for i in range(count):
            f.seek((lba + i) * SECTOR + DATA_OFFSET)
            out += f.read(2048)
        return bytes(out)

    def _walk(self, f, lba, size, path):
        data = self._sectors(f, lba, (size + 2047) // 2048)
        pos = 0
        while pos < len(data):
            rec_len = data[pos]
            if rec_len == 0:      # directory records never cross a sector: skip to the next one
                pos = (pos // 2048 + 1) * 2048
                continue
            ext_lba, ext_size = struct.unpack_from("<I", data, pos + 2)[0], struct.unpack_from("<I", data, pos + 10)[0]
            flags = data[pos + 25]
            name = data[pos + 33:pos + 33 + data[pos + 32]].decode("ascii", "replace")
            pos += rec_len
            if name in ("\x00", "\x01"):
                continue
            full = path + "/" + name.split(";")[0]
            if flags & 2:
                self._walk(f, ext_lba, ext_size, full)
            else:
                self.files[full.upper()] = (ext_lba, ext_size)

    def read(self, path):
        if path.upper() not in self.files:
            raise KeyError("%s is not on the Tomba! disc image" % path)
        READS.add(path.upper())
        return self._reader(path)

    def _read_raw(self, path):
        lba, size = self.files[path.upper()]
        with open(self.image, "rb") as f:
            return self._sectors(f, lba, (size + 2047) // 2048)[:size]

    def gam(self, path):
        return gam_unpack(self.read(path))


def gam_unpack(data):
    """GAM: "GAM" + pad, u32 LE unpacked size, then groups of a u16 LE flag word (bit 0 first) and 16 items:
    bit clear = one literal byte; bit set = (back offset u8, length u8) copied from the output (may overlap)."""
    if data[:3] != b"GAM":
        raise ValueError("not a GAM file")
    size = struct.unpack_from("<I", data, 4)[0]
    src, pos, out = memoryview(data)[8:], 0, bytearray()
    n = len(src)
    while len(out) < size and pos + 1 < n:
        flags = src[pos] | (src[pos + 1] << 8)
        pos += 2
        for bit in range(16):
            if len(out) >= size or pos >= n:
                break
            if flags & (1 << bit):
                if pos + 1 >= n:
                    break
                back, length = src[pos], src[pos + 1]
                pos += 2
                if back > len(out) or (back == 0 and length):
                    raise ValueError("GAM back reference before the start")
                start = len(out) - back
                for i in range(min(length, size - len(out))):
                    out.append(out[start + i])
            else:
                out.append(src[pos])
                pos += 1
    out.extend(b"\0" * (size - len(out)))      # (a short stream is zero-padded to the stated size)
    return bytes(out[:size])


def ps1_colours(clut, row):
    """The 16 PS1 15-bit colours of palette row `row` in an unpacked CLUT GAM (32 bytes a row)."""
    return list(struct.unpack_from("<16H", clut, 32 * row))


# Tomba's sprite pages are 4bpp, 512 px wide (256 bytes a row, LOW nibble = left pixel). His own palette is row 0 of
# the CLUT01 GAM (the same rows in every area's CLUT file). Found 2026-12-07 (tomba-mod.md "Disc formats").
PAGE_STRIDE = 256
TOMBA_PALETTE_ROW = 0
# The first test frame: a leap/dive frame on the bottom row of AREA00/B400 (x 1-46, y 203-244 of the 512x256 page;
# the frame to its right starts at x 49, the row above ends at y 198, the "E" filler row starts at y 249).
LEAP_FRAME = ("/AREA00/B400.GAM", "/AREA00/CLUT01.GAM", (1, 203, 47, 245))


def page_pixel(page, x, y):
    return (page[y * PAGE_STRIDE + x // 2] >> (4 * (x & 1))) & 15


def crop(page, box):
    """(w, h, 4-bit indices row by row) of box (x0, y0, x1, y1) of a sprite page, trimmed to its opaque pixels."""
    x0, y0, x1, y1 = box
    pts = [(x, y) for y in range(y0, y1) for x in range(x0, x1) if page_pixel(page, x, y)]
    if not pts:
        raise ValueError("empty frame box %r" % (box,))
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts) + 1
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts) + 1
    return x1 - x0, y1 - y0, [page_pixel(page, x, y) for y in range(y0, y1) for x in range(x0, x1)]


def leap_frame(disc):
    """(w, h, pixels, 16 PS1 colours) of LEAP_FRAME."""
    page_path, clut_path, box = LEAP_FRAME
    w, h, px = crop(disc.gam(page_path), box)
    return w, h, px, ps1_colours(disc.gam(clut_path), TOMBA_PALETTE_ROW)
