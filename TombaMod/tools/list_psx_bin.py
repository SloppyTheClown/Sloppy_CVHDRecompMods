"""List the ISO9660 files of a raw 2352-byte-sector PS1 image (Mode 2 Form 1 data at +24)."""
import struct, sys

SECTOR = 2352
DATA_OFFSET = 24  # 12 sync + 4 header + 8 subheader (Mode 2 XA)

def read_sector(f, lba):
    f.seek(lba * SECTOR + DATA_OFFSET)
    return f.read(2048)

def walk(f, lba, size, path):
    data = b"".join(read_sector(f, lba + i) for i in range((size + 2047) // 2048))
    pos = 0
    while pos < len(data):
        rec_len = data[pos]
        if rec_len == 0:
            pos = (pos // 2048 + 1) * 2048
            continue
        ext_lba = struct.unpack_from("<I", data, pos + 2)[0]
        ext_size = struct.unpack_from("<I", data, pos + 10)[0]
        flags = data[pos + 25]
        name_len = data[pos + 32]
        name = data[pos + 33:pos + 33 + name_len].decode("ascii", "replace")
        pos += rec_len
        if name in ("\x00", "\x01"):
            continue
        full = path + "/" + name
        if flags & 2:
            walk(f, ext_lba, ext_size, full)
        else:
            print(f"{ext_lba:8d} {ext_size:10d} {full}")

with open(sys.argv[1], "rb") as f:
    pvd = read_sector(f, 16)
    assert pvd[1:6] == b"CD001", "no ISO9660 PVD at sector 16"
    root = pvd[156:156 + 34]
    walk(f, struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0], "")
