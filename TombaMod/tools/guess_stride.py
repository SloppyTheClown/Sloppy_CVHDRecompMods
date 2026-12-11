"""Guess a sheet's row stride: for each candidate stride, the share of nonzero bytes equal to the byte one row below.
  python -I tools/guess_stride.py "<Tomba! folder>" <disc path>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tomba_disc import TombaDisc
disc = TombaDisc(sys.argv[1]); p = sys.argv[2]
d = disc.read(p)
if d[:3] == b"GAM": d = disc.gam(p)
res = []
for s in range(32, 1025, 8):
    n = m = 0
    for i in range(0, len(d) - s, 7):
        if d[i]:
            n += 1; m += d[i] == d[i + s]
    res.append((m / max(n, 1), s))
for r, s in sorted(res, reverse=True)[:8]:
    print("stride %4d bytes  match %.3f" % (s, r))
