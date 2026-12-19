"""The Orange Evil Pig's boulder, its chips and the dust of their crashes, made from Tomba!'s own files (manifest 60).

Up to manifest 59 the boulder was a generated lump; the user: "It's the wrong shape, the wrong texture, missing the
explosion dust effects ... run a proper render of the 3D model yourself, directly from the files". So this reads the
disc's 3D models and renders them:

* /AREA14/D104.GAM holds both models: the boulder at 0x542C (20 faces, 82 x 82 x 78 units: one model, whose texture
  starts again on every face, which is the seam one sees in the game) and the chip at 0x50EC (20 triangles, 18 x 20 x
  18). A scan of every file (work/v60/scan_disc_models.py) finds them only here and, with other colours, in D702.
* Their texture is page 0 of /AREA14/B102.GAM (video memory 832, 0), their palettes are in /AREA14/CLUT02.GAM (video
  memory 128, 480). The dark side is in the models' corner colours, so it turns with the rock, as in
  TombaOrangeBossAttack_2.mp4.
* The dust is three pictures of /SYSTEM/A00003.GAM: a spiky flash, a ball of round puffs, flying specks.

It does not move or light anything: tomba_behaviour.lua (PIG.boulder_draw) turns the one picture of the boulder, which
is what the game does too (it spins flat to the screen).

Preview: python tomba_rock_model.py <Tomba! folder> out.png
"""
import struct

import numpy as np

BOULDER_FILE, BOULDER_AT, CHIP_AT = "/AREA14/D104.GAM", 0x542C, 0x50EC
TEXTURE_FILE, TEXTURE_X, TEXTURE_Y = "/AREA14/B102.GAM", 832, 0
CLUT_FILE, CLUT_X, CLUT_Y = "/AREA14/CLUT02.GAM", 128, 480
CLUT_WORDS, CLUT_ROWS, PAGE_ROWS = 256, 32, 256

ROCK_SIZE = 60             # art px across the boulder as the script counts it (its radius, hit box: unchanged since v32)
ROCK_ART = 112             # px of its picture: finer than ROCK_SIZE so the stones show (a texture page is 128)
ROCK_VIEW = (105, 20, 0)   # yaw, pitch, roll in degrees: mostly the lit side, a third fading to black at one rim, as
                           # in the clip (at 60 hardly any dark shows, at 180 hardly any light)
CHIP_ART = 34              # px of a chip's picture: 0.3 of the boulder, as measured in the clip (40 of 130 px)
CHIP_DRAW = 0.5            # ... and how much of that the script draws: 17 of ROCK_SIZE's px (0.28)
CHIP_VIEWS = ((0, 20, 0), (70, 35, 20), (315, 40, 50))
SUPERSAMPLE = 4
ROCK_COLOURS = 15          # + clear

# The models' face records, one entry per section: (record size, corner colour offsets, corner offsets, GPU code).
# From the game's drawing routine 80026694 (NOTES/tomba-models.md); the four untextured sections are empty here.
SECTIONS = ((0x20, (4,), (0x08, 0x10, 0x18), 0x24), (0x28, (4,), (0x08, 0x10, 0x18, 0x20), 0x2C),
            (0x28, (4, 8, 0xC), (0x10, 0x18, 0x20), 0x34), (0x34, (4, 8, 0xC, 0x10), (0x14, 0x1C, 0x24, 0x2C), 0x3C))

# The dust on /SYSTEM/A00003.GAM (256 x 256, 4 bits a pixel): name: (x, y, w, h)
DUST_FILE, DUST_STRIDE = "/SYSTEM/A00003.GAM", 128
DUST_BOXES = {"rock_flash": (0, 184, 24, 31), "rock_burst": (27, 185, 36, 31), "rock_specks": (64, 185, 41, 39)}
# Its palette is not known for sure, so its greys are the clip's: colour 9 the brightest, 15 nearly black (drawn
# additively, so black is clear)
DUST_GREYS = {9: 224, 10: 200, 11: 160, 12: 120, 13: 84, 14: 52, 15: 28}


def _faces(data, at):
    faces = []
    for size, colour_offsets, corner_offsets, code in SECTIONS:
        count = struct.unpack_from("<I", data, at)[0]
        at += 4
        if count > 100:
            raise SystemExit("no rock model in %s: %d faces" % (BOULDER_FILE, count))
        for i in range(count):
            rec = at + i * size
            colours = [struct.unpack_from("<I", data, rec + c)[0] for c in colour_offsets]
            if (colours[0] >> 24) & 0xFC != code:
                raise SystemExit("no rock model in %s: face code %08x" % (BOULDER_FILE, colours[0]))
            clut, tpage = struct.unpack_from("<HH", data, rec)
            corners = [struct.unpack_from("<hhhBB", data, rec + c) for c in corner_offsets]
            faces.append((clut, tpage, (colours * len(corners))[:len(corners)], corners))
        at += count * size
    return faces


def _video_memory(gam):
    words = np.zeros((512, 1024), "<u2")
    words[CLUT_Y:CLUT_Y + CLUT_ROWS, CLUT_X:CLUT_X + CLUT_WORDS] = \
        np.frombuffer(gam(CLUT_FILE), "<u2").reshape(CLUT_ROWS, CLUT_WORDS)
    page = np.frombuffer(gam(TEXTURE_FILE), "<u2").reshape(PAGE_ROWS, -1)
    words[TEXTURE_Y:TEXTURE_Y + PAGE_ROWS, TEXTURE_X:TEXTURE_X + page.shape[1]] = page
    return words


def _turned(yaw, pitch, roll):
    a, b, c = np.radians((yaw, pitch, roll))
    ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    rz = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    return ry @ rx @ rz


def render(faces, words, view, size):
    """(size x size x 3 colours 0-255, size x size cover): the model filling the picture, seen along +z (y is down).
    The PS1's rules: the corner colours times the texture, 0x80 = x1; texture word 0 is clear."""
    n = size * SUPERSAMPLE
    matrix = _turned(*view)
    points = np.array([c[:3] for f in faces for c in f[3]], float)
    centre = (points.min(0) + points.max(0)) / 2
    flat = (points - centre) @ matrix.T
    middle = (flat.min(0) + flat.max(0))[:2] / 2
    scale = (n - 2 * SUPERSAMPLE) / (flat.max(0) - flat.min(0))[:2].max()
    rgb, depth = np.zeros((n, n, 3)), np.full((n, n), np.inf)
    gy, gx = np.mgrid[0:n, 0:n] + 0.5
    for clut, tpage, colours, corners in faces:
        page_x, page_y = (tpage & 15) * 64, (tpage >> 4 & 1) * 256
        clut_x, clut_y = (clut & 63) * 16, clut >> 6 & 511
        for pick in ((0, 1, 2), (1, 3, 2)) if len(corners) == 4 else ((0, 1, 2),):   # (PS1 quads: a Z of corners)
            p = np.array([corners[i][:3] for i in pick], float)
            p = (p - centre) @ matrix.T
            x, y = (p[:, 0] - middle[0]) * scale + n / 2, (p[:, 1] - middle[1]) * scale + n / 2
            den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(den) < 1e-9:
                continue
            w0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den
            w1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den
            w = np.stack([w0, w1, 1 - w0 - w1], -1)
            z = w @ p[:, 2]
            here = (w > -1e-6).all(-1) & (z < depth)
            if not here.any():
                continue
            w = w[here]
            uv = (w @ np.array([corners[i][3:5] for i in pick], float)).astype(int)
            word = words[page_y + uv[:, 1], page_x + uv[:, 0] // 4].astype(int)
            texel = words[clut_y, clut_x + (word >> 4 * (uv[:, 0] & 3) & 15)].astype(int)
            tone = w @ np.array([[colours[i] >> s & 255 for s in (0, 8, 16)] for i in pick], float)
            colour = np.stack([texel >> s & 31 for s in (0, 5, 10)], -1) * 255 / 31 * tone / 128
            ys, xs = np.nonzero(here)
            solid = texel != 0
            rgb[ys[solid], xs[solid]] = np.minimum(colour[solid], 255)
            depth[ys[solid], xs[solid]] = z[here][solid]
    cover = np.isfinite(depth)
    blocks = (size, SUPERSAMPLE, size, SUPERSAMPLE)
    share = cover.reshape(blocks).mean((1, 3))
    total = (rgb * cover[..., None]).reshape(blocks + (3,)).mean((1, 3))
    return total / np.maximum(share, 1e-9)[..., None], share >= 0.5


def _palette(pixels):
    """ROCK_COLOURS colours for the pixels: k-means from an even spread of brightness (the same every build)."""
    order = pixels[np.argsort(pixels.sum(1), kind="stable")]
    middle = order[np.linspace(0, len(order) - 1, ROCK_COLOURS).astype(int)]
    for _ in range(20):
        near = ((pixels[:, None] - middle[None]) ** 2).sum(-1).argmin(1)
        middle = np.array([pixels[near == k].mean(0) if (near == k).any() else middle[k] for k in range(ROCK_COLOURS)])
    return middle


def rock_parts(gam):
    """({"boulder_0", "boulder_chip<k>": (w, h, palette indexes, x, y, palette name)}, the palette's 16 colours).
    gam: reads an unpacked disc file (tomba_disc.TombaDisc.gam)."""
    models, words = gam(BOULDER_FILE), _video_memory(gam)
    views = [("boulder_0", BOULDER_AT, ROCK_VIEW, ROCK_ART)]
    views += [("boulder_chip%d" % k, CHIP_AT, view, CHIP_ART) for k, view in enumerate(CHIP_VIEWS)]
    pictures = {name: render(_faces(models, at), words, view, size) for name, at, view, size in views}
    colours = _palette(np.concatenate([rgb[cover] for rgb, cover in pictures.values()]))
    parts = {}
    for name, (rgb, cover) in pictures.items():
        n = len(rgb)
        index = ((rgb[:, :, None] - colours[None, None]) ** 2).sum(-1).argmin(-1) + 1
        parts[name] = (n, n, [int(v) for v in np.where(cover, index, 0).ravel()], -(n // 2), -(n // 2), "boulder")
    return parts, [(0, 0, 0)] + [tuple(int(round(v)) for v in c) for c in colours]


def dust_parts(gam):
    """The same for the crash dust: {"rock_flash", "rock_burst", "rock_specks"}, palette "rock_dust"."""
    page = np.frombuffer(gam(DUST_FILE), "u1").reshape(-1, DUST_STRIDE)
    page = np.stack([page & 15, page >> 4], -1).reshape(len(page), -1)        # (the low half is the left pixel)
    parts = {}
    for name, (x, y, w, h) in DUST_BOXES.items():
        cut = page[y:y + h, x:x + w]
        if not np.isin(cut, [0] + list(DUST_GREYS)).all() or not cut.any():
            raise SystemExit("the crash dust %s is not on %s" % (name, DUST_FILE))
        parts[name] = (w, h, [int(v) for v in cut.ravel()], -(w // 2), -(h // 2), "rock_dust")
    return parts, [(DUST_GREYS.get(k, 0),) * 3 for k in range(16)]


if __name__ == "__main__":
    import sys
    from PIL import Image
    import tomba_disc
    disc = tomba_disc.TombaDisc(sys.argv[1])
    rock, rock_rgb = rock_parts(disc.gam)
    dust, dust_rgb = dust_parts(disc.gam)
    sheet = Image.new("RGB", (124 * 4, 240), (0, 0, 0))
    for i, (w, h, px, _x, _y, name) in enumerate(list(rock.values()) + list(dust.values())):
        rgb = rock_rgb if name == "boulder" else dust_rgb
        img = Image.new("RGB", (w, h))
        img.putdata([rgb[v] for v in px])
        sheet.paste(img, (4 + i % 4 * 124, 4 + i // 4 * 120))
    sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(sys.argv[2])
