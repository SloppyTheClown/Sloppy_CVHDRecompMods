"""Render any disc file (raw, or GAM-unpacked if it starts with "GAM") as a 4bpp page with Tomba's palette.
  python -I tools/render_raw.py "<Tomba! folder>" <disc path> [width px, default 512] [byte offset]
Writes work/sheets/raw_<name>.png. Used to hunt Tomba's frame sets (tomba-mod.md)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
from tomba_disc import TombaDisc, ps1_colours
disc = TombaDisc(sys.argv[1]); path = sys.argv[2]
width = int(sys.argv[3]) if len(sys.argv) > 3 else 512
off = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0
data = disc.read(path)
if data[:3] == b"GAM":
    data = disc.gam(path)
data = data[off:]
pal = [((c & 31) * 8, ((c >> 5) & 31) * 8, ((c >> 10) & 31) * 8) for c in ps1_colours(disc.gam("/AREA00/CLUT01.GAM"), 0)]
pal[0] = (40, 40, 60)
stride = width // 2; h = len(data) // stride
img = Image.new("RGB", (width, h)); px = img.load()
for y in range(h):
    for i in range(stride):
        b = data[y * stride + i]; px[2 * i, y] = pal[b & 15]; px[2 * i + 1, y] = pal[b >> 4]
out = os.path.join(os.path.dirname(__file__), "..", "work", "sheets", "raw_%s_%d_%x.png" % (path.strip("/").replace("/", "_"), width, off))
img.save(out); print(out, width, h)
