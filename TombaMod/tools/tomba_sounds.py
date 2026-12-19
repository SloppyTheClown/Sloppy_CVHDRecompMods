"""tomba_sounds: Tomba's own sound effects from the user's Tomba! disc (cues TOMBA_LAND, TOMBA_THROW, TOMBA_JUMP),
added to the seat's voice banks for the mod (into_voice_bank).

The samples are the ones the user picked from the reference dump (TombaMod/references/audio/wvd/SND_INI/<chunk>_<n>.wav,
made by dump_tomba_refs.py: n counts samples across the whole WVD, not per chunk). They are decoded the same way
(dump_tomba_refs.vag_samples) at the dump's 22050 Hz: the game's own rate per tone is not decoded, but the user chose
them by ear at that rate. Played at the sounds' own pitch, not resampled.

One cue (TOMBA_WALL, v40) is cut from the user's own recording of the game instead (CLIP, below): no dumped sample
matches its sound.

What it does not do: read the dump's WAV files (the dump is the user's reference copy; the mod is built from the disc), share
or upload anything (the bank is the user's own game data, inside the mod they build on this PC).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dump_tomba_refs   # noqa: E402  (the dump's ADPCM decoder: one copy of it)
import tomba_disc        # noqa: E402

BANK = "SE_TOMBA"                 # built as its own bank, then merged into the seat's voice banks (into_voice_bank)
# cue -> (WVD bank, sample number in the dump's numbering, rate factor). The factor plays the sample that many times
# faster than the dump's 22050 Hz (pitched(): linear resampling); 1.0 = as the user picked it by ear.
# User picks 2026-12-08/09: landing 0_00, throwing a weapon 0_01, jump start 0_29, his "agh" when hurt 0_32.
# v32 (user recordings TombaSlidenRunSFX / TombaChargeSFXnHitFX, matched by work/probe_video_sfx.py, scan_sample_times.py
# and fine_rate.py; normalised correlation, 1.0 = the same waveform): the game plays its effects slower than the dump.
#   footstep: SND_INI 0_00 at x0.84 (score 0.88), every 0.27 s while he walks (13 steps in the clip);
#   slide:    SND_INI 0_16 at x0.84 (0.67), once as the slide starts (v31's 0_22 was the "weird squeak");
#   charge:   the throw SND_INI 0_01 repeated every 0.26 s: 4 ticks at x0.855 (0.97), then x1.02 (0.90-0.97) until he
#             lets go (v31 baked x1.0/1.12/1.26 steps: too high).
#   hit:      v38 (user clips TombaHitEnemySFX / TombaHitWallSFX, work/v38_ref; the clips' sound lags their picture by
#             ~0.9 s): an enemy hit is SND_INI 0_05 at x2.0 (fine_rate score 0.999, a 0.79 s sample heard ~0.4 s);
#             a wall hit is SND_INI 0_00 at x0.855 (0.85; a louder click ~0.06 s before it is unmatched);
#   wall:     v40 (user test v39: "I still don't hear the new SFX for hitting walls"): 0_00 is a 0.05 s thud (the
#             footstep sample), the clip's 2nd half only. Its louder click at 2.37 s matches no dumped sample at any
#             rate (fine_all best 0.36: an SPU noise voice or an undumped bank, unverified), so the cue is the clip's
#             own audio, click + thud, 2.355-2.545 s (silence on both sides; level as the dump's: thud RMS 2124 vs 2295).
#   staff:    the pig's cast, SND0140 1_19 at x0.855 (0.92, TombaOrangeBossAttack_2 at 1.65/7.17/12.68 s);
#   boulder:  SND0141 1_23 at x0.855 (0.54, a 1.16 s rumble that starts 0.45 s after each cast and runs over the break).
CUES = (("TOMBA_LAND", "SND_INI", 0, 1.0), ("TOMBA_THROW", "SND_INI", 1, 1.0), ("TOMBA_JUMP", "SND_INI", 29, 1.0),
        ("TOMBA_HURT", "SND_INI", 32, 1.0),
        ("TOMBA_SLIDE", "SND_INI", 16, 0.84), ("TOMBA_STEP", "SND_INI", 0, 0.84),
        ("TOMBA_CHARGE1", "SND_INI", 1, 0.855), ("TOMBA_CHARGE2", "SND_INI", 1, 1.02),
        ("TOMBA_HIT", "SND_INI", 5, 2.0), ("TOMBA_WALL", "CLIP", ("TombaHitWallSFX.wav", 2.355, 2.545), 1.0),
        ("TOMBA_STAFF", "SND0140", 19, 0.855), ("TOMBA_BOULDER", "SND0141", 23, 0.855),
        ("TOMBA_LAUGH", "SND_INI", 34, 0.855))   # (manifest 59: the rate matched to TombaIdleAndLaugh.mp4)
# CLIP cues: (file in CLIP_DIR, start s, end s) of a mono 16-bit 22050 Hz recording. Made from the user's clip with
#   ffmpeg -i TombaHitWallSFX.mp4 -vn -ac 1 -ar 22050 -c:a pcm_s16le TombaHitWallSFX.wav
CLIP = "CLIP"
CLIP_DIR = os.path.join(os.path.dirname(HERE), "references", "audio", "clips")
# USE_CLIPS = False plays a CLIP cue's nearest disc sample instead (v38's match for the wall hit: SND_INI 0_00 at
# x0.855, the thud without the click; quieter than the recording). Not used by any build since the handout ships the
# cut (user 2026-12-11); kept as the fallback if a clip ever has to come out.
USE_CLIPS = True
# CLIP_PRECUT: CLIP_DIR holds only each cue's cut (precut_name), not the whole recording. The handout builder ships
# those cuts (make_tomba_builder_release writes them with write_precut), so it carries no more than the cue itself.
CLIP_PRECUT = False
CLIP_STAND_INS = {"TombaHitWallSFX.wav": ("SND_INI", 0, 0.855)}
CLIP_FADE = 44                    # samples (2 ms) of fade in/out so the cut never clicks on its own
# v43 (user test v42: wall hit still silent; work/v43/probe_bank.py): the clip is the game's mixed output, so its peak is
# 5635 and RMS 1040, while every dumped sample is a full-scale SPU wave (peaks 27800-30900, RMS 3800-8200) that the game
# plays at the same cue volume: the cut was ~15 dB under the others. A CLIP cue is scaled so its peak is the dumped ones'.
CLIP_PEAK = 30000
# Simon's hurt voice is muted (user test v22: "Mute simons hurt voice too"): his *_DAM cues stay in the bank (the game
# looks them up by name) but their sounds play this short silent wave, added to the bank as one more cue.
SILENCE = "TOMBA_SILENCE"
SILENCE_SAMPLES = 1024            # (about 46 ms at 22050 Hz: long enough for the checks' "has samples" rule)
HOST_HURT_SUFFIX = "_DAM"         # (VX_CIM_DAM, VX_CIM1_DAM ... VXJ_CIM6_DAM: work/list_simon_cues.py, 2026-12-09)
RATE, CHANNELS = dump_tomba_refs.SAMPLE_RATE, 1
# The bank's layout and levels are the Shield Rod's (HoD Tools hodlib/rom_art/shield_rod_bank.json: "layout": "cvhd",
# category 9, volume 68), a script-played effects bank known to be heard. v15 wrote the "simple" layout (one plain cue
# a wave) with category 9: the log showed every cue found and played, yet none was heard (user test v15). The simple
# layout's documented category is 7 (voices); 9 is only used with the cvhd layout (one complex cue a wave, the game's
# distance attenuation on each sound). Which of the two silenced v15 is unverified.
CATEGORY = 9                      # the game's effects category (HoD Tools sotn_audio EFFECT_CATEGORY)
VOLUME = 68                       # XACT volume byte of the Shield Rod's effects (sotn_audio SHIELD_ROD_VOLUME)


def samples(disc, bank_name):
    """[16-bit samples] of every sample of /SOUND/<bank_name>.WVD, in the dump's numbering."""
    wvd = "/SOUND/%s.WVD" % bank_name
    if wvd not in disc.files:
        raise SystemExit("%s is not on the Tomba! disc image" % wvd)
    out = []
    for chunk in dump_tomba_refs.wvd_chunks(disc.read(wvd)):
        if dump_tomba_refs.vag_like(chunk):
            out += dump_tomba_refs.vag_samples(chunk)
    return out


def precut_name(spec):
    """File name of a CLIP cue's cut alone: TombaHitWallSFX.wav 2.355-2.545 -> TombaHitWallSFX_cut2355-2545.wav."""
    name, start, end = spec
    return "%s_cut%d-%d.wav" % (os.path.splitext(name)[0], round(start * 1000), round(end * 1000))


def write_precut(spec, out_dir):
    """Write the samples of one CLIP cue (unfaded, unscaled) from the full recording in CLIP_DIR to out_dir."""
    import wave as wavefile
    name, start, end = spec
    with wavefile.open(os.path.join(CLIP_DIR, name)) as w:
        params = w.getparams()
        w.setpos(int(start * RATE))
        raw = w.readframes(int(end * RATE) - int(start * RATE))
    out = os.path.join(out_dir, precut_name(spec))
    with wavefile.open(out, "wb") as w:
        w.setparams(params)
        w.writeframes(raw)
    return out


def clip_cues():
    """The CLIP cues' specs (file, start s, end s)."""
    return [n for _cue, bank_name, n, _factor in CUES if bank_name == CLIP]


def clip_samples(spec):
    """[16-bit samples] of one CLIP cue: (file, start s, end s), faded at both ends."""
    import wave as wavefile
    name, start, end = spec
    if CLIP_PRECUT:                     # (the file is the cut alone)
        name, start, end = precut_name(spec), 0.0, end - start
    path = os.path.join(CLIP_DIR, name)
    if not os.path.isfile(path):
        raise SystemExit("%s is missing: make it from the user's clip (ffmpeg line above CLIP in tomba_sounds.py)" % path)
    with wavefile.open(path) as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
            raise SystemExit("%s: expected mono 16-bit %d Hz" % (path, RATE))
        raw = w.readframes(w.getnframes())
    import array
    data = array.array("h", raw)
    if sys.byteorder == "big":
        data.byteswap()
    out = list(data[int(start * RATE):int(end * RATE)]) if not CLIP_PRECUT else list(data)
    if len(out) < 2 * CLIP_FADE:
        raise SystemExit("%s: the cut %.3f-%.3f s is too short" % (path, start, end))
    for i in range(CLIP_FADE):
        out[i] = int(out[i] * i / CLIP_FADE)
        out[-1 - i] = int(out[-1 - i] * i / CLIP_FADE)
    peak = max(abs(s) for s in out)
    if peak == 0:
        raise SystemExit("%s: the cut %.3f-%.3f s is silent" % (path, start, end))
    gain = CLIP_PEAK / peak
    return [max(-32768, min(32767, int(round(s * gain)))) for s in out]


def pitched(wave, factor):
    """16-bit samples played factor times faster (linear interpolation; factor > 1 is higher and shorter)."""
    out = []
    n = int(len(wave) / factor)
    for i in range(n):
        at = i * factor
        k = int(at)
        nxt = wave[k + 1] if k + 1 < len(wave) else wave[k]
        out.append(int(round(wave[k] + (nxt - wave[k]) * (at - k))))
    return out


def bank(tomba):
    """{"SE_TOMBA.xsb": bytes, "SE_TOMBA.xwb": bytes}, checked by HoD Tools' writer."""
    from hodlib import romsound
    from hodlib.cotm_nathan_audio import _big_endian    # (the bank wants big-endian PCM16)
    disc = tomba_disc.TombaDisc(tomba)
    banks = {}
    waves = []
    for cue, bank_name, n, factor in CUES:
        if bank_name == CLIP and USE_CLIPS:
            wave = clip_samples(n)
            waves.append((_big_endian(wave), len(wave)))
            continue
        if bank_name == CLIP:
            bank_name, n, factor = CLIP_STAND_INS[n[0]]
        if bank_name not in banks:
            banks[bank_name] = samples(disc, bank_name)
        found = banks[bank_name]
        if n >= len(found):
            raise SystemExit("%s: sample %d for %s not found (%d samples)" % (bank_name, n, cue, len(found)))
        wave = found[n] if factor == 1.0 else pitched(found[n], factor)
        waves.append((_big_endian(wave), len(wave)))
    waves.append((_big_endian([0] * SILENCE_SAMPLES), SILENCE_SAMPLES))   # (the last wave: into_voice_bank relies on it)
    names = [c[0] for c in CUES] + [SILENCE]
    return romsound.write_cvhd_bank(BANK, waves, names, RATE, CHANNELS, [CATEGORY] * len(names), [VOLUME] * len(names))

def into_voice_bank(xsb, xwb, own):
    r"""(xsb, xwb) of a host voice bank with Tomba's cues added (own: bank()'s output).

    Why: hod.sound_bank only opens D:\data\sound\<name>, and a package's files are not there (v16/v17 log:
    NtCreateFile FAILED on D:\data\sound\SE_TOMBA.xsb, so no Tomba cue was ever loaded). The seat's voice bank
    (data/sound/VX_CH.xsb in the package, installed as VX_CH<seat>) is loaded by the game itself, so its cues are
    in memory for hod.sound. Simon's bank keeps its 2 XMA waves and 14 cues in their places (the host's own voice
    cues still play); XACT keeps a format per wave, so the 3 PCM waves sit after them. The cue hash table is
    rebuilt as HoD Tools' one-chain fallback (every lookup compares names), since the game's hash is not known.
    """
    from hodlib import xact
    sb, wb = xact.read_soundbank(xsb), xact.read_wavebank(xwb)
    tsb, twb = xact.read_soundbank(own[BANK + ".xsb"]), xact.read_wavebank(own[BANK + ".xwb"])
    if tsb.variations or len(tsb.wavebank_names) != 1 or len(sb.wavebank_names) != 1:
        raise SystemExit("voice bank merge expects one wave bank each and no variation tables in %s" % BANK)
    tracks, sounds = len(wb.entries), len(sb.sounds)
    silent_track = tracks + len(twb.entries) - 1      # (bank() writes the silent wave last)
    muted = 0
    for c in sb.cues:                                 # (the host's hurt voice: its sounds play the silent wave)
        if c.name.endswith(HOST_HURT_SUFFIX) and c.sound is not None:
            s = sb.sounds[c.sound]
            if s.complex:
                raise SystemExit("host hurt cue %s is a complex sound: the mute expects simple ones" % c.name)
            s.track = silent_track
            muted += 1
    if not muted:
        raise SystemExit("no host hurt cue (*%s) found to mute" % HOST_HURT_SUFFIX)
    wb.entries += twb.entries
    for s in tsb.sounds:
        if not s.complex:
            s.track += tracks
            continue
        for clip in s.clips:
            for e in clip.events or ():
                if e.type == xact.Event.PLAY_WAVE:
                    pw = e.play_wave()
                    e.payload = xact.Event._PW.pack(pw["unknown"], pw["flags"], pw["track"] + tracks, pw["wavebank"],
                                                    pw["loop_count"], pw["pan_angle"], pw["pan_arc"])
    sb.sounds += tsb.sounds
    for c in tsb.cues:
        c.sound = None if c.sound is None else c.sound + sounds
    simple = [c for c in sb.cues + tsb.cues if c.simple]
    sb.cues = simple + [c for c in sb.cues + tsb.cues if not c.simple]   # (the writer wants simple cues first)
    sb.hash_buckets = sb.hash_heads = sb.hash_next = None
    out_xsb, out_xwb = xact.write_soundbank(sb), xact.write_wavebank(wb)
    names = [c.name for c in xact.read_soundbank(out_xsb).cues]          # read back: every cue still there
    missing = [c.name for c in sb.cues if c.name not in names]
    if missing or len(xact.read_wavebank(out_xwb).entries) != len(wb.entries):
        raise SystemExit("voice bank merge lost cues %s or waves" % missing)
    return out_xsb, out_xwb
