"""Rank disc sheets by Tomba-like 64x64-pixel tiles, each sheet read at its own guessed row stride.
Score of a tile = cosine of its 4bpp index histogram with Tomba's B400 frames; prints files with the most tiles > 0.95.
  python -I tools/rank_tiles.py "<Tomba! folder>" """
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tomba_disc import TombaDisc
def cos(a, b):
    return sum(x * y for x, y in zip(a, b)) / ((math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))) or 1)
def stride_of(d):
    best = (0, 256)
    for s in (128, 192, 256, 320, 384, 448, 512, 640, 768, 896, 1024):
        n = m = 0
        for i in range(0, len(d) - s, 13):
            if d[i]:
                n += 1; m += d[i] == d[i + s]
        best = max(best, (m / max(n, 1), s))
    return best[1]
def tiles(d, s):
    h = len(d) // s
    for ty in range(0, h - 63, 64):
        for tx in range(0, s - 31, 32):          # 32 bytes = 64 px
            hist = [0] * 16
            for y in range(ty, ty + 64):
                for b in d[y * s + tx:y * s + tx + 32]:
                    hist[b & 15] += 1; hist[b >> 4] += 1
            if sum(hist[1:]) > 600:
                hist[0] = 0
                yield tx * 2, ty, hist
disc = TombaDisc(sys.argv[1])
ref = [0] * 16
for _, _, h in tiles(disc.gam("/AREA00/B400.GAM"), 384):
    pass
b400 = disc.gam("/AREA00/B400.GAM")
for b in b400[:256 * 250]:
    ref[b & 15] += 1; ref[b >> 4] += 1
ref[0] = 0
seen = set(); out = []
for p in sorted(disc.files):
    if p.startswith(("/SOUND", "/MOVIE")) or p.endswith((".BIN", ".36", ".CNF", ".TIM", ".WMD")): continue
    try:
        d = disc.read(p)
        if d[:3] == b"GAM": d = disc.gam(p)
    except Exception:
        continue
    if len(d) < 16384 or hash(d) in seen: continue
    seen.add(hash(d))
    s = stride_of(d)
    good = [(x, y) for x, y, h in tiles(d, s) if cos(ref, h) > 0.95]
    if good:
        out.append((len(good), p, s * 2, good[:6]))
for r in sorted(out, reverse=True)[:30]:
    print("%3d %-22s width %4d  e.g. %s" % r)
