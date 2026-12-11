# Tomba! OST music pack

A HoD Tools music pack (`.hodmusic`) with the 49 tracks of the Tomba! (1997) soundtrack, for
Castlevania: Harmony of Despair's music menu and for stage music in HoD Tools levels. It is separate
from the Tomba character mod (`..\TombaMod`): either works without the other.

**Private.** The pack is built from your own rips of Tomba!'s music; never share the `.hodmusic`.

## Build and install

Close the game, then run `Build_TombaMusic.bat`. It:

1. encodes every `NN_Title.wav` in `TombaMod\references\audio\ost` to XMA with XACT, through HoD Tools'
   own music code (`tools\make_tomba_music.py`);
2. writes `_Releases\TombaOST_v0.1\tomba_ost.hodmusic` (titles come from the file names, each followed by " [Tomba!]" so they stand apart from HoD's own tracks in the music menus);
3. adds it to the HoD Tools Mod Loader and installs it into the game (`tools\install_hodmusic.ps1`).
   A new build replaces the old one in the same package.

Every track loops whole; tracks under 8 s (the jingles 05 and 49) play once. Encoded tracks are cached
in `F:\Builds\TombaMusic\work`, so a rebuild only re-encodes changed WAVs.

Needs: Python 3 with numpy, the HoD Tools source clone (`_references\_clones\HoD-Tools`), XACT
(`XactBld3.exe` from Microsoft's XNA Game Studio 4.0, unpacked to `F:\Builds\XNA\Tools`), and the
installed game (`_Releases\CastlevaniaHOD\HarmonyRecomp`).

## What it does not do

* It does not set loop points inside a track: each WAV must already be one clean loop.
* It does not pick which stage plays which track: choose tracks in the game's music menu or in HoD Tools.
* It does not rip the music from Tomba!: the WAVs must already be in `TombaMod\references\audio\ost`.

## Credits

HoD Tools (music packs, XMA banks, the Mod Loader): https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools (GPLv3).
XACT: Microsoft XNA Game Studio 4.0.
