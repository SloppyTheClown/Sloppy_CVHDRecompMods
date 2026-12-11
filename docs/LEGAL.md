# What is (and is not) in this repository

* **In it:** our own source code (Python build tools, the Lua behaviour script), batch wrappers and docs.
* **Not in it:** any *Tomba!* or *Castlevania: Harmony of Despair* data: no disc images, sprites, sounds, music,
  game packages, DLC files or built `.hodmod` / `.hodmusic` packs. `tools/check_repo.py` refuses those file types.
* **The Tomba builder release** holds the same code, the unchanged HoD Tools parts it needs (GPL-3.0, with their
  licence and notice), a one-file exe of the builder, and two tiny cuts from our own gameplay recordings that do
  not exist as files on the disc (four 35x20 seashell poses and a 0.19 s wall-hit sound). Everything else is read
  from the player's own copies at build time.
* **The packs the builder makes hold the player's own game data.** Keep them for yourself; every player builds
  their own.
