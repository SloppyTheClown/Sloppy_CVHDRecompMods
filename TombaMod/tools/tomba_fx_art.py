"""Generated art for the v32 effects (user test v31 with three recordings, 2026-12-09):

* the boulder: a faceted, shaded rock like the Orange Evil Pig's in TombaOrangeBossAttack_2.mp4 (a brown low-poly
  rock about 70 PS1 px across, lit from the upper left, dark lower right; work/v32_ref/boss_10fps.png). v31 cut the
  boss page B302 rock, which the user called "disgusting". Rendered here with tomba_model's z-buffer renderer: a
  once-subdivided icosahedron with seeded radial bumps, flat shaded per face, ROCK_FRAMES turns of the screen plane
  (the light stays put, so the facets' shading moves as it rolls);
* its chips (the "smaller rock particles" at each bounce and the break: ~15 px hexagonal chips in the clip): plain
  icosahedra, bumped, in the same palette;
* the hit effect for every weapon (TombaChargeSFXnHitFX.mp4 ~1.4 s; v38 re-read at 60 fps, work/v38_ref): a white
  burst, a thin ring, a green four-point star, a dot and short radial dashes (tinted when drawn);
* the staff effect at the bag's mouth (boss clip 1.4-1.9 s): a glowing yellow-white ball and an orange arc swoosh;
* the break's white/grey dithered dust puffs.

Every part is (w, h, palette indexes, origin x, origin y, palette name), as make_tomba_mod.blackjack_art gives them.
The art is drawn here, not cut from the disc (except the yellow bag's shell, cut from the user's capture: v37).
"""
import math
import os
import random

import numpy as np
from PIL import Image

import tomba_model

ROCK_SIZE = 60            # art px across the boulder frames (the clip's ~70 PS1 px rock, a little smaller for HoD's rooms)
ROCK_FRAMES = 16          # turns of the screen plane, 22.5 deg apart (counter-clockwise on screen, frame k = k * 22.5)
ROCK_SEED = 0x70B4        # (any fixed seed: the same rock every build)
ROCK_BUMP = 0.16          # vertex radius varies by +-this share
CHIP_SIZES = (16, 13, 11) # art px across the three chips
ROCK_LIGHT = (-0.55, -0.65, -0.52)   # towards the light: upper left, in front (screen x right, y down, -z to viewer)
ROCK_AMBIENT = 0.22
# palette "boulder": 0 clear, 1 the outline, 2-15 dark to light brown (sampled by eye from boss_10fps.png: shadow
# ~60,35,20, body ~140,95,55, lit top ~205,160,105)
ROCK_DARK, ROCK_LIGHT_RGB = (54, 32, 18), (214, 170, 116)
ROCK_OUTLINE = (30, 18, 10)
ROCK_LEVELS = 14          # palette indexes 2-15

# palette "fx": 0 clear; 1-5 white to grey; 6-10 the staff's pale yellow to deep orange
FX_COLOURS = [(0, 0, 0), (255, 255, 255), (224, 224, 228), (186, 186, 194), (146, 146, 156), (108, 108, 118),
              (255, 255, 214), (255, 240, 130), (255, 204, 70), (242, 146, 34), (204, 92, 18)]
FX_RING_SIZE, FX_RING_WIDTH = 48, 2.2     # art px across the hit ring, its line width
# v38 (user test v37: "the shape in the center is definitely wrong"): re-read frame by frame at 60 fps
# (TombaChargeSFXnHitFX.mp4 1.43-1.62 s, crop 540,760 260x200: work/v38_ref/hitfx_zoom.png; 4.5 video px = 1 PS1 px,
# art px = PS1 px). The middle is not one star: first a white burst (FX_BURST), then a green four-point star whose
# points are on the diagonals (a concave square, FX_STAR), then a small blue/purple dot (FX_DOT).
FX_STAR_SIZE = 18         # the green star: points about 9 PS1 px from the middle, on the diagonals
FX_BURST_SIZE = 44        # the white burst: thin ring 31 px across, an X of spokes to 21 px, a 13 px disc
FX_BURST_RING_R, FX_BURST_SPOKE_R, FX_BURST_DISC_R = 15.5, 21.0, 6.3
FX_DOT_SIZE = 8           # the blue/purple dot after the star (and, smaller and red, the frame between)
FX_DASH_W, FX_DASH_H = 3, 12              # a radial dash, upright (turned to its way out when drawn)
FX_GLOW_SIZE = 30
FX_ARC_SIZE = 46
FX_PUFF_SIZE = 22
BAYER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)   # 4x4 ordered dither (the PS1 look)


def _icosphere(subdivide):
    t = (1 + 5 ** 0.5) / 2
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
             (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    verts = [np.array(v, dtype=float) / np.linalg.norm(v) for v in verts]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
             (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11),
             (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(subdivide):
        mid, out = {}, []

        def middle(a, b):
            key = (min(a, b), max(a, b))
            if key not in mid:
                m = verts[a] + verts[b]
                verts.append(m / np.linalg.norm(m))
                mid[key] = len(verts) - 1
            return mid[key]
        for a, b, c in faces:
            ab, bc, ca = middle(a, b), middle(b, c), middle(c, a)
            out += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = out
    return verts, faces


def _rock(seed, subdivide):
    """A bumpy rock: (vertices, faces), radius about 1, squashed a little so it is not a ball."""
    rng = random.Random(seed)
    verts, faces = _icosphere(subdivide)
    squash = np.array([1.0, 0.86, 0.94])
    verts = [v * (1 + rng.uniform(-ROCK_BUMP, ROCK_BUMP)) * squash for v in verts]
    return verts, faces


def _rock_frame(verts, faces, turn_deg, size):
    """Render the rock turned turn_deg counter-clockwise on screen: palette indexes (outline 1, faces 2-15)."""
    a = math.radians(turn_deg)
    # (screen y is down: a counter-clockwise turn on screen takes x right towards y up)
    rot = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
    light = np.array(ROCK_LIGHT) / np.linalg.norm(ROCK_LIGHT)
    turned = [rot @ v for v in verts]
    model = []
    for i, j, k in faces:
        p0, p1, p2 = turned[i], turned[j], turned[k]
        normal = np.cross(p1 - p0, p2 - p0)
        normal /= np.linalg.norm(normal)
        if normal @ (p0 + p1 + p2) < 0:          # (outward)
            normal = -normal
        lit = ROCK_AMBIENT + (1 - ROCK_AMBIENT) * max(0.0, float(normal @ light))
        level = 2 + min(ROCK_LEVELS - 1, int(lit * ROCK_LEVELS))
        model.append({"verts": [tuple(p) for p in (p0, p1, p2)], "colours": [level]})
    radius = max(float(np.linalg.norm(v[:2])) for v in turned)
    scale = (size / 2 - 1.5) / radius
    grid = tomba_model.outlined(tomba_model.render_levels(model, np.eye(3), size, scale), 1)
    return [int(v) for v in grid.ravel()]


def rock_parts():
    """{"boulder_<k>": part for k < ROCK_FRAMES, "boulder_chip<k>": part}, and palette "boulder"'s 16 colours."""
    verts, faces = _rock(ROCK_SEED, 1)
    parts = {}
    n = ROCK_SIZE
    for k in range(ROCK_FRAMES):
        parts["boulder_%d" % k] = (n, n, _rock_frame(verts, faces, k * 360.0 / ROCK_FRAMES, n), -(n // 2),
                                   -(n // 2), "boulder")
    for k, size in enumerate(CHIP_SIZES):
        cv, cf = _rock(ROCK_SEED + 1 + k, 0)
        parts["boulder_chip%d" % k] = (size, size, _rock_frame(cv, cf, 40.0 * k, size), -(size // 2), -(size // 2),
                                       "boulder")
    ramp = [tuple(round(d + (l - d) * i / (ROCK_LEVELS - 1)) for d, l in zip(ROCK_DARK, ROCK_LIGHT_RGB))
            for i in range(ROCK_LEVELS)]
    return parts, [(0, 0, 0), ROCK_OUTLINE] + ramp


def _grid(n, pick):
    """n x n palette indexes from pick(dx, dy) (pixel centre minus the middle) -> index or 0."""
    c = (n - 1) / 2
    return [pick(x - c, y - c, x, y) for y in range(n) for x in range(n)]


def fx_parts():
    """The hit, staff and dust parts (palette "fx"), and the palette's 16 colours."""
    parts = {}

    def ring(dx, dy, x, y):
        r = math.hypot(dx, dy)
        return 1 if abs(r - (FX_RING_SIZE / 2 - FX_RING_WIDTH)) <= FX_RING_WIDTH / 2 else 0
    parts["fx_ring"] = (FX_RING_SIZE, FX_RING_SIZE, _grid(FX_RING_SIZE, ring), -(FX_RING_SIZE // 2),
                        -(FX_RING_SIZE // 2), "fx")

    def star(dx, dy, x, y):                       # concave square, points on the diagonals: an astroid turned 45 deg
        u, v = (dx + dy) / math.sqrt(2), (dy - dx) / math.sqrt(2)
        r = FX_STAR_SIZE / 2 - 0.5
        return 1 if abs(u) ** (2 / 3) + abs(v) ** (2 / 3) <= r ** (2 / 3) * 1.08 else 0
    parts["fx_star"] = (FX_STAR_SIZE, FX_STAR_SIZE, _grid(FX_STAR_SIZE, star), -(FX_STAR_SIZE // 2),
                        -(FX_STAR_SIZE // 2), "fx")

    def burst(dx, dy, x, y):                      # the first frames: ring, diagonal X, a disc with four short points
        r = math.hypot(dx, dy)
        if abs(r - FX_BURST_RING_R) <= 0.6:
            return 2
        if r <= FX_BURST_SPOKE_R and min(abs(dx - dy), abs(dx + dy)) <= 1.1:
            return 1
        if r <= FX_BURST_DISC_R:
            return 1
        if r <= FX_BURST_DISC_R + 2.5 and min(abs(dx), abs(dy)) <= 0.6:   # (the disc's small up/down/left/right points)
            return 1
        return 0
    parts["fx_burst"] = (FX_BURST_SIZE, FX_BURST_SIZE, _grid(FX_BURST_SIZE, burst), -(FX_BURST_SIZE // 2),
                         -(FX_BURST_SIZE // 2), "fx")
    parts["fx_dot"] = (FX_DOT_SIZE, FX_DOT_SIZE,
                       _grid(FX_DOT_SIZE, lambda dx, dy, x, y: 1 if math.hypot(dx, dy) <= FX_DOT_SIZE / 2 - 0.2 else 0),
                       -(FX_DOT_SIZE // 2), -(FX_DOT_SIZE // 2), "fx")
    dash = [1 if 0 < x < FX_DASH_W - 1 or 1 < y < FX_DASH_H - 2 else 0
            for y in range(FX_DASH_H) for x in range(FX_DASH_W)]
    parts["fx_dash"] = (FX_DASH_W, FX_DASH_H, dash, -(FX_DASH_W // 2), -(FX_DASH_H // 2), "fx")

    def glow(dx, dy, x, y):                       # bright core to orange rim (drawn with additive blend)
        r = math.hypot(dx, dy) / (FX_GLOW_SIZE / 2)
        if r > 1:
            return 0
        shade = (1 - r) * 5 + (BAYER[(y % 4) * 4 + x % 4] + 0.5) / 16
        return (10, 9, 8, 7, 6, 1)[min(5, int(shade))]
    parts["fx_glow"] = (FX_GLOW_SIZE, FX_GLOW_SIZE, _grid(FX_GLOW_SIZE, glow), -(FX_GLOW_SIZE // 2),
                        -(FX_GLOW_SIZE // 2), "fx")

    def arc(dx, dy, x, y):                        # a crescent swoosh over the top, thick in the middle, thin ends
        r, a = math.hypot(dx, dy), math.atan2(dy, dx)
        if not -math.pi <= a <= 0:                # (the upper half: screen y is down)
            return 0
        u = -a / math.pi                          # 0 at the right end, 1 at the left
        width = 1 + 4.5 * math.sin(math.pi * u)
        outer = FX_ARC_SIZE / 2 - 1
        if not outer - width <= r <= outer:
            return 0
        return 8 if r > outer - width / 2 else 7
    parts["fx_arc"] = (FX_ARC_SIZE, FX_ARC_SIZE, _grid(FX_ARC_SIZE, arc), -(FX_ARC_SIZE // 2), -(FX_ARC_SIZE // 2),
                       "fx")

    rng = random.Random(ROCK_SEED + 9)
    lumps = [(rng.uniform(-5, 5), rng.uniform(-5, 5), rng.uniform(4, 7)) for _ in range(6)]

    def puff(dx, dy, x, y):                       # a cloud of white lumps, grey underneath, dithered
        best = max((1 - math.hypot(dx - lx, dy - ly) / lr for lx, ly, lr in lumps), default=0)
        if best <= 0:
            return 0
        shade = best * 3 - dy / FX_PUFF_SIZE * 1.5 + (BAYER[(y % 4) * 4 + x % 4] + 0.5) / 16
        return (4, 3, 2, 1)[max(0, min(3, int(shade)))]
    parts["fx_puff"] = (FX_PUFF_SIZE, FX_PUFF_SIZE, _grid(FX_PUFF_SIZE, puff), -(FX_PUFF_SIZE // 2),
                        -(FX_PUFF_SIZE // 2), "fx")
    for name, part in parts.items():
        if not any(part[2]):
            raise SystemExit("generated part %s is empty" % name)
    return parts, FX_COLOURS + [(0, 0, 0)] * (16 - len(FX_COLOURS))


# ---- v33 the Green Evil Pig Bag's meteor (user 2026-12-09: "a red glowing rock that raises into the air a bit and then
# turns into a giant flaming meteor and crashes down and explodes into a bunch of tiny rocks"). Look read from the
# boss clip (TombaGreenBossAttack_2.mp4 ~20.7-22.6 s, work/v33_ref/green/last_cast_10fps.png): a faceted dark red rock
# with glowing yellow-orange cracks inside a flame teardrop (yellow-green core, orange-red flames trailing up), and at
# the crash 6-8 red-hot chunks (dark red bodies, bright red rims). Colours picked by eye (unverified against the disc).
# palette "meteor": 0 clear; 1 the bright red rim; 2-8 the rock, dark maroon to red; 9-10 the cracks' glow, orange and
# yellow; 11-15 the flame, deep red to its pale yellow-green core
METEOR_ROCK_SIZE = 40     # art px across the rock frames (the flame teardrop round it is bigger)
METEOR_ROCK_FRAMES = 8    # turns, 45 deg apart (it tumbles as it falls)
METEOR_SEED = 0x6E7E      # (any fixed seed)
METEOR_FLAME_W, METEOR_FLAME_H = 60, 96   # art px: the teardrop, the rock's centre METEOR_FLAME_R above its bottom
METEOR_FLAME_R = 25       # art px: the teardrop's round end, a little wider than the rock
METEOR_FLAME_FRAMES = 3   # flicker frames
METEOR_CHUNK_SIZES = (18, 14, 10)
METEOR_BUMP = 0.22        # extra vertex jitter on the 12-vertex rock: lumpy, not a regular solid
METEOR_CRACK_SHARE = 0.45 # share of the face edges drawn as glowing cracks
METEOR_RIM = (232, 44, 28)
METEOR_ROCK_DARK, METEOR_ROCK_LIGHT = (52, 8, 6), (178, 46, 26)
METEOR_ROCK_LEVELS = 7    # palette indexes 2-8
METEOR_CRACKS = [(255, 140, 30), (255, 226, 96)]
METEOR_FLAMES = [(196, 28, 8), (240, 84, 16), (255, 150, 32), (255, 214, 72), (236, 255, 168)]


def _cracked(f, g):
    """Whether the edge between faces f and g glows: about METEOR_CRACK_SHARE of the edges, the same ones in every
    turn (every edge lit looked like a die)"""
    a, b = min(f, g), max(f, g)
    return (a * 7919 + b * 104729) % 100 < METEOR_CRACK_SHARE * 100


def _meteor_rock(verts, faces, turn_deg, size, cracks):
    """The rock with each face's shade squeezed into 2-8, and (cracks) the lines where two faces meet lit 9/10."""
    a = math.radians(turn_deg)
    rot = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
    light = np.array(ROCK_LIGHT) / np.linalg.norm(ROCK_LIGHT)
    turned = [rot @ v for v in verts]
    model, shade = [], []
    for face_id, (i, j, k) in enumerate(faces):
        p0, p1, p2 = turned[i], turned[j], turned[k]
        normal = np.cross(p1 - p0, p2 - p0)
        normal /= np.linalg.norm(normal)
        if normal @ (p0 + p1 + p2) < 0:
            normal = -normal
        lit = ROCK_AMBIENT + (1 - ROCK_AMBIENT) * max(0.0, float(normal @ light))
        shade.append(2 + min(METEOR_ROCK_LEVELS - 1, int(lit * METEOR_ROCK_LEVELS)))
        model.append({"verts": [tuple(p) for p in (p0, p1, p2)], "colours": [face_id + 1]})   # (face ids, not shades)
    radius = max(float(np.linalg.norm(v[:2])) for v in turned)
    scale = (size / 2 - 1.5) / radius
    ids = tomba_model.render_levels(model, np.eye(3), size, scale)
    out = np.zeros_like(ids)
    for y in range(size):
        for x in range(size):
            f = ids[y, x]
            if not f:
                continue
            edge = cracks and any(0 <= x + dx < size and 0 <= y + dy < size and ids[y + dy, x + dx] not in (0, f)
                                  and _cracked(f, ids[y + dy, x + dx]) for dx, dy in ((1, 0), (0, 1)))
            out[y, x] = (10 if BAYER[(y % 4) * 4 + x % 4] < 7 else 9) if edge else shade[f - 1]
    return [int(v) for v in tomba_model.outlined(out, 1).ravel()]


def meteor_parts():
    """{"meteor_<k>": rock turn k, "meteor_flame<k>": flicker k (origin at the rock's centre), "meteor_chunk<k>"},
    and palette "meteor"'s 16 colours."""
    parts = {}
    verts, faces = _rock(METEOR_SEED, 0)
    jitter = random.Random(METEOR_SEED + 7)
    verts = [v * (1 + jitter.uniform(-METEOR_BUMP, METEOR_BUMP)) for v in verts]
    n = METEOR_ROCK_SIZE
    for k in range(METEOR_ROCK_FRAMES):
        parts["meteor_%d" % k] = (n, n, _meteor_rock(verts, faces, k * 360.0 / METEOR_ROCK_FRAMES, n, True),
                                  -(n // 2), -(n // 2), "meteor")
    w, h, r = METEOR_FLAME_W, METEOR_FLAME_H, METEOR_FLAME_R
    cx, cy = (w - 1) / 2, h - 1 - r              # (the rock's centre in the teardrop)
    tail = cy - 1
    for k in range(METEOR_FLAME_FRAMES):
        phase = k * 2 * math.pi / METEOR_FLAME_FRAMES

        def flame(x, y):
            dx, dy = x - cx, y - cy
            if dy >= 0:                          # the round end, a little ragged
                edge = r * (1 + 0.07 * math.sin(5 * math.atan2(dy, dx) + phase) * min(1.0, 3 * dy / r))
                s = math.hypot(dx, dy) / edge
                if s > 1:
                    return 0
            else:                                # the tail, narrowing upwards and wavering
                t = -dy / tail
                if t >= 1:
                    return 0
                # (the wobble grows from nothing at the round end: no seam where the two halves meet)
                half = r * (1 - t) ** 0.75 * (1 + 0.16 * min(1.0, 3 * t) * math.sin(9 * t + 2 * phase))
                mid = 3.5 * t * math.sin(6 * t + phase)
                across = abs(dx - mid) / max(half, 0.5)
                if across > 1:
                    return 0
                s = min(0.999, max(across, 0.25 + 0.75 * t) * (0.7 + 0.3 * across))
            s += (BAYER[(y % 4) * 4 + x % 4] / 16 - 0.5) * 0.12
            return 15 if s < 0.35 else 14 if s < 0.55 else 13 if s < 0.72 else 12 if s < 0.87 else 11
        parts["meteor_flame%d" % k] = (w, h, [flame(x, y) for y in range(h) for x in range(w)], -(w // 2),
                                       -int(round(cy)), "meteor")
    for k, size in enumerate(METEOR_CHUNK_SIZES):
        cv, cf = _rock(METEOR_SEED + 1 + k, 0)
        parts["meteor_chunk%d" % k] = (size, size, _meteor_rock(cv, cf, 50.0 * k, size, False), -(size // 2),
                                       -(size // 2), "meteor")
    for name, part in parts.items():
        if not any(part[2]):
            raise SystemExit("generated part %s is empty" % name)
    ramp = [tuple(round(d + (l - d) * i / (METEOR_ROCK_LEVELS - 1)) for d, l in zip(METEOR_ROCK_DARK,
                                                                                     METEOR_ROCK_LIGHT))
            for i in range(METEOR_ROCK_LEVELS)]
    colours = [(0, 0, 0), METEOR_RIM] + ramp + METEOR_CRACKS + METEOR_FLAMES
    assert len(colours) == 16
    return parts, colours


# ---- The Yellow Evil Pig Bag's seashell (user 2026-12-10, TombaYellowBossAttack.mp4: "summons a seashell that
# fires straight forward and leaves a bubble trail behind it. It starts slow and gains speed as it moves. It explodes
# into a small blue puff on contact").
# v37 (user test v36: "Did you actually pull these graphics from Tomba? ... I can see the opening of the shell while
# it's spinning but this is just a drill ... The shell is also too big ... bubbles seem different"): the shell is a
# textured 3D model in Tomba! (no sprite on the AREA14 boss pages), so its 4 spin poses are cut from that capture at
# PS1 px by tools/extract_video_shell.py into references/sprites/video/yellow_shell_<k>.png (about 35x20 px; the
# v36 hand-drawn cone was 50x28). Pose 3 shows the opening. Faces right (tip at +x); the behaviour flips it.
# The bubbles (same capture, 60 fps frames work/v37_ref/yellow/f60, bubble_track.py in the v37 scratch): soft
# lavender dots about 18 video px = 4 PS1 px, peak (108, 108, 210) over the dark water, no rim or glint.
# palette "shell": 0 clear; 1-9 the shell, dark to light (luminance bins of the cut frames); 10-12 the bubbles,
# edge / body / core; 13-15 the puff, deep blue to its pale core
SHELL_FRAMES = 4            # spin poses, a quarter turn apart (the pose repeats every 8 video frames at 60 fps)
SHELL_LEVELS = 9            # palette indexes 1-9
SHELL_VIDEO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "sprites", "video")
BUBBLE_SIZES = (3, 4, 5)    # art px across (the clip's are about 4)
BUBBLE_COLOURS = [(58, 60, 168), (100, 104, 208), (150, 152, 234)]
PUFF_SIZES = (14, 22, 30)   # the puff's growth frames (small: the user's "small blue puff")
PUFF_COLOURS = [(36, 70, 230), (96, 156, 255), (214, 238, 255)]


# "video" = the cut poses (from SHELL_VIDEO_DIR; the handout builder ships them, user 2026-12-11), "drawn" = a spiral
# cone of the cut poses' size and colours (_drawn_shell_frames), kept as the fallback if the cuts ever have to come out.
SHELL_SOURCE = "video"
DRAWN_SHELL_SIZE = (35, 20)                 # (w, h) art px, the cut poses' size
# colours: the cut frames' 95th / 5th luminance percentile (a pink-violet, measured 2026-12-11)
DRAWN_SHELL_LIGHT = (218, 169, 213)
DRAWN_SHELL_DARK = (84, 56, 102)
DRAWN_SHELL_OPENING = (52, 30, 60)
DRAWN_SHELL_WHORL = 8.0                     # art px between the spiral's ridges
DRAWN_SHELL_KNOB = 0.18                     # knob height on each whorl, as a share of the half-height there


def _drawn_shell_frames():
    """SHELL_FRAMES spin poses of a drawn spiral shell, (rgb array, alpha mask), tip at +x; the last pose shows the
    opening at the wide end, as the capture's pose 3 does."""
    w, h = DRAWN_SHELL_SIZE
    light, dark = np.array(DRAWN_SHELL_LIGHT), np.array(DRAWN_SHELL_DARK)
    frames = []
    for k in range(SHELL_FRAMES):
        rgb = np.zeros((h, w, 3), dtype=int)
        alpha = np.zeros((h, w), dtype=bool)
        for y in range(h):
            for x in range(w):
                t = (x + 0.5) / w                                   # 0 at the wide end, 1 at the tip
                half = (h / 2) * (1 - t) ** 0.85
                if x < 3:                                           # round off the wide end
                    half *= math.sqrt(max(0.0, 1 - ((3 - x - 0.5) / 3.5) ** 2))
                phase = 2 * math.pi * (x / DRAWN_SHELL_WHORL + k / SHELL_FRAMES)
                dy = y + 0.5 - h / 2
                if dy < 0:                                          # knobby top edge: one knob per whorl
                    half *= 1 + DRAWN_SHELL_KNOB * max(0.0, math.cos(phase))
                if half < 0.6 or abs(dy) > half:
                    continue
                v = dy / half                                       # -1 top .. 1 bottom
                ridge = math.sin(phase + 1.6 * v)
                lit = 0.55 - 0.35 * v + 0.2 * ridge - 0.25 * t     # light from above, ridges, darker tip
                lit = min(1.0, max(0.0, lit))
                colour = dark + (light - dark) * lit
                if k == SHELL_FRAMES - 1 and x < 7 and ((x - 1.5) / 5.5) ** 2 + (dy / (0.75 * h / 2)) ** 2 < 1:
                    colour = np.array(DRAWN_SHELL_OPENING)
                rgb[y, x] = colour.round()
                alpha[y, x] = True
        frames.append((rgb, alpha))
    return frames


def _shell_frames():
    """The cut poses as (rgb array, alpha mask), padded to one size with the tip (right edge) and the vertical
    middle lined up, so the spin does not jitter."""
    if SHELL_SOURCE == "drawn":
        return _drawn_shell_frames()
    frames = []
    for k in range(SHELL_FRAMES):
        path = os.path.join(SHELL_VIDEO_DIR, "yellow_shell_%d.png" % k)
        if not os.path.isfile(path):
            raise SystemExit("missing %s: run python -I tools/extract_video_shell.py <TombaYellowBossAttack.mp4>"
                             % path)
        a = np.asarray(Image.open(path).convert("RGBA")).astype(int)
        rgb, alpha = a[..., :3], a[..., 3] > 127
        # drop edge pixels that are mostly the blue water behind (blue well above red)
        alpha &= ~((rgb[..., 2] - rgb[..., 0] > 40) & (rgb.max(axis=2) < 150))
        frames.append((rgb, alpha))
    w = max(f[0].shape[1] for f in frames)
    h = max(f[0].shape[0] for f in frames)
    out = []
    for rgb, alpha in frames:
        fh, fw = alpha.shape
        x0, y0 = w - fw, (h - fh) // 2
        big_rgb = np.zeros((h, w, 3), dtype=int)
        big_alpha = np.zeros((h, w), dtype=bool)
        big_rgb[y0:y0 + fh, x0:x0 + fw] = rgb
        big_alpha[y0:y0 + fh, x0:x0 + fw] = alpha
        out.append((big_rgb, big_alpha))
    return out


def shell_parts():
    """{"shell_<k>": spin frame k (origin at the shell's middle), "shell_bubble<k>", "shell_puff<k>"}, and palette
    "shell"'s 16 colours."""
    frames = _shell_frames()
    # one luminance ramp shared by all poses: equal-count bins, each bin's colour = its pixels' mean
    lum_all = np.concatenate([(rgb[a] * (0.3, 0.59, 0.11)).sum(axis=1) for rgb, a in frames])
    rgb_all = np.concatenate([rgb[a] for rgb, a in frames])
    edges = np.quantile(lum_all, np.linspace(0, 1, SHELL_LEVELS + 1)[1:-1])
    bins_all = np.searchsorted(edges, lum_all)
    ramp = [tuple(int(round(c)) for c in rgb_all[bins_all == i].mean(axis=0)) for i in range(SHELL_LEVELS)]
    parts = {}
    for k, (rgb, alpha) in enumerate(frames):
        h, w = alpha.shape
        lum = (rgb * (0.3, 0.59, 0.11)).sum(axis=2)
        idx = np.where(alpha, 1 + np.searchsorted(edges, lum), 0)
        parts["shell_%d" % k] = (w, h, [int(v) for v in idx.ravel()], -(w // 2), -(h // 2), "shell")
    for k, n in enumerate(BUBBLE_SIZES):
        def bubble(dx, dy, x, y, n=n):              # a soft dot: pale core, body, darker edge (no rim, no glint)
            r = math.hypot(dx, dy) / (n / 2)
            if r > 1.05:
                return 0
            return 12 if r < 0.35 and n >= 4 else 11 if r < 0.75 else 10
        parts["shell_bubble%d" % k] = (n, n, _grid(n, bubble), -(n // 2), -(n // 2), "shell")
    for k, n in enumerate(PUFF_SIZES):
        def puff(dx, dy, x, y, n=n):
            r = math.hypot(dx, dy) / (n / 2)
            s = r + (BAYER[(y % 4) * 4 + x % 4] / 16 - 0.5) * 0.3
            if s > 1:
                return 0
            return 15 if s < 0.3 else 14 if s < 0.62 else 13
        parts["shell_puff%d" % k] = (n, n, _grid(n, puff), -(n // 2), -(n // 2), "shell")
    for name, part in parts.items():
        if not any(part[2]):
            raise SystemExit("generated part %s is empty" % name)
    colours = [(0, 0, 0)] + ramp + BUBBLE_COLOURS + PUFF_COLOURS
    assert len(colours) == 16
    return parts, colours


# ---- v44 the Lv9 Blue Evil Pig Bag's spore wheel (user test v43, TombaBlueBossAttack_2.mp4 9-16 s): a ring of
# shaded balls, blue, yellow and white, with a green spiky ball on two opposite sides. The behaviour draws the ring
# itself (PIG.wheel_draw: a torus of these balls); here only the balls. Sizes from the clip at PS1 px: balls ~12
# across, the spiky balls ~31 (smaller here, to suit the smaller ring: tune by eye).
# palette "wheel": 0 clear; 1-4 blue, 5-8 yellow, 9-11 white (each dark to light); 12 the spiky ball's dark core,
# 13-15 its leaves, dark to light
WHEEL_BALL_SIZE = 13
WHEEL_SPIKE_SIZE = 28
WHEEL_SPIKES = 11            # leaves round the spiky ball
WHEEL_COLOURS = [(0, 0, 0),
                 (30, 60, 120), (52, 112, 176), (92, 160, 214), (170, 214, 240),   # blue
                 (196, 120, 16), (240, 176, 24), (255, 220, 60), (255, 246, 170),  # yellow
                 (150, 150, 140), (214, 214, 204), (250, 250, 244),                # white
                 (16, 64, 16), (40, 128, 24), (100, 184, 40), (176, 230, 96)]      # green
WHEEL_LIGHT = (-0.5, -0.6)   # towards the light on screen: upper left (as the rocks)


def _shaded_ball(n, ramp):
    """A ball n px across lit from WHEEL_LIGHT, shaded with the palette indexes in ramp (dark to light), dithered."""
    def pick(dx, dy, x, y):
        r = math.hypot(dx, dy) / (n / 2)
        if r > 1.0:
            return 0
        z = math.sqrt(max(0.0, 1 - r * r))
        lit = (dx * WHEEL_LIGHT[0] + dy * WHEEL_LIGHT[1]) / (n / 2)   # (> 0 on the side towards the light)
        shade = 0.35 + 0.45 * (lit + z * 0.6) + (BAYER[(y % 4) * 4 + x % 4] / 16 - 0.5) * 0.25
        if r > 0.86:
            shade -= 0.35                              # (a darker rim, so balls stay apart in the ring)
        return ramp[max(0, min(len(ramp) - 1, int(shade * len(ramp))))]
    return _grid(n, lambda dx, dy, x, y: pick(dx + 0.5, dy + 0.5, x, y))


def wheel_parts():
    """{"wheel_blue", "wheel_yellow", "wheel_white": the balls, "wheel_spike": the spiky ball}, origin in the middle,
    and palette "wheel"'s 16 colours."""
    n, m = WHEEL_BALL_SIZE, WHEEL_SPIKE_SIZE
    parts = {}
    for name, ramp in (("blue", (1, 2, 3, 4)), ("yellow", (5, 6, 7, 8)), ("white", (9, 10, 11))):
        parts["wheel_" + name] = (n, n, _shaded_ball(n, ramp), -(n // 2), -(n // 2), "wheel")

    def spike(dx, dy, x, y):                       # a dark green core in a ring of pointed leaves
        dx, dy = dx + 0.5, dy + 0.5
        r = math.hypot(dx, dy) / (m / 2)
        a = math.atan2(dy, dx)
        point = abs(((a * WHEEL_SPIKES / (2 * math.pi)) % 1) - 0.5) * 2   # 1 at a leaf's tip line, 0 between
        edge = 0.55 + 0.45 * point                     # (the leaves reach the rim at their tips)
        if r > edge:
            return 0
        if r < 0.42:
            return 12 if r < 0.3 else 13
        lit = (dx * WHEEL_LIGHT[0] + dy * WHEEL_LIGHT[1]) / (m / 2)
        shade = (r - 0.42) / 0.58 * 0.5 + 0.5 * lit + (BAYER[(y % 4) * 4 + x % 4] / 16 - 0.5) * 0.3
        return 15 if shade > 0.55 else 14 if shade > 0.15 else 13
    parts["wheel_spike"] = (m, m, _grid(m, spike), -(m // 2), -(m // 2), "wheel")
    for name, part in parts.items():
        if not any(part[2]):
            raise SystemExit("generated part %s is empty" % name)
    assert len(WHEEL_COLOURS) == 16
    return parts, WHEEL_COLOURS


if __name__ == "__main__":                        # preview sheet: python tomba_fx_art.py out.png
    import sys
    from PIL import Image
    rock, rock_rgb = rock_parts()
    fx, fx_rgb = fx_parts()
    meteor, meteor_rgb = meteor_parts()
    shell, shell_rgb = shell_parts()
    wheel, wheel_rgb = wheel_parts()
    allp = (list(rock.items()) + list(fx.items()) + list(meteor.items()) + list(shell.items())
            + list(wheel.items()))
    sheet = Image.new("RGB", (100 * 8, 100 * ((len(allp) + 7) // 8)), (40, 60, 90))
    for i, (name, (w, h, px, _ox, _oy, pal)) in enumerate(allp):
        rgb = {"boulder": rock_rgb, "meteor": meteor_rgb, "shell": shell_rgb, "wheel": wheel_rgb}.get(pal, fx_rgb)
        img = Image.new("RGBA", (w, h))
        img.putdata([rgb[v] + (255,) if v else (0, 0, 0, 0) for v in px])
        sheet.paste(img, (100 * (i % 8) + 2, 100 * (i // 8) + 2), img)
    sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(sys.argv[1])
