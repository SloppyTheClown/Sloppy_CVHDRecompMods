"""Contact sheets of every SYSTEM/*.000 page (or AREA*/B*.GAM with arg AREAB) as 4bpp at its guessed width (Tomba palette), 12 per PNG, labelled.
  python -I tools/contact_system.py "<Tomba! folder>"  -> work/sheets/contact_NN.png"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
from tomba_disc import TombaDisc, ps1_colours
disc = TombaDisc(sys.argv[1])
pal = [((c & 31) * 8, ((c >> 5) & 31) * 8, ((c >> 10) & 31) * 8) for c in ps1_colours(disc.gam("/AREA00/CLUT01.GAM"), 0)]
pal[0] = (40, 40, 60)
def stride_of(d):
    best = (0, 256)
    for s in (128, 256, 384, 448, 512, 768):
        n = m = 0
        for i in range(0, len(d) - s, 13):
            if d[i]:
                n += 1; m += d[i] == d[i + s]
        best = max(best, (m / max(n, 1), s))
    return best[1]
prefix = sys.argv[2] if len(sys.argv) > 2 else "SYSTEM"
if prefix == "AREAB":
    paths, _seen = [], set()
    for p in sorted(disc.files):
        n = p.split("/")[-1]
        if p.startswith("/AREA") and n.startswith("B") and n.endswith(".GAM"):
            k = disc.files[p][1]
            if k in _seen: continue
            _seen.add(k); paths.append(p)
else:
    paths = [p for p in sorted(disc.files) if p.startswith("/SYSTEM/") and p.endswith(".000")]
outdir = os.path.join(os.path.dirname(__file__), "..", "work", "sheets")
TW = 512
for sheet in range(0, len(paths), 12):
    thumbs = []
    for p in paths[sheet:sheet + 12]:
        d = disc.read(p)
        if d[:3] == b"GAM": d = disc.gam(p)
        s = stride_of(d); w = s * 2; h = min(len(d) // s, 512)
        im = Image.new("RGB", (w, h)); px = im.load()
        for y in range(h):
            for i in range(s):
                b = d[y * s + i]; px[2 * i, y] = pal[b & 15]; px[2 * i + 1, y] = pal[b >> 4]
        im = im.resize((TW, max(1, h * TW // w)))
        ImageDraw.Draw(im).text((2, 2), "%s w%d" % (p.split("/")[-1], w), fill=(255, 255, 0))
        thumbs.append(im)
    cols = 3; rows = (len(thumbs) + 2) // 3
    rh = [max(t.height for t in thumbs[r * 3:r * 3 + 3]) for r in range(rows)]
    out = Image.new("RGB", (TW * cols, sum(rh)), (0, 0, 0))
    y = 0
    for r in range(rows):
        for c, t in enumerate(thumbs[r * 3:r * 3 + 3]):
            out.paste(t, (c * TW, y))
        y += rh[r]
    out.save(os.path.join(outdir, "contact_%s_%02d.png" % (prefix, sheet // 12)))
print(len(paths), "pages")
