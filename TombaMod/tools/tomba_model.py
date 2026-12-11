"""Tomba! object models: read one from the disc and render it into small palette-indexed sprite frames.

Format (decoded 2026-12-09 from FUN_80026694, the object model renderer of Steam Tomba! SE, and its section helpers;
validated by rendering all 72 models in a RAM capture, work/iron_model/scan_models.py):
a model is 8 sections back to back, each a u32 count then `count` fixed-size records. Vertices are inline SVECTORs
(x, y, z, pad); textured faces keep each corner's UV in the pad. The top byte of the first colour word is the GPU
primitive code. Quad corners are in Z-strip order (0, 1, 2, 3).

    section  helper      size  kind  fields (record offsets)
    0        80024CFC    0x20  FT3   clut 0, tpage 2, colour 4, verts 8/10/18
    1        80024EEC    0x28  FT4   clut 0, tpage 2, colour 4, verts 8/10/18/20
    2        800251C0    0x28  GT3   clut 0, tpage 2, colours 4/8/C, verts 10/18/20
    3        800253C8    0x34  GT4   clut 0, tpage 2, colours 4/8/C/10, verts 14/1C/24/2C
    4        inline      0x28  F3    colour 0, verts 4/C/14
    5        8002601C    0x30  F4    colour 0, verts 4/C/14/1C
    6        inline      0x40  G3    colours 0/4/8, verts C/14/1C
    7        800263F0    0x54  G4    colours 0/4/8/C, verts 10/18/20/28

render_frame() draws faces with their colour words only (no texture): the boomerang's texture page is never
resident in VRAM outside its own throw (NOTES/tomba-boomerangs.md "Iron model"), and its colour words already
carry the model's baked light (greys 0x3C..0xAA).
"""
import math
import struct

import numpy as np

# (record size, colour offsets, vertex offsets, GPU code) per section, in file order
SECTIONS = [
    (0x20, (4,), (0x08, 0x10, 0x18), 0x24),
    (0x28, (4,), (0x08, 0x10, 0x18, 0x20), 0x2C),
    (0x28, (4, 8, 0xC), (0x10, 0x18, 0x20), 0x34),
    (0x34, (4, 8, 0xC, 0x10), (0x14, 0x1C, 0x24, 0x2C), 0x3C),
    (0x28, (0,), (0x04, 0x0C, 0x14), 0x20),
    (0x30, (0,), (0x04, 0x0C, 0x14, 0x1C), 0x28),
    (0x40, (0, 4, 8), (0x0C, 0x14, 0x1C), 0x30),
    (0x54, (0, 4, 8, 0xC), (0x10, 0x18, 0x20, 0x28), 0x38),
]
MAX_FACES_PER_SECTION = 400   # sanity bound only (not a game limit): a wrong offset fails fast


def parse_model(data, off):
    """-> list of faces {"verts": [(x, y, z)], "colours": [u32]}; raises ValueError if `off` holds no model."""
    faces = []
    for sec, (size, col_offs, v_offs, code) in enumerate(SECTIONS):
        count = struct.unpack_from("<I", data, off)[0]
        off += 4
        if count > MAX_FACES_PER_SECTION or off + count * size > len(data):
            raise ValueError("no model here: section %d count %d" % (sec, count))
        for i in range(count):
            rec = off + i * size
            colours = [struct.unpack_from("<I", data, rec + c)[0] for c in col_offs]
            if (colours[0] >> 24) & 0xFC != code:
                raise ValueError("no model here: section %d face %d prim code %02X" % (sec, i, colours[0] >> 24))
            faces.append({"verts": [struct.unpack_from("<hhh", data, rec + v) for v in v_offs], "colours": colours})
        off += count * size
    return faces


def face_level(face):
    """The face's brightness byte (the mean red channel of its colour words; the boomerangs are all grey)."""
    return round(sum(c & 0xFF for c in face["colours"]) / len(face["colours"]))


def view_matrix(spin_deg, tilt_deg):
    """Spin about the model's own y axis (its thickness), then tilt it towards the viewer about screen x.
    tilt 90 shows the model's top face-on; image x right, y down (PS1 screen axes)."""
    a, b = math.radians(spin_deg), math.radians(tilt_deg)
    spin = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    tilt = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    return tilt @ spin


def model_radius(faces):
    """Largest distance of a vertex from the origin in the model's spin plane (x, z)."""
    return max(math.hypot(x, z) for f in faces for x, _y, z in f["verts"])


def render_levels(faces, matrix, size, scale, supersample=4):
    """Orthographic z-buffered render; -> size x size array of face levels (0 = empty). Each output pixel takes the
    level most of its subpixels show, and stays empty when under half of them are covered (no blended colours:
    the result goes into a 16-colour palette)."""
    n = size * supersample
    levels = np.zeros((n, n), dtype=np.int32)
    zbuf = np.full((n, n), np.inf)
    for f in faces:
        pts = [matrix @ np.array(v, dtype=float) for v in f["verts"]]
        sx = [n / 2 + p[0] * scale * supersample for p in pts]
        sy = [n / 2 + p[1] * scale * supersample for p in pts]
        sz = [p[2] for p in pts]
        level = face_level(f)
        for tri in ([(0, 1, 2), (1, 3, 2)] if len(pts) == 4 else [(0, 1, 2)]):
            x = [sx[i] for i in tri]
            y = [sy[i] for i in tri]
            z = [sz[i] for i in tri]
            den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(den) < 1e-9:
                continue
            x0, x1 = max(int(min(x)), 0), min(int(max(x)) + 1, n)
            y0, y1 = max(int(min(y)), 0), min(int(max(y)) + 1, n)
            if x0 >= x1 or y0 >= y1:
                continue
            gy, gx = np.mgrid[y0:y1, x0:x1] + 0.5
            w0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den
            w1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den
            w2 = 1 - w0 - w1
            depth = w0 * z[0] + w1 * z[1] + w2 * z[2]
            hit = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6) & (depth < zbuf[y0:y1, x0:x1])
            zbuf[y0:y1, x0:x1][hit] = depth[hit]
            levels[y0:y1, x0:x1][hit] = level
    out = np.zeros((size, size), dtype=np.int32)
    for py in range(size):
        for px in range(size):
            block = levels[py * supersample:(py + 1) * supersample, px * supersample:(px + 1) * supersample].ravel()
            covered = block[block > 0]
            if covered.size * 2 >= block.size:
                values, counts = np.unique(covered, return_counts=True)
                out[py, px] = values[counts.argmax()]
    return out


def outlined(levels, outline_value):
    """Mark empty pixels that touch a filled one (4-neighbours) with outline_value (a dark rim, as the game's
    sprites have, so the grey model reads on any background)."""
    filled = levels > 0
    rim = np.zeros_like(filled)
    rim[1:, :] |= filled[:-1, :]
    rim[:-1, :] |= filled[1:, :]
    rim[:, 1:] |= filled[:, :-1]
    rim[:, :-1] |= filled[:, 1:]
    out = levels.copy()
    out[rim & ~filled] = outline_value
    return out
