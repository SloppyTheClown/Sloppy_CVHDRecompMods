"""Build the Tomba character mod (stage 3): a HoD Tools character-host mod on the Simon host, seat 12, whose body
draws Tomba's own frames (idle, walk, crouch, jump, fall, attack, damage, death) taken from the player's own Tomba!
disc. Plan: .LLM_workspace/NOTES/tomba-mod.md.

What it builds (modelled on HoD Tools' tools/charhost/make_test_character.py, the Simon test character):
  * the Simon host's character record (def-clone), Simon's whip as the starting weapon (own weapon row, index
    WEAPON_INDEX) and the armour / sub-weapon bits, a portrait made from the Tomba frame;
  * body art: Simon's p_simon.opd (DLC 15) plus pages f_tomba00.csr.. holding Tomba's frames from his frame bank
    (tomba_bank.py; they face right, as Simon's), and its own palette file c_tomba.col (Simon's 256 palettes; see
    "Colours" below). Each Tomba frame is two parts: his body (skin, hair, eyes) and his pants. The animations in
    TOMBA_ANIMS get new frame records (Tomba's frames, Simon's hitboxes and step tails); in every other frame the
    parts drawn with Simon's body palette (row 0) become the DEFAULT_FRAME parts, feet on the origin; the whip /
    effect parts and the hitboxes stay;
  * the name, title and profile text (def +0x08/+0x0C/+0x10) in the package's own text bank, groups 6-8 as Simon's;
  * Simon's voice banks as the host's voice;
  * the blackjack (stage 4): Tomba's charge / throw / catch poses (POSES) and the blackjack's parts (its TIM on the
    disc, BLACKJACK_PARTS, plus a generated green disc) as extra frame records in p_body.opd, and the Lua behaviour
    tools/tomba_behaviour.lua with an ART table of those record numbers and the hand points written above it.

The mod is written to _Releases/Tomba_v<RELEASE_VERSION>/ (the release folder for others). It carries Tomba art and
Simon's DLC files: see TombaMod/README.md before posting it.

  python -I -B make_tomba_mod.py [--tomba <Tomba! folder>] [--exe <harmonyrecomp.exe>] [--content <content folder>]
      [--out <file.hodmod>]

It does not install the mod (TombaMod/Build_TombaMod.bat runs tools/install_hodmod.ps1 for that) and does not
touch either game's files.
"""
import argparse
import hashlib
import io
import os
import math
import struct
import uuid
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)                              # TombaMod
ROOT = os.path.dirname(PROJECT)                              # the HoD workspace
HOD_TOOLS = os.path.join(ROOT, "_references", "_clones", "HoD-Tools", "tools")   # read-only clone: only imported
sys.path.insert(0, HERE)
sys.path.insert(0, HOD_TOOLS)

import tomba_disc   # noqa: E402
import magnes_points   # noqa: E402
import tomba_model   # noqa: E402
import tomba_fx_art   # noqa: E402
import tomba_rock_model   # noqa: E402

DEFAULT_TOMBA = r"F:\Program Files (x86)\Steam\steamapps\common\Tomba!"
DEFAULT_EXE = os.path.join(ROOT, "_Releases", "CastlevaniaHOD", "HarmonyRecomp", "harmonyrecomp.exe")
DEFAULT_CONTENT = os.path.join(os.environ.get("USERPROFILE", ""), "Documents", "harmonyrecomp")
# The release version others see (the folder name _Releases\Tomba_v<it>). Raise it only when the user asks for a
# new release; the manifest's integer "version" below is the Mod Loader's update counter, a separate number.
RELEASE_VERSION = "0.1"
MANIFEST_VERSION = 71            # the Mod Loader's update counter: raise it with every build the user installs
DEFAULT_OUT = os.path.join(ROOT, "_Releases", "Tomba_v" + RELEASE_VERSION, "tomba.hodmod")
PREVIEW_DIR = os.path.join(PROJECT, "work")                 # tomba_frames.png: working material, not released

# Seat 12: host seats are 12-15 (CHARACTER_HOST_DESIGN.md); 13 and 14 are HoD Tools' own test characters'.
# The def file name must be player_test<seat>.def (hodlib/modpackage.py SEAT_DEF_RE).
SEAT = 12
DEF = "data/player/player_test12.def"
# (manifest 52: 17 -> 50; 17 is Odyssey's Library chapter in the modding server's "Mod Package numbers" thread, and 1-31 are
# the numbers chapters need)
BUILT = 50                       # built_package: the number our numbered files carry; the loader renumbers them
# Weapon row index (the package table-row's `first`): no official (0-144) or pinned (145, 146, 160) index, below the
# weapon kind's count 500 (hodlib/itemslots.py KINDS weapon; recipes.py checks `first` in that range), and clear of
# every other host character's: two mods that are on may not make the same weapon index (the lower one in the
# loader's order is refused). Taken (2026-12-10, NOTES/tomba-mod.md "Reserved numbers"): 147 (0x93, HoD Tools' test
# character), 149 Nathan, 164 Rusty, 300 Sonia, 310 M-308 Gunner, 320 Gabriel. Tomba used 149 (0x95) until v45, the
# same as Nathan, so the two could not be on together.
WEAPON_INDEX = 340
# v22 equip slots (user test v21: "I should just be able to edit what's in the X and Y slots like I can for other
# characters"): the def shows hand words 0 (X) and 1 (Y) on the equip screen (def +0x2C, the equipment-row mask: Simon
# 0x4FFC hides them, Alucard 0x4FFF shows them; HoD Tools HOST_CARDS_RE.md G-c), and his weapons are item_slots weapons
# only he may use ("characters": the Mod Loader ORs his seat's bit into their mask each start), so the script can give
# them (hod.modify_item takes declared items only) and the equip menu lists them (it lists owned items only).
DEF_ROW_BITS = 0x0003          # (+ RB_ROW_BIT below, ORed in where the def bits are set)
ITEM_TESTED_FIRST = 0x97     # the indexes they were made and tested with (the loader numbers them each start); 0x96
                             # was the item_slots blackjack until v26 (below), so wood keeps 0x97 as before
# No item_slots blackjack (v26, user test v25: "we have 2 Blackjacks with different ATK values and different
# descriptions"): the package's own weapon row (WEAPON_INDEX, item 0x33 + WEAPON_INDEX) is the blackjack. The game gives it to him
# itself as the def's start weapon the first time he is played on a save (exe 82224DD0 -> 82224C80; NOTES
# tomba-boomerangs.md "Start items"), so it needs no grant.
TOMBA_ITEMS = [   # (local name = the script's weapon name, name, description)
    ("wood", "Wooden Boomerang", "Comes back. One in the\nair at a time."),
    ("stone", "Stone Boomerang", "Comes back. Up to two\nin the air at once."),
    ("iron", "Iron Boomerang", "Burns as it flies. Up to\nthree in the air at once."),
    ("grapple", "Grapple", "Hook a ceiling and swing.\nJump to let go."),
]
MOD_UUID, CHAR_UUID, PKG_UUID = ("2fc54fff-a00d-498b-8751-927c7812c7fe", "c76bea34-11b0-4c59-af50-641415de4689",
                                 "4fecc181-a2c6-4a02-a5d5-4e0dbdebf468")
PKG = "tomba"
PORTRAIT = "files/tomba/portrait.png"
SCRIPT = "files/behaviour/tomba.lua"
LUA_SOURCE = os.path.join(HERE, "tomba_behaviour.lua")     # the behaviour; build() writes the ART table above it

# The character's own text: def field -> (text group, string). Simon's def points at his package's bank, groups 6
# (name "Simon Belmont"), 7 (profile) and 8 (short name "Simon"), index 0 (text ids 0x3C060000-0x3C080000; probe of
# dlc:15 textres15_en.txrc, 2026-12-07). Left alone the clone kept Simon's ids, so the select screen said "Simon
# Belmont". The def-clone's text_ids give each id this package's number as its top byte (recipes.py def-clone).
CHARACTER_TEXT = {"name_text": (6, "Tomba"),
                  "title_text": (7, "A wild boy from Tomba!, swinging\nhis blackjack: a ball on a string."),
                  "bio_text": (8, "Tomba")}

SIMON_DIR = "dlc:15/data/opd/player/simon/"
SIMON_BODY = SIMON_DIR + "p_simon.opd"
CHOST = "data/opd/player/chost/"            # the Simon host's placeholder folder (seat_names moves it to chost12/)
TOMBA_PAGE = "f_tomba%02d.csr"              # 13 characters, as Simon's f_simon00.csr
TOMBA_COL = "c_tomba.col"                   # 11 characters, as Simon's c_simon.col (the opd's palette name slot)
SIMON_BODY_PALETTE = 0                      # row of Simon's own colours (frames' parts flags 0x000)
# Colours. The character-select colour choice k (0-7, save +0x32C9, SAVE_NUMBER_KEYED_FIELDS.md) draws a part with
# palette row (part row + k): c_simon.col rows 0-7 are Simon's eight body colourings and rows 12-19 the same for his
# row-12 parts (probe 2026-12-07; a Tomba part in free row 8 drew rows 9-15 for choices 1-7, user test 2026-12-07).
# Tomba's body part uses rows 0-7 (Simon's body rows: no Simon body part is left), his pants part a free block of
# eight rows found by pants_palette_row(). In Tomba!, hair and pants share palette slots 9-13 and the pants are drawn
# with another CLUT01 row; the user asked for his game's pants colours as the eight choices, green by default, and
# his "super" look (dark skin, light everything else) as the last one (user test of v3, 2026-12-07).
COLOUR_CHOICES = 8
SUPER_CLUT_ROW = 128                        # CLUT01 row 128: a greyscale Tomba (dark skin, light hair/pants; the
                                            # closest to his super look in any CLUT file, probe 2026-12-07)
BODY_CLUT_ROWS = [0] * 7 + [SUPER_CLUT_ROW]                 # choice -> CLUT01 row for skin, hair, eyes
PANTS_CLUT_ROWS = [16, 32, 112, 48, 80, 64, 96, SUPER_CLUT_ROW]
# (CLUT01 pants rows: 16 green = his default, 32 blue, 112 red, 48 purple, 80 grey, 64 dark red, 96 lime green)
PAGE_SIZE = 128                             # Simon's pages are 128x128 4-bit
PACK_PADDING = 2                            # empty px right of / below every frame on a page: v3 packed them edge
                                            # to edge, and neighbours bled in at the part edges (user test, v3)

# Simon's animation (p_simon.opd anim index, its record names in brackets; probe 2026-12-07) -> Tomba's frames
# (tomba_bank index, delay in 60 Hz ticks). A frame is a bank index, or (bank index, degrees) for a copy turned
# that far forward (tomba_bank.rotated). Picked by eye from references/sprites/frame_banks/AREA01_A007.000 and
# NOTES/tomba-mod.md "Frame picks". The Tomba! animation table (which frames the game strings together, and their
# timing) is not found: these are guesses for the user test.
# Simon's animations the game may play while Tomba charges or throws (the behaviour maps all their frames to his pose;
# HoD Tools takes at most 32 frame_map entries, bh_rules.h kMaxBodyMap): on the ground wait, walk (turning), crouch,
# stand up, landing x2, jump start; in the air rising, falling, landing.
CHARGE_GROUND_ANIMS = (0, 2, 3, 6, 23, 4, 1)
CHARGE_AIR_ANIMS = (4, 5, 6, 23, 0, 2)
IDLE_FRAME = 0                              # his 3/4 stance, fists up (frame 9, v3's idle, is the first walk frame)
DEFAULT_FRAME = IDLE_FRAME                  # every Simon body frame not in TOMBA_ANIMS (back-dash, slide, ...)
# Walk read off the user's capture (2026-12-08, TombaWalk.mp4, 60 fps, every frame matched by
# TombaMod/work/match_video_frames.py): one full stride is 24 video frames and shows 14 poses, 9 10 12-22 24 (11 and 23
# never appear). Poses 9, 16, 17, 24 last 1 video frame, the rest 2. v9 slowed it 3x (72 ticks per stride); user
# test v9: no different from before, "copy the video frames and try not slowing it down" -> 1: 24 ticks per stride.
WALK_SLOW = 1                               # Castlevania ticks per video frame
WALK_CYCLE = [(9, 1), (10, 2), (12, 2), (13, 2), (14, 2), (15, 2), (16, 1),
              (17, 1), (18, 2), (19, 2), (20, 2), (21, 2), (22, 2), (24, 1)]   # (bank frame, video frames)
# Jump timing read off the user's Tomba! capture (2026-12-08, TombaJump.mp4 at 60 fps, frames
# matched by eye and TombaMod/work/match_video_frames.py): 68 for ~5 ticks off the ground, 69 for ~12 rising, 70 for
# ~3, then it tips over in ~8 ticks into the flat dive 71, reached before the peak and held to the ground; he lands
# straight into his stance (no crouch).
TAKEOFF_TICKS = 5                           # 68
RISE_TICKS = 12                             # 69
TIP_TICKS = 3                               # 70 before it starts turning
BLEND_TICKS = 2                             # per turned copy of 70 on the way to 71
HOLD = 999                                  # ticks: the last step stays until the game changes animation
# The dive keeps turning nose-down through the fall (video frames 140-195: about level near the top, 30-40 deg down
# by the landing). User test v9: v9 held 71 flat to the ground and the swap from the turned 70 snapped "far more
# suddenly than the source video". So 71 enters turned back a little (closer to the last turned 70) and turns on.
DIVE_TICKS = 6                              # ticks per turned copy of 71 (about 0.5 s from -10 to 30 deg)
# User test v12: still "snaps forward too jarringly". 71's dive is drawn 12 px lower in its entry than the tipped 70
# (mass centre y -18.7 against 70@60's -30.7, x 3 px further back: work/probe_jump_shift.py, 2026-12-08), so every
# copy of 71 is moved by DIVE_SHIFT to line up with the 70@60 it follows.
DIVE_SHIFT = (3, -12)                       # (x, y) px
DIVE_STEPS = [((71, -10), DIVE_TICKS), (71, DIVE_TICKS), ((71, 10), DIVE_TICKS), ((71, 20), DIVE_TICKS),
              ((71, 30), HOLD)]
# User tests v9-v12: his head bobs during the walk. Frames 13, 14, 21, 22 (the stride) sit his eyes 2-7 px lower
# than the rest (eye bottom row -25..-30 against -32: work/probe_walk_bob.py). Each walk frame is raised so the eyes
# stay within WALK_HEAD_SLACK px of WALK_EYE_BOTTOM; the stride's feet then leave the floor by up to 6 px (look
# unverified).
MIRROR_KEY_BASE = 3000                      # a TOMBA_ANIMS frame key past HUD_KEY: bank frame (key - this), mirrored


def mirror_key(k):
    """A TOMBA_ANIMS frame key for bank frame k mirrored (tomba_bank.mirrored: facing the other way)."""
    return MIRROR_KEY_BASE + k


WALK_EYE_BOTTOM = -32                       # the eye's bottom row in most walk frames (10, 15, 16, 18, 24)
WALK_HEAD_SLACK = 1                         # px the head may still dip (v13; 2 left a 3 px bob)
STONE_FRAME = 338                           # mouth open, arms and a leg thrown out (manifest 68)
STONE_SHAKE = {13: (0,), 14: (0, 1, -1, 1)}   # px across, per step: what Simon's frames 11, 12, 13, 12 do
TOMBA_ANIMS = {
    0: [(IDLE_FRAME, 44)],                              # wait (idle)
    1: [(k, n * WALK_SLOW) for k, n in WALK_CYCLE],     # walk
    2: [(50, 5)],                                       # syagami (crouch)
    # tatiagari (stand up). v47 (user tests v44 + v45: "There's still a crouch frame when getting knocked back"): the
    # game ends a knock-back with this animation, and its first step was the crouch frame 50. v45's GETUP script
    # window never fired (no "tomba getup" log line: the state he stands up in was not the one it waited for), so
    # both steps now show his stance; Simon's two steps (and their hitboxes) stay. Standing up from his own crouch
    # loses the 5-tick crouch step, which Tomba! does not have either.
    3: [(IDLE_FRAME, 5), (IDLE_FRAME, 5)],
    # jumpagari (rising) carries the whole jump (user video, v9): Tomba! dives before the peak
    4: [(68, TAKEOFF_TICKS), (69, RISE_TICKS), (70, TIP_TICKS), ((70, 15), BLEND_TICKS), ((70, 30), BLEND_TICKS),
        ((70, 45), BLEND_TICKS), ((70, 60), BLEND_TICKS)] + DIVE_STEPS,
    # rakkagari (from the peak): his own jump continues 68 -> 69, 70 (tipping forward) -> 71 (diving flat), held to
    # the ground. User 2026-12-08: the jump is 68-71; earlier picks (v4/v5: 82, 83, 91) were read off the label one
    # row below each frame on the unbordered sheet. User test v6: Tomba! blends 70 into 71 by turning 70 forward
    # until it lines up with 71, then swapping: 70 turned ~70 deg matches 71's dive (work/probe_rotate.py 70:20 ..
    # 70:80 71, 2026-12-08). User test v7: the turn should start sooner, so 70 starts turning at once after a short
    # 69 (v7: 69 and 70 held 4 ticks each before the turn began). User video (v9): the tip-over belongs in the rise
    # (anim 4); from the peak he stays in the dive (a short hop that peaks earlier snaps to it).
    5: DIVE_STEPS,
    # tyakuti (landing). v9 (user video): a landing goes straight into his stance (v4-v8 crouched on 50 for 5 ticks
    # first). Manifest 48 put the heavy landing 134/135 on this anim's long step; user test 48: "The heavy landing
    # doesn't play when he lands" (its log never saw these records). Manifest 49: the behaviour draws it (HEAVY_FRAMES).
    6: [(IDLE_FRAME, 58)],
    23: [(IDLE_FRAME, 34)],                             # tyakuti kaiten: straight into his stance (v9)
    # back dash (Simon: one step, frame 30, 21 ticks). Manifest 48 (user test 47: "use frame 41 but reversed (it faces
    # left in the reference but everything else generally faces right)")
    24: [(mirror_key(41), 21)],
    # hits, Simon's step count and timing kept where one step (Simon: damege 44, down 31, futtobi 31, die 160)
    10: [(283, 44)],                                    # damege: recoils, mouth open
    11: [(294, 31)],                                    # damage down (crouching): squats, yelling
    12: [(284, 31)],                                    # damage futtobi (knocked flying)
    # Manifest 68 (user 2026-12-18: "Tomba needs an animation for being turned to stone. Use animation frame 338 but
    # grayscale it"): Simon's anims 13 "stone" and 14 "stone yure" (the shake), his ticks. STONE_SHAKE moves the shake's
    # steps; body_art gives both the grey palettes. v1-v67 showed Simon's statue (its parts are not on the body row).
    13: [(STONE_FRAME, 16)],
    14: [(STONE_FRAME, 4)] * 4,
    15: [(284, 8), (285, 8), (286, 8), (287, 8), (288, 8), (289, 120)],   # die: tumbles back, lands flat
    # attacks, Simon's whip timing (5 / 7 / 9 ticks); the whip parts stay
    16: [(153, 5), (140, 7), (148, 9)],                 # attack: fist back, jab, lunging punch
    17: [(162, 5), (160, 7), (163, 9)],                 # attack down (crouching): fist back, gather, punch
    # v31 (user 2026-12-09): the slide (Simon's anim 7 "slykuti": one 40x24 frame, 31 ticks; work/probe_simon_anims.py)
    # is Tomba's 66-67-66, Simon's slide hitboxes on every step. Down a slope the behaviour holds 65 (SLIDE_DOWNHILL_FRAME)
    # and slides him to the slope's foot, then plays this animation's records (ART.slide.kick).
    7: [(66, 4), (67, 23), (66, 4)],
    # v35 (user: "His dive kick should use animation frame 47 and the landing for it should be 43"): Simon's air kicks,
    # anim 8 "kickuti" and 9 "kick naname" (the diagonal dive kick), one 31-tick step each; their attack box: DIVE_ATTACK_AREA.
    # Which of the two the game plays for the dive kick is not checked, so both show 47.
    8: [(47, 31)],
    9: [(47, 31)],
}
SLIDE_ANIM = 7
# Manifest 66 (user 2026-12-17, the slide kick: "I'd also like the hitbox for it expanded upwards a few pixels"): its
# attack box reaches this many px further up, its lower edge stays: 21x10 -> 21x15. (The script's own slide downhill:
# SLIDE.HIT_UP / HIT_HH in tomba_behaviour.lua.)
SLIDE_ATTACK_UP = 5
SLIDE_SIMON_ATTACK = (8, -10, 21, 10)       # x, y, w, h from the feet, y down (p_simon.opd, every step of anim 7)
SLIDE_DOWNHILL_FRAME = 65                   # (the behaviour draws it: a pose record with Simon's slide hitboxes)
DIVE_ANIMS = (8, 9)                         # the dive kick's animations (the behaviour tells a dive kick by them)
# Manifest 58 (user 2026-12-16: "His divekick hitbox should be a bit bigger, maybe 2x"): the kicks' attack box (a body
# frame's box 1; box 0 is the hurtbox and stays: NOTES tomba-hurtbox.md) gets this many times Simon's AREA, grown about
# its centre: straight 10x22 -> 14x31, diagonal 15x15 -> 21x21 (Soma's diagonal kick is 22x22, Jonathan's 20x23).
DIVE_ATTACK_AREA = 2.0
DIVE_SIMON_ATTACK = {8: (-6, -14, 10, 22), 9: (7, -8, 15, 15)}   # x, y, w, h from the feet, y down (p_simon.opd)
DIVE_LAND_FRAME = 43                        # the landing after a dive kick: Simon has no animation of its own for it,
                                            # so the behaviour draws it (a pose record with Simon's idle hitboxes)
SLIDE_FRAMES = (65, 66, 67)                 # (dropped onto the floor row as FLOOR_POSES are)
# v37 (user test v36: "the dive kick landing frame isn't on the ground ... double check that all our sprites that are
# meant to be ground animations are level with the ground at the lowest point of the animation"). Ground check
# (TombaMod/work/probe_ground.py, every ground animation's frames against the floor row): walk (9/17/18), crouch,
# stand-up, attacks, slide and the charge/throw poses already touch it; these floated and are dropped onto it as
# FLOOR_POSES are: 0 idle/landing 1 px, 43 dive landing 4, 283 hurt 4, 294 crouched hurt 7, 289 die (lying) 6.
# (The walk keeps its stride hop: only its lowest frames sit on the floor, as the user asked.)
# Manifest 49 (user test 48: the heavy landing "Should play immediate 134 and then 135 just before returning to
# idle"): the behaviour draws them as pose records (ART.heavy) after a long fall. Their pants split green as the rest
# (work/m48/preview_new.py; the reference sheet's pink pants were its palette).
HEAVY_FRAMES = (134, 135)                   # squat, rising
# Manifest 59 (user 2026-12-16, TombaIdleAndLaugh.mp4: "The part where he's sitting and nodding on the ground is the idle
# animation, it should use frames 269-277 ... Tomba laughing. It uses frames 190-191"): pose records the behaviour draws
# (ART.rest, DIVE.rest). Of the bank's frames 276 and 277 are the pictures of 270 and 269, and 273 never shows in the
# clip. 272 is the picture of 271 one px lower in the clip (work/v59/match_idle_laugh.py): nod_legs_still.
# Manifest 60: 105 is what he does while up is held, before the laugh (user 2026-12-16).
REST_FRAMES = (269, 270, 271, 274, 275, 190, 191, 105, 272)
# Manifest 61 (user test 60: "his legs still move during the nodding transitions"): in the game's own pictures they do:
# 272 lowers all of him 1 px, and 271's right knee is 1 px narrower than 274's and 275's (work/v61/dump_legs.py).
# All four get 275's legs; only what is above them nods.
NOD_FRAMES = (271, 272, 274, 275)
NOD_LEGS_OF = 275
NOD_LEGS_TOP = -8                           # his legs' top row, px from the floor line (-9 is the belt)
# px to the right that line their feet up with the standing frame's and with each other (manifest 60, user: "his
# whole body shifts position, line up the legs between frames"): tomba_bank.frame centres a picture on its upper
# body, which moves as he nods. 274 and 275 have 271's legs, pixel for pixel, 1 px further right (so 0 here).
REST_SHIFT = {269: 1, 270: 1, 271: 1, 272: 1, 190: 1, 191: 1, 105: 1}
GROUND_FRAMES = (IDLE_FRAME, DIVE_LAND_FRAME, 283, 294, 289) + HEAVY_FRAMES + REST_FRAMES
# The blackjack (stage 4; user spec 2026-12-07/08, .LLM_workspace/NOTES/tomba-moveset.md "Blackjack look").
# His poses, A007 bank, facing right: charge loops (three frames), throw, catch, per stance and aim. The air uses the
# standing poses. A crouched catch has no frames of its own: it holds the crouched throw (unconfirmed).
POSES = {
    "charge": {"stand": {"forward": [139, 140, 141], "diagonal": [142, 143, 144], "up": [145, 146, 147]},
               "crouch": {"forward": [154, 155, 156], "diagonal": [157, 158, 159], "up": [160, 161, 162]}},
    "throw": {"stand": {"forward": 148, "diagonal": 149, "up": 150},
              "crouch": {"forward": 163, "diagonal": 164, "up": 165}},
    "catch": {"stand": {"forward": 151, "diagonal": 152, "up": 153},
              "crouch": {"forward": 163, "diagonal": 164, "up": 165}},
}
# The hand the ball sits at in each pose, in frame px from the origin (torso x, floor y; y up is negative), read off
# work/hand_grid_*.png (work/hand_grid.py, 2026-12-08) by eye, before the floor drop below. Charge poses: the back
# hand, which the ball circles (Tomba! video, user test v6: v6 used the front fist for 139-147). Throw poses: the
# front hand, which the ball leaves from.
HAND = {139: (-13, -22), 140: (-13, -20), 141: (-14, -17), 142: (-11, -20), 143: (-12, -19), 144: (-11, -14),
        145: (-12, -19), 146: (-12, -14), 147: (-11, -11), 148: (16, -23), 149: (15, -41), 150: (9, -51),
        # catch: the raised fist the ball comes back to (user test v12 and the Tomba! video: he raises the arm as the
        # ball starts back and it lands in that hand; work/probe_hand_grid.py 151 152 153, the fist's centre)
        151: (-8, -40), 152: (-11, -40), 153: (-14, -26),
        154: (-10, -29), 155: (-12, -24), 156: (-14, -15), 157: (-10, -23), 158: (-11, -19), 159: (-10, -13),
        160: (-10, -21), 161: (-9, -15), 162: (-9, -10), 163: (17, -20), 164: (16, -35), 165: (8, -40),
        # the grapple's hanging poses (work/probe_hand_grid.py, 2026-12-08): the fist the rope comes down to; 172 has no
        # fist on top, so the rope meets the top of his hair there, as in the video (its frame 026)
        169: (0, -29), 170: (0, -28), 171: (-1, -36), 172: (4, -43), 173: (5, -50), 174: (6, -42), 175: (6, -34),
        176: (4, -29), 184: (5, -57), 185: (4, -49), 186: (6, -57),
        177: (4, -41),      # (the swing's turn at a peak: the fist's top)
        178: (2, -47)}      # (facing out at a slower swing's peak: the fist on top of his hair; work/hand_grid.png)
# Manifest 53 (user test 52: "the crouch animations move tomba downwards way too much, try to match with where his head is
# rather than his feet"): on the rope the crouched weapon poses have records of their own ("rope" in ART.charge / throw /
# catch), each raised so its eyes sit where ROPE_HEAD_FRAME's do (rope_lift). The floor's crouch is unchanged.
ROPE_HEAD_FRAME = 184                       # the resting hang pose, the one he leaves and goes back to
# Poses whose lowest row is above their entry's bottom row (the floor of every other frame): dropped onto it. v6
# dropped only the crouched ones; the diagonal and up poses floated a few px too (user test v6).
FLOOR_POSES = range(139, 166)
# The blackjack's art: TIM 0 of the AREA00/A006.GAM container (offset table, GAM-packed TIMs; tim0 grey = blackjack,
# named by the user 2026-12-08; 128x80 4bpp, CLUT 16x5, row 0 its grey). Part name -> (sheet x, y, w, h, origin x, y).
BLACKJACK_CONTAINER, BLACKJACK_TIM, BLACKJACK_CLUT_ROW = "/AREA00/A006.GAM", 0, 0
BLACKJACK_PARTS = {
    "ball0": (0, 0, 16, 16, 8, 8), "ball1": (16, 0, 16, 16, 8, 8),     # the ball, four tumbling frames
    "ball2": (32, 0, 16, 16, 8, 8), "ball3": (48, 0, 16, 16, 8, 8),
    "trail": (64, 0, 32, 16, 32, 8),            # the trail round the ball in flight; origin at its ball end
    # going out and hanging: the strip's straight part only (x 0-33; x 34-47 humps up: work/probe_string_rows.py; user
    # test v12: the rope curved while he hung)
    "string_out": (0, 16, 32, 15, 0, 7),
    "string_back": (48, 16, 48, 15, 0, 7),      # its second half (wavy): coming back; origin at the hand end
    # the yank's slash arcs (user test v12: they show the ball being yanked back; Tomba! video: s0 -> s3 at the ball,
    # about 2 ticks each, as it starts back). Boxes by work/probe_slash_boxes.py; origin at the box centre (unverified)
    "slash0": (2, 34, 14, 19, 7, 9), "slash1": (17, 33, 23, 23, 11, 11),
    "slash2": (43, 33, 28, 24, 14, 12), "slash3": (0, 61, 21, 18, 10, 9),
}
SLASH_PARTS = ("slash0", "slash1", "slash2", "slash3")   # (each also mirrored, "<name>_m", for facing left)
STRING_LENGTH = 48                              # px of string_back (stretched to the ball)
STRING_OUT_LENGTH = 32                          # px of string_out
# The grapple (user, 2026-12-08: "the blue sprite sheet", a blue gem on a string, on the Y button): TIM 1 of the same
# container, the same layout as TIM 0 (work/probe_grapple_tim.py: string and trail cut the same pixels; its "ball" is
# a blue gem pointing right, the same in all four frames), its own CLUT row 0 (light blue). Its trail and slash arcs
# sit where the blackjack's do (user test v13: the gem should have the same trail and yank slashes from its own sheet).
GRAPPLE_TIM, GRAPPLE_CLUT_ROW = 1, 0
# The gem's origin is its tip (x 15 of the 16 px box, row 8): the behaviour puts the tip on the hook and ends the
# string at the gem's back, GEM_LENGTH behind it (user test v10: centred, the string ran into the gem and z-fought).
GRAPPLE_PARTS = {"grapple_gem": (0, 0, 16, 16, 15, 8), "grapple_string_out": BLACKJACK_PARTS["string_out"],
                 "grapple_string_back": BLACKJACK_PARTS["string_back"], "grapple_trail": BLACKJACK_PARTS["trail"]}
GRAPPLE_PARTS.update({"grapple_" + n: BLACKJACK_PARTS[n] for n in SLASH_PARTS})
# The GrappleJack (user, v38: "the RED weapon sheet", the blackjack's evolution): TIM 2 of the same container, the same
# layout again (work/v38_ref/probe_gj_tim.py: every blackjack box cuts it, string/trail/slash pixel counts equal; its
# "ball" is a red spiked head pointing right, the same in all four frames, like the gem), CLUT row 0 (reds and golds).
# Origin at the head's centre, as the ball's.
GRAPPLEJACK_TIM, GRAPPLEJACK_CLUT_ROW = 2, 0
GRAPPLEJACK_PARTS = {"gj_" + n: BLACKJACK_PARTS[n] for n in ("trail", "string_out", "string_back") + SLASH_PARTS}
GRAPPLEJACK_PARTS["gj_head"] = BLACKJACK_PARTS["ball0"]
# The boomerangs (user spec v19, 2026-12-08: wood, stone, iron on the attack, picked with RB): Tomba! has no thrown
# boomerang sprite on the disc, so they are its item icons on the HUD page SYSTEM/A00000.GAM (4bpp, 256 rows) in the
# palette SYSTEM/A00001.000 (raw: 16 rows of 16 colours). Boxes by work/probe_boomerang_boxes.py; rows picked from
# work/palette_rows.py renders (2026-12-08): row 15 draws the V brown (wood) and the three-pointed one grey (stone);
# iron: row 4 draws the V dark grey with a light edge (v22; v20-v21 used row 14, which draws only its outline: user
# test v21, "the wrong sprite"; work/probe_rang_parts.py renders the built parts, work/rang_rows.png rows 0-15).
# The game's own iron icon colour is still unverified.
RANG_PAGE, RANG_PALETTE, RANG_PAGE_ROWS = "/SYSTEM/A00000.GAM", "/SYSTEM/A00001.000", 256
RANG_V_BOX, RANG_TRI_BOX = (96, 208, 16, 16), (114, 210, 19, 14)
RANG_PARTS = {"rang_wood": (RANG_V_BOX, "boomerang"), "rang_stone": (RANG_TRI_BOX, "boomerang")}
RANG_ROW = 15
# The iron boomerang (v29): Tomba!'s own 3D model, ripped from the disc and rendered into spin frames (v26-v28 drew a
# made-up cross: user test v25, "the wrong sprite"). The model is the four-armed cross that FUN_80026694 draws for an
# iron boomerang (RAM 0x8017B69C in the Steam SE capture, 48 faces); on the disc it is in chunk 3 of the weapon
# container, at IRON_MODEL_OFFSET (found by matching its bytes: work/iron_model/find_on_disc.py; the wood V is at
# 0x15198 and the stone at 0x15540 next to it). Its texture page (tpage 0x13, CLUT 0x7814) is never resident in VRAM
# outside its own throw, so the frames use the model's colour words (baked greys 0x3C..0xAA) on a silver base.
IRON_MODEL_CHUNK, IRON_MODEL_OFFSET, IRON_MODEL_FACES = 3, 0x15B1C, 48
IRON_CROSS_SIZE = 28             # px square, as in the user's capture (~130 of 1080 video px at 4.5x)
IRON_SPIN_FRAMES = 8             # frames over a quarter turn (the cross repeats every 90 degrees): 11.25 deg apart
IRON_TILT = 65                   # deg the spin plane leans towards the viewer (90 = face-on; 65 shows its depth)
IRON_SILVER = (200, 204, 216)    # the colour of colour word 0x80 (x1 on the PS1); 0xAA lights it, 0x3C darkens it
IRON_OUTLINE = (34, 34, 44)      # the 1 px dark rim round each frame
# Its fire (same capture): round orange-yellow puffs that it leaves behind, which swell and fade. Drawn with the glow
# disc (DISC_BOX) in a fire ramp made from the disc palette's lightness (dark -> deep red, light -> pale yellow).
FLAME_RAMP = [(150, 30, 10), (230, 80, 20), (255, 150, 40), (255, 210, 90), (255, 245, 190)]
# The hook's sparkle burst (user 2026-12-08, Tomba! swing video: the hook shows a burst of blue streak sparkles): the
# streaks and four-point stars on the effect page A001 (boxes by work/probe_sparkle_boxes.py, 2026-12-08), in CLUT01
# row 32 (blue with a white centre: work/probe_effect_rows.py). Origins at the box centre (the behaviour turns them).
SPARKLE_CLUT_ROW = 32
SPARKLE_BOXES = {
    "sparkle_streak": (82, 56, 4, 40),          # a long thin streak (vertical on the page)
    "sparkle_streak_thin": (91, 56, 2, 40),     # a thinner one
    "sparkle_star_big": (115, 36, 11, 11),      # four-point stars, big to small
    "sparkle_star": (132, 38, 8, 7),
    "sparkle_star_small": (149, 38, 7, 7),
}
# Hanging from the grapple, as Tomba! does it (user's swing video, 2026-12-08, matched by work/rot_match.py: NOTES
# tomba-grapple.md "Swing video"): hanging still is 184 (arm straight up); climbing alternates 185 / 186 (arm up, the
# legs apart); swinging plays 169 (curled, at the peak he leaves) through 176 (legs kicked out toward the peak ahead),
# each facing the way he moves (a mirrored copy when that is not the way he faces) and turned with the rope. In every
# one the rope runs straight up from the hand point (HAND below). Each is turned about its hand in HANG_STEP steps up to
# HANG_MAX either way. Keyed HANG_KEY_BASE + bank frame (+ HANG_MIRROR_KEY for the mirrored copy) in tomba_frames (a
# turned copy whose pivot is the hand, not the centre; never floor-dropped: he hangs).
HANG_REST_POSES = (184, 185, 186)               # (only as he faces: at rest he does not turn round)
# 177 (front-facing, legs still out) is the turn at each peak: the swing video shows 176 -> 177 -> the curled 169 of the
# other side (user test v12: the in-between frames were missing; NOTES tomba-grapple.md "Swing video"). A slower swing
# turns through 177 then 178 (facing out, the fist on his hair) before the other side's poses (the video's later
# swings, 2026-12-08 re-match: 176 -> 177 -> 178 -> 169/171 mirrored; user test v15)
SWING_POSES = tuple(range(169, 179))            # (both ways)
HANG_POSES = [(k, False) for k in HANG_REST_POSES + SWING_POSES] + [(k, True) for k in SWING_POSES]
# Every hang record is re-origined so its hand sits at (0, HANG_HAND_Y): the rope's end and his position (and the box
# round it) then stay put when the pose changes. User test v12: the hand points differ by up to 29 px between poses
# (185's hand is 8 px lower than 184's), so each pose change moved his box: the string missed his hand for a tick on
# climbing, and near the floor the box dipped into it (jitter).
HANG_HAND_Y = -50                               # 184's hand (HAND -57) less its drawn feet (7 px above its origin):
                                                # the hang origin sits at his drawn feet, so the box stands on them and
                                                # the ground lift is measured from the feet (v18; v12-v17 used -57)
HANG_STEP, HANG_MAX = 15, 90
HANG_KEY_BASE, HANG_MIRROR_KEY = 1000, 500
# The party member box (the online HUD's small gold frame) draws one frame record of the body at a fixed 2.0 scale:
# the record whose number is the def's u16 at file offset 0x1C (sub_8245D4A8 copies def record +0x18 to the member
# record +660; sub_825A9F38 draws it through sub_823D2648; NOTES tomba-mod.md "Party member box"). Simon's def says
# 31, a 16x22 px walking pose no animation plays, so the box fits it. Tomba's full idle (32x46) poked out of the box
# (user test v54), so that record got his idle at half size (about Simon's 16x22). User test 2026-12-13: zoom in on
# his upper body instead, so the record is now the idle's head and chest (a HUD_WINDOW-sized window from the top,
# centred on his head) at 2/3 size, in the same 16x23 spot the half-size idle took.
SIMON_DEF = "dlc:15/data/player/player_simon.def"
DEF_HUD_FRAME_AT = 0x1C
HUD_KEY = 2000                     # tomba_frames' key of the half-size box pose (past the hanging poses' keys)
HUD_SHRINK = 2                     # the box's spot: where the idle at 1/2 (32x46 -> 16x23) would be drawn
HUD_ZOOM = (2, 3)                  # the upper body is drawn at 2/3 size: the 16x23 spot shows a 24x34 window
# The green glow disc at the swing centre (user: it hides the string at the hand; v6 drew a generated 9 px one, user
# test v6: double it and use the game's own). Tomba!'s glow discs are on the effect page AREA00/A001.GAM (4bpp,
# 256 rows); the 18x18 one at (203, 163) in CLUT01 row 13 (pale green, white centre) is the charge glow's look
# (work/probe_disc_boxes.py, probe_effect_rows.py, 2026-12-08). The behaviour draws it see-through.
DISC_PAGE, DISC_CLUT, DISC_CLUT_ROW = "/AREA00/A001.GAM", "/AREA00/CLUT01.GAM", 13
DISC_BOX = (203, 163, 18, 18)                   # x, y, w, h on the page; origin at its centre
# The grapple's charge disc (user 2026-12-08: the gem charges like the blackjack): the same disc, blue. v8-v34 used
# CLUT01 row 29, which keeps blue at full strength out to the rim (row 29 colour 6: 9,18,31 against row 13's 9,18,10),
# so the see-through disc ended in a hard, bright pixel octagon (user test v34: "straight edges on it like it's been
# chopped up"). v35 takes row 13 with green and blue swapped (blue_twin), which fades out to the rim as the green one.
DISC_PAGE_ROWS = 256
# The Blue Evil Pig Bag sub-weapon (user spec 2026-12-09: the big blue pig bag appears closed, opens, and fires three
# multi-coloured spore balls). Art from the boss area AREA14 (the user found it; boxes by work/page_boxes.py,
# 2026-12-09). The bag: page A003 in CLUT01 row 23 (blue, gold rim); every pose faces left (flip it to face right).
PIGBAG_PAGE, PIGBAG_CLUT, PIGBAG_CLUT_ROW = "/AREA14/A003.GAM", "/AREA14/CLUT01.GAM", 23
PIGBAG_BOXES = {
    "pigbag_closed": (54, 9, 82, 44),   # lying on its side, the gold tie pointing left
    "pigbag_open": (4, 1, 40, 55),      # the mouth open on the left (gold rim)
}
# v31 (user 2026-12-09): the Orange Evil Pig Bag, the same bag in CLUT01 row 55 (orange, gold tie: the blue one's row
# 23 plus a block of 32; work/region_all_rows.py), rolls a boulder. The boulder is the boss page B302 in CLUT01 row 0
# (v32: replaced by a generated rock; manifest 60: by the game's own 3D model, tomba_rock_model.py).
PIGBAG_ORANGE_CLUT_ROW = 55
# v33: the green bag's colours, the same bag in CLUT01 row 39 (work/bag_row_hues.py: rows 23 blue, 39 green, 55 orange)
PIGBAG_GREEN_CLUT_ROW = 39
# v36: the yellow bag's colours, CLUT01 row 71 (work/bag_row_hues.py /AREA14/CLUT01.GAM: row 71 eede00..5a1800, yellow;
# 87 is a darker orange, 103 purple, 119 grey)
PIGBAG_YELLOW_CLUT_ROW = 71
# v31: the slide's dust trail (user 2026-12-09: "leave a dust trail"): the tan puffs on the effect page A001 in CLUT01
# row 3 (work/region_all_rows.py, 2026-12-09), small -> big -> breaking up; the behaviour grows and fades them
DUST_CLUT_ROW = 3
DUST_BOXES = {"dust_small": (189, 22, 15, 15), "dust_big": (184, 41, 24, 21), "dust_break": (187, 65, 20, 20)}
PIGBAG_MOUTH_X = -18                    # the open mouth's centre from the open part's centre (facing left; v24 by eye)
# The spore shot (v26; user test v25: the AREA14 page art "looks really cool but totally wrong"). The boss's real attack
# (user video TombaBlueBoss.mp4) is a rolling ring of small smooth-shaded balls, cyan-blue, yellow-orange and white,
# with a green spiky pod at each end. The balls' smooth shading and the ring's 3D roll point to polygons, not page art
# (as the iron boomerang is a model: no TIM or page holds either), so the mod draws its own: shaded spheres and a pod
# in one palette ("spore", colours picked from the video by eye), which the behaviour lays out as a ring.
# v27 (user test v26: "you were looking at the entirely wrong attack"; screenshots at 1.62 s and 6.08 s of the video):
# the ring with the pods is the giant wheel, not the bag's attack. The attack is the pig wizard's wand shot: a white
# flash at the wand, then ONE big smooth blue bubble that drifts forward and pops into a few small blue droplets that
# float off. It is see-through (over the orange sky the same bubble reads lilac, at 1.62 s). Measured on the 1080p
# frame (work/spore_ref/, work/probe_bubble_colours.py): 144 px across at 4.5 px per PS1 line = 32 PS1 px, about
# Tomba's own height; colours below sampled across it (rim to centre, the brighter top).
# v28 (user test v27: "it fires bubbles ... totally wrong. It's a spore launcher", and the see-through look did not
# match): the shots are SOLID matte spores, a blue one and a lilac one, each a dithered PS1-style sphere lit from
# above, no highlight blob, no transparency (work/spore_ref/bubble_crop.png, high.png; work/probe_spore_ramp.py: 5x5
# averages along the sphere's vertical, blue at 6.08 s in f6083.png, lilac in the 3x3 sheet high.png).
SPORE_SIZE = 32             # art px across a spore (= PS1 px: the art is drawn 1:1 like the bag's page art)
SPORE_FLASH_SIZE = 24       # art px across the white launch flash at the mouth (drawn with additive blend)
SPORE_LIGHT = (-0.1, -0.85, 0.52)   # (both spores are lightest about 0.6 r above the centre, darkest at the bottom)
SPORE_BLUE_SHADES = (1, 2, 3, 4, 5, 6)      # palette indexes, dark to light
SPORE_LILAC_SHADES = (7, 8, 9, 10, 11, 12)
SPORE_FLASH_SHADES = (13, 14, 15)           # outside to centre
# v30 (user test v28 with TombaBlueBoss_2.mp4, 25.7 s): a third, grey spore (palette "spore2", its own row block:
# "spore" is full), and on landing each spore bursts into 3-4 small spheres of its own colour that fly apart for about
# 0.3 s (12.6-12.9 s: about 7 PS1 px across, 130-220 px/s, no visible gravity).
SPORE_DROP_SIZE = 8         # art px across a burst droplet
SPORE_GREY_SHADES = (1, 2, 3, 4, 5, 6)      # palette "spore2"
SPORE2_COLOURS = [(0, 0, 0),
                  # 1-6 grey, dark to light (work/probe_spore_ramp.py spore_ref2/grey.png 1028 548 62, vertical:
                  # bottom 160,142,133 ... middle 203,192,192 ... top 226,221,219)
                  (150, 132, 124), (168, 152, 146), (184, 173, 169), (200, 190, 188), (214, 206, 204), (228, 223, 221)]
SPORE_COLOURS = [(0, 0, 0),
                 # 1-6 blue, dark to light (measured: bottom 75,105,205 ... middle 145,188,240 ... top 195,215,235)
                 (66, 92, 198), (84, 116, 216), (106, 146, 232), (132, 174, 242), (156, 194, 244), (194, 214, 236),
                 # 7-12 lilac, dark to light (measured: bottom 145,80,120 ... middle 200,158,195 ... top 225,190,236)
                 (136, 74, 114), (156, 96, 138), (180, 122, 162), (196, 146, 182), (206, 166, 210), (226, 190, 236),
                 # 13-15 the flash, edge to centre
                 (190, 206, 250), (230, 238, 255), (255, 255, 255)]
# 4x4 ordered (Bayer) dither: the video's spheres show the PS1's dithered gradient, not flat bands
SPORE_DITHER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
# The pig bag item (user 2026-12-09): one of the mod's own sub-weapon rows, a copy of the base table's row 0 (its MP
# and throw pose stay; the script answers its cast "handled", so the game makes no shot of its own), only he may use
# it. Its icon is Tomba!'s own inventory icon (SYSTEM/A00021.000 cell (2, 11) in DSPCLUT.TIM CLUT 13, frame removed:
# work/export_item_icons.py) in a free cell of the game's sub icon sheet (cells 37-127 are empty in the base sheet,
# work/probe_sub_icon_word.py; 80 and 81 are taken by the CotM and SotN card mods, so 120). The icon word is the row's
# u16 at +0x1A (item_slots offsets): it is the sheet cell in every official row (base 0-12 skipping 4, the sheet's
# "DAMMY" cell; DLC 2's 28; DLC 4's 29-32, whose cells are its dagger, axe, holy water and cross). +0x28 / +0x2C are the
# low halves of the text words (+0x26, +0x2A), which only look like it. work/probe_sub_row_dump.py and
# work/render_sub_sheet.py, 2026-12-09.
# v36 descriptions (user: "The [color] bag that seals the powers of the [Color] Evil Pig.", the second capitalised
# because it is part of the pig's name). Line break where the old ones had it (~25-28 characters a line: unverified fit)
def pigbag_desc(colour):
    return "The %s bag that seals the\npowers of the %s Evil Pig." % (colour.lower(), colour)


PIGBAG_ITEM = ("pigbag", "Blue Evil Pig Bag", pigbag_desc("Blue"))
PIGBAG_TESTED_INDEX = 40              # (sub-weapon indexes 0-99, official 0-19)
PIGBAG_FROM, PIGBAG_ROW = "data/player/subweaponset.dat", 0
SUB_MASK_AT = 0x22                    # (ITEM_SLOTS_SPEC section 3: the sub-weapon row's character mask, u32)
SUB_ICON_WORDS = (0x1A,)
PIGBAG_ICON_CELL = 120
# v41 (user 2026-12-10: "Acidic bubbles for blue ... starting damage to 6 and raise the max damage to 20", "Ricochet
# Rock for Orange", "Dark inferno for Green", "use Ice Needle" for yellow): each bag's row takes its stats from that
# skill's row (work/pigbag_stats skill_stats.csv; TombaMod/PIGBAG_STATS.md). Offsets in item_slots terms (the game's
# subweaponset row offset + 4, NOTES skill-rows.md): element bits 0x0A (row bits: 1 slash, 2 strike, 4 pierce, 8 fire,
# 16 ice, 64 holy, 128 dark, 1024 poison = hod.elements >> 5), power Lv1 0x0E, power Lv9 0x10 (confirmed: the getter
# 82517D48 -> 82452E18 reads it), MP 0x14 (probable). The script gives its strikes the same elements (PIG.ELEMENTS) and
# powers (hod.skill_power reads these words). Hit repeat and count stay the knife's: the script makes the shots.
SUB_ELEMENT_AT, SUB_POWER1_AT, SUB_POWER9_AT, SUB_MP_AT = 0x0A, 0x0E, 0x10, 0x14
# the knife row (PIGBAG_ROW) as the dump has it: pierce, power 4 / 24, MP 6. Checked before the copy so a shifted
# table stops the build instead of writing the stats into the wrong words.
PIGBAG_ROW_CHECK = [[SUB_ELEMENT_AT, "u16", 4], [SUB_POWER1_AT, "u16", 4], [SUB_POWER9_AT, "u16", 24],
                    [SUB_MP_AT, "u16", 6]]
def bag_stats(elements, power1, power9, mp):
    return [[SUB_ELEMENT_AT, "u16", elements], [SUB_POWER1_AT, "u16", power1], [SUB_POWER9_AT, "u16", power9],
            [SUB_MP_AT, "u16", mp]]
PIGBAG_STATS = bag_stats(2 | 1024, 6, 20, 15)   # Acidic Bubbles: strike + poison, MP 15; power 6 / 20 (the user's;
                                                # the spell's is 4 / 16)
PIGBAG_ICON_SOURCE = ("/SYSTEM/A00021.000", 2, 11)  # page, cell row, col: the Blue Evil Pig Bag's own cell
# Cell and colours read from the running game (2026-12-09, tools/tomba_capture.py with the item screen open, then
# work/capture/find_icon_cell.py): the blue bag drawn on screen matches page x 696, y 40 = cell (2, 11) exactly, in the
# VRAM CLUT at (240, 480), which is DSPCLUT.TIM CLUT 13 (DSPCLUT sits at VRAM 240..287, 476..507, 3 CLUTs a row).
# v24-v28 used cell (2, 7), another bag of the set, hence the wrong colours in CLUT 13.
PIGBAG_ICON_CLUT_FILE, PIGBAG_ICON_CLUT = "/SYSTEM/DSPCLUT.TIM", 13   # (raw 32-byte CLUTs, no TIM header)
PIGBAG_ICON_FILL = (0x5, 0xC, 0xE)    # the menu box's shade and fill, cleared from the frame inwards
# v36 (user test v35: "fix the newer pig bag icons", in-game screenshots in TombaMod/references/pigbag_icons/): each bag
# colour is its own cell of the set (A00021 row 2, cols 7-13: work/render_icon_page.py) in its own CLUT; v31-v35 drew
# the orange and green bags from the blue bag's cell (2, 11), which the notes below still describe. Matched against the
# screenshots by work/match_bag_icons.py (best fits rms ~10-12 of 255; green 58 from a looser crop, exact by eye).
PIGBAG_ICON_CELLS = {             # colour: ((cell row, col), DSPCLUT CLUT)
    "red": ((2, 7), 7), "orange": ((2, 8), 7), "yellow": ((2, 9), 1), "green": ((2, 10), 1),
    "blue": ((2, 11), 13),        # the light blue bag: the Blue Evil Pig Bag since v29 (user-passed v30)
    "darkblue": ((2, 12), 13), "pink": ((2, 13), 10),
}
PIGBAG_ICON = "files/tomba/pigbag_icon.png"
# v31: the Orange Evil Pig Bag (user 2026-12-09): its own sub-weapon row (index 41) and icon cell (121). Its icon is the
# same bag cell in DSPCLUT CLUT 7, orange on the same dark box as CLUT 13's blue (work/icon_row_cluts.py sweep of cell
# (2, 11); not matched against the running game's item screen: unverified).
# (item ids: lower-case letters, digits and - only: hodmod.parse_manifest)
PIGBAG_ORANGE_ITEM = ("orangebag", "Orange Evil Pig Bag", pigbag_desc("Orange"))
PIGBAG_ORANGE_TESTED_INDEX = 41
PIGBAG_ORANGE_ICON_CELL = 121
PIGBAG_ORANGE_STATS = bag_stats(4, 6, 48, 12)        # Ricochet Rock: pierce, 6 / 48, MP 12
PIGBAG_ORANGE_ICON = "files/tomba/pigbag_orange_icon.png"
# v33: the Green Evil Pig Bag (user 2026-12-09: "a red glowing rock that raises into the air a bit and then turns into a
# giant flaming meteor and crashes down and explodes into a bunch of tiny rocks"): its own row (42) and icon cell (122). Icon: the same bag cell in DSPCLUT CLUT 1, green on the same dark box (work/icon_green_clut.py and
# icon_row_cluts.py sweep, work/v33_ref/green/icon_cluts.png; not matched against the running game: unverified).
PIGBAG_GREEN_ITEM = ("greenbag", "Green Evil Pig Bag", pigbag_desc("Green"))
PIGBAG_GREEN_TESTED_INDEX = 42
PIGBAG_GREEN_ICON_CELL = 122
PIGBAG_GREEN_STATS = bag_stats(8 | 128, 12, 72, 15)  # Dark Inferno: fire + dark, 12 / 72, MP 15
PIGBAG_GREEN_ICON = "files/tomba/pigbag_green_icon.png"
# v36: the Yellow Evil Pig Bag (user 2026-12-10, video TombaYellowBossAttack.mp4: "summons a seashell that fires
# straight forward and leaves a bubble trail behind it. It starts slow and gains speed as it moves. It explodes into a
# small blue puff on contact."): its own row (43) and icon cell (123), icon cell (2, 9) in CLUT 1 (PIGBAG_ICON_CELLS).
PIGBAG_YELLOW_ITEM = ("yellowbag", "Yellow Evil Pig Bag", pigbag_desc("Yellow"))
PIGBAG_YELLOW_TESTED_INDEX = 43
PIGBAG_YELLOW_ICON_CELL = 123
PIGBAG_YELLOW_STATS = bag_stats(4 | 16, 6, 24, 15)   # Ice Needle: pierce + ice, 6 / 24, MP 15
PIGBAG_YELLOW_ICON = "files/tomba/pigbag_yellow_icon.png"
# all three icons in one item-icon-art recipe (it takes up to 8 drawings): two overlays of the same sheet would each expect
# the game's own sheet
PIGBAG_ICON_PARAMS = {"files": {"item_icon.png": PIGBAG_ICON, "item_icon2.png": PIGBAG_ORANGE_ICON,
                                "item_icon3.png": PIGBAG_GREEN_ICON, "item_icon4.png": PIGBAG_YELLOW_ICON},
                      "sheet": "sub", "cell": PIGBAG_ICON_CELL, "cell2": PIGBAG_ORANGE_ICON_CELL,
                      "cell3": PIGBAG_GREEN_ICON_CELL, "cell4": PIGBAG_YELLOW_ICON_CELL}
AREA_PAGE_ROWS = 256                    # (every Tomba! picture GAM is 256 rows: dump_tomba_refs.page_layout)

# Portrait (disc-only players: no SE museum art): Tomba at PORTRAIT_SCALE, laid out so his head sits in the default menu
# crops (HoD Tools nathan_menu_art.CROPS: "face" for the small face, "panel" for the equipment menu); the stage 1
# portrait centred the frame at 8x, so the equipment menu's panel crop showed only a foot (user test 2026-12-07).
# Bank frame 139, the punch pose: the user's pick for the disc portrait (2026-12-14; was frame 0, facing the viewer).
# `work\disc_portrait_frame.py <frame> <out.png>` shows any frame in the crops next to frame 0.
PORTRAIT_FRAME = 139
PORTRAIT_SCALE = 5
PORTRAIT_SIZE = (400, 600)                  # as the HoD Tools test character's
HEAD_SHARE = 0.4                            # the head is the top 40% of the frame (for centring it in the face crop)
# Where the head's centre sits in the face crop, from its top: v3 used the middle (0.5) and the equipment menu cut
# him off at the base of his head, under the panel's frame (user test). 0.2 raises him by 0.3 of the crop (~31 px).
HEAD_IN_FACE_CROP = 0.2

# Menu art from the Tomba! Special Edition's museum (user v54: the select screen should show real artwork, not the
# idle sprite). museum.pak is a plain zip of the SE's gallery PNGs; Tomba_008-color is Tomba swinging his
# blackjack at the viewer (1832x1147 on white; manifest 55, user; Tomba_002-color, the shrug, until then). A disc-only player has no museum: the sprite portrait above is used then.
MUSEUM_PAK = os.path.join("assets", "museum", "museum.pak")       # (relative to the SE's game folder)
MENU_ART_ENTRY = "OfficialArtwork/Tomba/Tomba_008-color.png"
MENU_ART_HEIGHT = 800               # downscaled from 1130 (trimmed): the menus' largest use is 704 px wide, this is 1291
# The art is padded with transparency, MENU_ART_PAD of its width on each side: the panel and face crops can then reach
# past the picture (Tomba stands at its right edge). Crops are fractions of the padded image, tuned by eye against Simon's
# four textures (`work\menu_art_preview.py out.png "art.png@face@panel"`, 2026-12-13; `work\run_menu_recipe.py` runs the real recipe): select = the whole picture, ball
# and all; panel = Tomba alone from his forearm to his back fist, hair to belt, inside the equipment frame (the recipe
# shows x 32-297 of its 320 px); face = the head centred in the round HUD face.
MENU_ART_PAD = 0.5
# Transparent rows above the picture, so that the select screen shows it at the bottom of the figure box (manifest 56, user:
# it sat too high). The recipe fits the select crop into Simon's 520x503 box at its TOP, and this wide picture is only 322
# rows there: (503 - 322) rows at 1291 / 520 picture px each = 449. (225 would centre it.) The status art is fitted by its
# width and sits at the bottom already: not changed by this. `work\select_art_height.py` prints both boxes.
MENU_ART_HEADROOM = 449


def menu_art_crop(left, top, right, bottom):
    """A crop given as fractions of the picture without its headroom, as fractions of the canvas with it."""
    rows = MENU_ART_HEADROOM + MENU_ART_HEIGHT
    down = lambda y: round((MENU_ART_HEADROOM + y * MENU_ART_HEIGHT) / rows, 6)
    return [left, down(top), right, down(bottom)]


MENU_ART_CROPS = {"select": [0.25, 0.0, 0.75, 1.0],                   # (headroom and all: that is what lowers it)
                  "panel": menu_art_crop(0.5328, 0.1142, 0.7668, 0.6805),
                  "face": menu_art_crop(0.5794, 0.2336, 0.7029, 0.6319)}


def parts_with_tail(rec):
    """(hitboxes, [(x, y, page, u, v, w, h, flags, 6-byte tail)]) of a frame record."""
    nh, np_ = struct.unpack_from(">HH", rec, 39)
    boxes = [struct.unpack_from(">hhhh", rec, 45 + 8 * k) for k in range(nh)]
    at = 45 + 8 * nh
    parts = [struct.unpack_from(">hhHHHHHH", rec, at + 22 * k) + (rec[at + 22 * k + 16:at + 22 * k + 22],)
             for k in range(np_)]
    return boxes, parts


def dive_attack_box(box):
    """A dive kick's attack box (x, y, w, h) at DIVE_ATTACK_AREA times its area, same centre (to the pixel)."""
    x, y, w, h = box
    side = math.sqrt(DIVE_ATTACK_AREA)
    new_w, new_h = round(w * side), round(h * side)
    return x - (new_w - w) // 2, y - (new_h - h) // 2, new_w, new_h


def slide_boxes(boxes):
    """A slide record's boxes with the attack box (box 1) SLIDE_ATTACK_UP px taller at the top."""
    if len(boxes) != 2 or boxes[1] != SLIDE_SIMON_ATTACK:
        raise SystemExit("Simon's slide has boxes %s, not the known ones" % (boxes,))
    x, y, w, h = boxes[1]
    return [boxes[0], (x, y - SLIDE_ATTACK_UP, w, h + SLIDE_ATTACK_UP)]


def frame_id(f):
    """(bank index, degrees) of a TOMBA_ANIMS frame (a bank index alone = not turned)."""
    return f if isinstance(f, tuple) else (f, 0)


def tomba_frames(tomba):
    """({(bank index, degrees): (tw, th, pixels, x, y)} of every frame the mod uses (pants pixels carry
    tomba_bank.PANTS_FLAG), [body colours per choice], [pants colours per choice])."""
    import tomba_bank
    bank, _colours = tomba_bank.load(tomba)
    used = sorted({frame_id(DEFAULT_FRAME), frame_id(PORTRAIT_FRAME)} |
                  {frame_id(f) for steps in TOMBA_ANIMS.values() for f, _d in steps} |
                  {frame_id(k) for k in pose_frames()} | {frame_id(SLIDE_DOWNHILL_FRAME), frame_id(DIVE_LAND_FRAME)} |
                  {frame_id(k) for k in HEAVY_FRAMES + REST_FRAMES})
    def bank_frame(k):                     # (a mirror_key: the bank frame mirrored)
        if k >= MIRROR_KEY_BASE:
            return tomba_bank.mirrored(tomba_bank.frame(bank, k - MIRROR_KEY_BASE))
        return tomba_bank.frame(bank, k)
    frames = {(k, deg): tomba_bank.rotated(bank_frame(k), deg) for k, deg in used}
    for k, mirror in HANG_POSES:
        fr = tomba_bank.frame(bank, k)
        if mirror:
            fr = tomba_bank.mirrored(fr)
        hx, hy = hang_hand(k, mirror)
        for deg in hang_angles():
            tw, th, px, x, y = tomba_bank.rotated(fr, deg, about=(hx, hy))
            frames[(hang_key(k, mirror), deg)] = (tw, th, px, x - hx, y - (hy - HANG_HAND_Y))
    walk_frames = {f for f, _n in WALK_CYCLE}
    for (k, deg), (tw, th, px, x, y) in list(frames.items()):
        if k == 71:
            frames[(k, deg)] = (tw, th, px, x + DIVE_SHIFT[0], y + DIVE_SHIFT[1])
        elif k in walk_frames:
            frames[(k, deg)] = (tw, th, px, x, y - walk_lift(frames[(k, deg)]))
    for k in list(FLOOR_POSES) + list(SLIDE_FRAMES) + list(GROUND_FRAMES):
        tw, th, px, x, y = frames[(k, 0)]
        floor_drop_of[k] = floor_drop(frames[(k, 0)])
        frames[(k, 0)] = (tw, th, px, x + REST_SHIFT.get(k, 0), y + floor_drop_of[k])
    nod_legs_still(frames)
    check_rest_legs(frames)
    frames[frame_id(HUD_KEY)] = upper_body(frames[frame_id(IDLE_FRAME)])
    clut = tomba_disc.TombaDisc(tomba).gam("/AREA00/CLUT01.GAM")
    body = [tomba_disc.ps1_colours(clut, r) for r in BODY_CLUT_ROWS]
    pants = [tomba_disc.ps1_colours(clut, r) for r in PANTS_CLUT_ROWS]
    return frames, body, pants


def frame_dots(fr):
    """{(x, y): pixel value} of a frame (tw, th, pixels, x, y), clear pixels left out."""
    tw, _th, px, x, y = fr
    return {(x + i % tw, y + i // tw): v for i, v in enumerate(px) if v}


def nod_legs_still(frames):
    """Manifest 61: gives every picture of the nod the same legs (NOD_LEGS_OF's). 272 is 271 with what is above the
    legs 1 px lower (its belt row goes behind them)."""
    legs = {at: v for at, v in frame_dots(frames[(NOD_LEGS_OF, 0)]).items() if at[1] >= NOD_LEGS_TOP}
    above = {}
    for k in NOD_FRAMES:
        source, lower = (271, 1) if k == 272 else (k, 0)
        above[k] = {(x, y + lower): v for (x, y), v in frame_dots(frames[(source, 0)]).items()
                    if y + lower < NOD_LEGS_TOP}
    for k in NOD_FRAMES:
        dots = {**above[k], **legs}
        left, top = min(x for x, _ in dots), min(y for _, y in dots)
        tw, th = max(x for x, _ in dots) - left + 1, max(y for _, y in dots) - top + 1
        # (the pixels keep the kind of sequence tomba_bank gives)
        px = type(frames[(k, 0)][2])(dots.get((left + i % tw, top + i // tw), 0) for i in range(tw * th))
        frames[(k, 0)] = (tw, th, px, left, top)


def check_rest_legs(frames):
    """The nod's pictures have the same legs, pixel for pixel, and their bodies still differ (manifest 61, user: his
    legs moved during the nod)."""
    legs, bodies = set(), set()
    for k in NOD_FRAMES:
        dots = frame_dots(frames[(k, 0)])
        legs.add(frozenset(d for d in dots.items() if d[0][1] >= NOD_LEGS_TOP))
        bodies.add(frozenset(d for d in dots.items() if d[0][1] < NOD_LEGS_TOP))
    if len(legs) != 1 or len(bodies) != len(NOD_FRAMES):
        raise SystemExit("idle legs: %d kinds of legs, %d bodies in the nod" % (len(legs), len(bodies)))


def shrunk(fr, n):
    """A frame (tw, th, pixels, x, y) at 1/n size: each n x n block becomes its most common opaque value when at
    least half the block is opaque (ties: the value seen first, so the outline's top-left wins), else clear. Values
    stay palette slots (pants keep tomba_bank.PANTS_FLAG), so the colour choices still recolour it. The feet stay on
    the origin line: the bottom edge (y + th) is divided as well."""
    tw, th, px, x, y = fr
    sw, sh = -(-tw // n), -(-th // n)
    out = []
    for by in range(sh):
        for bx in range(sw):
            block = [px[yy * tw + xx] for yy in range(by * n, min(by * n + n, th))
                     for xx in range(bx * n, min(bx * n + n, tw))]
            opaque = [v for v in block if v]
            out.append(max(opaque, key=lambda v, o=opaque: (o.count(v), -o.index(v)))
                       if 2 * len(opaque) >= n * n else 0)
    bottom = -(-(y + th) // n)          # (ceil: a frame ending at -1 still ends at -1 or 0)
    return sw, sh, out, x // n, bottom - sh


def upper_body(fr):
    """The party-box pose: the idle's head and chest zoomed to HUD_ZOOM, in the rectangle the idle at 1/HUD_SHRINK
    would take (so it fits the box like Simon's record). The window starts at the frame's top row and is centred on
    his head (the opaque columns of the top HEAD_SHARE of the frame)."""
    tw, th, px, _x, _y = fr
    sw, sh, _px, spot_x, spot_y = shrunk(fr, HUD_SHRINK)
    num, den = HUD_ZOOM
    ww, wh = min(tw, sw * den // num), min(th, sh * den // num)
    head = [i % tw for i, v in enumerate(px) if v and i // tw < th * HEAD_SHARE]
    left = max(0, min(tw - ww, round(sum(head) / len(head) - ww / 2)))
    out = []
    for oy in range(sh):
        for ox in range(sw):
            rows = range(oy * wh // sh, max(oy * wh // sh + 1, (oy + 1) * wh // sh))
            cols = range(left + ox * ww // sw, left + max(ox * ww // sw + 1, (ox + 1) * ww // sw))
            block = [px[yy * tw + xx] for yy in rows for xx in cols]
            opaque = [v for v in block if v]
            out.append(max(opaque, key=lambda v, o=opaque: (o.count(v), -o.index(v)))
                       if 2 * len(opaque) >= len(block) else 0)
    return sw, sh, out, spot_x, spot_y


def walk_lift(fr):
    """px to raise a walk frame so its eyes sit within WALK_HEAD_SLACK of WALK_EYE_BOTTOM (0 if no eye shows)."""
    import tomba_bank
    tw, _th, px, _x, y = fr
    eye = [i // tw + y for i, v in enumerate(px) if v in tomba_bank.EYE]
    if not eye:
        return 0
    return max(0, max(eye) - WALK_EYE_BOTTOM - WALK_HEAD_SLACK)


def hang_key(k, mirror):
    """tomba_frames' key of a hanging pose (its turns share it)."""
    return HANG_KEY_BASE + k + (HANG_MIRROR_KEY if mirror else 0)


def hang_hand(k, mirror):
    """The hand point of a hanging pose; a mirrored copy's pixel column x lands on -1 - x (tomba_bank.mirrored)."""
    hx, hy = HAND[k]
    return (-1 - hx, hy) if mirror else (hx, hy)


def hang_angles():
    """The turns (degrees clockwise, facing right) of the hanging poses."""
    return list(range(-HANG_MAX, HANG_MAX + 1, HANG_STEP))


def pose_frames():
    """Every bank frame POSES names."""
    out = set()
    for stances in POSES.values():
        for aims in stances.values():
            for v in aims.values():
                out |= set(v) if isinstance(v, list) else {v}
    return sorted(out)


def rope_pose_frames():
    """Every bank frame of POSES' crouched poses (the ones shown on the rope)."""
    out = set()
    for stances in POSES.values():
        for v in stances["crouch"].values():
            out |= set(v) if isinstance(v, list) else {v}
    return sorted(out)


def eye_row(fr):
    """The mean row of a frame's eye-white pixels, px from its origin (y down)."""
    import tomba_bank
    tw, _th, px, _x, y = fr
    rows = [i // tw + y for i, v in enumerate(px) if v == tomba_bank.EYE[0]]
    if not rows:
        raise SystemExit("a rope pose shows no eye white: its head height cannot be matched")
    return sum(rows) / len(rows)


def rope_lift(frames, k):
    """px to raise crouched pose k on the rope so its eyes are level with the resting hang pose's."""
    return round(eye_row(frames[(k, 0)]) - eye_row(frames[(hang_key(ROPE_HEAD_FRAME, False), 0)]))


floor_drop_of = {}      # bank frame -> px dropped (tomba_frames fills it; lua_art moves the hand points with it)


def floor_drop(fr):
    """px to move a frame down so its lowest pixel row sits on the floor row (y -1)."""
    _tw, th, _px, _x, y = fr
    return max(0, -1 - (y + th - 1))


def blackjack_art(tomba):
    """({part name: (w, h, 4bpp pixel values, x, y, palette name)}, {palette name: 16 colours}): the parts cut from
    the blackjack and grapple TIMs, plus the disc cut from the effect page."""
    disc_files = tomba_disc.TombaDisc(tomba)
    data = disc_files.gam(BLACKJACK_CONTAINER)
    count = struct.unpack_from("<I", data, 0)[0] // 4          # (the offset table: its first offset is its size)
    offsets = list(struct.unpack_from("<%dI" % count, data, 0)) + [len(data)]
    chunks = [tomba_disc.gam_unpack(data[a:b]) if data[a:a + 3] == b"GAM" else data[a:b]
              for a, b in zip(offsets, offsets[1:]) if a < b]
    tims = [c for c in chunks if c[:4] == b"\x10\x00\x00\x00"]
    parts = {}
    bj_colours = tim_parts(tims, BLACKJACK_TIM, BLACKJACK_CLUT_ROW, BLACKJACK_PARTS, "blackjack", parts)
    grapple_colours = tim_parts(tims, GRAPPLE_TIM, GRAPPLE_CLUT_ROW, GRAPPLE_PARTS, "grapple", parts)
    gj_colours = tim_parts(tims, GRAPPLEJACK_TIM, GRAPPLEJACK_CLUT_ROW, GRAPPLEJACK_PARTS, "grapplejack", parts)
    icons = disc_files.read(RANG_PAGE)
    icons = tomba_disc.gam_unpack(icons) if icons[:4] == b"GAM\x00" else icons
    icon_stride = len(icons) // RANG_PAGE_ROWS
    for name, ((bx, by, bw, bh), palette) in RANG_PARTS.items():
        px = [icons[(by + y) * icon_stride + (bx + x) // 2] >> (4 * ((bx + x) & 1)) & 15
              for y in range(bh) for x in range(bw)]
        if not any(px):
            raise SystemExit("boomerang part %s is empty on %s" % (name, RANG_PAGE))
        parts[name] = (bw, bh, px, -(bw // 2), -(bh // 2), palette)
    icon_clut = disc_files.read(RANG_PALETTE)
    rang_colours = [0] + list(tomba_disc.ps1_colours(icon_clut, RANG_ROW))[1:16]
    iron_parts, rang_iron_colours = iron_spin_parts(chunks)
    parts.update(iron_parts)
    page = disc_files.gam(DISC_PAGE)
    stride = len(page) // DISC_PAGE_ROWS                        # (bytes per row: two 4-bit pixels a byte)
    dx, dy, dw, dh = DISC_BOX
    disc = [page[(dy + y) * stride + (dx + x) // 2] >> (4 * ((dx + x) & 1)) & 15 for y in range(dh) for x in range(dw)]
    parts["disc"] = (dw, dh, disc, -(dw // 2), -(dh // 2), "disc")
    parts["grapple_disc"] = (dw, dh, disc, -(dw // 2), -(dh // 2), "grapple_disc")
    parts["rang_flame"] = (dw, dh, disc, -(dw // 2), -(dh // 2), "flame")
    for name, (bx, by, bw, bh) in SPARKLE_BOXES.items():
        px = [page[(by + y) * stride + (bx + x) // 2] >> (4 * ((bx + x) & 1)) & 15 for y in range(bh) for x in range(bw)]
        if not any(px):
            raise SystemExit("sparkle part %s is empty on %s" % (name, DISC_PAGE))
        parts[name] = (bw, bh, px, -(bw // 2), -(bh // 2), "sparkle")
    for name, (bx, by, bw, bh) in DUST_BOXES.items():
        px = [page[(by + y) * stride + (bx + x) // 2] >> (4 * ((bx + x) & 1)) & 15 for y in range(bh) for x in range(bw)]
        if not any(px):
            raise SystemExit("dust part %s is empty on %s" % (name, DISC_PAGE))
        parts[name] = (bw, bh, px, -(bw // 2), -(bh // 2), "dust")
    clut = disc_files.gam(DISC_CLUT)
    disc_colours = [0] + list(tomba_disc.ps1_colours(clut, DISC_CLUT_ROW))[1:16]
    grapple_disc_colours = [0] + [blue_twin(c) for c in tomba_disc.ps1_colours(clut, DISC_CLUT_ROW)[1:16]]
    sparkle_colours = [0] + list(tomba_disc.ps1_colours(clut, SPARKLE_CLUT_ROW))[1:16]
    flame_colours = [0] + [fire_colour(c) for c in tomba_disc.ps1_colours(clut, DISC_CLUT_ROW)[1:16]]
    boss_clut = disc_files.gam(PIGBAG_CLUT)
    orange_boxes = {name.replace("pigbag_", "pigbag_orange_"): box for name, box in PIGBAG_BOXES.items()}
    green_boxes = {name.replace("pigbag_", "pigbag_green_"): box for name, box in PIGBAG_BOXES.items()}
    yellow_boxes = {name.replace("pigbag_", "pigbag_yellow_"): box for name, box in PIGBAG_BOXES.items()}
    for page_name, boxes, palette in ((PIGBAG_PAGE, PIGBAG_BOXES, "pigbag"),
                                      (PIGBAG_PAGE, orange_boxes, "pigbag_orange"),
                                      (PIGBAG_PAGE, green_boxes, "pigbag_green"),
                                      (PIGBAG_PAGE, yellow_boxes, "pigbag_yellow")):
        boss_page = disc_files.gam(page_name)
        boss_stride = len(boss_page) // AREA_PAGE_ROWS
        for name, (bx, by, bw, bh) in boxes.items():
            px = [boss_page[(by + y) * boss_stride + (bx + x) // 2] >> (4 * ((bx + x) & 1)) & 15
                  for y in range(bh) for x in range(bw)]
            if not any(px):
                raise SystemExit("pig bag part %s is empty on %s" % (name, page_name))
            parts[name] = (bw, bh, px, -(bw // 2), -(bh // 2), palette)
    pigbag_colours = [0] + list(tomba_disc.ps1_colours(boss_clut, PIGBAG_CLUT_ROW))[1:16]
    pigbag_orange_colours = [0] + list(tomba_disc.ps1_colours(boss_clut, PIGBAG_ORANGE_CLUT_ROW))[1:16]
    pigbag_green_colours = [0] + list(tomba_disc.ps1_colours(boss_clut, PIGBAG_GREEN_CLUT_ROW))[1:16]
    pigbag_yellow_colours = [0] + list(tomba_disc.ps1_colours(boss_clut, PIGBAG_YELLOW_CLUT_ROW))[1:16]
    # manifest 60: the boulder, its chips and their crash dust come from the game's own 3D models and effect page
    # (tomba_rock_model.py); v32: the hit and staff effects are drawn by tomba_fx_art.py
    rock, rock_rgb = tomba_rock_model.rock_parts(disc_files.gam)
    rock_dust, rock_dust_rgb = tomba_rock_model.dust_parts(disc_files.gam)
    parts.update(rock_dust)
    rock_dust_colours = [0] + [ps1_colour(c) for c in rock_dust_rgb[1:]]
    fx, fx_rgb = tomba_fx_art.fx_parts()
    parts.update(rock)
    parts.update(fx)
    meteor, meteor_rgb = tomba_fx_art.meteor_parts()   # (v33 the green bag's meteor)
    parts.update(meteor)
    meteor_colours = [0] + [ps1_colour(c) for c in meteor_rgb[1:]]
    shell, shell_rgb = tomba_fx_art.shell_parts()     # (v36 the yellow bag's seashell, bubbles and puff)
    parts.update(shell)
    shell_colours = [0] + [ps1_colour(c) for c in shell_rgb[1:]]
    wheel, wheel_rgb = tomba_fx_art.wheel_parts()     # (v44 the Lv9 blue bag's spore wheel balls)
    parts.update(wheel)
    wheel_colours = [0] + [ps1_colour(c) for c in wheel_rgb[1:]]
    boulder_colours = [0] + [ps1_colour(c) for c in rock_rgb[1:]]
    fx_colours = [0] + [ps1_colour(c) for c in fx_rgb[1:]]
    dust_colours = [0] + list(tomba_disc.ps1_colours(clut, DUST_CLUT_ROW))[1:16]
    parts.update(spore_parts())
    spore_colours = [0] + [ps1_colour(c) for c in SPORE_COLOURS[1:]]
    spore2_colours = [0] + [ps1_colour(c) for c in SPORE2_COLOURS[1:]]
    return parts, {"pigbag_orange": pigbag_orange_colours, "boulder": boulder_colours, "fx": fx_colours,
                   "rock_dust": rock_dust_colours,
                   "pigbag_green": pigbag_green_colours, "meteor": meteor_colours,
                   "pigbag_yellow": pigbag_yellow_colours, "shell": shell_colours, "wheel": wheel_colours,
                   "dust": dust_colours,
                   "pigbag": pigbag_colours, "spore": spore_colours, "spore2": spore2_colours, "blackjack": bj_colours, "grapple": grapple_colours, "grapplejack": gj_colours, "disc": disc_colours,
                   "grapple_disc": grapple_disc_colours, "sparkle": sparkle_colours, "flame": flame_colours,
                   "boomerang": rang_colours, "boomerang_iron": rang_iron_colours}


def ps1_colour(rgb):
    """(r, g, b) 0-255 -> a PS1 15-bit colour (never 0, which the PS1 draws transparent)."""
    r, g, b = rgb
    return max(1, (r >> 3) | (g >> 3) << 5 | (b >> 3) << 10)


def blue_twin(ps1):
    """A PS1 colour with its green and blue swapped (the green glow disc -> the grapple's blue one; STP bit kept)."""
    r, g, b = ps1 & 31, ps1 >> 5 & 31, ps1 >> 10 & 31
    return (ps1 & 0x8000) | r | b << 5 | g << 10


def fire_colour(ps1):
    """A disc palette colour -> the FLAME_RAMP colour of its lightness (so the glow's bright core turns pale yellow)."""
    r, g, b = (ps1 & 31) / 31, (ps1 >> 5 & 31) / 31, (ps1 >> 10 & 31) / 31
    light = max(r, g, b)
    return ps1_colour(FLAME_RAMP[min(len(FLAME_RAMP) - 1, int(light * len(FLAME_RAMP)))])


def spore_light(dx, dy, radius):
    """How lit a sphere's point is (0-1): its normal against SPORE_LIGHT; None outside the circle."""
    dz2 = radius * radius - dx * dx - dy * dy
    if dz2 < 0:
        return None
    lx, ly, lz = SPORE_LIGHT
    norm = math.sqrt(lx * lx + ly * ly + lz * lz)
    return max(0.0, (dx * lx + dy * ly + math.sqrt(dz2) * lz) / (radius * norm))


def spore_parts():
    """The bag's shots (see SPORE_SIZE): a blue and a lilac spore (palette "spore"), a grey one ("spore2"), each with
    a small burst droplet of its colour (dithered shading), and the white launch flash (palette "spore", a soft disc,
    brightest in the middle, for blend "add")."""
    def spore(n, shades):
        c, radius = (n - 1) / 2, n / 2
        grid = [0] * (n * n)
        for y in range(n):
            for x in range(n):
                lit = spore_light(x - c, y - c, radius)
                if lit is None:
                    continue
                level = 0.12 + 0.88 * lit       # (the unlit bottom keeps the darkest shade, not black)
                dither = (SPORE_DITHER[(y % 4) * 4 + x % 4] + 0.5) / 16
                k = max(0, min(len(shades) - 1, int(level * (len(shades) - 1) + dither)))
                grid[y * n + x] = shades[k]
        return (n, n, grid, -(n // 2), -(n // 2), "spore")
    parts = {"spore_blue": spore(SPORE_SIZE, SPORE_BLUE_SHADES), "spore_lilac": spore(SPORE_SIZE, SPORE_LILAC_SHADES),
             "spore_drop_blue": spore(SPORE_DROP_SIZE, SPORE_BLUE_SHADES),
             "spore_drop_lilac": spore(SPORE_DROP_SIZE, SPORE_LILAC_SHADES)}
    grey, grey_drop = spore(SPORE_SIZE, SPORE_GREY_SHADES), spore(SPORE_DROP_SIZE, SPORE_GREY_SHADES)
    parts["spore_grey"] = grey[:5] + ("spore2",)
    parts["spore_drop_grey"] = grey_drop[:5] + ("spore2",)
    n = SPORE_FLASH_SIZE
    c, radius = (n - 1) / 2, n / 2
    grid = [0] * (n * n)
    for y in range(n):
        for x in range(n):
            r = math.hypot(x - c, y - c) / radius
            if r <= 1:
                k = min(len(SPORE_FLASH_SHADES) - 1, int((1 - r) * len(SPORE_FLASH_SHADES) * 1.3))
                grid[y * n + x] = SPORE_FLASH_SHADES[k]
    parts["spore_flash"] = (n, n, grid, -(n // 2), -(n // 2), "spore")
    return parts


def iron_spin_parts(chunks):
    """The iron boomerang's spin frames (see IRON_MODEL_OFFSET): {"rang_iron_<k>": part}, frame k turned
    k * 90 / IRON_SPIN_FRAMES degrees counter-clockwise on screen (as a positive draw angle turns art), and its
    16 colours (0 clear, 1 outline, then one per brightness level of the model's faces)."""
    faces = tomba_model.parse_model(chunks[IRON_MODEL_CHUNK], IRON_MODEL_OFFSET)
    if len(faces) != IRON_MODEL_FACES:
        raise SystemExit("iron boomerang model at chunk %d +0x%X has %d faces, expected %d"
                         % (IRON_MODEL_CHUNK, IRON_MODEL_OFFSET, len(faces), IRON_MODEL_FACES))
    levels = sorted({tomba_model.face_level(f) for f in faces})
    if len(levels) > 14:
        raise SystemExit("iron boomerang model has %d brightness levels; the palette holds 14" % len(levels))
    index_of = {level: 2 + i for i, level in enumerate(levels)}
    n = IRON_CROSS_SIZE
    scale = (n / 2 - 1.5) / tomba_model.model_radius(faces)      # (a pixel of margin for the outline)
    parts = {}
    for k in range(IRON_SPIN_FRAMES):
        # (a positive model spin turns it clockwise on screen, so the frame's counter-clockwise turn is negated)
        matrix = tomba_model.view_matrix(-k * 90.0 / IRON_SPIN_FRAMES, IRON_TILT)
        grid = tomba_model.outlined(tomba_model.render_levels(faces, matrix, n, scale), 1)
        px = [index_of.get(int(v), int(v)) for v in grid.ravel()]
        parts["rang_iron_%d" % k] = (n, n, px, -(n // 2), -(n // 2), "boomerang_iron")
    colours = [0, ps1_colour(IRON_OUTLINE)]
    colours += [ps1_colour(tuple(min(255, round(c * level / 128)) for c in IRON_SILVER)) for level in levels]
    return parts, colours + [0] * (16 - len(colours))


def tim_parts(tims, index, clut_row, boxes, palette, parts):
    """Cut `boxes` ({name: (sheet x, y, w, h, origin x, y)}) from TIM `index` into `parts` (as blackjack_art gives
    them, palette name `palette`); returns the TIM's 16 colours of CLUT row `clut_row`."""
    tim = tims[index]
    if struct.unpack_from("<I", tim, 4)[0] != 8:
        raise SystemExit("%s TIM %d is not a 4bpp TIM with a CLUT" % (BLACKJACK_CONTAINER, index))
    # TIM: u32 0x10, u32 flags (8 = has CLUT), CLUT block, image block; block = u32 length, u16 x, y, w, h
    clut_len, _cx, _cy, clut_w, clut_h = struct.unpack_from("<I4H", tim, 8)
    clut = struct.unpack_from("<%dH" % (clut_w * clut_h), tim, 20)
    at = 8 + clut_len
    img_len, _ix, _iy, img_w16, _img_h = struct.unpack_from("<I4H", tim, at)
    raw = tim[at + 12:at + img_len]
    width = img_w16 * 4                                         # (4bpp: four pixels per 16-bit VRAM unit)

    def pixel(x, y):
        i = y * width + x
        return raw[i // 2] >> (4 * (i & 1)) & 15

    for name, (sx, sy, w, h, ox, oy) in boxes.items():
        px = [pixel(sx + x, sy + y) for y in range(h) for x in range(w)]
        if not any(px):
            raise SystemExit("%s TIM %d: part %s is empty" % (BLACKJACK_CONTAINER, index, name))
        parts[name] = (w, h, px, -ox, -oy, palette)
        if name.replace("grapple_", "").replace("gj_", "") in SLASH_PARTS:     # (mirrored: column x -> w - 1 - x, the origin with it)
            flipped = [px[y * w + (w - 1 - x)] for y in range(h) for x in range(w)]
            parts[name + "_m"] = (w, h, flipped, -(w - 1 - ox), -oy, palette)
    return list(clut[16 * clut_row:16 * clut_row + 16])


def layers(fr):
    """[(name, w, h, pixels, x, y)]: a frame split into its body and pants images (each trimmed; pants pixels back
    to palette slots 9-13), skipping an empty one."""
    import tomba_bank
    tw, th, px, x, y = fr
    out = []
    for name, keep in (("body", lambda v: v if v < tomba_bank.PANTS_FLAG else 0),
                       ("pants", lambda v: v - tomba_bank.PANTS_FLAG if v >= tomba_bank.PANTS_FLAG else 0)):
        lpx = [keep(v) for v in px]
        if any(lpx):
            x0, y0, lw, lh, tpx = tomba_bank.trimmed(tw, th, lpx)
            out.append((name, lw, lh, tpx, x + x0, y + y0))
    return out


# The weapon parts' palettes, a block of eight rows each (blackjack_art's palette names; in the order their rows are
# taken, so a new one goes last and the earlier ones keep their rows)
PART_PALETTES = ("blackjack", "disc", "grapple", "grapple_disc", "sparkle", "flame", "boomerang", "boomerang_iron",
                 "pigbag", "spore", "spore2", "dust", "pigbag_orange", "boulder", "fx", "pigbag_green", "meteor",
                 "pigbag_yellow", "shell", "grapplejack", "wheel", "rock_dust", "stone_body", "stone_pants")


def greyed(colours):
    """15-bit PS1 colours (5 bits each: red lowest) as greys of the same brightness (Rec. 601 weights). The flag bit
    (0x8000) stays, and so does 0 (clear)."""
    out = []
    for c in colours:
        level = round(0.299 * (c & 31) + 0.587 * (c >> 5 & 31) + 0.114 * (c >> 10 & 31))
        out.append(c & 0x8000 | level << 10 | level << 5 | level)
    return out


def free_palette_rows(doc, rows_total, count, taken=()):
    """First row R with R..R+count-1 clear of every kept Simon part's rows (row + choice), of Tomba's body rows and
    of `taken`."""
    used = {SIMON_BODY_PALETTE}
    for rec in doc.frames:
        used |= {p[7] >> 8 for p in parts_with_tail(rec)[1]}
    blocked = {r + k for r in used for k in range(COLOUR_CHOICES)} | set(taken)
    for r in range(rows_total - count + 1):
        if not blocked & set(range(r, r + count)):
            return r
    raise SystemExit("no free block of %d palette rows in Simon's palette" % count)


def pants_palette_row(doc, rows_total):
    """First block of eight rows for the pants (one per colour choice)."""
    return free_palette_rows(doc, rows_total, COLOUR_CHOICES)


def body_art(read, frames, body_colours, pants_colours, blackjack):
    """{chost file name: bytes}: p_body.opd, Simon's pages, the f_tomba pages and c_tomba.col; and the record
    numbers of the extra frames ({"pose": {bank frame: record}, "part": {part name: record}})."""
    from hodlib import sotn_sprites as ss
    from hodlib.cotm_nathan import pack     # (HoD Tools' shelf packer, the CotM Nathan body's)
    doc = ss.read_opd(read, SIMON_BODY)
    simon_pages = doc.texture_names()
    page_header = read(SIMON_DIR + simon_pages[0])[:ss.CSR_HEADER]
    col_header, entries = ss.col_entries(read(SIMON_DIR + doc.palette))
    top = ss.col_top(col_header)
    pants_row = pants_palette_row(doc, len(entries) // 16)
    for choice in range(COLOUR_CHOICES):    # (Simon's body colourings, replaced: no Simon body part is left)
        for row, colours in ((SIMON_BODY_PALETTE, body_colours), (pants_row, pants_colours)):
            at = 16 * (row + choice)
            entries[at:at + 16] = [ss._bgr15(c, top) for c in colours[choice]]
    # the blackjack's, the disc's and the grapple's rows: a block of eight each, the same colours in all eight, because the game
    # may add the colour choice (0-7) to a part's row when hod.draw draws it too (unverified; the body parts do)
    bj_parts, part_colours = blackjack
    # (manifest 68: the statue, one grey for every colour choice)
    part_colours = dict(part_colours, stone_body=greyed(body_colours[0]), stone_pants=greyed(pants_colours[0]))
    rows_total = len(entries) // 16
    taken = list(range(pants_row, pants_row + COLOUR_CHOICES))
    row_of = {"body": SIMON_BODY_PALETTE, "pants": pants_row}
    for name in PART_PALETTES:   # (in the order added: earlier rows stay)
        colours = part_colours[name]
        # a list of rows (the spore: one colouring per row) fills its own block; 16 colours fill all eight rows
        block = colours if isinstance(colours[0], list) else [colours] * COLOUR_CHOICES
        row = free_palette_rows(doc, rows_total, len(block), taken)
        taken += list(range(row, row + len(block)))
        row_of[name] = row
        for k, row_colours in enumerate(block):
            # a part with fewer than 16 colours (v27 spore: 11) is padded with black: a short slice assignment would
            # shrink the palette below the 4096 entries a .col must hold (v27 build: "short palette file")
            if len(row_colours) > 16:
                raise SystemExit("%s: %d colours, a palette row holds 16" % (name, len(row_colours)))
            row_colours = list(row_colours) + [0] * (16 - len(row_colours))   # (15-bit colour words; 0 = black)
            entries[16 * (row + k):16 * (row + k) + 16] = [ss._bgr15(c, top) for c in row_colours]
    if len(entries) != 16 * rows_total:
        raise SystemExit("the palette has %d entries, not %d" % (len(entries), 16 * rows_total))

    pieces = [(k, layer) for k in sorted(frames) for layer in layers(frames[k])]
    pieces += [(("part", name), (pal, w, h, px, x, y)) for name, (w, h, px, x, y, pal) in sorted(bj_parts.items())]
    positions, npages = pack([(lw + PACK_PADDING, lh + PACK_PADDING) for _k, (_n, lw, lh, _p, _x, _y) in pieces],
                             PAGE_SIZE)
    pages = [[0] * (PAGE_SIZE * PAGE_SIZE) for _ in range(npages)]
    first_page = len(doc.textures)
    part = {k: [] for k, _layer in pieces}
    for (k, (name, lw, lh, px, x, y)), (pg, gx, gy) in zip(pieces, positions):
        for yy in range(lh):
            pages[pg][(gy + yy) * PAGE_SIZE + gx:(gy + yy) * PAGE_SIZE + gx + lw] = px[yy * lw:(yy + 1) * lw]
        part[k].append((x, y, first_page + pg, gx, gy, lw, lh, row_of[name] << 8))
    doc.textures = list(doc.textures) + [ss.texture_entry(TOMBA_PAGE % i) for i in range(npages)]
    doc.palette = TOMBA_COL

    def body_swapped(rec, tomba_parts):
        boxes, parts = parts_with_tail(rec)
        keep = [p for p in parts if p[7] >> 8 != SIMON_BODY_PALETTE]
        return boxes, (tomba_parts + keep if len(keep) != len(parts) else parts), len(keep) != len(parts)

    simon_def = read(SIMON_DEF)
    hud_record = struct.unpack_from(">H", simon_def, DEF_HUD_FRAME_AT)[0]
    if hud_record >= len(doc.frames) or any(f == hud_record for a in doc.anims for f, _d, _t in ss.anim_steps(a)):
        raise SystemExit("Simon's party box frame %d is not a record of its own (another p_simon.opd?)" % hud_record)
    frames_out, changed = [], 0
    for n, rec in enumerate(doc.frames):
        drawn = part[frame_id(HUD_KEY)] if n == hud_record else part[frame_id(DEFAULT_FRAME)]
        boxes, parts, swapped = body_swapped(rec, drawn)
        changed += swapped
        frames_out.append(ss.frame_record(rec[:45], boxes, parts))
    anims = list(doc.anims)
    anim_records = {}
    for a, tomba_steps in sorted(TOMBA_ANIMS.items()):
        simon_steps = ss.anim_steps(anims[a])
        steps = []
        for j, (k, delay) in enumerate(tomba_steps):
            simon_frame, _d, tail = simon_steps[min(j, len(simon_steps) - 1)]
            rec = doc.frames[simon_frame]
            boxes, parts, _ = body_swapped(rec, part[frame_id(k)])   # (Simon's hitboxes and non-body parts stay)
            if a in STONE_SHAKE:           # (his whole picture is the statue: none of it stays)
                grey = {row_of["body"] << 8: row_of["stone_body"] << 8, pants_row << 8: row_of["stone_pants"] << 8}
                parts = [(p[0] + STONE_SHAKE[a][j],) + tuple(p[1:7]) + (grey[p[7]],) for p in part[frame_id(k)]]
            if a in DIVE_ANIMS:
                if len(boxes) != 2 or boxes[1] != DIVE_SIMON_ATTACK[a]:
                    raise SystemExit("Simon's kick (anim %d) has boxes %s, not the known ones" % (a, boxes))
                boxes = [boxes[0], dive_attack_box(boxes[1])]
            elif a == SLIDE_ANIM:
                boxes = slide_boxes(boxes)
            frames_out.append(ss.frame_record(rec[:45], boxes, parts))
            steps.append((len(frames_out) - 1, delay, tail))
        anims[a] = ss.anim_record(anims[a][:39], steps)
        anim_records[a] = [rec for rec, _d, _t in steps]
    # the extra records (no animation plays them: the behaviour draws them): poses with Simon's idle hitboxes, the
    # blackjack's parts with none
    idle_rec = doc.frames[ss.anim_steps(doc.anims[0])[0][0]]
    records = {"pose": {}, "part": {}, "anim": anim_records, "hang": {}, "hud": hud_record,
               "rope": {}, "rope_lift": {}}
    for k in pose_frames():
        boxes, parts, _ = body_swapped(idle_rec, part[frame_id(k)])
        frames_out.append(ss.frame_record(idle_rec[:45], boxes, parts))
        records["pose"][k] = len(frames_out) - 1
    slide_rec = doc.frames[ss.anim_steps(doc.anims[SLIDE_ANIM])[0][0]]   # (Simon's own slide frame: doc.anims is
    boxes, parts, _ = body_swapped(slide_rec, part[frame_id(SLIDE_DOWNHILL_FRAME)])   # still his until the end)
    frames_out.append(ss.frame_record(slide_rec[:45], slide_boxes(boxes), parts))
    records["slide"] = len(frames_out) - 1
    boxes, parts, _ = body_swapped(idle_rec, part[frame_id(DIVE_LAND_FRAME)])
    frames_out.append(ss.frame_record(idle_rec[:45], boxes, parts))
    records["dive_land"] = len(frames_out) - 1
    records["heavy"] = []
    for k in HEAVY_FRAMES:                 # (manifest 49: the heavy landing, drawn by the behaviour)
        boxes, parts, _ = body_swapped(idle_rec, part[frame_id(k)])
        frames_out.append(ss.frame_record(idle_rec[:45], boxes, parts))
        records["heavy"].append(len(frames_out) - 1)
    for k, mirror in HANG_POSES:
        for deg in hang_angles():
            boxes, parts, _ = body_swapped(idle_rec, part[(hang_key(k, mirror), deg)])
            frames_out.append(ss.frame_record(idle_rec[:45], boxes, parts))
            records["hang"][(k, mirror, deg)] = len(frames_out) - 1
    for name in sorted(bj_parts):
        frames_out.append(ss.frame_record(idle_rec[:45], [], part[("part", name)]))
        records["part"][name] = len(frames_out) - 1
    for k in rope_pose_frames():           # (manifest 53: the same pictures, raised; last, so the other numbers stay)
        lift = rope_lift(frames, k)
        raised = [(p[0], p[1] - lift) + tuple(p[2:]) for p in part[frame_id(k)]]
        boxes, parts, _ = body_swapped(idle_rec, raised)
        frames_out.append(ss.frame_record(idle_rec[:45], boxes, parts))
        records["rope"][k], records["rope_lift"][k] = len(frames_out) - 1, lift
    records["rest"] = {}
    for k in REST_FRAMES:                  # (manifest 59: the idle and the laugh; last, as the rope's)
        boxes, parts, _ = body_swapped(idle_rec, part[frame_id(k)])
        frames_out.append(ss.frame_record(idle_rec[:45], boxes, parts))
        records["rest"][k] = len(frames_out) - 1
    doc.frames, doc.anims = frames_out, anims
    files = {"p_body.opd": doc.to_bytes(), TOMBA_COL: ss.col_bytes(col_header, entries)}
    for i, px in enumerate(pages):
        files[TOMBA_PAGE % i] = ss.csr_bytes(page_header, PAGE_SIZE, PAGE_SIZE, px)
    for name in simon_pages:              # Simon's own pages beside the body (the game looks beside the .opd)
        files[name] = read(SIMON_DIR + name)
    ss.OpdDoc(files["p_body.opd"])        # (reads back)
    rows = tuple(row_of[name] for name in PART_PALETTES)
    return files, changed, len(doc.frames), npages, pants_row, rows, records


def lua_art(records, magnes=None):
    """The behaviour script: the ART table (record numbers and hand points, and magnes: the stages' Magnes points,
    magnes_points.points) above tools/tomba_behaviour.lua."""
    pose = records["pose"]

    def by_aim(aims, numbers=pose):
        return "{%s}" % ", ".join("%s = %s" % (aim, "{%s}" % ", ".join(str(numbers[k]) for k in v)
                                               if isinstance(v, list) else numbers[v])
                                  for aim, v in sorted(aims.items()))
    out = ["local ART = {   -- (written by make_tomba_mod.py: p_body.opd frame records; hands in frame px, y down)",
           "  blackjack_item = %d,   -- (the package's weapon row: weapon item base 0x33 + WEAPON_INDEX %d)"
           % (0x33 + WEAPON_INDEX, WEAPON_INDEX)]
    for kind in ("charge", "throw", "catch"):
        stances = ["%s = %s" % (st, by_aim(aims)) for st, aims in sorted(POSES[kind].items())]
        stances.append("rope = %s" % by_aim(POSES[kind]["crouch"], records["rope"]))     # (raised: rope_lift)
        out.append("  %s = {%s}," % (kind, ", ".join(stances)))
    hands = []
    for k in pose_frames():
        hx, hy = HAND[k]
        hands.append("[%d] = {%d, %d}" % (pose[k], hx, hy + floor_drop_of.get(k, 0)))
    for k, rec in sorted(records["rope"].items()):
        hx, hy = HAND[k]
        hands.append("[%d] = {%d, %d}" % (rec, hx, hy + floor_drop_of.get(k, 0) - records["rope_lift"][k]))
    hang = records["hang"]
    for (k, mirror, deg), rec in sorted(hang.items()):  # (re-origined on the hand: tomba_frames)
        hands.append("[%d] = {0, %d}" % (rec, HANG_HAND_Y))
    out.append("  hand = {%s}," % ", ".join(hands))
    # hanging poses: [bank frame, negative for the mirrored copy] = {[degrees clockwise, facing right] = record}
    out.append("  hang = {%s}, hang_step = %d, hang_max = %d," % (", ".join(
        "[%d] = {%s}" % (-k if mirror else k, ", ".join("[%d] = %d" % (deg, hang[(k, mirror, deg)])
                                                        for deg in hang_angles()))
        for k, mirror in HANG_POSES), HANG_STEP, HANG_MAX))
    part = records["part"]
    out.append("  ball = {%s}," % ", ".join(str(part["ball%d" % i]) for i in range(4)))
    out.append("  trail = %d, string_out = %d, string_back = %d, disc = %d, string_length = %d, "
               "string_out_length = %d," % (part["trail"], part["string_out"], part["string_back"], part["disc"],
                                            STRING_LENGTH, STRING_OUT_LENGTH))
    out.append("  slash = {%s}, slash_m = {%s}," % (", ".join(str(part[n]) for n in SLASH_PARTS),
                                                     ", ".join(str(part[n + "_m"]) for n in SLASH_PARTS)))
    out.append("  grapple = {gem = %d, string_out = %d, string_back = %d, disc = %d, trail = %d,"
               % (part["grapple_gem"], part["grapple_string_out"], part["grapple_string_back"],
                  part["grapple_disc"], part["grapple_trail"]))
    out.append("    slash = {%s}, slash_m = {%s}}," % (
        ", ".join(str(part["grapple_" + n]) for n in SLASH_PARTS),
        ", ".join(str(part["grapple_" + n + "_m"]) for n in SLASH_PARTS)))
    out.append("  grapplejack = {head = %d, string_out = %d, string_back = %d, trail = %d,"
               % (part["gj_head"], part["gj_string_out"], part["gj_string_back"], part["gj_trail"]))
    out.append("    slash = {%s}, slash_m = {%s}}," % (
        ", ".join(str(part["gj_" + n]) for n in SLASH_PARTS),
        ", ".join(str(part["gj_" + n + "_m"]) for n in SLASH_PARTS)))
    out.append("  sparkle = {%s}," % ", ".join("%s = %d" % (n[len("sparkle_"):], part[n]) for n in SPARKLE_BOXES))
    out.append("  rang = {wood = %d, stone = %d, iron = %d, flame = %d},"
               % (part["rang_wood"], part["rang_stone"], part["rang_iron_0"], part["rang_flame"]))
    out.append("  rang_iron_spin = {%s},   -- (a quarter turn, counter-clockwise: iron_spin_parts)"
               % ", ".join(str(part["rang_iron_%d" % k]) for k in range(IRON_SPIN_FRAMES)))
    out.append("  pigbag = {closed = %d, open = %d, mouth_x = %d, closed_width = %d, open_height = %d, "
               "spores = {%d, %d, %d}, drops = {%d, %d, %d}, flash = %d},   -- (spores/drops: blue, lilac, grey)"
               % (part["pigbag_closed"], part["pigbag_open"], PIGBAG_MOUTH_X, PIGBAG_BOXES["pigbag_closed"][2],
                  PIGBAG_BOXES["pigbag_open"][3],
                  part["spore_blue"], part["spore_lilac"], part["spore_grey"],
                  part["spore_drop_blue"], part["spore_drop_lilac"], part["spore_drop_grey"], part["spore_flash"]))
    out.append("  pigbag_orange = {closed = %d, open = %d, boulder = {%d}, boulder_size = %d, boulder_draw = %.4f, "
               "chips = {%s}, chip_draw = %.2f,"
               % (part["pigbag_orange_closed"], part["pigbag_orange_open"], part["boulder_0"],
                  tomba_rock_model.ROCK_SIZE, tomba_rock_model.ROCK_SIZE / tomba_rock_model.ROCK_ART,
                  ", ".join(str(part["boulder_chip%d" % k]) for k in range(len(tomba_rock_model.CHIP_VIEWS))),
                  tomba_rock_model.CHIP_DRAW))
    out.append("    flash = %d, burst = %d, specks = %d},   -- (tomba_rock_model: the game's 3D rock, drawn finer than it"
               " shows: x boulder_draw / chip_draw; its crash dust)"
               % (part["rock_flash"], part["rock_burst"], part["rock_specks"]))
    out.append("  pigbag_green = {closed = %d, open = %d, rock = {%s}, rock_size = %d, flame = {%s}, chunks = {%s}},"
               "   -- (tomba_fx_art.meteor_parts: rock turns, flame flicker, red-hot chunks)"
               % (part["pigbag_green_closed"], part["pigbag_green_open"],
                  ", ".join(str(part["meteor_%d" % k]) for k in range(tomba_fx_art.METEOR_ROCK_FRAMES)),
                  tomba_fx_art.METEOR_ROCK_SIZE,
                  ", ".join(str(part["meteor_flame%d" % k]) for k in range(tomba_fx_art.METEOR_FLAME_FRAMES)),
                  ", ".join(str(part["meteor_chunk%d" % k]) for k in range(len(tomba_fx_art.METEOR_CHUNK_SIZES)))))
    out.append("  pigbag_yellow = {closed = %d, open = %d, shell = {%s}, bubbles = {%s}, puffs = {%s}},"
               "   -- (tomba_fx_art.shell_parts: spin frames facing right, bubbles small to big, puff growing)"
               % (part["pigbag_yellow_closed"], part["pigbag_yellow_open"],
                  ", ".join(str(part["shell_%d" % k]) for k in range(tomba_fx_art.SHELL_FRAMES)),
                  ", ".join(str(part["shell_bubble%d" % k]) for k in range(len(tomba_fx_art.BUBBLE_SIZES))),
                  ", ".join(str(part["shell_puff%d" % k]) for k in range(len(tomba_fx_art.PUFF_SIZES)))))
    out.append("  pigbag_wheel = {balls = {%d, %d, %d}, spike = %d, ball_size = %d},"
               "   -- (v44 tomba_fx_art.wheel_parts: blue, yellow, white balls; the green spiky ball)"
               % (part["wheel_blue"], part["wheel_yellow"], part["wheel_white"], part["wheel_spike"],
                  tomba_fx_art.WHEEL_BALL_SIZE))
    out.append("  fx = {%s},   -- (tomba_fx_art.fx_parts: hit ring / star / dash / burst / dot, staff glow /"
               " arc, dust puff)"
               % ", ".join("%s = %d" % (n, part["fx_" + n]) for n in ("ring", "star", "dash", "burst", "dot", "glow",
                                                                     "arc", "puff")))
    out.append("  dust = {%s},   -- (small, big, breaking up)"
               % ", ".join(str(part[n]) for n in ("dust_small", "dust_big", "dust_break")))
    out.append("  slide = {downhill = %d, kick = {%s}},   -- (kick: anim %d's records, 66-67-66)"
               % (records["slide"], ", ".join(str(r) for r in records["anim"][SLIDE_ANIM]), SLIDE_ANIM))
    # v36: crouch = the crouch (anim 2) and stand-up (anim 3, first step) records, frame 50: after a dive kick he
    # lands holding down, so the game crouches him; the behaviour keeps the landing pose over them
    # v45: idle = the idle anim's first record (v45's GETUP used it; v47 fixed the stand-up in TOMBA_ANIMS 3 instead)
    out.append("  dive = {land = %d, idle = %d, kick = {%s}, crouch = {%s}},   -- (kick: anims %s's records, frame "
               "%d; land: frame %d)"
               % (records["dive_land"], records["anim"][0][0], ", ".join(str(r) for a in DIVE_ANIMS for r in records["anim"][a]),
                  ", ".join(str(r) for r in records["anim"][2] + records["anim"][3][:1]),
                  "/".join(str(a) for a in DIVE_ANIMS), TOMBA_ANIMS[DIVE_ANIMS[0]][0][0], DIVE_LAND_FRAME))
    # the frames the game may show while he charges (the behaviour maps them all to the pose at once: a map of only
    # the frame it last saw let each new animation step through for one tick, user test v7)
    anim = records["anim"]

    def frames_of(anim_ids):
        seen = []
        for a in anim_ids:
            seen += [r for r in anim[a] if r not in seen]
        return "{%s}" % ", ".join(str(r) for r in seen)
    out.append("  ground_frames = %s," % frames_of(CHARGE_GROUND_ANIMS))
    out.append("  heavy = {squat = %d, rise = %d},   -- (manifest 49: the heavy landing, frames %d / %d)"
               % (records["heavy"][0], records["heavy"][1], HEAVY_FRAMES[0], HEAVY_FRAMES[1]))
    out.append("  rest = {%s},   -- (manifest 59: the idle and the laugh, by bank frame)"
               % ", ".join("[%d] = %d" % kv for kv in sorted(records["rest"].items())))
    out.append("  air_frames = %s," % frames_of(CHARGE_AIR_ANIMS))
    out.append(magnes_points.lua(magnes or {}))
    out.append("}")
    with open(LUA_SOURCE, encoding="utf-8") as f:
        return ("\n".join(out) + "\n\n" + f.read()).encode("utf-8")


def frame_image(frame, body, pants, scale=1):
    """RGBA image of one trimmed frame in one colour choice (body / pants: 16 colours each)."""
    from PIL import Image
    import tomba_bank
    tw, th, px = frame[:3]
    img = Image.new("RGBA", (tw, th))
    img.putdata([(0, 0, 0, 0) if v == 0 else tomba_bank.colour_of(v, body, pants) for v in px])
    return img.resize((tw * scale, th * scale), Image.NEAREST)


def preview(frames, body, pants, scale=3):
    """Every used frame side by side, feet on one line, each with its bank number (and turn) above it; below, the
    idle frame in each colour choice."""
    from PIL import Image, ImageDraw
    cell, high = 64, 96
    order = sorted(frames)
    img = Image.new("RGBA", (cell * max(len(order), COLOUR_CHOICES), high * 2), (60, 60, 80, 255))
    d = ImageDraw.Draw(img)
    for i, k in enumerate(order):
        x, y = frames[k][3:5]
        img.alpha_composite(frame_image(frames[k], body[0], pants[0]), (i * cell + cell // 2 + x, high - 6 + y))
        d.text((i * cell + 2, 0), "%d" % k[0] + ("/%d" % k[1] if k[1] else ""), fill=(255, 255, 0, 255))
    idle = frames[frame_id(IDLE_FRAME)]
    for c in range(COLOUR_CHOICES):
        img.alpha_composite(frame_image(idle, body[c], pants[c]), (c * cell + cell // 2 + idle[3], 2 * high - 6 +
                                                                   idle[4]))
        d.text((c * cell + 2, high), "colour %d" % c, fill=(255, 255, 0, 255))
    return img.resize((img.width * scale, img.height * scale), Image.NEAREST)


def portrait(frame, body, pants):
    """Select / status portrait: Tomba facing the viewer at PORTRAIT_SCALE on a transparent ground, his head centred
    in the menu's face crop (so the panel crop, which holds the face crop, shows head and shoulders)."""
    from PIL import Image
    from hodlib.nathan_menu_art import CROPS
    pw, ph = PORTRAIT_SIZE
    sprite = frame_image(frame, body, pants, PORTRAIT_SCALE)
    tw, th, px = frame[:3]
    head = [i % tw for i, v in enumerate(px) if v and i // tw < th * HEAD_SHARE]
    head_x = sum(head) / len(head) * PORTRAIT_SCALE
    head_y = th * HEAD_SHARE / 2 * PORTRAIT_SCALE
    fl, ft, fr, fb = CROPS["face"]
    x = round((fl + fr) / 2 * pw - head_x)
    y = round((ft + (fb - ft) * HEAD_IN_FACE_CROP) * ph - head_y)
    x, y = max(0, min(pw - sprite.width, x)), max(0, min(ph - sprite.height, y))
    im = Image.new("RGBA", PORTRAIT_SIZE, (0, 0, 0, 0))
    im.alpha_composite(sprite, (x, y))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def pigbag_icon(tomba, clut_index=PIGBAG_ICON_CLUT, cell=None):
    """Tomba!'s Blue Evil Pig Bag inventory icon as a 16x16 PNG in the game's own CLUT (PIGBAG_ICON_SOURCE), with its
    menu frame (outer 2 px) and the box fill behind the bag (PIGBAG_ICON_FILL reached from the frame) made clear."""
    from PIL import Image
    import tomba_bank
    disc = tomba_disc.TombaDisc(tomba)
    page_name, row, col = PIGBAG_ICON_SOURCE
    if cell:                                        # (v36: each bag colour has its own cell in the set, row 2 cols 7-13)
        row, col = cell
    page = disc.read(page_name)
    clut_file = disc.read(PIGBAG_ICON_CLUT_FILE)
    colours = struct.unpack_from("<16H", clut_file, 32 * clut_index)
    frame_ring = 2
    index = [[(page[(8 + 16 * row + y) * 384 + (520 + 16 * col + x) // 2] >> (4 * (x & 1))) & 15  # (x 520 + 16c is
              for x in range(16)] for y in range(16)]                                              # even: same parity)
    clear = {(x, y) for y in range(16) for x in range(16) if min(x, y, 15 - x, 15 - y) < frame_ring}
    todo = list(clear)
    while todo:                                     # (flood the box fill from the frame; the snout's E/5 are walled in)
        x, y = todo.pop()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < 16 and 0 <= ny < 16 and (nx, ny) not in clear and index[ny][nx] in PIGBAG_ICON_FILL:
                clear.add((nx, ny))
                todo.append((nx, ny))
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y in range(16):
        for x in range(16):
            if (x, y) not in clear and index[y][x]:
                im.putpixel((x, y), tomba_bank.rgba(colours[index[y][x]]))
    if not im.getbbox():
        raise SystemExit("the pig bag icon is empty on %s" % page_name)
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def pigbag_item(read, item=PIGBAG_ITEM, tested_index=PIGBAG_TESTED_INDEX, icon_cell=PIGBAG_ICON_CELL,
                stats=PIGBAG_STATS):
    """A pig bag's item_slots row: the knife's, its icon word naming its sub sheet cell, its stats (bag_stats)."""
    src = read(PIGBAG_FROM)
    if src is None:
        raise SystemExit("the game's %s is not here" % PIGBAG_FROM)
    name, title, desc = item
    return {"uuid": str(uuid.uuid5(uuid.UUID(MOD_UUID), "item/subweapon/tomba-" + name)), "id": "tomba-" + name,
            "kind": "subweapon", "tested_index": tested_index, "from": PIGBAG_FROM,
            "from_sha256": hashlib.sha256(src).hexdigest(), "row": PIGBAG_ROW, "check": PIGBAG_ROW_CHECK,
            "set": [[SUB_MASK_AT, "u32", 0]] + [[at, "u16", icon_cell] for at in SUB_ICON_WORDS] + stats,
            "characters": [{"character": CHAR_UUID}], "shop": shop(name), "text": {"en": [title, desc]}}


# v32 (user test v31: "RB is grapple now, but it shows as blank in the equip screen. I think it should at least say the
# name even if it's not selectable"): the equip screen's RB row is equipment word 12, shown when def +0x2C bit 12 is
# set (HoD Tools HOST_CARDS_RE.md G-c), and it lists souls whose soul type is the RB type (G-b; Nathan's Action cards
# use type 14 and the game's Action icon 23: make_hodmods.CARD_RECORDS). So the RB row gets one soul of its own,
# "Grapple", only he may use; the script equips it in word 12 (EQUIP.stock). It does nothing itself: the script throws
# the grapple on RB whatever word 12 holds. Copied as HoD Tools' familiar cards are (make_hodmods SOUL_SOURCE row 10,
# Aliorumnas, its record zeroed and the needed fields set: +0x10 soul type, +0x30 1 as theirs, +0x34 icon).
# v33 (user test v32: "I can now select RB but it's still blank ... just have it say "Grapple" without letting it be
# selectable. That's what Shanoa does with hers"): Shanoa's def has bit 12 off yet shows Magnes (glyph in word 12,
# SHANOA_TEMPLATE_RE.md), so bit 12 makes the row selectable, not visible. Bit 12 stays off; the row shows word 12's item
# read-only once the soul is owned and equipped (unverified in game).
# v56 (user 2026-12-14: "I still can't see the grapple listed in the RB equip slot"): the v33 read-only row never
# showed. The log shows the soul given and equipped (`tomba equip: ... RB row: item 1781 owned, word 12 was 1781`), so
# v32's blank list was the soul not being owned yet (no give before v46). Bit 12 is on again: the row shows and lists
# the owned "Grapple" soul. The script still throws the grapple on RB whatever word 12 holds.
RB_ROW_BIT = 1 << 12
RB_SOUL_FROM, RB_SOUL_ROW, RB_SOUL_SIZE = "data/player/soulset.dat", 10, 60
RB_SOUL_CHECK = [[0x10, "u16", 3], [0x34, "u16", 22]]   # (the source row: an Enchanted soul, the Enchanted icon)
RB_SOUL_TYPE, RB_SOUL_ICON = 14, 23
RB_SOUL_TESTED_INDEX = 130      # (souls: official 0-89, Nathan 90-110, Alucard's familiars 111-115, CotM 116-118)
RB_SOUL_ITEM = ("rbgrapple", "Grapple", "RB: throw the grapple.\nAlways on RB.")


def rb_soul_item(read):
    src = read(RB_SOUL_FROM)
    if src is None:
        raise SystemExit("the game's %s is not here" % RB_SOUL_FROM)
    name, title, desc = RB_SOUL_ITEM
    return {"uuid": str(uuid.uuid5(uuid.UUID(MOD_UUID), "item/soul/tomba-" + name)), "id": "tomba-" + name,
            "kind": "soul", "tested_index": RB_SOUL_TESTED_INDEX, "from": RB_SOUL_FROM,
            "from_sha256": hashlib.sha256(src).hexdigest(), "row": RB_SOUL_ROW, "check": RB_SOUL_CHECK,
            "fill": [[0x04, RB_SOUL_SIZE, 0]],
            "set": [[0x0C, "u32", 0], [0x10, "u16", RB_SOUL_TYPE], [0x30, "u16", 1], [0x34, "u16", RB_SOUL_ICON]],
            "characters": [{"character": CHAR_UUID}], "text": {"en": [title, desc]}}


def pigbag_icon_overlay(read, files):
    """The item-icon-art overlay (the game's sub icon sheet with the pig bag in its cell), as HoD Tools' own Jump
    Boots overlay is made (make_hodmods.jump_boots_overlay)."""
    from hodlib import resrecipes
    outputs, _inputs = resrecipes.made("item-icon-art", PIGBAG_ICON_PARAMS, None, read, files=files)
    (name, made), = outputs.items()
    target = resrecipes.output("item-icon-art", PIGBAG_ICON_PARAMS, name)[1]
    src = read(target)
    if src is None:
        raise SystemExit("the game's %s is not here" % target)
    return {"id": "pigbag-icon", "target": target,
            "build": {"kind": "item-icon-art", "params": PIGBAG_ICON_PARAMS, "output": name},
            "expect_sha256": hashlib.sha256(src).hexdigest(), "sha256": hashlib.sha256(made).hexdigest()}


# v27: the weapons keep the host whip row's attack (user, v26 test: "Have all the new weapons mimic the old simon whip ATK
# stats for now"). HoD Tools' HOST_UTILITY_FILL (hodlib/recipes.py) zeroes table-row 0x12..0x29, which holds the start
# and max ATK at 0x20/0x22 (Simon's whip, dlc:15 weaponset_dlc15.dat row 0: 10 and 60; work/probe_whip_row_stats.py).
# This fill is the same with those four bytes left alone; the rest of that span stays zeroed as before.
WEAPON_ATK_AT, WEAPON_ATK_LEN = 0x20, 4
ITEM_FILL_KEEP_ATK = [[0x0C, 4, 0], [0x12, WEAPON_ATK_AT - 0x12, 0], [WEAPON_ATK_AT + WEAPON_ATK_LEN,
                      0x12 + 0x18 - (WEAPON_ATK_AT + WEAPON_ATK_LEN), 0], [0x44, 0x10, 0], [0x54, 0x40, 0xFF]]

# v67: the rows' weapon kind is "thrown" (12), not the whip's 17 they are copied from. Boss Astarte measures a player's
# weapon by its swing sprite with no null check (sub_8225F0A8), and these rows have no sprite, so the game crashed
# (NOTES/crash-astarte-charm.md). For kind 12 that function takes the game's own default reach before it looks for a
# sprite. Kind = u32 at table-row 0x08 (getter sub_8246C700: record +4); the low half is enough. The item scripts don't
# read it; the game's other uses found are shield tests (14) and the menus' weapon type.
WEAPON_KIND_AT, KIND_WHIP, KIND_THROWN = 0x0A, 17, 12

# v27: sold in the shop from the start so a new player can get them (user, v26 test). HoD Tools item_slots "shop"
# (0.6.0+, docs/HODMOD_REFERENCE_FOR_AI.md): the game sells an item back for a quarter of the price. Prices follow the
# kinds' order (wood < stone < iron); the grapple sits between wood and stone.
SHOP_PRICES = {"wood": 100, "grapple": 500, "stone": 1000, "iron": 3000, "pigbag": 1500, "orangebag": 2000, "greenbag": 2500,
               "yellowbag": 3000}


def shop(name):
    return {"price": SHOP_PRICES[name], "unlock": "always"}


def tomba_items(t):
    """The item_slots weapons (TOMBA_ITEMS): each a copy of the host template's weapon row as a utility row (no stats
    or sprites, but the whip's attack kept: ITEM_FILL_KEEP_ATK), its kind "thrown" (WEAPON_KIND_AT), its mask cleared so only the seats named in
    "characters" (his) may use it, sold in the shop (SHOP_PRICES). The script's X/Y actions come from the item."""
    from charhost import template as T
    w = T.equipment(t)["weapon"]
    mask_at = T.WEAPON_ROW[3]   # (the weapon row's character mask, table-row offset 0x38)
    return [{"uuid": str(uuid.uuid5(uuid.UUID(MOD_UUID), "item/weapon/tomba-" + name)), "id": "tomba-" + name,
             "kind": "weapon", "tested_index": ITEM_TESTED_FIRST + k,
             "from": w["from"], "from_sha256": w["sha256"], "row": w["row"],
             "check": [[mask_at, "u32", w["mask"]], [WEAPON_KIND_AT, "u16", KIND_WHIP]], "fill": ITEM_FILL_KEEP_ATK,
             "set": [[mask_at, "u32", 0], [WEAPON_KIND_AT, "u16", KIND_THROWN]],
             "characters": [{"character": CHAR_UUID}], "shop": shop(name), "text": {"en": [title, desc]}}
            for k, (name, title, desc) in enumerate(TOMBA_ITEMS)]


def manifest(read, exe_sha256, files, menu_art=False):
    import make_hodmods
    from charhost import equipment, template as T
    t = T.load("simon")
    fields = dict(equipment.def_fields(t, WEAPON_INDEX))
    fields.update({name: group << 16 for name, (group, _text) in CHARACTER_TEXT.items()})   # index 0 of each group
    items = tomba_items(t)
    pigbag = pigbag_item(read)
    pigbag_orange = pigbag_item(read, PIGBAG_ORANGE_ITEM, PIGBAG_ORANGE_TESTED_INDEX, PIGBAG_ORANGE_ICON_CELL,
                                 PIGBAG_ORANGE_STATS)
    pigbag_green = pigbag_item(read, PIGBAG_GREEN_ITEM, PIGBAG_GREEN_TESTED_INDEX, PIGBAG_GREEN_ICON_CELL,
                                PIGBAG_GREEN_STATS)
    pigbag_yellow = pigbag_item(read, PIGBAG_YELLOW_ITEM, PIGBAG_YELLOW_TESTED_INDEX, PIGBAG_YELLOW_ICON_CELL,
                                 PIGBAG_YELLOW_STATS)
    rb_soul = rb_soul_item(read)
    # (v44) The blackjack's ATK grows with mastery like Simon's whip: the game's basic weapon growth (8245D178,
    # debug-menu.md "Basic weapon growth") scales the weapon row's ATK 10 -> 60 by the sum of the mastery levels of the
    # def's collection list (mode 2) over count*9. The clone kept Simon's five sub-weapons, which Tomba never owns, so
    # it stayed at 10; the list is now his four pig bags (all at Lv9 = 60, as Simon's whip with all five subs).
    # Item references (HoD Tools after 0.7.3, HODMOD_REFERENCE "A character's starting items"): the loader puts in
    # the numbers the bags get at each start, so another mod's sub-weapons moving them can't leave the list stale.
    bags = (pigbag, pigbag_orange, pigbag_green, pigbag_yellow)
    fields["collection_mode"] = 2       # (2 = mastery level per skill; Simon's own value)
    fields["collection_count"] = len(bags)
    for n, bag in enumerate(bags):
        fields["collection_%d" % n] = {"item": bag["uuid"], "as": "id"}
    fields["collection_4"] = 0          # (past the count: not read, cleared so no Simon sub-weapon id is left)
    make = {DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": SEAT, "fields": fields,
                                                  "bits": [[0x2C, "u16", DEF_ROW_BITS | RB_ROW_BIT, 0]],
                                                  "text_ids": sorted(int(t["def"]["fields"][n]["offset"], 16)
                                                                       for n in CHARACTER_TEXT)}},
            "data/menu/": menu_recipe(menu_art)}
    make.update(equipment.package_make(t, SEAT, WEAPON_INDEX, BUILT, {
        "en": ["Blackjack", "Tomba's ball on a string. Hold\nattack to charge, release to throw."]}))
    banks = [r for rel, r in make.items() if r["kind"] == "text-bank"]
    if not banks:
        raise SystemExit("HoD Tools' package_make made no text bank: the character's name has nowhere to go")
    for r in banks:      # (English in every language for now)
        r["params"]["strings"] += [[group, {"text": text}] for group, text in CHARACTER_TEXT.values()]
    m = {"format": "hodmod", "format_version": 1, "uuid": MOD_UUID, "id": "tomba", "version": MANIFEST_VERSION,
         "title": "Tomba (stage 6: blackjack and grapple)",
         "summary": "Tomba from Tomba! as a character on the Simon host, seat 12. Stage 4: his blackjack (tap or "
                    "hold attack, aim forward, diagonal or up), Tomba's own stand, walk, crouch, jump, fall, hit "
                    "and death frames from your own Tomba! disc, his game's pants colours as the colour choices. "
                    "Built on this PC; never share it.",
         "author": "HoD workspace",
         "needs": ["packages", "behaviour", "file-overlay", "table-edit", "item-slots", "sprite-edit"],
         # Wrexxial v0.6.0 (what HoD Tools' proxy knows), plus this PC's own HarmonyRecomp build by its hash: a source
         # build has no release tag, so hodmod.Exe names it None and the Mod Loader refuses a behaviour mod on it
         # ("made for Wrexxial v0.6.0 only") unless the mod lists that hash. The hash changes with every game rebuild:
         # build this mod again after one.
         "builds": [{"name": n, "family": "wrexxial", "tested": False}
                    for n in (make_hodmods.WREXXIAL_060, make_hodmods.WREXXIAL_060_SETUP)] + [
                   {"name": "wrexxial-local-" + exe_sha256[:8], "family": "wrexxial", "sha256": exe_sha256,
                    "tested": False}],
         "characters": [{"uuid": CHAR_UUID, "name": "Tomba", "seat": SEAT, "package": PKG, "def": DEF}],
         "packages": [{"id": PKG, "uuid": PKG_UUID, "title": "Tomba", "built_package": BUILT,
                       "seat_names": True, "make": make}],
         "item_slots": items + [pigbag, pigbag_orange, pigbag_green, pigbag_yellow, rb_soul],
         "behaviour": {"api": 1, "scripts": [{"id": "tomba", "lua": SCRIPT}], "families": ["wrexxial"],
                       "items": dict({name: {"item": it["uuid"]} for (name, _t, _d), it in zip(TOMBA_ITEMS, items)},
                                     **{PIGBAG_ITEM[0]: {"item": pigbag["uuid"]},
                                        PIGBAG_ORANGE_ITEM[0]: {"item": pigbag_orange["uuid"]},
                                        PIGBAG_GREEN_ITEM[0]: {"item": pigbag_green["uuid"]},
                                        PIGBAG_YELLOW_ITEM[0]: {"item": pigbag_yellow["uuid"]},
                                        RB_SOUL_ITEM[0]: {"item": rb_soul["uuid"]}}),
                       "characters": {"tomba": {"character": CHAR_UUID, "host": "simon", "scripts": ["tomba"]}}},
         # manifest 68 (user 2026-12-18: "maybe it's time to remove his ability to use simons subweapons by default"):
         # not Simon's subweapon rows (the base five and the DLC five, his two sets); the guard sets stay his
         "overlays": [o for o in equipment.bits_overlays(t, CHAR_UUID, SEAT, read)
                      if "subweaponset" not in o["id"]] + [pigbag_icon_overlay(read, files)]}
    return m


def museum_art(tomba):
    """The SE's official Tomba art as the menu portrait (PNG bytes, transparent ground, padded), or None when this
    copy of Tomba! has no museum (a disc image or a folder without assets/museum)."""
    import zipfile
    from PIL import Image
    from hodlib.nathan_menu_art import _load_art     # (cuts the white ground out as the recipe would)
    folder = os.path.dirname(os.path.dirname(os.path.dirname(tomba))) if os.path.isfile(tomba) else tomba
    pak = os.path.join(folder, MUSEUM_PAK)           # (for the .car: <SE>/assets/data/t_data_u.car -> <SE>)
    if not os.path.isfile(pak):
        return None
    try:
        with zipfile.ZipFile(pak) as z:
            data = z.read(MENU_ART_ENTRY)
    except (zipfile.BadZipFile, KeyError, OSError):
        return None
    im = _load_art(data)
    im = im.crop(im.getbbox())
    im = im.resize((round(im.width * MENU_ART_HEIGHT / im.height), MENU_ART_HEIGHT), Image.LANCZOS)
    pad = round(im.width * MENU_ART_PAD)
    canvas = Image.new("RGBA", (im.width + 2 * pad, MENU_ART_HEADROOM + im.height), (0, 0, 0, 0))
    canvas.alpha_composite(im, (pad, MENU_ART_HEADROOM))
    # The recipe trims fully transparent edges off: one pixel of alpha 1 of 255 (not visible) keeps the headroom.
    canvas.putpixel((canvas.width // 2, 0), (0, 0, 0, 1))
    out = io.BytesIO()
    canvas.save(out, "PNG", optimize=True)
    return out.getvalue()


def menu_recipe(art):
    """The data/menu/ recipe: the SE art with its own crops, or the sprite portrait with nathan-menu-art's."""
    if art:
        return {"kind": "character-menu-art", "params": {"files": {"portrait.png": PORTRAIT}, "reference": "dlc:15",
                                                         "slot": 9, "seat": SEAT, "crops": MENU_ART_CROPS}}
    return {"kind": "nathan-menu-art", "params": {"files": {"nathan_menu_art.png": PORTRAIT}, "seat": SEAT}}


def build(tomba, exe, content):
    import make_hodmods
    from charhost import make_test_character
    from hodlib import hodmod
    frames, body, pants = tomba_frames(tomba)
    read, _stack = make_hodmods.glyph_reader(exe, content=content)
    if read(SIMON_BODY) is None:
        raise SystemExit("Simon's DLC (package 15) is needed: %s is not in this game" % SIMON_BODY)
    weapon_art = blackjack_art(tomba)
    art, changed, total, npages, pants_row, bj_row, records = body_art(read, frames, body, pants, weapon_art)
    # the stages' Magnes points from the player's own stage files (base game, installed DLC, and the workspace's DLC
    # packages when present): user v20, the game registers them once, so the script cannot see them through
    # hod.collision_boxes
    magnes = magnes_points.points(read, magnes_points.DEFAULT_DLC, content)
    if not magnes:
        raise SystemExit("no Magnes points found in the stage files: the grapple's Magnes hooking needs them")
    menu_art = museum_art(tomba)     # (the SE's official art for the menus; the sprite portrait without a museum)
    files = {SCRIPT: lua_art(records, magnes),
             PORTRAIT: menu_art or portrait(frames[frame_id(PORTRAIT_FRAME)], body[0], pants[0]),
             PIGBAG_ICON: pigbag_icon(tomba),
             PIGBAG_ORANGE_ICON: pigbag_icon(tomba, PIGBAG_ICON_CELLS["orange"][1], PIGBAG_ICON_CELLS["orange"][0]),
             PIGBAG_GREEN_ICON: pigbag_icon(tomba, PIGBAG_ICON_CELLS["green"][1], PIGBAG_ICON_CELLS["green"][0]),
             PIGBAG_YELLOW_ICON: pigbag_icon(tomba, PIGBAG_ICON_CELLS["yellow"][1], PIGBAG_ICON_CELLS["yellow"][0])}
    for name, data in art.items():
        files["files/packages/%s/%s%s" % (PKG, CHOST, name)] = data
    # Simon's voice banks (VX_CH / VXJ_CH: the game loads them for the seat), with Tomba's own sound effects
    # (tomba_sounds.py) added to each: hod.sound finds the cues there (a bank of the mod's own via hod.sound_bank
    # is never found: NOTES tomba-grapple.md "v16/v17 test and v18 build")
    import tomba_sounds
    own = tomba_sounds.bank(tomba)
    banks = {}
    for src, dst in make_test_character.MODS["simon"]["stand_ins"].items():
        if "/sound/" in dst:
            b = read(src)
            if b is None:
                raise SystemExit("%s is not in this game" % src)
            banks[dst] = b
    for dst in [d for d in banks if d.endswith(".xsb")]:
        xwb = dst[:-4] + ".xwb"
        if xwb not in banks:
            raise SystemExit("%s has no wave bank among Simon's stand-ins" % dst)
        banks[dst], banks[xwb] = tomba_sounds.into_voice_bank(banks[dst], banks[xwb], own)
    for dst, b in banks.items():
        files["files/packages/%s/%s" % (PKG, dst)] = b
    exe_sha256 = hodmod.identify(exe)["sha256"]
    report = ("menu art: %s; " % ("the SE museum's " + MENU_ART_ENTRY if menu_art else "the sprite portrait (no SE museum)")) + \
        ("%d Tomba frames on %d page(s); %d animations re-strung; %d of the other Simon frames draw frame %d; "
              "pants palette rows %d-%d; part palette rows %s (+0-7 each); "
              "%d frame records, "
              "extra %d-%d"
              % (len(frames), npages, len(TOMBA_ANIMS), changed, DEFAULT_FRAME, pants_row,
                 pants_row + COLOUR_CHOICES - 1,
                 ", ".join("%s %d" % (n, r) for n, r in zip(PART_PALETTES, bj_row)), total,
                 min(records["pose"].values()), max(records["part"].values())))
    return hodmod.build_patch(manifest(read, exe_sha256, files, bool(menu_art)), files), (frames, body, pants), report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tomba", default=DEFAULT_TOMBA, help="the Tomba! game folder (or its t_data_u.car)")
    ap.add_argument("--exe", default=DEFAULT_EXE)
    ap.add_argument("--content", default=DEFAULT_CONTENT, help="the game's content folder (installed DLC)")
    ap.add_argument("--out", default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    data, (frames, body, pants), report = build(a.tomba, a.exe, a.content)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as f:
        f.write(data)
    os.makedirs(PREVIEW_DIR, exist_ok=True)   # (agent material: not next to the mod in the release folder)
    png = os.path.join(PREVIEW_DIR, os.path.splitext(os.path.basename(a.out))[0] + "_frames.png")
    preview(frames, body, pants).save(png)
    print("%s (%d bytes, sha256 %s)" % (a.out, len(data), hashlib.sha256(data).hexdigest()[:16]))
    print("%s; preview %s" % (report, png))
    return 0


if __name__ == "__main__":
    sys.exit(main())
