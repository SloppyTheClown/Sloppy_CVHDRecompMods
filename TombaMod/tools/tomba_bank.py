"""Tomba's main sprite frames: the per-frame bank /AREA01/A007.000 on the Tomba! disc (the same 188424-byte file is
AREA03/A004, AREA04/A006, AREA07/A007, ...; AREA00/A005.000 is a longer variant). Found 2026-12-07
(NOTES/tomba-mod.md "Frame bank").

Format: u32 count (358), count + 1 u32 LE offsets from +4 (entry k = data[off[k]:off[k+1]]). An entry is a 4-byte
header (byte 1 = width in 4-px units, byte 3 = height, byte 2 = 0; byte 0 bits 3-7 = the first five flag bits) then a
flag-driven RLE: for each token take the next flag bit (low bit first); 1 -> a (count, byte) pair = byte repeated
count times, 0 -> one literal byte; after the header's 5 bits, a new flag byte precedes every 8 tokens. Output =
width/2 * height bytes of 4bpp pixels, LOW nibble = left pixel, palette CLUT01 row 0 (tomba_disc.TOMBA_PALETTE_ROW).
The frames face right. No per-frame offsets are in the entry (the game's animation table, not found, holds them).

Two things the raw entries need before use (user test of mod v3, 2026-12-07):
  * an entry is a rectangle cut from the game's sheet, so its edges can hold scraps of the neighbouring frames:
    clean() drops small pieces that touch the entry's border and are not joined to the body;
  * hair and pants use the same palette slots 9-13. The game draws the pants with another CLUT row (row 16 = his
    green default, 32 / 48 / 64 / 80 / 96 / 112 the other pants, 128 = a greyscale Tomba; probe of CLUT01,
    2026-12-07). split_pants() marks the pants pixels by adding PANTS_FLAG to their index: the hair is the 9-13
    region next to his eye (top-most 9-13 pixel when no eye shows) plus pieces within HAIR_REACH of it; the
    largest remaining piece is pants, and smaller ones go to whichever of the two is nearer. Upside-down frames
    (flips, 72-78, 169-177) split wrong; none is used.

  python -I tomba_bank.py [<Tomba! folder>]   -> TombaMod/work/sheets/bank_A007.png, every entry numbered
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tomba_disc   # noqa: E402

BANK = "/AREA01/A007.000"
HEADER = 4
FIRST_FLAG_BITS = 5     # header byte 0 >> 3 holds the first five flag bits

HAIR_OR_PANTS = range(9, 14)        # palette slots 9-13: hair (CLUT row 0) and pants (CLUT row 16..)
EYE = (15, 14)                      # slot 15 = eye white (0x7fff), 14 = light grey (0x6739): next to the hair
PANTS_FLAG = 16                     # a pants pixel's value = its slot + PANTS_FLAG (fits one byte, never 0)
PANTS_CORE_SHARE = 0.25               # pants picked first must be >= this share of the seed hair (frames 88-94: ~0.5)
HAIR_REACH = 3                      # px: hair pieces split by a skin line still count as hair (back spikes)
# Scraps: a piece not joined to the body (8-connected), touching the entry's border, smaller than SCRAP_SHARE of
# the body; or any loose piece under SPECK_SIZE pixels.
SCRAP_SHARE = 0.25
WRAP_COLUMNS = 4           # a wrapped piece is narrower than this (unwrapped; the widest seen is 3)
SPECK_SIZE = 6


def entries(data):
    """[entry bytes] of a frame bank."""
    n = struct.unpack_from("<I", data, 0)[0]
    offs = struct.unpack_from("<%dI" % (n + 1), data, 4)
    return [data[offs[k]:offs[k + 1]] for k in range(n)]


BANK_TAIL_PADDING = 2048    # the last offset may stop short of the file's end (A007.000: 1 byte; a sector at most)


def is_bank(data):
    """True if data looks like a frame bank: a count, rising offsets ending near the file's end, sane entry headers,
    and the first entry decoding to its width x height."""
    if len(data) < 16:
        return False
    n = struct.unpack_from("<I", data, 0)[0]
    if not 1 <= n <= 4096 or 4 + 4 * (n + 1) > len(data):
        return False
    offs = struct.unpack_from("<%dI" % (n + 1), data, 4)
    if (offs[0] < 4 + 4 * (n + 1) or not 0 <= len(data) - offs[-1] < BANK_TAIL_PADDING
            or any(b < a for a, b in zip(offs, offs[1:]))):
        return False
    if not all(data[o + 2] == 0 and data[o + 1] and data[o + 3] for o, end in zip(offs, offs[1:]) if end - o >= 4):
        return False
    try:
        entry_pixels(data[offs[0]:offs[1]])
    except (ValueError, IndexError):
        return False
    return True


def decode_entry(e):
    """The entry's packed 4bpp bytes (width/2 per row)."""
    out = bytearray()
    flags, left, p = e[0] >> 3, FIRST_FLAG_BITS, HEADER
    while p < len(e):
        if left == 0:
            flags, left = e[p], 8
            p += 1
            if p >= len(e):
                break
        if flags & 1:
            out += bytes([e[p + 1]]) * e[p]
            p += 2
        else:
            out.append(e[p])
            p += 1
        flags >>= 1
        left -= 1
    return out


def entry_pixels(e):
    """(width, height, [palette index per pixel, row-major])."""
    w, h = e[1] * 4, e[3]
    packed = decode_entry(e)
    need = w // 2 * h
    if len(packed) < need:
        raise ValueError("bank entry decodes to %d bytes, %dx%d needs %d" % (len(packed), w, h, need))
    px = []
    for b in packed[:need]:
        px += (b & 15, b >> 4)
    return w, h, px


def components(w, h, cells):
    """8-connected groups of the pixel indices in `cells` (a set) -> [set]."""
    left, groups = set(cells), []
    while left:
        seed = left.pop()
        group, todo = {seed}, [seed]
        while todo:
            i = todo.pop()
            x, y = i % w, i // w
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    j = (y + dy) * w + x + dx
                    if 0 <= x + dx < w and 0 <= y + dy < h and j in left:
                        left.discard(j)
                        group.add(j)
                        todo.append(j)
        groups.append(group)
    return groups


def unwrapped(w, h, px):
    """(w, px) with the columns a too narrow entry stores wrapped round to its left edge put back at its right one
    (manifest 60). Some pictures are 1-3 px wider than their entry: the idle's nod (273-275) and the laugh (190, 191)
    lost the side of a leg and an elbow, because clean() took those columns for a neighbour's scraps. 274 row 38 ends
    ..778887 and starts ba; 271, the same legs in a wider entry, has ..7788873a there in its row 30. A piece goes back
    only when, set there, it touches the body."""
    groups = sorted(components(w, h, {i for i, v in enumerate(px) if v}), key=len, reverse=True)
    if len(groups) < 2:
        return w, px
    body_right = {i // w for i in groups[0] if i % w == w - 1}
    back = [g for g in groups[1:]
            if len(g) < len(groups[0]) * SCRAP_SHARE and max(i % w for i in g) < WRAP_COLUMNS
            and any(i % w == 0 and {i // w - 1, i // w, i // w + 1} & body_right for i in g)]
    if not back:
        return w, px
    wide = w + WRAP_COLUMNS
    out = [0] * (wide * h)
    moved = set().union(*back)
    for i, v in enumerate(px):
        if v:
            out[i // w * wide + i % w + (w if i in moved else 0)] = v
    return wide, out


def clean(w, h, px):
    """px with the neighbouring frames' scraps cleared (see the module doc)."""
    groups = sorted(components(w, h, {i for i, v in enumerate(px) if v}), key=len, reverse=True)
    if not groups:
        return px
    out = list(px)
    body = len(groups[0])
    for g in groups[1:]:
        on_border = any(i % w in (0, w - 1) or i // w in (0, h - 1) for i in g)
        if len(g) < SPECK_SIZE or (on_border and len(g) < body * SCRAP_SHARE):
            for i in g:
                out[i] = 0
    return out


# Frames the split rules get wrong, by hand: a point (entry pixel x, y) inside each hair piece that starts the hair
# and inside the pants piece. List the pieces with `work\probe_pieces.py <frame>`. Jump frames (user 2026-12-08):
# 70 has two hair strands under his arm 1 px from the pants (they went green); 71 dives head-down, so the rule
# "pants reach below the eye" picked nothing and the larger hair mass became the pants.
SPLIT_HINTS = {
    70: {"hair": [(15, 1), (16, 18), (11, 17)], "pants": (21, 24)},
    71: {"hair": [(32, 7)], "pants": (8, 19)},
    # 177 (the swing's turn at a peak, front-facing): the eye rule seeded the pants as hair (work/probe_hand_grid.py
    # 177 drew the hair green); points from work/probe_entry_offset.py (origin col 23, row 40)
    177: {"hair": [(13, 10)], "pants": (38, 20)},
    # 43 (the dive kick's landing crouch, v36; user test v35 "the landing animation has pink pants"): the eye row (23)
    # is the hair's bottom row, so the pants just under it (rows 24-32) never reached below the eye and went to the hair
    43: {"hair": [(31, 5)], "pants": (23, 24)},
}


def split_pants(w, h, px, hints=None):
    """px with every pants pixel's value raised by PANTS_FLAG (see the module doc). Frames with no eye showing
    (back views) seed the hair from the top-most 9-13 pixel instead. hints (a SPLIT_HINTS entry) name the hair seed
    pieces and the pants piece outright; the remaining pieces then join the nearer side as usual."""
    eye = [i for i, v in enumerate(px) if v == EYE[0]] or [i for i, v in enumerate(px) if v == EYE[1]]
    groups = components(w, h, {i for i, v in enumerate(px) if v in HAIR_OR_PANTS})
    if not groups:
        return px
    if eye:
        ex, ey = sum(i % w for i in eye) / len(eye), sum(i // w for i in eye) / len(eye)
    else:
        top = min((i for g in groups for i in g), key=lambda i: i // w)
        ex, ey = top % w, top // w

    def gap(a, b):          # nearest distance (Chebyshev, px) between two pixel groups
        return min(max(abs(i % w - j % w), abs(i // w - j // w)) for i in a for j in b)

    seed = min(groups, key=lambda g: min((i % w - ex) ** 2 + (i // w - ey) ** 2 for i in g))
    rest = [g for g in groups if g is not seed]
    # Pants picked first: the largest piece not touching the seed hair (>= HAIR_REACH px away) that reaches below
    # the eye. Frames 87-94 (arms up, falling / grab pose) put the pants exactly 3 px under the hair, so growing the
    # hair first swallowed them (v4 test, 2026-12-07). "Reaches below the eye" keeps a hair tuft above the head
    # (frames 52, 97) out, PANTS_CORE_SHARE a stray hair bit under his upside-down head (291). No such piece
    # (legs-up frames, back views) -> the core is chosen after the hair grows, as before.
    eye_top = min(i // w for i in eye) if eye else ey
    candidates = [g for g in rest if gap(g, seed) >= HAIR_REACH and max(i // w for i in g) > eye_top
                  and len(g) >= len(seed) * PANTS_CORE_SHARE]
    core = max(candidates, key=len) if candidates else None
    if hints:
        def piece_at(x, y):
            found = [g for g in groups if y * w + x in g]
            if not found:
                raise ValueError("SPLIT_HINTS point (%d, %d) is not on a hair/pants pixel" % (x, y))
            return found[0]
        seed = set().union(*(piece_at(x, y) for x, y in hints["hair"]))
        core = piece_at(*hints["pants"])
        rest = [g for g in groups if not g <= seed]
    hair = set(seed)
    rest = [g for g in rest if g is not core]
    grew = True
    while grew:                     # hair pieces within HAIR_REACH of the hair found so far (and nearer it than the core)
        grew = False
        for g in list(rest):
            if gap(g, hair) <= HAIR_REACH and (core is None or gap(g, hair) <= gap(g, core)):
                hair |= g
                rest.remove(g)
                grew = True
    # what is left: the largest piece is the pants; a smaller piece joins whichever is nearer, the hair or that
    # piece (frame 82: hair tufts under his raised arm sit 4-5 px from the rest of the hair, far from the pants)
    if core is None:
        core = max(rest, key=len) if rest else set()
        rest = [g for g in rest if g is not core]
    pants = [core] + [g for g in rest if gap(g, core) <= gap(g, hair)] if core else []
    out = list(px)
    for g in pants:
        for i in g:
            out[i] += PANTS_FLAG
    return out


def trimmed(w, h, px):
    """(x0, y0, tw, th, pixels) of the opaque bounding box."""
    xs = [i % w for i, v in enumerate(px) if v]
    ys = [i // w for i, v in enumerate(px) if v]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    return x0, y0, x1 - x0, y1 - y0, [px[y * w + x] for y in range(y0, y1) for x in range(x0, x1)]


# Anchor: no offsets are stored with the frames, but each entry is a cell cut from the game's sheet with the floor
# at the entry's bottom row: mid-stride walk frames leave up to 10 px under the feet (frame 13), and that gap is the
# hop in his step. So y keeps the entry's own floor (v4 dropped each frame's lowest pixel onto the ground, which
# made him sink at the top of each step; user test 2026-12-07). x is the mean column of the opaque pixels in the top
# TORSO_SHARE of the frame (head and torso move least in a walk cycle; centring each frame by its own width made the
# legs' reach shift the body).
TORSO_SHARE = 0.6


# Rows cut out of an entry before cleaning, the rows above moved down to close the gap (the entry's height stays).
# 147 (charge, aiming up): rows 30-32 are empty but for a few hair dots, so his torso drew in two halves (user test
# v6, 2026-12-08; work/probe_gap.py 147).
ENTRY_ROW_CUTS = {147: (30, 33)}


def frame(bank, index):
    """(tw, th, pixels, x, y) of bank frame `index`, cleaned, pants marked (split_pants) and trimmed; (x, y) = the
    trimmed image's top left relative to the origin (HoD part coordinates): x from the torso, y from the entry's
    bottom row (the floor)."""
    w, h, px = entry_pixels(bank[index])
    if index in ENTRY_ROW_CUTS:
        a, b = ENTRY_ROW_CUTS[index]
        px = [0] * (w * (b - a)) + list(px[:a * w]) + list(px[b * w:])
    # (the origin is found without the columns unwrapped() puts back: the frames keep the one they were tuned with)
    kept = clean(w, h, px)
    _x, y0, _tw, th, _tpx = trimmed(w, h, kept)
    cols = [i % w for i, v in enumerate(kept) if v and i // w < y0 + th * TORSO_SHARE]
    ax = round(sum(cols) / len(cols))
    narrow = w
    w, px = unwrapped(w, h, px)
    px = split_pants(w, h, clean(w, h, px), SPLIT_HINTS.get(index) if w == narrow else None)
    x0, y0, tw, th, tpx = trimmed(w, h, px)
    return tw, th, tpx, x0 - ax, y0 - h


def mirrored(fr):
    """A frame (as frame() gives) flipped left to right about the origin: pixel column x (from the origin) lands on
    -1 - x, so the image's left edge goes from x to -x - tw. (A flip of the hanging swing poses: he faces the way he
    swings, user's swing video 2026-12-08.)"""
    tw, th, px, x, y = fr
    flipped = [px[r * tw + tw - 1 - c] for r in range(th) for c in range(tw)]
    return tw, th, flipped, -x - tw, y


ROTATE_SUPERSAMPLE = 4      # rotate at 4x (nearest) and sample each 4x4 block's centre: cleaner edges than 1x


def rotated(fr, degrees, about=None):
    """A frame (as frame() gives) turned `degrees` clockwise on screen (forward, for a right-facing frame) about the
    centre of its opaque pixels, or about the point `about` (x, y from the origin, e.g. a hand); that point keeps its
    place relative to the origin. Palette values are kept."""
    if not degrees:
        return fr
    from PIL import Image
    tw, th, px, x, y = fr
    s = ROTATE_SUPERSAMPLE
    img = Image.new("L", (tw, th))
    img.putdata(px)
    if about is not None:
        cx, cy = about[0] - x + 0.5, about[1] - y + 0.5     # (the pixel's centre, in the frame image)
    else:
        opaque = [i for i, v in enumerate(px) if v]
        cx, cy = sum(i % tw for i in opaque) / len(opaque) + 0.5, sum(i // tw for i in opaque) / len(opaque) + 0.5
    big = img.resize((tw * s, th * s), Image.NEAREST)
    # room to turn in, centred on the pivot: a pivot at the frame's edge (a hand) needs the diagonal. A multiple of s,
    # so the sample grid sits on the pivot as before (frames turned about their centre come out unchanged).
    pad = (max(tw, th) if about is None else int((tw * tw + th * th) ** 0.5) + 2) * s
    canvas = Image.new("L", (pad * 2, pad * 2))
    canvas.paste(big, (round(pad - cx * s), round(pad - cy * s)))
    turned = canvas.rotate(-degrees, resample=Image.NEAREST, center=(pad, pad))
    n = pad * 2 // s
    small = [turned.getpixel((bx * s + s // 2, by * s + s // 2)) for by in range(n) for bx in range(n)]
    x0, y0, rw, rh, rpx = trimmed(n, n, small)
    # the opaque centre sat at (x + cx, y + cy) from the origin; in the turned image it is at (n/2, n/2)
    return rw, rh, rpx, round(x + cx - n / 2 + x0), round(y + cy - n / 2 + y0)


def load(tomba):
    """(bank entries, Tomba's 16 colours) from the Tomba! folder."""
    disc = tomba_disc.TombaDisc(tomba)
    clut = disc.gam("/AREA00/CLUT01.GAM")
    return entries(disc.read(BANK)), tomba_disc.ps1_colours(clut, tomba_disc.TOMBA_PALETTE_ROW)


def palettes(tomba, body_row, pants_row):
    """(body colours, pants colours): two CLUT01 rows."""
    clut = tomba_disc.TombaDisc(tomba).gam("/AREA00/CLUT01.GAM")
    return tomba_disc.ps1_colours(clut, body_row), tomba_disc.ps1_colours(clut, pants_row)


def rgba(c):
    return ((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31, 255)


def colour_of(v, body, pants):
    """RGBA of a pixel value (pants pixels carry PANTS_FLAG)."""
    return rgba(pants[v - PANTS_FLAG]) if v >= PANTS_FLAG else rgba(body[v])


def main(argv):
    from PIL import Image, ImageDraw
    tomba = argv[1] if len(argv) > 1 else r"F:\Program Files (x86)\Steam\steamapps\common\Tomba!"
    bank, colours = load(tomba)
    cols, cw, ch = 20, 56, 72
    sheet = Image.new("RGBA", (cols * cw, (len(bank) + cols - 1) // cols * ch), (40, 40, 60, 255))
    dr = ImageDraw.Draw(sheet)
    for k, e in enumerate(bank):
        w, h, px = entry_pixels(e)
        x0, y0 = k % cols * cw, k // cols * ch
        for i, v in enumerate(px):
            if v:
                sheet.putpixel((x0 + i % w, y0 + 10 + i // w), rgba(colours[v]))
        dr.text((x0 + 1, y0), str(k), fill=(255, 255, 0, 255))
    out = os.path.join(os.path.dirname(HERE), "work", "sheets", "bank_A007.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sheet.save(out)
    print("%d frames -> %s" % (len(bank), out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
