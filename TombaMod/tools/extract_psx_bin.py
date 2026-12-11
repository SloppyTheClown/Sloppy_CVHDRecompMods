"""Extract files from a raw 2352-byte-sector PS1 image (Mode 2 Form 1, ISO9660).

usage: python -I extract_psx_bin.py <image.car|.bin> <out dir> [path prefix ...]
Prefixes (e.g. /SYSTEM /AREA00) limit what is written; none = everything except /MOVIE and /ZZZ.
Only reads the image; writes under <out dir>.
"""
import os
import struct
import sys

SECTOR = 2352
DATA_OFFSET = 24  # 12 sync + 4 header + 8 XA subheader before the 2048 user bytes (Mode 2 Form 1)


def read_sectors(f, lba, count):
    out = bytearray()
    for i in range(count):
        f.seek((lba + i) * SECTOR + DATA_OFFSET)
        out += f.read(2048)
    return bytes(out)


def walk(f, lba, size, path, found):
    data = read_sectors(f, lba, (size + 2047) // 2048)
    pos = 0
    while pos < len(data):
        rec_len = data[pos]
        if rec_len == 0:  # records never cross a sector: skip to the next one
            pos = (pos // 2048 + 1) * 2048
            continue
        ext_lba, = struct.unpack_from("<I", data, pos + 2)
        ext_size, = struct.unpack_from("<I", data, pos + 10)
        flags = data[pos + 25]
        name = data[pos + 33:pos + 33 + data[pos + 32]].decode("ascii", "replace")
        pos += rec_len
        if name in ("\x00", "\x01"):
            continue
        full = path + "/" + name.split(";")[0]
        if flags & 2:
            walk(f, ext_lba, ext_size, full, found)
        else:
            found.append((full, ext_lba, ext_size))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    image, out_dir, prefixes = sys.argv[1], sys.argv[2], sys.argv[3:]
    with open(image, "rb") as f:
        pvd = read_sectors(f, 16, 1)
        if pvd[1:6] != b"CD001":
            sys.exit("no ISO9660 volume descriptor at sector 16: not a raw Mode 2 PS1 image")
        root = pvd[156:190]
        found = []
        walk(f, struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0], "", found)
        written = 0
        for path, lba, size in found:
            if prefixes:
                if not any(path.upper().startswith(p.upper()) for p in prefixes):
                    continue
            elif path.startswith(("/MOVIE", "/ZZZ")):
                continue
            dst = os.path.join(out_dir, *path.strip("/").split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as o:
                o.write(read_sectors(f, lba, (size + 2047) // 2048)[:size])
            written += 1
        print("%d files written to %s" % (written, out_dir))


if __name__ == "__main__":
    main()
