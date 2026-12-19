# Pig bag stats: which game skill to base each bag on

**Chosen (v41, 2026-12-10):** blue = Acidic Bubbles with power 6 / 20, orange = Ricochet Rock, green = Dark Inferno, yellow = Ice Needle. Details: `.LLM_workspace/NOTES/tomba-pigbag-v41.md`.

Made 2026-12-10 from the game's own skill tables (base game + all 13 DLC packages).
Regenerate: `.LLM_workspace/work/pigbag_stats/skill_stats.py` (all 144 rows to CSV) and `tables.py` (these tables).

## How to read the tables

* **Power Lv1 / Lv9**: the row's two power numbers. The game scales between them by skill level
  (copies collected): power = Lv1 + (Lv9 - Lv1) x 0.125 x (level - 1). Your INT/STR and the enemy's
  resistances are applied on top, the same way for every row, so these numbers compare directly.
* **MP**: cost per cast.
* **Hit repeat**: frames (60 = 1 s) before the same shot can hit the same enemy again; **1 = hits once
  and is gone** (a single-hit projectile). Probable reading (fits every row; not traced in code).
* **Cap**: a per-row count. For Acidic Bubbles it is the max bubbles (confirmed); for the rest it is
  probably the most shots on screen. Not the per-cast projectile count (that grows with level, see the last column).
* **Element**: bits read from the rows (1 slash, 2 strike, 4 pierce, 8 fire, 16 ice, 32 lightning,
  64 light, 128 dark, 512 curse?, 1024 poison). Probable, matched by name.
* **Rate of fire**: there is **no cooldown field** in these rows. How fast you can cast comes from the
  character's throw/cast animation and the MP cost, so MP is the real "rate" knob; hit repeat decides how
  fast a lingering shot (rock, bomb, meteor) re-hits.
* **Growth**: from tracing each shot's code in default.xex (`.LLM_workspace/NOTES/skill-levels.md`); not
  checked in game. "Power only" = the level changes nothing else. Rows marked "not traced" (mostly DLC) are
  described from the games, not from code.
* Picking a row also picks its element and MP; the bags' extra multipliers (below) stay ours.

## What the bags do now

All four bags copy the **Knife** row (subweapon 0x60F): pierce, power 4 / 24, MP 6.

| bag | what it does | hits per cast | power per hit (Lv1 / Lv9) |
|---|---|---|---|
| Blue | 3 spores (0.45/0.6/0.75 s), +-15 deg, 200 px/s, 2 s life, burst on hit/wall/floor | up to 3 | 4 / 24 each = 12 / 72 per cast |
| Orange | (manifest 59) rock bounces in place, moves when hit, breaks on the first bounce after its life | every enemy it passes, again each 0.4 s | 4 / 24 |
| Green | rock rises 110 px (x1.0), falls as a 45 deg meteor (x1.5, re-hit 0.25 s), explodes (x2.0) + 8 chunks | 3 phases | rise 4 / 24, fall 6 / 36, blast 8 / 48 |
| Yellow | seashell 40 px/s accelerating to 420 px/s, 2.5 s, one hit then a puff | 1 | x1.5 = 6 / 36 |

### Blue (3 spores)

| skill | kind (item) | element | power Lv1 / Lv9 | MP | hit repeat (frames) | cap | what it does / growth |
|---|---|---|---|---|---|---|---|
| Knife | subweapon 60F | pierce | 4 / 24 | 6 | 1 | 1 | fast straight dagger; +0/1/2 extra knives at Lv1-4/5-8/9. **Current base of all bags** |
| Poison Spores | spell 754 | poison | 7 / 56 | 12 | 15 | 3 | spore cloud; 4/6/8 spores at Lv1-4/5-8/9, each at full power |
| Moldy Corpse | soul 6A3 | poison | 7 / 56 | 12 | 15 | 1 | Poison Spores as a soul (same shot class) |
| Acidic Bubbles | spell 74A | strike+poison | 4 / 16 | 15 | 1 | 12 | bubble spray; 6/7/8/10/12 bubbles by level, max 12 |
| Glasya Labolas | soul 683 | strike+poison | 4 / 16 | 15 | 1 | 3 | Acidic Bubbles as a soul |
| Ice Needle | spell 74C | pierce+ice | 6 / 24 | 15 | 1 | 6 | needle fan; 2/3/4 needles at Lv1-3/4-6/7-9 |
| Frozen Shade | soul 69B | pierce+ice | 6 / 24 | 15 | 1 | 3 | Ice Needle as a soul (spawn-N-children class) |
| Demonseed | spell 74F | strike | 5 / 20 | 15 | 1 | 9 | seeds; count 3,4,5,6,6,7,7,8,8 by level (probable) |
| Featherblades | spell 753 | pierce | 9 / 54 | 10 | 1 | 2 | feather spread; power only |
| Harpy | soul 693 | pierce | 9 / 54 | 10 | 1 | 2 | Featherblades as a soul |
| Shuriken | subweapon 616 | slash | 5 / 30 | 10 | 1 | 5 | 2/3/4 stars at Lv1-4/5-8/9 |
| Kunai | subweapon 617 | pierce | 5 / 30 | 10 | 1 | 4 | 2/3/4 wavy kunai; Lv9 wider wave |
| Throwing Star | subweapon 622 dlc16 | slash+pierce | 8 / 32 | 10 | 1 | 5 | DLC; growth not traced |
| Ukoback | soul 6AA dlc02 | fire | 6 / 48 | 5 | 30 | 10 | DLC fire spray; growth not traced |

### Orange (rolling boulder)

| skill | kind (item) | element | power Lv1 / Lv9 | MP | hit repeat (frames) | cap | what it does / growth |
|---|---|---|---|---|---|---|---|
| Ricochet Rock | subweapon 613 | pierce | 6 / 48 | 12 | 12 | 3 | rock that bounces off walls; lifetimes 3.0+0.25xLv and 4.0+0.25xLv s |
| Lerajie | soul 6A4 | pierce | 6 / 48 | 12 | 12 | 2 | Ricochet Rock as a soul (same class) |
| Wrecking Ball | subweapon 619 | strike | 9 / 72 | 12 | 12 | 3 | heavy ball; size 1+0.0625xLv (probable) |
| Cave Troll | soul 68F | pierce | 9 / 72 | 10 | 20 | 1 | rolling/charging troll; a value = Lv+1 (meaning unknown) |
| Boomerang | subweapon 615 | slash | 6 / 48 | 10 | 20 | 2 | returns through enemies; Lv9 path x1.5 |
| Bible | subweapon 614 | light | 8 / 48 | 15 | 40 | 5 | orbiting book; hit limit 5..8 by level |
| Disc Armor | soul 690 | slash | 7 / 49 | 15 | 15 | 3 | thrown disc; growth not traced |
| Summon Skeleton | spell 748 | strike | 8 / 64 | 12 | 20 | 3 | walking minion; 1/2/3 skeletons by level (probable) |

### Green (rise, meteor, explosion)

| skill | kind (item) | element | power Lv1 / Lv9 | MP | hit repeat (frames) | cap | what it does / growth |
|---|---|---|---|---|---|---|---|
| Axe | subweapon 610 | slash | 8 / 64 | 12 | 25 | 2 | arcs up then falls through enemies; Lv5+ new look |
| Axe Knight | soul 67B | slash | 8 / 64 | 12 | 25 | 2 | Axe as a soul (same class) |
| R. Axe | subweapon 61E dlc04 | slash | 10 / 60 | 10 | 18 | 3 | DLC Axe |
| Grenade | subweapon 61A | fire | 10 / 60 | 12 | 20 | 3 | lobbed bomb that explodes; 1..4 fragments ((Lv+1)/3+1) |
| Hexplosives | subweapon 621 dlc16 | fire+curse? | 12 / 72 | 10 | 12 | 3 | DLC bomb; growth not traced |
| R. Fire Bomb | subweapon 61D dlc04 | fire+light | 12 / 72 | 12 | 20 | 5 | DLC bomb |
| Holy Water | subweapon 611 | light | 10 / 60 | 15 | 16 | 3 | lobbed flask, burns on the floor 0.5..1.0 s |
| Dark Inferno | spell 758 | fire+dark | 12 / 72 | 15 | 20 | 2 | big dark fireball; power only |
| Dracula | soul 676 | fire+dark | 12 / 72 | 15 | 20 | 2 | Dark Inferno as a soul |
| Hellfire | spell 757 | fire | 8 / 48 | 12 | 1 | 3 | fire spell; no level read found |

### Yellow (accelerating seashell)

| skill | kind (item) | element | power Lv1 / Lv9 | MP | hit repeat (frames) | cap | what it does / growth |
|---|---|---|---|---|---|---|---|
| Fireball | spell 74D | fire | 7 / 56 | 8 | 1 | 1 | single fireball; power only |
| R. Fireball | spell 75C dlc04 | fire | 6 / 48 | 12 | 1 | 4 | DLC Fireball |
| Paper Airplane | subweapon 618 | pierce | 4 / 32 | 5 | 1 | 1 | glides forward; Lv5+ different flight |
| Sickle Moon | spell 75B | slash | 11 / 88 | 10 | 15 | 1 | crescent; size 1.0+0.1xLv (probable) |
| Piercing Beam | spell 74B | fire+light | 8 / 48 | 15 | 30 | 3 | beam; no level read found |
| Skeleton Gunman | soul 68B | pierce | 9 / 72 | 8 | 1 | 1 | bullet; power only |
| Summon Gunman | spell 746 | pierce | 9 / 54 | 12 | 1 | 3 | summoned gunman's shot; power only |
| Amalaric Sniper | soul 67C | pierce | 14 / 112 | 12 | 15 | 1 | arrow; growth not traced |
| Spittle Bone | soul 67E | fire | 5 / 40 | 12 | 32 | 4 | spit; power only |
| Specter | soul 68D | fire | 11 / 66 | 10 | 12 | 2 | fire shot; power only |
| Kung Fugu | soul 6C3 dlc07 | strike | 9 / 72 | 6 | 1 | 1 | DLC; growth not traced |
| Javelin | subweapon 61B dlc02 | pierce | 12 / 72 | 10 | 16 | 1 | DLC; growth not traced |
| R. Dagger | subweapon 61F dlc04 | pierce | 6 / 36 | 4 | 1 | 1 | DLC Knife |

## Suggested bases (pick per bag)

| bag | suggested row | why | with our multipliers (Lv1 / Lv9) |
|---|---|---|---|
| Blue | **Poison Spores** (spell 0x754, poison 7/56, MP 12) | same idea: a spore volley. It fires 4/6/8 spores; ours fires 3, so one cast stays under Poison Spores' full volley | 3 x 7/56 = 21 / 168 |
| Blue (weaker) | Ice Needle (6/24, MP 15) or Kunai (5/30, MP 10) | multi-shot rows with low per-shot power | 3 x 6/24 or 3 x 5/30 |
| Orange | **Ricochet Rock** (subweapon 0x613, 6/48, MP 12, re-hit 12 f) | the same mechanic (a rock that bounces off walls). Its life is 3-5 s; ours rolls up to 10 s with a 0.4 s re-hit, so ours hits more often per cast | 6 / 48 per hit |
| Orange (heavier) | Wrecking Ball (strike 9/72, MP 12) | strike suits a boulder | 9 / 72 |
| Green | **Grenade** (subweapon 0x61A, fire 10/60, MP 12) | lobbed, explodes; fire matches the meteor | rise 10/60, fall 15/90, blast 20/120 |
| Green (alt) | Axe (slash 8/64, MP 12) | the up-then-down arc; grows faster (x8) | rise 8/64, fall 12/96, blast 16/128 |
| Yellow | **Fireball** (spell 0x74D, fire 7/56, MP 8) | single shot that flies forward, cheap | x1.5 = 10 / 84 |
| Yellow (alt) | Sickle Moon (slash 11/88, MP 10) or Skeleton Gunman (pierce 9/72, MP 8) | heavier single hit | 16 / 132 or 13 / 108 |

Note the Green blast at x2.0 on a 10/60 row hits harder than any single base-game projectile row at Lv1.
If that is too much, lower BLAST_POWER rather than picking a weaker row.
