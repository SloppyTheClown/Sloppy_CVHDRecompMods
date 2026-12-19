"""Offline check of a built tomba.hodmod: reads its body art back (p_body.opd, its pages and palette, all from the
mod's own files) and draws every step of the first animations (one row each) the way the opd describes them, with
each part's palette row. Writes TombaMod/work/<mod>_check.png and prints what each drawn frame holds. Also checks (the stage 1
test's bugs, 2026-12-07): Tomba's parts use two palette blocks of 8 rows (the select screen's colour choice k draws
row + k): his body rows, the same skin / hair for choices 0-6 and his super look for 7, and his pants rows, eight
different pants colours; no kept Simon part (whip, effects) shares a row with either block (v4); the portrait's ground is transparent and its menu "face" crop is mostly
Tomba (stage 1's centred 8x frame showed only a foot in the equipment menu); and the def and text bank, made by HoD Tools'
own recipes from this PC's game, give the name, profile and short name as this package's text ("Tomba", not Simon's);
and (v18) every cue tomba.lua plays is in the seat's voice banks (VX_CH / VXJ_CH) with a PCM wave.

  python -I -B check_tomba_mod.py [<file.hodmod>]

It checks the files only; it does not run the game.
"""
import io
import json
import os
import re
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)                              # TombaMod
sys.path.insert(0, os.path.join(os.path.dirname(PROJECT), "_references", "_clones", "HoD-Tools", "tools"))
sys.path.insert(0, HERE)
from hodlib import itemslots, recipes, txrc   # noqa: E402
from hodlib import sotn_sprites as ss   # noqa: E402
from PIL import Image                   # noqa: E402
import make_tomba_mod as M              # noqa: E402  (its defaults: this PC's exe and content folder)

DEFAULT_MOD = M.DEFAULT_OUT                                  # _Releases\Tomba_v<version>\tomba.hodmod
CHECK_DIR = os.path.join(PROJECT, "work")                   # (the check image: working material, not released)
CHOST = "files/packages/tomba/data/opd/player/chost/"
ANIMS_DRAWN = 8
CELL = 96          # px per drawn frame; the origin (feet) sits at (CELL/2, CELL-8)
COLOUR_CHOICES = 8 # select-screen colour choices 0-7: choice k draws a part's row + k (make_tomba_mod.py)
TEXT_FIELDS = {"name_text": "Tomba", "title_text": None, "bio_text": "Tomba"}   # None: any text but Simon's


# The portrait's menu "face" crop must show his head: at least HAIR_SHARE of it in his hair colours (Tomba palette
# indices 9-13, tomba-mod.md "Disc formats"). A plain opaque-share test passed stage 1's foot-only crop (43%).
HAIR_INDICES = range(9, 14)
HAIR_SHARE = 0.15
COLOUR_SLACK = 12  # per channel: the portrait's 0-255 colours vs the palette's 5-bit ones


def check_colour_choices(doc, col, tomba_pages):
    """Tomba's parts use the body row (choices 0-6 one colouring, 7 another), the pants row (8 different colourings),
    then one row per weapon palette (M.PART_PALETTES: 8 equal colourings each); the kept Simon parts' rows
    (row + choice) and all these blocks stay clear of each other."""
    parts = [p for f in range(len(doc.frames)) for p in doc.frame_parts(f)]
    tomba = {p[7] >> 8 for p in parts if p[2] in tomba_pages}
    kept = {p[7] >> 8 for p in parts if p[2] not in tomba_pages}
    if M.SIMON_BODY_PALETTE not in tomba or len(tomba) != 2 + len(M.PART_PALETTES):
        raise SystemExit("Tomba's parts use palette rows %s; expected the body row %d, a pants row and one each for %s"
                         % (sorted(tomba), M.SIMON_BODY_PALETTE, ", ".join(M.PART_PALETTES)))
    body_row, pants_row, *part_rows = sorted(tomba)
    row = lambda r: col[16 * r:16 * r + 16]
    span = lambda r: set(range(r, r + COLOUR_CHOICES))
    blocks = [body_row, pants_row] + part_rows
    for i, a in enumerate(blocks):
        for b in blocks[i + 1:]:
            if span(a) & span(b):
                raise SystemExit("Tomba's palette blocks %d+ and %d+ overlap" % (a, b))
    for r in kept:
        if any(span(r) & span(b) for b in blocks):
            raise SystemExit("kept Simon part row %d overlaps Tomba's rows %s" % (r, blocks))
    for r in part_rows:
        if any(row(r + k) != row(r) for k in range(1, COLOUR_CHOICES)):
            raise SystemExit("weapon part rows %d-%d differ between colour choices" % (r, r + COLOUR_CHOICES - 1))
    if any(row(body_row + k) != row(body_row) for k in range(1, COLOUR_CHOICES - 1)):
        raise SystemExit("Tomba's body rows %d-%d differ: choices 0-6 should all be his own skin and hair"
                         % (body_row, body_row + COLOUR_CHOICES - 2))
    if row(body_row + COLOUR_CHOICES - 1) == row(body_row):
        raise SystemExit("colour choice %d draws his normal skin, not the super look" % (COLOUR_CHOICES - 1))
    pants = [tuple(map(tuple, row(pants_row + k))) for k in range(COLOUR_CHOICES)]
    if len(set(pants)) != COLOUR_CHOICES:
        raise SystemExit("pants rows %d-%d: two colour choices have the same pants" % (pants_row,
                                                                                     pants_row + COLOUR_CHOICES - 1))
    return blocks


def check_portrait(z, hair):
    """The portrait's corners are transparent (an opaque ground shows as a box on the select screen)."""
    im = Image.open(io.BytesIO(z.read(M.PORTRAIT))).convert("RGBA")
    corners = [(0, 0), (im.width - 1, 0), (0, im.height - 1), (im.width - 1, im.height - 1)]
    if any(im.getpixel(c)[3] for c in corners):
        raise SystemExit("the portrait's ground is not transparent")
    from hodlib.nathan_menu_art import CROPS
    menu = json.loads(z.read("hodmod.json"))["packages"][0]["make"]["data/menu/"]
    fl, ft, fr, fb = menu["params"].get("crops", CROPS)["face"]     # (the SE art carries its own crops)
    face = im.crop((round(fl * im.width), round(ft * im.height), round(fr * im.width), round(fb * im.height)))
    pixels = list(face.get_flattened_data() if hasattr(face, "get_flattened_data") else face.getdata())
    if "crops" in menu["params"]:
        # the SE's painted art: its hair is shaded pinks, not the sprite's palette; pink = strong red, blue over green
        # (measured 2026-12-13: 42% of the face crop, 0% of a crop round the legs)
        near = lambda c: c[0] > 180 and c[2] > 90 and c[1] < c[0] - 70 and c[2] > c[1]
    else:
        near = lambda c: any(all(abs(c[i] - h[i]) <= COLOUR_SLACK for i in range(3)) for h in hair)
    share = sum(1 for c in pixels if c[3] and near(c)) / len(pixels)
    if share < HAIR_SHARE:
        raise SystemExit("the portrait's face crop is %.0f%% hair (< %.0f%%): the menus would not show his head"
                         % (share * 100, HAIR_SHARE * 100))
    return share


# The multiplayer party-member box draws frame record 31 (Simon's def u16 at 0x1C) at a fixed 2x: Simon's own record
# there is ~16x23 px, and Tomba's full-size idle (32x46) spilled out of the box (user test v54). Tomba's record must
# stay within Simon's size, with a pixel of slack.
MEMBER_BOX_MAX = (17, 24)
MEMBER_BOX_RECORD = 31      # (Simon's def u16 at 0x1C; make_tomba_mod.body_art reads it from the def and checks it)


def check_member_box(doc, tomba_pages):
    """The member-box record draws Tomba (a Tomba page) and fits the box."""
    parts = doc.frame_parts(MEMBER_BOX_RECORD)
    if not parts or not all(p[2] in tomba_pages for p in parts):
        raise SystemExit("the member-box record %d draws no Tomba part" % MEMBER_BOX_RECORD)
    x0, y0 = min(p[0] for p in parts), min(p[1] for p in parts)
    x1, y1 = max(p[0] + p[5] for p in parts), max(p[1] + p[6] for p in parts)
    if x1 - x0 > MEMBER_BOX_MAX[0] or y1 - y0 > MEMBER_BOX_MAX[1]:
        raise SystemExit("the member-box record is %dx%d, over the box's %dx%d" % ((x1 - x0, y1 - y0) + MEMBER_BOX_MAX))
    return x1 - x0, y1 - y0


def check_texts(z):
    """Run the package's def-clone and English text-bank recipes (HoD Tools' recipes.run, this PC's game) and read
    the def's text ids back from the bank."""
    import make_hodmods
    m = json.loads(z.read("hodmod.json"))
    pkg = m["packages"][0]
    built = pkg["built_package"]
    read, _stack = make_hodmods.glyph_reader(M.DEFAULT_EXE, content=M.DEFAULT_CONTENT)
    make = pkg["make"]
    bank_path = "data/text/textres%02d_en.txrc" % built
    made = {}
    for rel in (M.DEF, bank_path):
        r = make[rel]
        # item references ({"item": uuid, "as": "id"}: the def's collection list) with the numbers the mod was made
        # with, as the Mod Loader's own check does (hodlib/hodmod.py _probe_tested); each start puts in its own
        params = itemslots.probe(r["params"], m.get("id"), m.get("item_slots"), rel, True)
        made[rel] = recipes.run(r["kind"], recipes.parse(r["kind"], params), read, pkg=built)
    groups = txrc.read(made[bank_path])[1][0]
    simon = txrc.read(read("dlc:15/data/text/textres15_en.txrc"))[1][0]
    from charhost import template as T
    fields = T.load("simon")["def"]["fields"]
    out = []
    for name, want in TEXT_FIELDS.items():
        tid = struct.unpack_from(">I", made[M.DEF], int(fields[name]["offset"], 16))[0]
        bank, group, index = tid >> 24, tid >> 16 & 0xFF, tid & 0xFFFF
        if bank != built * 4:
            raise SystemExit("def %s 0x%08X: bank byte 0x%02X, not this package's 0x%02X" % (name, tid, bank, built * 4))
        try:
            text = groups[group][index]
        except IndexError:
            raise SystemExit("def %s 0x%08X: the package's bank has no string %d in group %d" % (
                name, tid, index, group)) from None
        if (want is not None and text != want) or text in (simon[group][:1] or [None]):
            raise SystemExit("def %s reads %r" % (name, text))
        out.append("%s=%r" % (name, text.split("\n")[0]))
    return out


def draw_record(sheet, doc, pages, col, top, frame, ox, oy):
    """Draw p_body.opd frame record `frame` with its origin at (ox, oy) on `sheet` (each part in its own row)."""
    for x, y, page, u, v, w, h, flags in doc.frame_parts(frame):
        pw, ph, px = pages[page]
        if u + w > pw or v + h > ph:
            raise SystemExit("frame %d: a part runs off page %d" % (frame, page))
        row = flags >> 8
        for yy in range(h):
            for xx in range(w):
                i = px[(v + yy) * pw + u + xx]
                if i and 0 <= ox + x + xx < sheet.width and 0 <= oy + y + yy < sheet.height:
                    b, g, r, _ = col[16 * row + i]
                    sheet.putpixel((ox + x + xx, oy + y + yy), (r * 255 // top, g * 255 // top, b * 255 // top, 255))


def lua_art(z):
    """The behaviour script's ART table, read back: {name: [record numbers]} and {record: (hand x, y)}."""
    import re
    lua = z.read("files/behaviour/tomba.lua").decode("utf-8")
    head = lua.split("\n}\n", 1)[0]
    if not head.startswith("local ART = {"):
        raise SystemExit("tomba.lua does not start with the ART table")
    hands = {int(r): (int(x), int(y)) for r, x, y in re.findall(r"\[(\d+)\] = \{(-?\d+), (-?\d+)\}", head)}
    named = {}
    for line in head.splitlines()[1:]:
        if line.strip().startswith(("hand =", "hang =")):
            continue
        prefix = ("grapple_" if line.strip().startswith("grapple =") else    # (their keys repeat the blackjack's)
                  "gj_" if line.strip().startswith("grapplejack =") else "")
        for key, val in re.findall(r"(\w+) = (\d+)", line):
            named.setdefault(prefix + key, []).append(int(val))
        for key, vals in re.findall(r"(\w+) = \{([\d, ]+)\}", line):
            named.setdefault(prefix + key, []).extend(int(v) for v in vals.split(","))
    return named, hands


SOUND_DIR = "files/packages/tomba/data/sound/"


MIN_CUE_PEAK = 20000   # every dumped Tomba cue peaks at 27800-30900 (work/v43/probe_bank.py); quieter is not heard


def check_sounds(z):
    """v18 sounds (tomba_sounds.into_voice_bank): every cue tomba.lua plays is in each of the seat's voice banks
    (VX_CH / VXJ_CH, which the game loads itself) and points at a PCM wave with samples; Simon's own cues are still
    there; tomba.lua loads no bank of its own (hod.sound_bank only opens the game's data/sound: v16/v17 log, never found).
    (It cannot check that hod.sound finds a cue in a voice bank: in-game test.)"""
    import re
    from hodlib import xact
    lua = z.read("files/behaviour/tomba.lua").decode("utf-8")
    if "hod.sound_bank(" in lua:
        raise SystemExit("tomba.lua still loads a bank of its own (never found in-game: v16/v17)")
    played = set(re.findall(r'play\(p, "(\w+)"\)', lua))
    played |= set(re.findall(r'"(TOMBA_\w+)"', lua)) & {c[0] for c in __import__("tomba_sounds").CUES}
    # (v32: cues passed to hod.sound or held in tables, not only play(p, "...") calls)
    if not played:
        raise SystemExit("tomba.lua plays no cue")
    counts = []
    for stem in ("VX_CH", "VXJ_CH"):
        sb = xact.read_soundbank(z.read(SOUND_DIR + stem + ".xsb"))
        wb = xact.read_wavebank(z.read(SOUND_DIR + stem + ".xwb"))
        cues = {c.name: c for c in sb.cues}
        if sum(1 for n in cues if n.startswith(("VX_CIM", "VXJ_CIM"))) != 14:
            raise SystemExit("%s: Simon's 14 voice cues are not all there" % stem)
        for name in sorted(played):
            c = cues.get(name)
            if c is None:
                raise SystemExit("%s has no cue %s that tomba.lua plays" % (stem, name))
            s = sb.sounds[c.sound]
            tracks = [s.track] if not s.complex else [e.play_wave()["track"] for cl in s.clips for e in cl.events
                                                       if e.type == xact.Event.PLAY_WAVE]
            for t in tracks:
                w = wb.entries[t]
                if w.fmt.tag != xact.TAG_PCM or len(w.data) < 1000:
                    raise SystemExit("%s cue %s: wave %d is %r, %d bytes" % (stem, name, t, w.fmt, len(w.data)))
                peak = max(abs(v) for v in struct.unpack(">%dh" % (len(w.data) // 2), w.data[:len(w.data) // 2 * 2]))
                if peak < MIN_CUE_PEAK:   # (v43: the v40-v42 wall cue peaked at 5635, ~15 dB under the rest: not heard)
                    raise SystemExit("%s cue %s: wave %d peaks at %d, under %d (too quiet to hear in game)"
                                     % (stem, name, t, peak, MIN_CUE_PEAK))
        for name, c in cues.items():   # (user test v22: Simon's hurt voice is muted: his *_DAM cues play silence)
            if name.endswith("_DAM"):
                s = sb.sounds[c.sound]
                w = wb.entries[s.track]
                if s.complex or w.fmt.tag != xact.TAG_PCM or any(w.data):
                    raise SystemExit("%s: Simon's hurt cue %s still plays a voice" % (stem, name))
        counts.append("%s %d cues %d waves" % (stem, len(sb.cues), len(wb.entries)))
    return "voice banks %s, Tomba cues %s" % (", ".join(counts), sorted(played))


def check_blackjack(z, doc, pages, col, top, rows):
    """Every record the ART table names exists; every pose has a hand; each part record draws one part in the
    blackjack's, the disc's or the grapple's row. Draws every pose with the disc and the ball at its hand (work/check)."""
    named, hands = lua_art(z)
    poses = sorted(hands)
    part_records = {k: v for k, v in named.items() if k in ("ball", "trail", "string_out", "string_back", "disc",
                                                             "grapple_gem", "grapple_string_out",
                                                             "grapple_string_back", "grapple_disc", "gj_head",
                                                             "gj_trail", "gj_string_out", "gj_string_back")}
    if len(part_records) != 13:
        raise SystemExit("tomba.lua's ART table lacks part records: has %s" % sorted(part_records))
    for rec in poses + [r for v in part_records.values() for r in v]:
        if not 0 <= rec < len(doc.frames):
            raise SystemExit("tomba.lua names frame record %d; p_body.opd has %d" % (rec, len(doc.frames)))
    for name, recs in part_records.items():
        for rec in recs:
            parts = doc.frame_parts(rec)
            want = (rows[3] if name == "disc" else rows[5] if name == "grapple_disc" else
                    rows[2 + M.PART_PALETTES.index("grapplejack")] if name.startswith("gj_") else   # (v38)
                    rows[4] if name.startswith("grapple_") else rows[2])
            if len(parts) != 1 or parts[0][7] >> 8 != want:
                raise SystemExit("record %d (%s) should draw one part in row %d" % (rec, name, want))
    cell = 72
    sheet = Image.new("RGBA", (cell * 9, cell * ((len(poses) + 8) // 9)), (60, 60, 80, 255))
    for i, rec in enumerate(poses):
        ox, oy = (i % 9) * cell + cell // 2, (i // 9) * cell + cell - 8
        draw_record(sheet, doc, pages, col, top, rec, ox, oy)
        hx, hy = hands[rec]
        draw_record(sheet, doc, pages, col, top, part_records["disc"][0], ox + hx, oy + hy)
        draw_record(sheet, doc, pages, col, top, part_records["ball"][0], ox + hx + 5, oy + hy)
    out = os.path.join(CHECK_DIR, "blackjack_poses_check.png")
    os.makedirs(CHECK_DIR, exist_ok=True)
    sheet.resize((sheet.width * 3, sheet.height * 3), Image.NEAREST).save(out)
    return "%d poses, part records %s; drawn %s" % (len(poses), part_records, out)


# v37 (user test v36: the dive kick's landing floated; "all our sprites that are meant to be ground animations are
# level with the ground at the lowest point of the animation"): the animations he plays standing on the floor, and the
# bank frames make_tomba_mod drops onto it. The floor is the row above the origin (y -1: make_tomba_mod.floor_drop).
GROUND_ANIMS = (0, 1, 2, 3, 6, 23, 10, 11, 16, 17, 7)   # wait, walk, crouch, stand up, landings, hurts, attacks, slide


def check_ground(doc, tomba_pages):
    """Every ground animation's lowest frame touches the floor row (its Tomba parts' bottom is the origin)."""
    out = []
    for a in GROUND_ANIMS:
        bottoms = []
        for frame, _delay, _tail in ss.anim_steps(doc.anims[a]):
            ys = [y + h for x, y, page, u, v, w, h, flags in doc.frame_parts(frame) if page in tomba_pages]
            bottoms.append(max(ys))
        if max(bottoms) != 0:
            raise SystemExit("ground check: anim %d's lowest frame is %d px %s the floor (bottoms %s)"
                             % (a, abs(max(bottoms)), "above" if max(bottoms) < 0 else "below", bottoms))
        out.append(a)
    return "ground anims %s touch the floor" % out


REST_FRAMES = {105: 0, 190: 0, 191: 0, 269: 0, 270: 0, 271: 0, 272: 0, 274: 0, 275: 0}
# (manifest 59, the idle and the laugh: {bank frame: px its lowest row is under the floor row}; 272 is the nod's dip)


def check_rest(z, doc, tomba_pages):
    """The script's idle and laugh poses (ART.rest) exist and stand on the floor."""
    import re
    lua = z.read("files/behaviour/tomba.lua").decode("utf-8")
    line = re.search(r"^  rest = \{(.*?)\},", lua, re.M)
    records = {int(k): int(r) for k, r in re.findall(r"\[(\d+)\] = (\d+)", line.group(1))} if line else {}
    if set(records) != set(REST_FRAMES):
        raise SystemExit("ART.rest has the bank frames %s, not %s" % (sorted(records), sorted(REST_FRAMES)))
    for frame, record in sorted(records.items()):
        bottom = max(y + h for x, y, page, u, v, w, h, flags in doc.frame_parts(record) if page in tomba_pages)
        if bottom != REST_FRAMES[frame]:
            raise SystemExit("rest check: bank frame %d's bottom is at %d, not %d" % (frame, bottom, REST_FRAMES[frame]))
    return "idle and laugh poses %s stand on the floor" % sorted(records)


def check_slide_kick(doc, behaviour):
    """Every slide record (anim 7's and the downhill one the behaviour draws) has the taller attack box."""
    x, y, w, h = M.SLIDE_SIMON_ATTACK
    want = (x, y - M.SLIDE_ATTACK_UP, w, h + M.SLIDE_ATTACK_UP)
    downhill = int(re.search(r"slide = \{downhill = (\d+)", behaviour).group(1))
    records = [f for f, _d, _t in ss.anim_steps(doc.anims[M.SLIDE_ANIM])] + [downhill]
    for record in records:
        boxes = M.parts_with_tail(doc.frames[record])[0]
        if len(boxes) != 2 or boxes[1] != want:
            raise SystemExit("slide record %d has boxes %s; its attack box should be %s" % (record, boxes, want))
    return "slide kick attack box %dx%d on records %s" % (w, want[3], records)


def check_dive_kick(doc):
    """Every dive kick record keeps its hurtbox (box 0) and has the enlarged attack box (box 1)."""
    found = []
    for a in M.DIVE_ANIMS:
        want = M.dive_attack_box(M.DIVE_SIMON_ATTACK[a])
        for frame, _delay, _tail in ss.anim_steps(doc.anims[a]):
            boxes, _parts = M.parts_with_tail(doc.frames[frame])
            if len(boxes) != 2 or boxes[1] != want:
                raise SystemExit("dive kick anim %d (record %d) has boxes %s; its attack box should be %s"
                                 % (a, frame, boxes, want))
            found.append("anim %d %dx%d" % (a, want[2], want[3]))
    return "dive kick attack boxes " + ", ".join(found)


def check_weapon_kinds(z):
    """Every weapon item whose fill blanks the swing sprites is kind "thrown", or boss Astarte crashes the game
    (make_tomba_mod.py WEAPON_KIND_AT; the 2026-12-18 online crash)."""
    items = [i for i in json.loads(z.read("hodmod.json"))["item_slots"] if i["kind"] == "weapon"]
    blank = [i for i in items if any(at == 0x54 and value == 0xFF for at, _length, value in i.get("fill") or [])]
    if len(blank) != len(M.TOMBA_ITEMS):
        raise SystemExit("%d weapon items have no swing sprite, expected %d" % (len(blank), len(M.TOMBA_ITEMS)))
    for item in blank:
        if [M.WEAPON_KIND_AT, "u16", M.KIND_THROWN] not in item["set"]:
            raise SystemExit("%s has no swing sprite and is not kind %d: Astarte would crash the game"
                             % (item["id"], M.KIND_THROWN))
    return "%d sprite-less weapons are kind %d (no Astarte crash)" % (len(blank), M.KIND_THROWN)


def check_no_simon_subweapons(z):
    """Manifest 68 (user 2026-12-18): Tomba may not use Simon's sub-weapons, so no overlay may give his seat's equip
    bit to a sub-weapon table (NOTES/tomba-forms.md). His own pig bags are the package's rows, not overlays."""
    overlays = json.loads(z.read("hodmod.json"))["overlays"]
    given = [o["id"] for o in overlays if "subweaponset" in o["id"] + o["target"]]
    if given:
        raise SystemExit("these overlays give Tomba the game's sub-weapons: " + ", ".join(given))
    return "%d overlays, none on a sub-weapon table" % len(overlays)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MOD
    z = zipfile.ZipFile(path)
    names = {n[len(CHOST):] for n in z.namelist() if n.startswith(CHOST)}
    doc = ss.OpdDoc(z.read(CHOST + "p_body.opd"))
    problems = []
    for page in doc.texture_names() + [doc.palette]:
        if page not in names:
            problems.append("%s is named by p_body.opd but not beside it" % page)
    if problems:
        raise SystemExit("; ".join(problems))
    pages = [ss.csr_pixels(z.read(CHOST + n)) for n in doc.texture_names()]
    top = ss.col_top(z.read(CHOST + doc.palette)[:0x20])
    _, col = ss.col_entries(z.read(CHOST + doc.palette))
    tomba_pages = {i for i, n in enumerate(doc.texture_names()) if n.startswith("f_tomba")}
    if not tomba_pages:
        raise SystemExit("p_body.opd names no f_tomba page")
    tomba_rows = check_colour_choices(doc, col, tomba_pages)
    tomba_row = tomba_rows[0]          # (the body row: his hair is slots 9-13 there)
    hair = [tuple(col[16 * tomba_row + i][2 - c] * 255 // top for c in range(3)) for i in HAIR_INDICES]
    face_fill = check_portrait(z, hair)
    texts = check_texts(z)
    blackjack = check_blackjack(z, doc, pages, col, top, tomba_rows)
    sounds = check_sounds(z)
    kinds = check_weapon_kinds(z)
    print("sub-weapons: " + check_no_simon_subweapons(z))
    ground = check_ground(doc, tomba_pages) + "; " + check_rest(z, doc, tomba_pages)
    dive_kick = check_dive_kick(doc)
    slide_kick = check_slide_kick(doc, z.read("files/behaviour/tomba.lua").decode("utf-8"))
    member_box = check_member_box(doc, tomba_pages)
    anims = sorted(set(range(min(ANIMS_DRAWN, len(doc.anims)))) | set(M.TOMBA_ANIMS))
    longest = max(len(ss.anim_steps(doc.anims[a])) for a in anims)
    sheet = Image.new("RGBA", (CELL * longest, CELL * len(anims)), (60, 60, 80, 255))
    for row_at, a in enumerate(anims):
        steps = ss.anim_steps(doc.anims[a])
        for s_at, (frame, delay, _tail) in enumerate(steps):
            parts = doc.frame_parts(frame)
            if a in M.TOMBA_ANIMS and not any(p[2] in tomba_pages for p in parts):
                raise SystemExit("anim %d step %d (frame %d) draws no Tomba part" % (a, s_at, frame))
            for x, y, page, u, v, w, h, flags in parts:
                pw, ph, px = pages[page]
                if u + w > pw or v + h > ph:
                    raise SystemExit("frame %d: a part runs off page %d" % (frame, page))
                row = flags >> 8
                for yy in range(h):
                    for xx in range(w):
                        i = px[(v + yy) * pw + u + xx]
                        if i:
                            b, g, r, _ = col[16 * row + i]
                            sheet.putpixel((s_at * CELL + CELL // 2 + x + xx, row_at * CELL + CELL - 8 + y + yy),
                                           (r * 255 // top, g * 255 // top, b * 255 // top, 255))
        print("anim %d: %d step(s), frames %s, %d ticks" % (a, len(steps), [f for f, _d, _t in steps],
                                                           sum(d for _f, d, _t in steps)))
    os.makedirs(CHECK_DIR, exist_ok=True)
    out = os.path.join(CHECK_DIR, os.path.splitext(os.path.basename(path))[0] + "_check.png")
    sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(out)
    print("ok: pages %s, palette %s; drawn %s" % (doc.texture_names(), doc.palette, out))
    print("ok: Tomba body / pants / blackjack / disc palette rows %s x %d colour choices; portrait ground transparent, face crop %.0f%% hair; %s"
          % (tomba_rows, COLOUR_CHOICES, face_fill * 100, ", ".join(texts)))
    print("ok: blackjack %s" % blackjack)
    print("ok: %s" % sounds)
    print("ok: %s" % kinds)
    print("ok: %s" % ground)
    print("ok: %s" % dive_kick)
    print("ok: %s" % slide_kick)
    print("ok: party member box record %d is %dx%d (box %dx%d)" % ((MEMBER_BOX_RECORD,) + member_box + MEMBER_BOX_MAX))
    return 0


if __name__ == "__main__":
    sys.exit(main())
