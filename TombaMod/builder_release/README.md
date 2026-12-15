# Tomba! mod builder for Castlevania: Harmony of Despair - v0.2.1

Makes the Tomba character mod (and the Tomba! soundtrack pack) **on your PC, from your own copy of Tomba!**.
This download holds no Tomba! disc files and no Konami game data: only the program that converts your copy, plus
two tiny cuts from the author's own gameplay recordings (see below).

## What you need

* Castlevania: Harmony of Despair as **HarmonyRecomp**, with **HoD Tools** next to the game and the
  **Simon Belmont DLC** installed (Tomba is built on Simon's character).
* Your own **Tomba!** (or Tombi!) in one of these forms:
  * **Tomba! Special Edition** (PC): its install folder, `Tomba.exe`, or `assets\data\t_data_u.car`
    (`t_data_e` / `t_data_j` work too). This is the only one that also gives you the soundtrack pack.
  * The original **PS1 disc** as `.cue` + `.bin`, `.chd`, `.iso`, or a `.zip` of one of those.

## How to use it

1. Unzip this folder **inside the game's folder** (the one with `harmonyrecomp.exe`), so the builder can find
   the game and your Simon DLC.
2. Either **drag** your Tomba! (the disc image, the Special Edition folder or `Tomba.exe`) **onto
   `Make_Tomba_Mod.bat`**, or copy the disc image into this folder and **double-click** `Make_Tomba_Mod.bat`.
3. It checks the game (a damaged or different disc is refused) and writes, into the **`Your Tomba mod`** folder:
   * `tomba.hodmod`: Tomba as a playable character.
   * `tomba_ost.hodmusic`: the Tomba! soundtrack (Special Edition only; with a PS1 disc, drop the
     Special Edition's `assets\ost.pak` on the .bat as well, or it is skipped: the PS1 disc has no recorded music).
4. In HoD Tools: **Mod Loader** -> add `tomba.hodmod` and turn it on; **Music** tab -> add `tomba_ost.hodmusic`.
   Start the game from HoD Tools; Tomba is in the character select.

Building takes well under a minute. If it fails it says why; an unexpected error writes
`tomba_builder_log.txt` here: send that file to the mod's author.

## What it does not do

* It does not contain any Tomba! disc files or Konami data, and does not download or upload anything. Everything
  except the two recording cuts below is read from your copies.
* It does not install or switch on the mod (HoD Tools does that) and does not change your Tomba! or HoD files.
* The files it makes **hold your own game data: keep them for yourself, do not share them.** Each player runs
  the builder on their own copy.

## What comes from recordings

Two pieces are not on the Tomba! disc as usable files, so they were cut from the author's own gameplay recordings
and come with the builder (`builder\recorded\`): the yellow pig bag's spinning seashell (4 small poses, 35x20 px)
and the 0.19 s wall-hit sound. The mod you build is the same as the author's.

## Source and licence

`builder\` holds the full source: the builder's Python code (run directly with Python 3 + numpy + Pillow when
`builder\Make_Tomba_Mod.exe` is absent) and, in `builder\hod_tools\`, the parts of HoD Tools it uses (hodlib),
unchanged, with HoD Tools' `LICENSE` (GPL-3.0) and `NOTICE.md`. Because it includes hodlib, the builder as a
whole is distributed under the GPL-3.0.

## Credits

* **HoD Tools** by diabloterrorgf (GPL-3.0): the mod format, the character host and the readers this builder uses -
  https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools
* **HarmonyRecomp** (https://github.com/Wrexxial/HarmonyRecomp), built with **ReXGlue**, with thanks to **Xenia**.
* Tomba! is by Whoopee Camp; Castlevania: Harmony of Despair is by Konami. This is an unofficial fan mod, not
  affiliated with either. You need to own both games.
