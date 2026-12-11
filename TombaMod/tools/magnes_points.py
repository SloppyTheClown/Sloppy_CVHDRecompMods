"""The Magnes points (magnetHook gimmicks) of every stage, read from the player's own stage placement files at build
time, for the behaviour script's ART.magnes table: {stage name: {x1, y1, x2, y2, ...}} in world pixels.

Why a table: the game registers a Magnes point's shape once (magnetHook, flags 0x40000000), so hod.collision_boxes()
never lists it (v20 log: "tomba magnet: 0 candidate(s) seen"). The points are plain data in the stage's *_set.dat
('SSD*'), so the script looks them up by hod.stage() instead (user, v20: no DLL should be needed, Julius does it).

Format (HoD Tools hodlib/stage.py SetFile, read-only use): each magnetHook gimmick's params are big-endian int32
(x, y) pairs, world pixels (the Level Editor's magnetHook "Hook points"). Checked with work/probe_magnet_points.py
(2026-12-08): 40 hooks over stage00_00-02, 04, 05, 07, 09-11 and survival; stage00_07 repeats points, so deduped.

Usage: points(read) with make_hodmods.glyph_reader's read (game data plus installed DLC); run alone to print them.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOD_TOOLS = os.path.join(HERE, "..", "..", "_references", "_clones", "HoD-Tools", "tools")
if HOD_TOOLS not in sys.path:
    sys.path.insert(0, HOD_TOOLS)

# The workspace's DLC build inputs (HarmonyRecomp/dlc: the player's own packages, git-ignored)
DEFAULT_DLC = os.path.join(HERE, "..", "..", "HarmonyRecomp", "dlc")
# Stage files to look for: the base game's stage00_00 to stage00_11 and survival, plus a margin for DLC stage numbers
# (a name the player's game does not have is skipped)
STAGE_NAMES = ["stage00_%02d" % i for i in range(32)] + ["survival"]


def hooks(data):
    """[(x, y), ...] of every magnetHook point in one *_set.dat."""
    from hodlib.stage import SetFile
    out = []
    for g in SetFile.parse(data).gimmicks:
        if g.name == "magnetHook":
            words = len(g.params) // 4
            values = struct.unpack(">%di" % words, g.params[:words * 4])
            out += list(zip(values[0::2], values[1::2]))
    return out


def dlc_set_files(dlc_dir):
    """(stage name, bytes) of every *_set.dat inside the STFS DLC packages in dlc_dir (the stage DLC: stage00_04,
    09, 10, 11 on 2026-12-08). The build's read() stack does not find these (it read none of them), so the packages
    are opened directly, as work/probe_magnet_points.py does."""
    from hodlib.stfs import Stfs
    if not dlc_dir or not os.path.isdir(dlc_dir):
        return
    for entry in sorted(os.listdir(dlc_dir)):
        path = os.path.join(dlc_dir, entry)
        if not os.path.isfile(path):
            continue
        try:
            pkg = Stfs(open(path, "rb").read())
            names = pkg.names()
        except Exception:      # (not an STFS package: skipped)
            continue
        for name in sorted(names):
            if name.lower().endswith("_set.dat"):
                yield name.replace("\\", "/").split("/")[-1][:-8], pkg.read(name)


# Installed official DLC in the content folder: <content>/0000000000000000/<title id>/00000002/<package hash>/data/...
# (the hash folders are 42 hex digits; HoDMod_* / HoDEditor_* folders there are mods and are skipped)
CONTENT_DLC_GLOB = ("0000000000000000", "*", "00000002", "*", "data", "stage", "*_set.dat")


def content_set_files(content):
    """(stage name, bytes) of every *_set.dat in the installed official DLC under the content folder: the same files
    as dlc_set_files finds in the packages (checked 2026-12-11), and what a player who has no package folder has."""
    import glob
    if not content:
        return
    for path in sorted(glob.glob(os.path.join(content, *CONTENT_DLC_GLOB))):
        package = os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(path))))
        if len(package) != 42 or any(c not in "0123456789abcdefABCDEF" for c in package):
            continue
        with open(path, "rb") as f:
            yield os.path.basename(path)[:-8], f.read()


def points(read, dlc_dir=None, content=None):
    """{stage name: [(x, y), ...]} (sorted, no repeats) for every stage file read(), the installed DLC in content or
    the DLC packages in dlc_dir have, with Magnes points."""
    found = {}
    for name in STAGE_NAMES:
        data = read("data/stage/%s_set.dat" % name)
        if data is not None:
            found.setdefault(name, set()).update(hooks(data))
    for name, data in content_set_files(content):
        found.setdefault(name, set()).update(hooks(data))
    for name, data in dlc_set_files(dlc_dir):
        found.setdefault(name, set()).update(hooks(data))
    return {name: sorted(pts) for name, pts in found.items() if pts}


def lua(table):
    """The ART field: magnes = {["stage00_00"] = {x1, y1, ...}, ...}."""
    rows = ", ".join('["%s"] = {%s}' % (name, ", ".join("%d, %d" % p for p in pts)) for name, pts in sorted(table.items()))
    return "  magnes = {%s}," % rows


if __name__ == "__main__":
    import make_tomba_mod
    import make_hodmods
    read, _stack = make_hodmods.glyph_reader(make_tomba_mod.DEFAULT_EXE, content=make_tomba_mod.DEFAULT_CONTENT)
    t = points(read, DEFAULT_DLC, make_tomba_mod.DEFAULT_CONTENT)
    alone = points(read, None, make_tomba_mod.DEFAULT_CONTENT)       # (what a player without the package folder gets)
    print("content folder alone gives the same table:", alone == t)
    for name, pts in sorted(t.items()):
        print(name, len(pts), pts)
    print("%d stage(s), %d point(s)" % (len(t), sum(len(v) for v in t.values())))
