"""Rank every disc file by how much its 4bpp nibble histogram looks like Tomba's own sheet (AREA00/B400).
  python -I tools/rank_tomba_like.py "<Tomba! folder>"   -> top 25 (score, path, size)"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tomba_disc import TombaDisc
def hist(data):
    h = [0] * 16
    for b in data:
        h[b & 15] += 1; h[b >> 4] += 1
    h[0] = 0
    return h
def cos(a, b):
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) or 1)
disc = TombaDisc(sys.argv[1])
ref = hist(disc.gam("/AREA00/B400.GAM"))
rows = []
for p in sorted(disc.files):
    if p.startswith("/SOUND") or p.startswith("/MOVIE"):
        continue
    try:
        d = disc.read(p)
        if d[:3] == b"GAM": d = disc.gam(p)
    except Exception:
        continue
    if len(d) < 8192: continue
    # score in 32 KB chunks: the best chunk (a sheet can share a file with other data)
    best = max(cos(ref, hist(d[i:i + 32768])) for i in range(0, len(d) - 8191, 32768))
    rows.append((best, p, len(d)))
for r in sorted(rows, reverse=True)[:25]:
    print("%.3f %s %d" % r)
