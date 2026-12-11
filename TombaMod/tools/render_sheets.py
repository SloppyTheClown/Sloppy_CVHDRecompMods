"""Render every AREA*/[ABD]*.GAM and SYSTEM/A*.GAM on the Tomba! disc as a 4bpp 512-wide page with Tomba's palette (CLUT01 row 0).

Used to find Tomba's frame sets (tomba-mod.md "Tomba's source data"). Writes PNGs to work/sheets/, 2x size.
  python -I tools/render_sheets.py "<Tomba! folder>" [out dir]
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
from tomba_disc import TombaDisc, ps1_colours, PAGE_STRIDE

def rgb(c):
    return ((c & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, ((c >> 10) & 31) * 255 // 31)

def main():
    disc = TombaDisc(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "work", "sheets")
    os.makedirs(out, exist_ok=True)
    pal = [rgb(c) for c in ps1_colours(disc.gam("/AREA00/CLUT01.GAM"), 0)]
    pal[0] = (40, 40, 60)
    seen = {}
    for path in sorted(disc.files):
        name = path.split("/")[-1]
        if not (name.endswith(".GAM") and ((path.startswith("/AREA") and name[0] in "ABD") or path.startswith("/SYSTEM/A"))):
            continue
        try:
            data = disc.gam(path)
        except Exception as e:
            print("skip", path, e); continue
        h = len(data) // PAGE_STRIDE
        key = hash(data)
        if key in seen:
            print("%s = %s" % (path, seen[key])); continue
        seen[key] = path
        img = Image.new("RGB", (512, h))
        px = img.load()
        for y in range(h):
            row = data[y * PAGE_STRIDE:(y + 1) * PAGE_STRIDE]
            for i, b in enumerate(row):
                px[2 * i, y] = pal[b & 15]; px[2 * i + 1, y] = pal[b >> 4]
        img.save(os.path.join(out, path.strip("/").replace("/", "_").replace(".GAM", ".png")))
        print(path, len(data))

main()
