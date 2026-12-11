"""Contact sheets of dumped pages for browsing: python -I contact_pages.py <prefix> <out folder> [scale] [per sheet]
Writes <out>/<prefix>_contact_N.png, each page labelled with its file name. Probe tool (2026-12-08)."""
import os
import sys
from PIL import Image, ImageDraw

PAGES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "references", "sprites", "pages")
prefix, out = sys.argv[1], sys.argv[2]
scale = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
per_sheet = int(sys.argv[4]) if len(sys.argv) > 4 else 12
names = sorted(n for n in os.listdir(PAGES) if n.startswith(prefix) and n.endswith(".png"))
os.makedirs(out, exist_ok=True)
for sheet_no in range(0, len(names), per_sheet):
    imgs = []
    for n in names[sheet_no:sheet_no + per_sheet]:
        im = Image.open(os.path.join(PAGES, n)).convert("RGBA")
        imgs.append((n, im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.NEAREST)))
    width = max(im.width for _, im in imgs)
    sheet = Image.new("RGBA", (width, sum(im.height + 12 for _, im in imgs)), (20, 20, 30, 255))
    draw, y = ImageDraw.Draw(sheet), 0
    for n, im in imgs:
        draw.text((2, y), n, fill=(255, 255, 0, 255))
        sheet.alpha_composite(im, (0, y + 12))
        y += im.height + 12
    sheet.save(os.path.join(out, "%s_contact_%d.png" % (prefix, sheet_no // per_sheet)))
print(len(names), "pages")
