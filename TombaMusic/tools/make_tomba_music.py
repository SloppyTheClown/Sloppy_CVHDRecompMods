"""Build the Tomba! OST music pack (tomba_ost.hodmusic) for Castlevania: Harmony of Despair.

Each WAV in TombaMod/references/audio/ost (your own rips of Tomba!'s music, 48 kHz stereo 16-bit) becomes one
XMA track: XACT (XNA Game Studio 4.0, XactBld3 /XBOX360) encodes it, HoD Tools' own code (hodlib, read-only clone
in _references/_clones/HoD-Tools/tools) builds the cue/wave banks and writes the .hodmusic, the same as its Music
tab does. Every track loops whole, except the short jingles (under JINGLE_SECONDS), which play once.

Encoded banks are cached on a local disk (WORK) by the WAV's hash and the quality, so a rebuild only re-encodes
what changed. The pack is private game-music data: never publish it.

Usage:  python -X utf8 make_tomba_music.py [--only 01] [--out <file>]
Does NOT install the pack: tools/install_hodmusic.ps1 (Build_TombaMusic.bat) adds it to the Mod Loader.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import wave

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # TombaMusic/
WORKSPACE = os.path.dirname(PROJECT)
HOD_TOOLS = os.path.join(WORKSPACE, "_references", "_clones", "HoD-Tools", "tools")   # read-only: imported, never written
OST_DIR = os.path.join(WORKSPACE, "TombaMod", "references", "audio", "ost")
GAME_DATA = os.path.join(WORKSPACE, "_Releases", "CastlevaniaHOD", "HarmonyRecomp", "assets")  # BGM_1_1.xsb: bank template
XACT_DIR = r"F:\Builds\XNA\Tools"   # XactBld3.exe, unpacked from Microsoft's XNAGS40_setup.exe (2026-12-10)
WORK = r"F:\Builds\TombaMusic\work"  # (Z: rejects atomic renames, and XACT runs are faster on a local disk)
RELEASE_VERSION = "0.1"
DEFAULT_OUT = os.path.join(WORKSPACE, "_Releases", "TombaOST_v%s" % RELEASE_VERSION, "tomba_ost.hodmusic")

PACK_ID = "tomba_ost"
PACK_UUID = "891047c2-afb4-40e7-ba0a-fdf62fa29084"   # fixed, so a new build replaces the old one in the Mod Loader
QUALITY = 60          # hodlib/xmatracks.QUALITY: what HoD's shipped music sounds like at its sizes
JINGLE_SECONDS = 8    # 05_The_Expanding_World (6.9 s) and 49_Event_Clear (5.0 s) are one-shot jingles; 23_Leaf_Slider (9.0 s) loops
CACHE_VERSION = 1     # bump when the encode settings below change

# Titles the file names can't spell (apostrophes)
TITLE_FIX = {"TitleScreen": "Title Screen", "100 Year Old Mans Hut": "100-Year-Old Man's Hut", "100 Year Old Mans Story": "100-Year-Old Man's Story",
             "The Mermaids Singing Rock": "The Mermaid's Singing Rock", "Tombas Farewell": "Tomba's Farewell"}

# Shown after every track title in HoD's music menus, so Tomba! tracks stand apart from HoD's own (user's ask, 2026-12-11).
# Titles are cut at 80 characters (hodlib.musicpack._clean_track); the longest here is well under that.
TITLE_SUFFIX = " [Tomba!]"


def track_title(raw):
    """Menu title from a file name's title part: underscores to spaces, TITLE_FIX spellings, then TITLE_SUFFIX."""
    title = raw.replace("_", " ")
    return TITLE_FIX.get(title, title) + TITLE_SUFFIX


FILE_RE = re.compile(r"^(\d\d)_(.+)\.wav\Z", re.I)


def load_hodlib(need_xact=True):
    """hodlib from the clone, pointed at our paths: nothing is written into the clone. need_xact=False (the PCM
    pack, tomba_handout.py): hodlib may already be importable (bundled); XACT and HoD's game data are not used."""
    if not need_xact:
        try:
            from hodlib import xact, musicpack
        except ImportError:
            sys.path.insert(0, HOD_TOOLS)
            from hodlib import xact, musicpack
        return None, None, xact, musicpack
    if not os.path.isdir(HOD_TOOLS):
        raise SystemExit("HoD Tools source not found: %s" % HOD_TOOLS)
    sys.path.insert(0, HOD_TOOLS)
    from hodlib import library, xnatools, xmatracks, xact, musicpack
    library.GAME_DATA = GAME_DATA
    xnatools.SETTINGS = os.path.join(WORK, "no-xna-setting.json")   # (never read: HOME below is the one we use)
    xnatools.HOME = XACT_DIR
    if not xnatools.find()["found"]:
        raise SystemExit("XACT not found in %s (XactBld3.exe): unpack XNA Game Studio 4.0's tools there" % XACT_DIR)
    if xmatracks._template() is None:
        raise SystemExit("HoD's BGM_1_1.xsb not found under %s (the banks copy its settings)" % GAME_DATA)
    return xnatools, xmatracks, xact, musicpack


def sources(only=None):
    out = []
    for name in sorted(os.listdir(OST_DIR)):
        m = FILE_RE.match(name)
        if not m or (only and m.group(1) not in only):
            continue
        out.append({"num": int(m.group(1)), "path": os.path.join(OST_DIR, name),
                    "title": track_title(m.group(2)), "cue": "BGM_TOMBA_%s" % m.group(1)})
    if not out:
        raise SystemExit("no NN_Title.wav files in %s" % OST_DIR)
    return out


def pak_sources(pak, only=None):
    """sources() from Tomba! Special Edition's assets/ost.pak: a plain zip of the same NN_Title.wav files (48 kHz
    stereo 16-bit, 49 tracks; checked 2026-12-11). Each source carries "member" instead of a file path."""
    import zipfile
    try:
        z = zipfile.ZipFile(pak)
    except (OSError, zipfile.BadZipFile) as e:
        raise SystemExit("%s is not Tomba! Special Edition's soundtrack file (%s)" % (pak, e))
    out = []
    with z:
        for name in sorted(z.namelist()):
            m = FILE_RE.match(os.path.basename(name))
            if not m or (only and m.group(1) not in only):
                continue
            out.append({"num": int(m.group(1)), "pak": pak, "member": name,
                        "title": track_title(m.group(2)), "cue": "BGM_TOMBA_%s" % m.group(1)})
    if not out:
        raise SystemExit("no NN_Title.wav tracks in %s" % pak)
    return out


def source_bytes(src):
    if "member" in src:
        import zipfile
        with zipfile.ZipFile(src["pak"]) as z:
            return z.read(src["member"])
    with open(src["path"], "rb") as f:
        return f.read()


# PCM pack (tomba_handout.py: no XACT on a player's PC). HoD Tools' own rom music writes the same banks
# (hodlib/rommusic.track_bank: xact.music_soundbank + music_wavebank). A PCM track must fit musicpack.TRACK_BUDGET
# (5,138,432 bytes, the largest shipped music bank) to play on the stock sound heap: 22050 Hz stereo is 88,200 bytes
# a second (58 s); a longer track drops to 16000 Hz (80 s). The game's PCM rates: 16000/22050/32000/44100.
PCM_RATES = (22050, 16000)
PCM_BANK_ROOM = 4096    # bytes kept free in the budget for the wave bank's own header


def pcm_track(src, xact, budget):
    """(xsb, xwb, info) of one source as a PCM track (linear resample from 48 kHz, as rommusic._resample does)."""
    import io
    import numpy as np
    pcm, rate = read_wav(io.BytesIO(source_bytes(src)), src.get("member") or src.get("path"))
    loop = len(pcm) >= JINGLE_SECONDS * rate
    for out_rate in PCM_RATES:
        n = len(pcm) * out_rate // rate
        if n * 4 <= budget - PCM_BANK_ROOM:
            break
    else:
        raise SystemExit("%s is too long for the stock sound memory even at %d Hz" % (src["title"], PCM_RATES[-1]))
    t = np.arange(n, dtype=np.float64) * (rate / out_rate)
    idx = np.arange(len(pcm), dtype=np.float64)
    out = np.stack([np.interp(t, idx, pcm[:, c].astype(np.float64)) for c in range(2)], axis=1)
    out = np.clip(np.round(out), -32768, 32767).astype(np.int16)
    sb = xact.music_soundbank(src["cue"], None, loop_count=255 if loop else 0, build_time=(0, 0))
    wb = xact.music_wavebank(src["cue"], out, out_rate, 0, n if loop else 0, build_time=(0, 0))
    xsb, xwb = xact.write_soundbank(sb), xact.write_wavebank(wb)
    info = {"cue": src["cue"], "title": src["title"], "seconds": round(n / out_rate, 3), "rate": out_rate,
            "channels": 2, "codec": "PCM", "loop": loop}
    return xsb, xwb, info


def write_pack(out, tracks, banks, musicpack, summary, work=None):
    """Write the .hodmusic (on a local disk first when work is given: Z: rejects os.replace) and check it."""
    meta = {"id": PACK_ID, "uuid": PACK_UUID, "title": "Tomba! OST", "author": "", "summary": summary}
    local = os.path.join(work, os.path.basename(out)) if work else out
    os.makedirs(os.path.dirname(os.path.abspath(local)), exist_ok=True)
    man = musicpack.write_hodmusic(local, meta, tracks, banks, {})
    musicpack.read_hodmusic(local)   # (HoD Tools' own check: the files match the manifest)
    if os.path.abspath(local) != os.path.abspath(out):
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        shutil.copyfile(local, out)
    return man


def build_pcm_pack(pak, out, progress=print, work=None):
    """tomba_ost.hodmusic of PCM tracks from the player's own ost.pak; returns the manifest."""
    _, _, xact, musicpack = load_hodlib(need_xact=False)
    tracks, banks = [], {}
    for src in pak_sources(pak):
        xsb, xwb, info = pcm_track(src, xact, musicpack.TRACK_BUDGET)
        banks[src["cue"]] = (xsb, xwb)
        tracks.append(info)
        progress("  %s %-43s %5.1f s  %d Hz  %s" % (src["cue"], src["title"][:43], info["seconds"], info["rate"],
                                                     "loop" if info["loop"] else "once"))
    return write_pack(out, tracks, banks, musicpack, "Tomba! (1997) soundtrack, %d tracks, for HoD's music menu. "
                      "Built on this PC from your own Tomba! Special Edition; do not share." % len(tracks), work)


def read_wav(path, label=None):
    """(frames as a numpy int16 [n, 2] array, rate): only 48 kHz stereo 16-bit PCM, as the OST rips are."""
    import numpy as np
    with wave.open(path, "rb") as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (2, 2, 48000):
            raise SystemExit("%s: %d ch, %d-bit, %d Hz; need 48000 Hz stereo 16-bit" % (
                label or path, w.getnchannels(), 8 * w.getsampwidth(), w.getframerate()))
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, dtype="<i2").reshape(-1, 2), 48000


def encode_track(src, xnatools, xmatracks, xact):
    """(xsb, xwb, info) for one source, from the cache when the WAV and settings are unchanged."""
    data = open(src["path"], "rb").read()
    with wave.open(src["path"], "rb") as w:   # (the loop choice is part of the cached encode)
        loop = w.getnframes() >= JINGLE_SECONDS * w.getframerate()
    key = hashlib.sha256(data + b"|q%d|v%d|l%d" % (QUALITY, CACHE_VERSION, loop)).hexdigest()[:16]
    cache = os.path.join(WORK, "%s_%s" % (src["cue"], key))
    if os.path.isfile(cache + ".xwb"):
        xwb = open(cache + ".xwb", "rb").read()
        e = xact.read_wavebank(xwb).entries[0]
    else:
        pcm, rate = read_wav(src["path"])
        wav = os.path.join(WORK, "in_%s.wav" % src["cue"])
        xmatracks._wav_with_loop(pcm, rate, wav, 0 if loop else None, len(pcm) if loop else None)
        try:
            xwb_raw = xnatools.build_xma(wav, QUALITY)
        finally:
            os.remove(wav)
        e = xact.read_wavebank(xwb_raw).entries[0]
        if e.fmt.tag != xact.TAG_XMA or not e.seek:
            raise SystemExit("%s: XACT did not build an XMA wave with a seek table" % src["path"])
        xmatracks._check_blocks(e.data, e.seek)
        if loop and not e.loop_length:   # (as xmatracks.encode: the loop on XMA's 128-sample grid)
            e.loop_start, e.loop_length = 0, (e.duration // 128) * 128
        if len(e.data) > xmatracks.XMA_MAX:
            raise SystemExit("%s: %.1f MB of XMA, over XACT's 8 MB in-memory limit" % (src["path"], len(e.data) / 1e6))
        xwb = None
    loop = bool(e.loop_length)
    xsb, xwb_new = xmatracks.banks_for(src["cue"], e, loop)
    if xwb is None:   # (cache the entry as banks_for wrote it; xsb is rebuilt each run, it is tiny)
        xwb = xwb_new
        open(cache + ".xwb", "wb").write(xwb)
    rate = e.fmt.rate or 1
    info = {"cue": src["cue"], "title": src["title"], "seconds": round(e.duration / rate, 3), "rate": e.fmt.rate,
            "channels": e.fmt.channels, "codec": "XMA", "loop": loop}
    return xsb, xwb, info


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="*", help="track numbers (01 49 ...) to build, for a test")
    ap.add_argument("--out", default=None, help="the .hodmusic to write (default %s)" % DEFAULT_OUT)
    ap.add_argument("--pcm", metavar="OST_PAK", help="build the handout's PCM pack from this ost.pak instead (a test)")
    a = ap.parse_args()
    out = a.out or DEFAULT_OUT
    os.makedirs(WORK, exist_ok=True)
    if a.pcm:
        man = build_pcm_pack(a.pcm, out, work=WORK)
        print("Wrote %s: %.1f MB, needs %d MiB sound memory" % (out, os.path.getsize(out) / 1e6,
                                                                man["needs_sound_heap_mib"]))
        return
    xnatools, xmatracks, xact, musicpack = load_hodlib()
    tracks, banks = [], {}
    for src in sources(a.only):
        xsb, xwb, info = encode_track(src, xnatools, xmatracks, xact)
        banks[src["cue"]] = (xsb, xwb)
        tracks.append(info)
        print("%-14s %-43s %6.1f s  %s  %7d bytes" % (src["cue"], src["title"][:43], info["seconds"],
                                                       "loop" if info["loop"] else "once", len(xwb)), flush=True)
    man = write_pack(out, tracks, banks, musicpack, "Tomba! (1997) soundtrack, %d tracks, for HoD's music menu. "
                     "Private: built from your own copy of Tomba!; do not share." % len(tracks), work=WORK)
    total = sum(len(x) + len(y) for x, y in banks.values())
    print("Wrote %s: %d tracks, %.1f MB, needs %d MiB sound memory" % (out, len(tracks), os.path.getsize(out) / 1e6,
                                                                       man["needs_sound_heap_mib"]))
    if total and man["needs_sound_heap_mib"] != 16:
        print("Note: a track is larger than the stock game holds; turn on HoD Tools' sound-memory game mod.")


if __name__ == "__main__":
    main()
