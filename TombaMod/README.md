# TombaMod

Tomba as a playable character in Castlevania: Harmony of Despair (HarmonyRecomp), made as a HoD Tools
character-host mod on the Simon host.

Players do not need anything here: they use the **Tomba builder** release (see the repository README).
This folder is the source, for developers.

## Build (developer)

Run `Build_TombaMod.bat`. It:

1. builds `tomba.hodmod` from your own Tomba! (Steam Special Edition) and HoD files
   (`tools/make_tomba_mod.py`), into `_Releases/Tomba_v<version>/`;
2. checks it offline (`tools/check_tomba_mod.py`; picture in `work/tomba_check.png`);
3. installs it in the HoD Tools Mod Loader (`tools/install_hodmod.ps1`, its web API on port 8780),
   replacing the copy added before. Turn the mod on once in HoD Tools; it stays on after rebuilds.

The release version is `RELEASE_VERSION` in `tools/make_tomba_mod.py`. The built pack holds Tomba! art and
Simon-DLC files: never share it. Share the builder instead.

It does not touch either game's files and does not publish anything.

## The builder release

`python tools/make_tomba_builder_release.py --exe` assembles `_Releases/TombaBuilder_v<version>/`: our modules,
the unchanged HoD Tools parts it needs (from your `_references/_clones/HoD-Tools` clone, checked against git),
`builder_release/` (the player's `.bat` and README) and a PyInstaller one-file exe (`pip install pyinstaller`).
It then runs an asset check: no file may equal a disc file, a `references/` or `work/` file, and only the
expected recording cuts may be pictures or sounds. The recording cuts come from `references/sprites/video/`
(`tools/extract_video_shell.py`, from your own capture) and `references/audio/`; they are not in this repository.

`tools/tomba_handout.py` is what the player's `Make_Tomba_Mod.bat` runs: it finds the disc or Special Edition
files, checks them against `tools/tomba_disc_fingerprint.json`, finds the game, and builds both packs.

## Reference dump (personal use)

`Dump_Tomba_References.bat` unpacks Tomba's sprites and sounds from your own Tomba! into `references/`
(frame banks as numbered PNGs, sprite pages, palettes, sound-bank samples, the soundtrack). The frame numbers
are what `TOMBA_ANIMS` in `tools/make_tomba_mod.py` uses. `references/` is your game's data: never share it.

## Layout

| Path | What |
|---|---|
| `tools/make_tomba_mod.py` | builds the mod (art, sounds, items, host setup) |
| `tools/tomba_behaviour.lua` | his moves in game: grapple, boomerangs, pig bags, slide, online replay |
| `tools/check_tomba_mod.py` | offline check: body frames, palettes, portrait, name text |
| `tools/tomba_handout.py`, `make_tomba_builder_release.py` | the player builder and its release assembly |
| `tools/tomba_disc.py`, `list_psx_bin.py`, `extract_psx_bin.py`, `gam_unpack.py` | read the Tomba! disc / `.car` and its `.GAM` sprite sheets |
| `tools/tomba_bank.py`, `tomba_model.py`, `tomba_fx_art.py` | frame banks, 3D boomerang models, effect art |
| `tools/tomba_sounds.py`, `dump_tomba_refs.py` | sound banks (ADPCM), the reference dump |
| `tools/magnes_points.py` | the grapple's hook points, read from the installed DLC stages |
| `tools/install_hodmod.ps1` | hands any `.hodmod` to the HoD Tools Mod Loader |
| `PIGBAG_STATS.md` | the Evil Pig Bag sub-weapon numbers |

The other `tools/*.py` are small research probes (sprite pages, tiles, contact boxes).

Credits: HoD Tools (diabloterrorgf, GPL-3.0; imported, not copied here), HarmonyRecomp, ReXGlue, Xenia.
