"""Assemble the shareable Tomba builder release (_Releases/TombaBuilder_v<version>/) and prove it holds no game data.

Copies only code: the builder (tomba_handout.py and the TombaMod modules it imports, the behaviour script and the disc
fingerprint), make_tomba_music.py, and the parts of HoD Tools it uses (hodlib, charhost, make_hodmods.py, the
sound-heap mod) unchanged from the clone with HoD Tools' LICENSE and NOTICE. Then the asset check (refuses, exit 1):
  * our files may only be source/text (.py .lua .json .md .bat .txt), each under OUR_FILE_LIMIT, except
    builder/recorded/: exactly the RECORDED cuts from our own gameplay recordings (user 2026-12-11), each under
    RECORDED_FILE_LIMIT (they are the one thing allowed to equal a TombaMod/references file);
  * every HoD Tools file must be tracked in its public git repo (git ls-files) and byte-identical to it;
  * no file may equal (sha256) any file under TombaMod/references or TombaMod/work, or any fingerprinted disc file.
--exe also builds builder/Make_Tomba_Mod.exe with PyInstaller (one file; needs `pip install pyinstaller`).

Does not: copy the private full packs (_Releases/Tomba_v*, TombaOST_v*), zip or publish anything.
Usage: python make_tomba_builder_release.py [--exe]
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
VERSION = "0.2.2"
RELEASE = os.path.join(ROOT, "_Releases", "TombaBuilder_v%s" % VERSION)
BUILDER = os.path.join(RELEASE, "builder")
KIT = os.path.join(HERE, "..", "builder_release")              # the .bat and README sources
HOD_TOOLS_CLONE = os.path.join(ROOT, "_references", "_clones", "HoD-Tools")
MUSIC_TOOLS = os.path.join(ROOT, "TombaMusic", "tools")
PRIVATE_DIRS = [os.path.join(HERE, "..", "references"), os.path.join(HERE, "..", "work")]

# The modules a handout build imports from TombaMod/tools (listed by an audit-hook run of tomba_handout, 2026-12-11)
OUR_MODULES = ["tomba_handout.py", "make_tomba_mod.py", "magnes_points.py", "dump_tomba_refs.py", "tomba_bank.py",
               "tomba_disc.py", "tomba_fx_art.py", "tomba_model.py", "tomba_rock_model.py",
               "tomba_sounds.py"]
OUR_DATA = ["tomba_behaviour.lua", "tomba_disc_fingerprint.json"]
# HoD Tools paths (relative to the clone) the build loads: hodlib whole (its own data files included), the character
# host and its templates, make_hodmods.py, and the sound-heap mod make_tomba_mod reads
HOD_TOOLS_PARTS = ["tools/hodlib", "tools/charhost", "tools/make_hodmods.py", "tools/modloader/mods/sound-heap.hodmod",
                   "LICENSE", "NOTICE.md"]
OUR_EXTENSIONS = (".py", ".lua", ".json", ".md", ".bat", ".txt")
# Cuts from the user's own gameplay recordings that the builder ships (user 2026-12-11: "include our content from
# recordings and renders in the builder but that's it"): the 4 seashell poses extract_video_shell.py cut from
# TombaYellowBossAttack.mp4, and each CLIP cue's samples alone (tomba_sounds.write_precut, not the whole recording).
SHELL_VIDEO_DIR = os.path.join(HERE, "..", "references", "sprites", "video")
RECORDED_SHELLS = ["yellow_shell_%d.png" % k for k in range(4)]     # (tomba_fx_art.SHELL_FRAMES)
RECORDED_FILE_LIMIT = 64 * 1024         # (the poses are ~2 KB, the wall-hit cut ~8 KB)
OUR_FILE_LIMIT = 300 * 1024
# tomba_behaviour.lua alone may be larger (306 KB on 2026-12-19, a third of it comments). In exchange none of its lines may
# be long: the limit is there to catch game data pasted into a source file, and that comes as long lines (longest now 167).
BIG_SCRIPT, BIG_SCRIPT_LIMIT, BIG_SCRIPT_LINE = "tomba_behaviour.lua", 400 * 1024, 200
SKIP_NAMES = ("__pycache__",)


def copy_tree(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*SKIP_NAMES, "*.pyc"))


def assemble():
    if os.path.basename(BUILDER) != "builder" or os.path.basename(RELEASE) != "TombaBuilder_v%s" % VERSION:
        raise SystemExit("unexpected release path %s" % BUILDER)
    if os.path.isdir(BUILDER):
        shutil.rmtree(BUILDER)          # (our own generated folder, rebuilt each time)
    os.makedirs(BUILDER)
    for name in OUR_MODULES + OUR_DATA:
        shutil.copy2(os.path.join(HERE, name), BUILDER)
    os.makedirs(os.path.join(BUILDER, "tomba_music"))
    shutil.copy2(os.path.join(MUSIC_TOOLS, "make_tomba_music.py"), os.path.join(BUILDER, "tomba_music"))
    commit = subprocess.run(["git", "-C", HOD_TOOLS_CLONE, "rev-parse", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    for part in HOD_TOOLS_PARTS:
        src, dst = os.path.join(HOD_TOOLS_CLONE, part), os.path.join(BUILDER, "hod_tools", part)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        (copy_tree if os.path.isdir(src) else shutil.copy2)(src, dst)
    with open(os.path.join(BUILDER, "hod_tools", "SOURCE.txt"), "w", encoding="utf-8") as f:
        f.write("Unchanged parts of HoD Tools by diabloterrorgf (GPL-3.0, see LICENSE and NOTICE.md):\n"
                "https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools at commit %s\n" % commit)
    for name in ("Make_Tomba_Mod.bat", "README.md"):
        shutil.copy2(os.path.join(KIT, name), RELEASE)
    recorded = os.path.join(BUILDER, "recorded")
    os.makedirs(recorded)
    for name in RECORDED_SHELLS:
        shutil.copy2(os.path.join(SHELL_VIDEO_DIR, name), recorded)
    sys.path.insert(0, HERE)
    import tomba_sounds
    for spec in tomba_sounds.clip_cues():
        tomba_sounds.write_precut(spec, recorded)


def recorded_names():
    import tomba_sounds
    return set(RECORDED_SHELLS) | {tomba_sounds.precut_name(s) for s in tomba_sounds.clip_cues()}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def release_files():
    for at, dirs, names in os.walk(RELEASE):
        for name in names:
            yield os.path.join(at, name)


def check_assets():
    """[problem, ...] (empty = the release holds only code and HoD Tools' own public files)."""
    problems = []
    hod_root = os.path.join(BUILDER, "hod_tools")
    tracked = set(subprocess.run(["git", "-C", HOD_TOOLS_CLONE, "ls-files"], capture_output=True,
                                 text=True).stdout.split("\n"))
    recorded_root = os.path.join(BUILDER, "recorded")
    allowed_recorded = recorded_names()
    exe = os.path.join(BUILDER, "Make_Tomba_Mod.exe")
    files = [p for p in release_files() if p != exe]
    recorded = [p for p in files if p.startswith(recorded_root + os.sep)]
    found = {os.path.relpath(p, recorded_root) for p in recorded}
    if found != allowed_recorded:
        problems.append("recorded/ holds %s, expected exactly %s" % (sorted(found), sorted(allowed_recorded)))
    for p in files:
        rel = os.path.relpath(p, RELEASE)
        if p in recorded:
            if os.path.getsize(p) > RECORDED_FILE_LIMIT:
                problems.append("%s is larger than a recorded cut should be" % rel)
        elif p.startswith(hod_root + os.sep):
            up = os.path.relpath(p, hod_root).replace(os.sep, "/")
            if up == "SOURCE.txt":
                continue
            if up not in tracked:
                problems.append("%s is not a tracked HoD Tools file" % rel)
            elif sha256_file(p) != sha256_file(os.path.join(HOD_TOOLS_CLONE, up)):
                problems.append("%s differs from HoD Tools" % rel)
        elif not p.lower().endswith(OUR_EXTENSIONS):
            problems.append("%s is not source or text" % rel)
        elif os.path.getsize(p) > (BIG_SCRIPT_LIMIT if os.path.basename(p) == BIG_SCRIPT else OUR_FILE_LIMIT):
            problems.append("%s is larger than any source file should be" % rel)
        elif os.path.basename(p) == BIG_SCRIPT and max(map(len, open(p, "rb").read().splitlines())) > BIG_SCRIPT_LINE:
            problems.append("%s has a line over %d bytes: data in the script?" % (rel, BIG_SCRIPT_LINE))
    # nothing may equal a private input or a disc file the mod is made from (sizes first: references holds WAVs)
    private_by_size = {}
    for d in PRIVATE_DIRS:
        for at, _dirs, names in os.walk(d):
            for name in names:
                path = os.path.join(at, name)
                private_by_size.setdefault(os.path.getsize(path), []).append(path)
    with open(os.path.join(HERE, "tomba_disc_fingerprint.json"), encoding="utf-8") as f:
        disc_hashes = set(json.load(f)["files"].values())
    for p in files + ([exe] if os.path.isfile(exe) else []):
        digest = sha256_file(p)
        if digest in disc_hashes:
            problems.append("%s is a Tomba! disc file" % os.path.relpath(p, RELEASE))
        if p in recorded:
            continue                    # (the cuts are the allowed copies of references/ files)
        for q in private_by_size.get(os.path.getsize(p), []):
            if sha256_file(q) == digest:
                problems.append("%s equals private file %s" % (os.path.relpath(p, RELEASE), q))
    return problems, len(files)



# HoD Tools' own packages: shipped as source, never frozen (see build_exe).
HOD_TOOLS_SOURCE = ("hodlib", "charhost", "make_hodmods")


def hod_tools_imports(tools_dir):
    """Every module the HoD Tools source imports that this Python has, minus HoD Tools itself.

    PyInstaller cannot see these imports once hodlib/charhost are excluded, so they become hidden imports.
    A module this Python lacks (an optional GUI or test dependency) is skipped: the build never uses it."""
    import ast
    import importlib.util
    found = set()
    files = [os.path.join(tools_dir, "make_hodmods.py")]
    for package in ("hodlib", "charhost"):
        for root, _dirs, names in os.walk(os.path.join(tools_dir, package)):
            files += [os.path.join(root, n) for n in names if n.endswith(".py")]
    for path in files:
        try:
            tree = ast.parse(open(path, encoding="utf-8").read())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module)
                found.update(node.module + "." + a.name for a in node.names)
    keep = set()
    for name in found:
        if name.split(".")[0] in HOD_TOOLS_SOURCE:
            continue
        try:
            if importlib.util.find_spec(name) is not None:
                keep.add(name)
        except (ImportError, ValueError, AttributeError):
            pass
    return sorted(keep)

def build_exe():
    """builder/Make_Tomba_Mod.exe: one file with Python, numpy, Pillow and the builder folder's code and data
    (unpacked to _MEIPASS at run time, where tomba_handout looks for it). Built on the local temp disk (Z: is a
    virtual disk), then copied."""
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit("PyInstaller is not installed (pip install pyinstaller)")
    sep = os.pathsep
    with tempfile.TemporaryDirectory() as tmp:
        stage = os.path.join(tmp, "builder")
        copy_tree(BUILDER, stage)
        hod_tools = os.path.join(stage, "hod_tools", "tools")
        cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--console", "--name", "Make_Tomba_Mod",
               "--distpath", os.path.join(tmp, "dist"), "--workpath", os.path.join(tmp, "work"),
               "--specpath", tmp, "--paths", stage, "--paths", hod_tools, "--paths", os.path.join(stage, "tomba_music"),
               # hodlib/charhost stay plain source under hod_tools\tools (they find their data next to
               # __file__, which a frozen copy would move); only the modules they import are frozen.
               "--exclude-module", "hodlib", "--exclude-module", "charhost", "--exclude-module", "make_hodmods"]
        for name in hod_tools_imports(hod_tools):
            cmd += ["--hidden-import", name]
        for name in OUR_MODULES[1:] + ["make_tomba_music"]:
            cmd += ["--hidden-import", name.replace(".py", "")]
        for name in OUR_DATA:
            cmd += ["--add-data", "%s%s." % (os.path.join(stage, name), sep)]
        cmd += ["--add-data", "%s%shod_tools" % (os.path.join(stage, "hod_tools"), sep),
                "--add-data", "%s%stomba_music" % (os.path.join(stage, "tomba_music"), sep),
                "--add-data", "%s%srecorded" % (os.path.join(stage, "recorded"), sep),
                os.path.join(stage, "tomba_handout.py")]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("PyInstaller failed:\n" + "\n".join(r.stderr.splitlines()[-25:]))
        shutil.copy2(os.path.join(tmp, "dist", "Make_Tomba_Mod.exe"), BUILDER)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--exe", action="store_true", help="also build builder/Make_Tomba_Mod.exe (PyInstaller)")
    a = ap.parse_args()
    assemble()
    if a.exe:
        build_exe()
    problems, count = check_assets()
    if problems:
        print("ASSET CHECK FAILED (do not share this folder):")
        for p in problems:
            print("  " + p)
        return 1
    print("%s: %d files, asset check passed%s" % (RELEASE, count, " (+ Make_Tomba_Mod.exe)" if a.exe else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
