"""Tomba! for Castlevania: Harmony of Despair: the shareable builder (Make_Tomba_Mod.bat runs it).

Drop your own Tomba! game onto Make_Tomba_Mod.bat, or put it in the same folder and run the .bat. This builds, on
your PC and from your own files:
  tomba.hodmod        Tomba as a playable character (art and sounds from your Tomba!, built on your Simon DLC)
  tomba_ost.hodmusic  the Tomba! soundtrack for HoD's music menu (only from Tomba! Special Edition, see below)
into the "Your Tomba mod" folder next to the .bat. Add them in HoD Tools (Mod Loader / Music).

Takes (any one):
  Tomba! Special Edition: its install folder, Tomba.exe, or assets/data/t_data_u.car (t_data_e / t_data_j too);
  the original PS1 disc: .cue + .bin, .chd, .iso, or a .zip of one of them.
The disc is checked against the files the mod is made from (sha256 of each, tomba_disc_fingerprint.json), so a
damaged or different game is refused before anything is built. The soundtrack exists only in the Special Edition
(assets/ost.pak, its recorded music); the PS1 disc has sequenced music only, so with a disc image the music pack is
skipped unless ost.pak is dropped on the .bat (or put in this folder) as well.

Needs: Castlevania: Harmony of Despair as HarmonyRecomp with the Simon Belmont DLC installed (the character is built
on Simon's), and this builder's folder inside the game's folder (or the game's folder inside this one).

Carries: two small cuts from the author's own gameplay recordings (the yellow pig bag's seashell, 4 poses of
35x20 px, and the 0.19 s wall-hit sound), in recorded/. Everything else is read from your own copies.

Does NOT: carry any Tomba! disc file or Konami data, download or upload anything,
install or switch on the mod (HoD Tools does that), or change your Tomba! or HoD files.

Developer use (TombaMod workspace): --make-fingerprint <disc> rewrites tomba_disc_fingerprint.json from a build.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import traceback

FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
CODE = getattr(sys, "_MEIPASS", HERE)       # (a PyInstaller build unpacks the bundled code and data here)
sys.path.insert(0, CODE)
# HoD Tools' hodlib (GPL-3), bundled as source in the release under hod_tools/tools; the workspace uses its clone
BUNDLED_HOD_TOOLS = os.path.join(CODE, "hod_tools", "tools")
if os.path.isdir(BUNDLED_HOD_TOOLS):
    sys.path.insert(0, BUNDLED_HOD_TOOLS)
HOME = HERE                                 # the folder the .bat is in (--home): ROM scan, output, game search

FINGERPRINT = os.path.join(CODE, "tomba_disc_fingerprint.json")
# Cuts from the author's own gameplay recordings (shell poses, wall-hit sound); the release script fills it. In the
# workspace (no release) the private build's inputs are used instead.
RECORDED = os.path.join(CODE, "recorded")
OUT_FOLDER = "Your Tomba mod"
LOG_NAME = "tomba_builder_log.txt"
MOD_NAME, MUSIC_NAME = "tomba.hodmod", "tomba_ost.hodmusic"
GAME_EXE = "harmonyrecomp.exe"
GAME_SEARCH_UP = 4                          # parent folders searched for the game (builder inside the game's folder)

# What a player may give us. The SE keeps the PS1 disc as assets/data/t_data_<region>.car (a raw 2352-byte-sector
# image); all three regions hold the same data files (checked 2026-12-11), so any of them builds the same mod.
SE_IMAGES = ("t_data_u.car", "t_data_e.car", "t_data_j.car")
DISC_EXTENSIONS = (".car", ".cue", ".chd", ".iso", ".bin", ".zip")   # (preference order when a folder has several)
OST_PAK = "ost.pak"


class Refused(Exception):
    """A plain-language reason the build cannot go on (printed as is, exit code 1)."""


def say(text=""):
    print(text, flush=True)


# ---------------------------------------------------------------------------------------------- finding the disc
def se_folder_images(folder):
    """The SE's disc images in an install folder (or its assets / assets\\data folder)."""
    out = []
    for sub in ("", "assets", os.path.join("assets", "data"), "data"):
        for name in SE_IMAGES:
            p = os.path.join(folder, sub, name)
            if os.path.isfile(p) and p not in out:
                out.append(p)
    return out


def folder_candidates(folder):
    """Disc images in a folder (not its subfolders, except an SE install's own), best first."""
    found = se_folder_images(folder)
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found
    cue_bins = set()
    for name in names:
        if name.lower().endswith(".cue"):
            try:
                with open(os.path.join(folder, name), "r", errors="replace") as f:
                    cue_bins.update(line.split('"')[1].lower() for line in f if line.strip().upper().startswith("FILE")
                                    and line.count('"') >= 2)
            except OSError:
                pass
    for ext in DISC_EXTENSIONS:
        for name in names:
            p = os.path.join(folder, name)
            if name.lower().endswith(ext) and os.path.isfile(p) and p not in found:
                if ext == ".bin" and name.lower() in cue_bins:
                    continue                    # (its .cue is tried instead)
                found.append(p)
    for name in names:                          # an SE install folder one level down (e.g. "Tomba!")
        sub = os.path.join(folder, name)
        if os.path.isdir(sub):
            found += [p for p in se_folder_images(sub) if p not in found]
    return found


def inputs_from(paths):
    """(disc candidates, ost.pak candidates) from what was dropped, or from this folder when nothing was."""
    discs, paks = [], []
    for p in paths:
        p = os.path.abspath(p.strip('"'))
        if os.path.isdir(p):
            discs += folder_candidates(p)
            paks += [x for x in (os.path.join(p, OST_PAK), os.path.join(p, "assets", OST_PAK)) if os.path.isfile(x)]
        elif os.path.basename(p).lower() == OST_PAK:
            paks.append(p)
        elif p.lower().endswith(".exe"):        # Tomba.exe: its install folder
            discs += se_folder_images(os.path.dirname(p))
        elif os.path.isfile(p):
            discs.append(p)
        else:
            raise Refused("Not found: %s" % p)
    if not paths:
        discs = folder_candidates(HOME)
        paks = [x for x in (os.path.join(HOME, OST_PAK),) if os.path.isfile(x)]
    for d in discs:                             # an SE image: its own soundtrack sits in assets\ost.pak
        if os.path.basename(d).lower() in SE_IMAGES:
            pak = os.path.join(os.path.dirname(os.path.dirname(d)), OST_PAK)
            if os.path.isfile(pak) and pak not in paks:
                paks.append(pak)
    return discs, paks


def load_fingerprint():
    try:
        with open(FINGERPRINT, encoding="utf-8") as f:
            return json.load(f)["files"]
    except (OSError, ValueError, KeyError) as e:
        raise Refused("The builder is incomplete: %s is missing or damaged (%s). Download it again."
                      % (os.path.basename(FINGERPRINT), e))


def check_disc(path, fingerprint):
    """None when path is a Tomba! disc whose files match the fingerprint, else why not."""
    import tomba_disc
    try:
        disc = tomba_disc.TombaDisc(path)
    except SystemExit as e:
        return "not a readable PS1 disc image (%s)" % e
    except Exception as e:                      # (a damaged image: the readers raise their own errors)
        return "not a readable PS1 disc image (%s: %s)" % (type(e).__name__, e)
    for name, want in sorted(fingerprint.items()):
        if name not in disc.files:
            return "not Tomba! (%s is not on it)" % name
        if hashlib.sha256(disc.read(name)).hexdigest() != want:
            return "a different or damaged Tomba! disc (%s does not match)" % name
    return None


def pick_disc(candidates, fingerprint):
    for p in candidates:
        say("Checking %s ..." % p)
        why = check_disc(p, fingerprint)
        if why is None:
            say("  OK: Tomba! disc found.")
            return p
        say("  Skipped: %s." % why)
    return None


# ---------------------------------------------------------------------------------------------- finding the game
def documents_folder():
    """The user's Documents folder, also when Windows has moved it (OneDrive): the shell's own setting first."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            p = os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])
            if os.path.isdir(p):
                return p
    except OSError:
        pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def find_game(exe=None):
    """(harmonyrecomp.exe, content folder): the game is searched for in this folder, its parents and their
    HarmonyRecomp subfolders; the content folder (installed DLC) is the game's own "user" folder or
    Documents\\harmonyrecomp, the one that holds the DLC."""
    folders, at = [], HOME
    if exe and not os.path.isfile(exe):
        raise Refused("Not found: %s" % exe)
    for _ in range(GAME_SEARCH_UP + 1):
        folders += [at, os.path.join(at, "HarmonyRecomp")]
        up = os.path.dirname(at)
        if up == at:
            break
        at = up
    exe = exe or next((os.path.join(f, GAME_EXE) for f in folders if os.path.isfile(os.path.join(f, GAME_EXE))), None)
    if not exe:
        raise Refused("Castlevania: Harmony of Despair (%s) was not found. Put this builder's folder inside the "
                      "game's folder (the one with %s and HoD Tools) and run it again." % (GAME_EXE, GAME_EXE))
    content = None
    for c in (os.path.join(os.path.dirname(exe), "user"), os.path.join(documents_folder(), "harmonyrecomp")):
        if os.path.isdir(os.path.join(c, "0000000000000000")):
            content = c
            break
    if not content:
        raise Refused("The game's DLC folder was not found (Documents\\harmonyrecomp\\0000000000000000). Install the "
                      "Simon Belmont DLC for HarmonyRecomp first.")
    return exe, content


# ---------------------------------------------------------------------------------------------- building
def use_handout_inputs():
    """The two pieces cut from the author's own gameplay recordings come with the builder (recorded/, user
    2026-12-11): the yellow pig bag's 4 shell poses (35x20 px each) and the 0.19 s wall-hit sound. Everything else is
    read from the player's Tomba!."""
    import magnes_points
    import tomba_fx_art
    import tomba_sounds
    if not os.path.isdir(RECORDED):
        raise Refused("The builder's recorded folder is missing (%s). Unpack the whole builder again." % RECORDED)
    tomba_fx_art.SHELL_SOURCE = "video"
    tomba_fx_art.SHELL_VIDEO_DIR = RECORDED
    tomba_sounds.USE_CLIPS = True
    tomba_sounds.CLIP_PRECUT = True
    tomba_sounds.CLIP_DIR = RECORDED
    magnes_points.DEFAULT_DLC = None        # (the workspace's raw DLC packages: a player's installed DLC is read)


def build_mod(disc, exe, content, out):
    use_handout_inputs()
    import make_tomba_mod
    data, _art, report = make_tomba_mod.build(disc, exe, content)
    with open(out, "wb") as f:
        f.write(data)
    return report


def build_music(pak, out, work):
    music = os.path.join(CODE, "tomba_music")      # (TombaMusic/tools in the workspace, bundled in the release)
    if not os.path.isdir(music):
        music = os.path.join(HERE, "..", "..", "TombaMusic", "tools")
    sys.path.insert(0, music)
    import make_tomba_music
    return make_tomba_music.build_pcm_pack(pak, out, progress=say, work=work)


def make_fingerprint(disc):
    """Developer use: build once (into a temp folder) and record every disc file the build read."""
    import tomba_disc
    exe, content = find_game_for_dev()
    tomba_disc.READS.clear()
    with tempfile.TemporaryDirectory() as tmp:
        build_mod(disc, exe, content, os.path.join(tmp, MOD_NAME))
    d = tomba_disc.TombaDisc(disc)
    files = {name: hashlib.sha256(d.read(name)).hexdigest() for name in sorted(tomba_disc.READS)}
    doc = {"what": "sha256 of every Tomba! disc file the mod is built from (tomba_handout.py --make-fingerprint); "
                   "same in the US, EU and JP data images", "files": files}
    with open(os.path.join(HERE, "tomba_disc_fingerprint.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=1)
    say("%d files fingerprinted" % len(files))


def find_game_for_dev():
    import make_tomba_mod
    return make_tomba_mod.DEFAULT_EXE, make_tomba_mod.DEFAULT_CONTENT


def run(paths, out_dir, game=None):
    fingerprint = load_fingerprint()
    discs, paks = inputs_from(paths)
    if not discs:
        raise Refused("No Tomba! game was found%s. Drop your Tomba! disc image (.cue, .chd, .iso, .bin, .zip) or "
                      "Tomba! Special Edition's folder or Tomba.exe onto Make_Tomba_Mod.bat, or put the image in "
                      "this folder." % ("" if paths else " in " + HOME))
    disc = pick_disc(discs, fingerprint)
    if not disc:
        raise Refused("None of these is a Tomba! disc this builder knows (Tomba! / Tombi!, PS1, or Tomba! "
                      "Special Edition).")
    exe, content = find_game(game)
    say("Game: %s" % exe)
    say("DLC:  %s" % content)
    os.makedirs(out_dir, exist_ok=True)
    say()
    say("Building %s (a minute or two) ..." % MOD_NAME)
    mod = os.path.join(out_dir, MOD_NAME)
    build_mod(disc, exe, content, mod)
    say("  Wrote %s" % mod)
    say()
    music = None
    if paks:
        say("Building %s from %s ..." % (MUSIC_NAME, paks[0]))
        music = os.path.join(out_dir, MUSIC_NAME)
        with tempfile.TemporaryDirectory() as work:     # (written on the local temp disk, then copied)
            build_music(paks[0], music, work)
        say("  Wrote %s" % music)
    else:
        say("Soundtrack skipped: it comes from Tomba! Special Edition's assets\\ost.pak (the PS1 disc has no "
            "recorded music). Drop ost.pak on Make_Tomba_Mod.bat too to build it.")
    say()
    say("Done. In HoD Tools: Mod Loader -> add mod -> %s, then turn it on." % MOD_NAME)
    if music:
        say("      Music -> add -> %s." % MUSIC_NAME)
    say("These files hold your own game data: keep them for yourself, do not share them.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*", help="what was dropped on the .bat: a disc image, Tomba.exe, a folder, ost.pak")
    ap.add_argument("--home", default=HERE, help=argparse.SUPPRESS)  # (the .bat's folder)
    ap.add_argument("--out", help=argparse.SUPPRESS)
    ap.add_argument("--game", help=argparse.SUPPRESS)   # (tests: harmonyrecomp.exe somewhere else)
    ap.add_argument("--make-fingerprint", metavar="DISC", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    global HOME
    HOME = os.path.abspath(a.home)
    out = a.out or os.path.join(HOME, OUT_FOLDER)
    if a.make_fingerprint:
        make_fingerprint(a.make_fingerprint)
        return 0
    say("Tomba! mod builder for Castlevania: Harmony of Despair")
    say()
    try:
        run(a.paths, out, a.game)
        return 0
    except Refused as e:
        say()
        say("Stopped: %s" % e)
    except SystemExit as e:                     # (the build's own checks stop with a message)
        say()
        say("Stopped: %s" % e)
    except KeyboardInterrupt:
        say("Stopped.")
    except Exception:
        log = os.path.join(HOME, LOG_NAME)
        try:
            with open(log, "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
            say("\nSomething went wrong. Details are in %s; please send that file to the mod's author." % log)
        except OSError:
            traceback.print_exc()
    return 1


if __name__ == "__main__":
    sys.exit(main())
