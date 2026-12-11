"""Unpack Tomba! (PS1) .GAM files: "GAM" + pad byte + u32 LE unpacked size, then LZ data.

LZ format (from hansbonini/tombatools, pkg/decoders.go, MIT): groups of a u16 LE flag word,
bit 0 first; bit 0 = one literal byte, bit 1 = two bytes (back offset, length), copy from the
output (overlap allowed). Stops at the unpacked size.

usage: python -I gam_unpack.py <file.GAM | folder> <out folder>
Writes <name>.UNGAM for each GAM; reads nothing else.
"""
import os
import struct
import sys


def gam_unpack(data):
    if data[:3] != b"GAM":
        raise ValueError("not a GAM file (no 'GAM' magic)")
    size = struct.unpack_from("<I", data, 4)[0]
    src = memoryview(data)[8:]
    n = len(src)
    out = bytearray()
    pos = 0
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
                    raise ValueError("bad back reference at input 0x%X" % (pos + 6))
                start = len(out) - back
                for i in range(min(length, size - len(out))):
                    out.append(out[start + i])
            else:
                out.append(src[pos])
                pos += 1
    out.extend(b"\0" * (size - len(out)))
    return bytes(out[:size])


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, out_dir = sys.argv[1], sys.argv[2]
    files = [src] if os.path.isfile(src) else [
        os.path.join(root, f) for root, _, names in os.walk(src) for f in names if f.upper().endswith(".GAM")]
    done = failed = 0
    for path in files:
        rel = os.path.relpath(path, os.path.dirname(src) if os.path.isfile(src) else src)
        dst = os.path.join(out_dir, os.path.splitext(rel)[0] + ".UNGAM")
        try:
            with open(path, "rb") as f:
                data = gam_unpack(f.read())
        except ValueError as e:
            print("FAILED %s: %s" % (rel, e))
            failed += 1
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        done += 1
    print("%d unpacked, %d failed -> %s" % (done, failed, out_dir))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
