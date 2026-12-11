"""Classify every distinct .GAM on the Tomba! disc: picture page (with row stride and bit depth) or not a picture.
Probe tool for fixing the references dump's sprites/pages (2026-12-08). Writes one line per file to stdout.

  python -I survey_gams.py ["<Tomba! folder>"]

Columns: path, unpacked size, best row stride in bytes + its row-match share, share of bytes whose two nibbles are
equal (high in 4bpp art, where neighbouring pixels repeat), and a table guess (u32/u16 count + rising offsets).
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tomba_disc import TombaDisc   # noqa: E402

TOMBA = r"F:\Program Files (x86)\Steam\steamapps\common\Tomba!"


def row_match(data, stride, step=7):
    """Share of nonzero bytes equal to the byte one row (stride bytes) below: high for pictures at their real width."""
    n = m = 0
    for i in range(0, len(data) - stride, step):
        if data[i]:
            n += 1
            m += data[i] == data[i + stride]
    return m / max(n, 1)


def best_stride(data):
    # PS1 texture widths are multiples of 64 px; at 4bpp that is 32 bytes, so try 32-byte steps up to 2048 px (8bpp)
    scores = [(row_match(data, s), s) for s in range(32, 2049, 32) if s * 4 <= len(data)]
    return max(scores) if scores else (0.0, 0)


def nibble_pair_share(data):
    nonzero = [b for b in data[::3] if b]
    return sum(1 for b in nonzero if b & 15 == b >> 4) / max(len(nonzero), 1)


def table_guess(data):
    """'u32 N' / 'u16 N' if the file starts with a count and N+1 rising offsets that fit the file, else ''."""
    for width, fmt in ((4, "<I"), (2, "<H")):
        if len(data) < 16:
            return ""
        n = struct.unpack_from(fmt, data, 0)[0]
        if 1 <= n <= 4096 and (n + 2) * width <= len(data):
            offs = struct.unpack_from("<%d%s" % (n + 1, fmt[1]), data, width)
            if all(a <= b for a, b in zip(offs, offs[1:])) and offs[-1] <= len(data) and offs[0] >= (n + 1) * width:
                return "u%d %d" % (width * 8, n)
    return ""


def main(argv):
    disc = TombaDisc(argv[1] if len(argv) > 1 else TOMBA)
    seen = set()
    for path in sorted(disc.files):
        if not path.endswith(".GAM"):
            continue
        try:
            data = disc.gam(path)
        except Exception as e:      # noqa: BLE001
            print("%-24s unpack failed: %s" % (path, e))
            continue
        digest = hashlib.sha1(data).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        score, stride = best_stride(data)
        print("%-24s %7d  stride %4d match %.2f  nib= %.2f  %s"
              % (path, len(data), stride, score, nibble_pair_share(data), table_guess(data)))


if __name__ == "__main__":
    main(sys.argv)
