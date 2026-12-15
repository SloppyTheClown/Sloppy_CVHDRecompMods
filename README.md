# Sloppy_CVHDRecompMods

Mods for **HarmonyRecomp**, the static recompilation of *Castlevania: Harmony of Despair* (XBLA) for Windows,
made for the **HoD Tools** Mod Loader (`.hodmod` characters, `.hodmusic` music packs).

**No game assets are in this repository or its releases.** Every mod is built on the player's own PC from
their own copies of the games. See [`docs/LEGAL.md`](docs/LEGAL.md).

## Mods

| Mod | What it adds | Download | Source | State |
| --- | --- | --- | --- | --- |
| **Tomba** | Tomba (*Tomba!*, PS1 1997) as a playable character on the Simon host: grapple, boomerangs, blackjack / grapplejack, the Evil Pig Bags as sub-weapons, slide and dive kicks, online play | [Tomba builder v0.2.1](https://github.com/SloppyTheClown/Sloppy_CVHDRecompMods/releases/tag/tomba-builder-v0.2.1) | [`TombaMod`](TombaMod) | Playable; in testing |
| **Tomba! OST** | The 49 tracks of the *Tomba!* soundtrack as a HoD Tools music pack (" [Tomba!]" after each title) | Made by the same [Tomba builder](https://github.com/SloppyTheClown/Sloppy_CVHDRecompMods/releases/tag/tomba-builder-v0.2.1) (needs *Tomba! Special Edition*) | [`TombaMusic`](TombaMusic) | Built; not yet tested in game |

### How to get the Tomba mod

1. Download `TombaBuilder_v0.2.1.zip` from the [release](https://github.com/SloppyTheClown/Sloppy_CVHDRecompMods/releases/tag/tomba-builder-v0.2.1)
   and unzip it inside your game folder (the one with `harmonyrecomp.exe`).
2. Drag your own *Tomba!* (the Special Edition folder or `Tomba.exe`, or a PS1 `.cue` / `.chd` / `.iso` / `.zip`)
   onto `Make_Tomba_Mod.bat`.
3. In HoD Tools, add the `tomba.hodmod` (Mod Loader) and `tomba_ost.hodmusic` (Music) it wrote.

The release's own README has the details. You need HarmonyRecomp v0.6, HoD Tools next to the game, and the
Simon Belmont DLC.

## Other mods for the recomp

* [DanaCrysalis/CVHDmods](https://github.com/DanaCrysalis/CVHDmods): Nathan Graves, Rusty, Shanoa's glyphs,
  Alucard's familiars and Shield Rod, the Catacombs chapter.
* [HoD Tools](https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools): the Mod Loader, Level
  Editor and Enemy Maker these mods are built for.

## Layout

```
TombaMod/
  tools/              the mod: make_tomba_mod.py (build), tomba_behaviour.lua (his moves, in game),
                      check_tomba_mod.py (offline check), the Tomba! disc/sprite/sound readers,
                      tomba_handout.py (the builder players run), make_tomba_builder_release.py
  builder_release/    the release's Make_Tomba_Mod.bat and player README
  Build_TombaMod.bat  developer build + check + install
TombaMusic/
  tools/              make_tomba_music.py (XMA via XACT, or PCM from the Special Edition's ost.pak)
docs/LEGAL.md         what is and is not in this repository
tools/check_repo.py   no game files, binaries, local paths or personal details
```

## Building from source (developers)

The developer scripts expect this repository as the workspace root, with two folders you add yourself
(both are git-ignored):

* `_references/_clones/HoD-Tools/`: a clone of [HoD Tools](https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools)
  (its `hodlib` reads and writes the mod formats);
* `_Releases/CastlevaniaHOD/HarmonyRecomp/`: the installed game (`harmonyrecomp.exe`, with the Simon DLC).

Then see [`TombaMod/README.md`](TombaMod/README.md) and [`TombaMusic/README.md`](TombaMusic/README.md).
Needs Windows, Python 3.11+ with numpy and Pillow.

Before a commit: `python -I tools/check_repo.py`.

## Licence and credits

The source in this repository is MIT ([`LICENSE`](LICENSE)). The Tomba builder **release** bundles parts of
HoD Tools (hodlib, GPL-3.0), so the release as a whole is distributed under the GPL-3.0.

* **HoD Tools** by diabloterrorgf: the mod formats, the character host, the Mod Loader.
* **HarmonyRecomp** (https://github.com/Wrexxial/HarmonyRecomp), built with **ReXGlue**, with thanks to **Xenia**.
* *Tomba!* is by Whoopee Camp; *Castlevania: Harmony of Despair* is by Konami. These are unofficial fan mods,
  not affiliated with either. You need to own the games.
