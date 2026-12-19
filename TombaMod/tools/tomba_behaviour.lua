-- tomba: Tomba's blackjack (attack) and grapple (Y) on the Simon host (seat 12). The ART table above this text is written by
-- TombaMod/tools/make_tomba_mod.py: the p_body.opd frame records of his throw poses and of the blackjack's parts, and
-- each pose's hand point. Spec and sheet layout: .LLM_workspace/NOTES/tomba-moveset.md "Blackjack look" and
-- "Grapple".
--
-- Attack never reaches the game (no whip). Press attack: he charges; the ball circles his back hand round a green
-- glow disc, and after CHARGE_FULL seconds it swings wider (fully charged). Standing or in the air he aims forward,
-- up + forward (diagonal) or up; crouched (down held on the ground) he aims forward only.
-- Release (a tap too): a short wind-up swings the ball over and behind the back hand, then he throws. The ball is
-- its own object from then on, like a sub-weapon: it flies out from his front hand to a point fixed in the world
-- (REACH px, REACH_CHARGED when fully charged), so it does not fall or walk with him; it then homes back to his hand
-- wherever he is, and he catches it (151 / 152 / 153). The string is drawn from his hand to the ball all the time.
-- On the ground he can turn but not walk while the blackjack is out; in the air he can jump and drift.
-- Y throws the grapple the same way (charge, tap or charged, wind-up, throw) but it does no damage: it hooks
-- ceilings and platforms and he hangs from it (below). One weapon at a time.
-- This machine's player only (the input event): other players' screens do not draw his blackjack yet.

local NAME = "tomba"
local STAGE = 0                -- counts stage starts: the engine drops body overrides and our state at each one
local BY_CHARACTER = {filter = {character = NAME}}
-- the game's states the script reads or asks for (Simon template, HoD Tools charhost simon.json "states": 11 jump,
-- 12 double jump, 15 fall, 26-30 hurt, 31 death)
local STATE_JUMP, STATE_AIR_JUMP, STATE_FALL = 11, 12, 15
local STATE_HURT_FIRST, STATE_DEATH = 26, 31  -- (never overridden)

-- game button bits (HoD-Tools proof-nathan-host/dss.lua: DIRS 0xF with left 1 / right 2 / up 4 / down 8, ATTACK 0x20)
local LEFT, RIGHT, UP, DOWN, ATTACK = 0x1, 0x2, 0x4, 0x8, 0x20
local JUMP, GRAPPLE_BUTTON = 0x10, 0x40     -- (jump: A; Y: Simon's sub-weapon button, now the grapple's)
local DIRS = LEFT | RIGHT | UP | DOWN
local TURN_TICKS = 8           -- at most this many ticks of the back direction reach the game while he turns
local SIDEWAYS = LEFT | RIGHT
-- position y = feet_y + this: feet_y is the position + the box's bottom edge, and the box ends 1 px above the position
-- for the foot-anchored characters HoD Tools measured (Soma -40..-1, Jonathan -43..-1: bh_game.h PF_FEET_Y). Simon's
-- box is not measured; v8's lift (about half his height when anchored at the box centre) says it is foot-anchored too.
local FEET_TO_POSITION = 1

-- timing and sizes (px are the body's own art pixels, times by the scale the body is drawn at)
local CHARGE_FULL = 0.75       -- s held before the swing widens (user test v6: 2 s was long; v35 1 s; v36, user: 0.75 s)
local CHARGED_POWER = 2        -- a fully charged blackjack / boomerang hits this many times harder (user, manifest 55; 1.5 since v36)
-- v48 (user test v47: "I want blackjack to do strike damage. I want grapplejack to do strike+holy"; the stone
-- boomerang strike+ice, the iron strike+fire, RANG below). hod.strike elements: weaknesses and resistances apply.
local FLAIL_ELEMENTS = {blackjack = hod.elements.strike, grapplejack = hod.elements.strike | hod.elements.holy}
local STEP_TIME, STEP_MIN_SPEED = 0.27, 20   -- s between footsteps (v32 recording), px/s that counts as walking
-- v36 (user test v35: "too much speed jumping out of a hang now. It should be at minimum the same as his movement
-- speed ... maximum can be based on swing speed ... the higher of those two"): the jump-out's and the flight steer's
-- floor is his own walking speed, read off the game while he walks (step_sounds keeps v.walk_speed per stage).
-- (a table, not locals: the chunk is at Lua's 200-local cap)
local WALK = {
  DEFAULT = 150,         -- px/s: his walking speed before the game has shown one this stage (a guess; v35's 330 was
                         -- too fast)
  MAX = 300,             -- px/s: a read above this is not a walk (a knock-back, a slope push) and is not kept
  AVERAGE = 0.05,        -- v37: each walking tick moves the kept speed this far toward the tick's own (an average)
}
function WALK.speed(p)
  local v = hod.vars(p)
  return v.walk_stage == STAGE and v.walk_speed or WALK.DEFAULT
end
local CHARGE_TICK = 0.26       -- s between charge whooshes (user recording v32: 0.26-0.27 s, 16 game frames)
local CHARGE_TICKS = 6         -- 60 Hz ticks per charge pose (three poses loop)
local BALL_TICKS = 3           -- ticks per ball frame (four frames: it tumbles)
local SPIN = 2 * math.pi * 2.5     -- rad/s of the charge swing
local SPIN_FULL = 2 * math.pi * 3  -- rad/s once fully charged
local SWING_RADIUS = 8         -- ball centre from the hand while charging (user test v7: 5 was too close; half way
                               -- to v7's full radius 11)
local SWING_RADIUS_FULL = 15   -- fully charged: round the grown disc's rim (user test v7: 11 a bit too close)
local DISC_SCALE_FULL = 1.35   -- the disc grows this much when fully charged (user test v7: no sign it was charged) ...
local DISC_GROW_TIME = 0.15    -- ... over this many s, ...
local DISC_FLASH_TIME = 0.2    -- ... flashing opaque for this long, then settling at DISC_OPACITY_FULL
local DISC_OPACITY_FULL = 0.8
local WINDUP_TIME = 0.1        -- s of the wind-up: the ball goes over and behind the back hand (Tomba! video ~0.1 s)
local REACH = 72               -- px the ball flies on a tap (user test v6: about right)
local REACH_CHARGED = 108      -- fully charged: about 1.5x (spec)
-- The GrappleJack (v38, user: the blackjack's evolution, "the RED weapon sheet"; "make the evolution happen if we have
-- enough mastery to max out even one single sub-weapon"; "range should be a full 2x more than the blackjack"). The
-- game's own whip evolution (sub_8244D4E8, NOTES/tomba-mod.md) sums sub-weapon levels for character ids 10-11 only,
-- and Tomba is seat 12, so it is ours: a pig bag cast at level index 8 (Lv9, 99999 mastery: cast_fire's level) marks
-- him evolved for the session (hod.vars; mastery never drops), and each blackjack charge from then on is the
-- GrappleJack: red art (ART.grapplejack) and EVOLVE.REACH_FACTOR times the reach. v39 (user: "make it so that the
-- grapple evolves into the grapplejack as well (but still doesn't have hitboxes when used as grapple)"): the grapple
-- (RB) charge then throws the GrappleJack too: the same red art and the same reach as the evolved blackjack
-- (EVOLVE.reach), still the grapple's hook and no hitbox. Other machines get it from bit 7 of the CHARGE/THROW message
-- (NET.weapon_bits), for both weapons.
-- v54 (user, HoD Tools 0.9.1 added hod.mastery): the check runs on every blackjack / grapple charge and reads the pig
-- bags' mastery points; the GrappleJack needs "a mastery amount that could max out 2 of his pig bags" (it does not
-- matter which bags hold the points): the four bags' points (each capped at MASTERY_MAX) summed >= BAGS_MAXED x
-- MASTERY_MAX. Read live each charge, so lowering mastery (F8 menu) turns him back. A proxy without hod.mastery (before
-- 0.9.1) or a nil read (no save yet) falls back to the v38 mark: a Lv9 pig bag cast (EVOLVE.note).
local EVOLVE = {
  LEVEL = 8,            -- cast_fire level index 0-8; 8 = Lv9, the most a sub-weapon reaches (fallback trigger)
  REACH_FACTOR = 2,     -- the user's "a full 2x": 144 px on a tap, 216 charged
  MASTERY_MAX = 99999,  -- one skill's cap in the save (HoD Tools BEHAVIOUR_API_SPEC v0.69: "capped at 99999")
  BAGS_MAXED = 2,       -- user v54: enough points to max out 2 pig bags
  BAG_INDEXES = {},     -- the four bags' sub-weapon indexes (filled after PIG.lookup, below: PIG is a later local)
}
-- the pig bags' summed mastery points (each capped), or nil when the proxy cannot say (no hod.mastery, remote player,
-- no save yet)
function EVOLVE.bag_points(p)
  if not hod.mastery then return nil end
  local total, read = 0, false
  for _, index in ipairs(EVOLVE.BAG_INDEXES) do
    local ok, points = pcall(hod.mastery, p, "subweapon", index)
    if ok and type(points) == "number" then
      total, read = total + math.min(points, EVOLVE.MASTERY_MAX), true
    end
  end
  return read and total or nil
end
function EVOLVE.has(p)
  local vars = hod.vars(p)
  local points = EVOLVE.bag_points(p)
  if points == nil then return vars.grapplejack == true end   -- (fallback: the Lv9 cast mark)
  local evolved = points >= EVOLVE.MASTERY_MAX * EVOLVE.BAGS_MAXED
  if evolved ~= (vars.grapplejack == true) then                -- (logged on a change only, not each charge)
    hod.log("info", string.format("tomba evolve: pig bag mastery %d of %d: %s", points,
                                  EVOLVE.MASTERY_MAX * EVOLVE.BAGS_MAXED,
                                  evolved and "the blackjack is now the GrappleJack" or "back to the blackjack"))
  end
  vars.grapplejack = evolved
  return evolved
end
-- the GrappleJack's reach from either button: the blackjack's REACH / REACH_CHARGED (above) times REACH_FACTOR
function EVOLVE.reach(full) return (full and REACH_CHARGED or REACH) * EVOLVE.REACH_FACTOR end
function EVOLVE.note(p, level)   -- (the fallback trigger only: with hod.mastery, EVOLVE.has reads the points)
  if hod.mastery or type(level) ~= "number" or level < EVOLVE.LEVEL or EVOLVE.has(p) then return end
  hod.vars(p).grapplejack = true
  hod.log("info", string.format("tomba evolve: a sub-weapon cast at level %d (Lv%d): the blackjack is now the "
                                .. "GrappleJack (reach x%d)", level, level + 1, EVOLVE.REACH_FACTOR))
end
-- The throw's legs, re-read off the Tomba! blackjack video at 60 fps for user test v12 (NOTES tomba-grapple.md "v12
-- test and v13 build"): out about 8 ticks; at the far point a yank of about 8 ticks (the string goes wavy, the ball
-- drifts about 14 px across the throw and a little back, the slash arcs play at it); then he raises his arm (the catch
-- pose) and the ball flies to that fist in about 4 ticks; he holds it there about 7 ticks before idle.
local OUT_TIME = 0.15          -- s out (v6-v12: 0.2)
local YANK_TIME = 0.13         -- s of the yank at the far point
local YANK_DRIFT = 14          -- art px the ball drifts across the throw during the yank (up, for a forward throw) ...
local YANK_PULL = 6            -- ... and back toward him
-- The slash arcs play where the yank starts, on into the way back (user test v13: probably there, make them more
-- noticeable; v13: 2 ticks each, opacity 0.7, the ball's size, during the 8-tick yank only)
local SLASH_TICKS = 3          -- ticks per slash arc (four arcs: 12 ticks, from the yank's start)
local SLASH_OPACITY = 0.8      -- (user test v14: 1 a bit strong, about 80 %)
local SLASH_BACK = 16          -- art px the arcs sit back toward him and up from where the yank starts: the ball's
                               -- width (user test v14: at the ball's centre they looked like a spike on its end)
local SLASH_SCALE = 1.25       -- times the body's scale
local SLASH_DOWN = 8           -- art px every flail's arcs are moved down: half the ball's width (user test v16/v17:
                               -- the slash too high, about half the ball's width down; meant for all flails, v19)
local SLASH_DELAY = 6          -- ticks after the yank starts before the first arc (user tests v15 and v19: a frame or
                               -- two too early at 4; the arcs still end inside yank + back + catch: blackjack 8 + 5 + 7)
local BACK_TIME = 0.08         -- s back to the raised fist (v6-v12: 0.18 to the throw hand)
local CATCH_TICKS = 7          -- ticks he holds the ball up in the catch pose before idle (v12: 12, without the ball)
local HIT_HALF = 8             -- half size of the ball's hit box (the ball is 16 px)
local DISC_OPACITY = 0.6       -- the glow disc, see-through (user test v6)
local TRAIL_OPACITY = 0.5      -- the trail (v6 0.75 too solid, v7/v8 0.4 a little too faint: user tests)
local TRAIL_SHRINK_FROM = 0.75 -- out: full length until the ball is this far to its farthest point, then it shrinks
                               -- into the ball (user test v8: it shrank from the start, hard to see)
local TRAIL_STRETCH_OUT = 1.8  -- trail length times its art leaving the hand (video: a long streak) ...
local TRAIL_STRETCH_BACK = 1.2 -- ... and arriving back. In between it follows the ball's speed: it shrinks into the
                               -- ball at the far end and grows out of it on the way back (user test v7: it snapped)
local TRAIL_LENGTH = 32        -- px of the trail art (make_tomba_mod.py BLACKJACK_PARTS "trail")

-- Draw angles: the spec says clockwise with y down, but in game a positive angle turned the art the other way (user
-- test v6: an upward throw drew the string downward), so every draw angle is the negated screen angle.
local function draw_angle(dx, dy) return -math.atan(dy, dx) end

local DIAG = math.sqrt(0.5)
local AIM_VECTOR = {forward = {1, 0}, diagonal = {DIAG, -DIAG}, up = {0, -1}}   -- (y down; x times facing)
local ABOVE, BEHIND = -math.pi / 2, -math.pi   -- swing angles in facing space (x times facing, y down)

local function bit(v, b) return v & b ~= 0 end

local function stance_of(p, held)
  -- (v6 used the game's crouching flag: it dropped after one tick, so the crouch showed for one frame only)
  -- on the rope (whatever the grounded flag says near the floor: v14) the crouched poses, second value true. Manifest
  -- 51, user test 50: "try using the crouch charge/attack animation frames and see if that looks better" (m50 stood;
  -- return "stand" here to go back). They sit with the legs out: the rope runs down behind him (LAND.STRING_IN).
  -- Manifest 53 (user test 52: "try to match with where his head is rather than his feet"): "rope" is the crouched
  -- poses raised to the hang pose's eye height (make_tomba_mod.py rope_lift); NET.rope_stance turns it on and off
  local bj = hod.vars(p).blackjack
  local rope = bj and bj.grapple and bj.grapple.phase
  if rope == "hang" or rope == "land" then return "rope", true end
  if hod.get(p, "grounded") and bit(held, DOWN) then return "crouch" end
  return "stand"   -- (in the air too: the standing poses, spec)
end

local function aim_of(held, stance, on_rope)
  -- (on the floor a crouched throw goes forward only: the crouched angled poses are for hanging swings, user v6)
  if stance == "crouch" and not on_rope then return "forward" end
  if bit(held, UP) then return bit(held, SIDEWAYS) and "diagonal" or "up" end
  return "forward"
end

-- the pose (an ART.poses frame record) for this tick
local function pose_of(s)
  if s.phase == "charge" or s.phase == "windup" then
    local loop = ART.charge[s.stance][s.aim]
    return loop[math.floor(s.ticks / CHARGE_TICKS) % #loop + 1]
  elseif s.phase == "back" or s.phase == "catch" then
    return ART.catch[s.stance][s.aim]           -- (the arm goes up as the ball starts back: user test v12, video)
  end
  return ART.throw[s.stance][s.aim]
end

-- the hand of a pose in the world (charge poses: the back hand; throw and catch poses: the front hand)
local function hand(p, pose)
  local h = ART.hand[pose] or {0, -24}
  local sx, sy = p.scale_x or 1, p.scale_y or 1
  return p.feet_x + h[1] * sx * (p.facing or 1), p.feet_y + h[2] * sy
end

-- per player: {phase = nil | "charge" | "windup" | "out" | "back" | "catch", ..., grapple = {phase = nil | "charge" |
-- "windup" | "out" | "hang" | "land" | "back" | "catch", ...}} (the charge fields are the same in both)
local function state(p)
  local v = hod.vars(p)
  if v.blackjack_stage ~= STAGE then v.blackjack, v.blackjack_stage = {grapple = {}}, STAGE end
  return v.blackjack
end

-- ---- sounds: Tomba!'s own (TombaMod/tools/tomba_sounds.py builds the bank from the user's disc: SND_INI samples
-- 0_00 landing, 0_01 a weapon thrown, 0_29 a jump's start, user 2026-12-08). The cues are added to the seat's
-- voice banks (VX_CH / VXJ_CH, which the game loads itself): a bank loaded with hod.sound_bank from the package was
-- never opened (v16/v17 log: NtCreateFile FAILED on D:\data\sound\SE_TOMBA.xsb; hod.sound_bank only reads
-- D:\data\sound). The game's own jump and landing sounds still play beside these: the HoD Tools API mutes a
-- character's voice only (hod.mute_native_voice), not his sound effects.
local SOUND_LOG_LINES = 60      -- capped log per stage of cues played and not played

local function play(p, cue)
  local played = hod.sound(cue, p.feet_x or 0, p.feet_y or 0)
  local v = hod.vars(p)
  if v.sound_log_stage ~= STAGE then v.sound_log_stage, v.sound_log = STAGE, 0 end
  if v.sound_log < SOUND_LOG_LINES then
    v.sound_log = v.sound_log + 1
    hod.log("info", string.format("tomba sound: %s %s at (%.0f, %.0f)", cue,
                                  played and "played" or "not played (bank not loaded?)", p.feet_x or 0, p.feet_y or 0))
  end
  return played
end

-- the landing and jump-start sounds, from his grounded flag and the game's state (hanging: none; the jump let-go plays
-- its own)
local function step_sounds(p, s, dt)
  local v = hod.vars(p)
  local grounded, st = hod.get(p, "grounded"), hod.get(p, "state")
  local g = s.grapple
  local hanging = g.phase == "hang" or g.phase == "land"
  -- his "agh" (0_32, user 2026-12-09) on the first tick of any hurt state (26-30), hanging or not; death (31) is not
  -- a hurt state, and a state moving between hurt states is one hit, not a new one
  local hurt = st and st >= STATE_HURT_FIRST and st < STATE_DEATH
  local was_hurt = v.was_state and v.was_state >= STATE_HURT_FIRST and v.was_state < STATE_DEATH
  if v.sound_stage == STAGE and hurt and not was_hurt then play(p, "TOMBA_HURT") end
  if v.sound_stage == STAGE and not hanging then
    if grounded and v.was_grounded == false then play(p, "TOMBA_LAND") end
    if (st == STATE_JUMP or st == STATE_AIR_JUMP) and st ~= v.was_state and not g.flight then   -- (a flight plays its own)
      play(p, "TOMBA_JUMP")
    end
  end
  -- v32 footsteps (user recording TombaSlidenRunSFX: SND_INI 0_00 at x0.84 every 0.27 s while he walks): on the ground,
  -- moving, nothing of ours running (a charge, the grapple, the slide); the first step as he sets off
  local vx = hod.get(p, "velocity.x") or 0
  local walking = grounded and not hanging and not s.phase and not s.slide and not g.phase
    and math.abs(vx) > STEP_MIN_SPEED and not (st and st >= STATE_HURT_FIRST)
  -- v37 (user test v36: the hang jump "way faster than his move speed even when jumping from stationary"; the v36
  -- log kept walk 261 = the highest velocity.x read): his walk is now measured from his position, averaged over the
  -- ticks he walks two ticks running (WALK.AVERAGE), not the largest velocity read
  local x = hod.get(p, "x")
  if walking and x and v.walk_last_x and dt > 0 then
    local seen = math.abs(x - v.walk_last_x) / dt
    if seen > STEP_MIN_SPEED and seen <= WALK.MAX then
      if v.walk_stage ~= STAGE then v.walk_stage, v.walk_speed, v.walk_logged, v.walk_seen = STAGE, nil, nil, 0 end
      v.walk_speed = v.walk_speed and (v.walk_speed + (seen - v.walk_speed) * WALK.AVERAGE) or seen
      if not v.walk_logged and v.walk_speed and (v.walk_seen or 0) >= 60 then   -- (once a stage, after a second)
        v.walk_logged = true
        hod.log("info", string.format("tomba walk: %.0f px/s from position (velocity.x %.0f)", v.walk_speed, vx))
      end
      v.walk_seen = (v.walk_seen or 0) + 1
    end
  end
  v.walk_last_x = walking and x or nil
  if walking then
    v.step_t = (v.step_t or STEP_TIME) + dt
    if v.step_t >= STEP_TIME then v.step_t = 0 play(p, "TOMBA_STEP") end
  else
    v.step_t = nil
  end
  v.sound_stage, v.was_grounded, v.was_state = STAGE, grounded, st
end

-- ---- boomerangs: their entry points (the module is the function called just above after_update: its locals stay
-- out of the main chunk, which Lua caps at 200)
local WEAPON_BUTTON = 0x100    -- RB (NOTES tomba-moveset.md input bits; on Simon the item crash / alternate whip, which
                               -- Tomba does not use). v31 (user 2026-12-09): RB always throws the grapple, whatever X
                               -- and Y hold (v22-v30 showed X's weapon over his head)
local RANG_THROW_TICKS = 8     -- ticks he holds the throw pose after letting go (then he can move or throw again)
local weapon_of, can_charge, throw_rang, rangs_update, draw_rangs, draw_rang_charge
-- online (v34): his weapons as the other machines see them (the NET table, defined after the boomerangs)
local NET

-- ---- equipment (v22, user test v21: "I should just be able to edit what's in the X and Y slots"): X and Y do what
-- the equip menu put in hand words 0 and 1 (the def shows those rows for him: make_tomba_mod.py DEF_ROW_BITS). His
-- weapons are the mod's item_slots items (only he may use them), numbered by the Mod Loader each start and handed to
-- the script in the data file "items" (HoD Tools ITEM_SLOTS_SPEC §8: {local name: {type, index, id, ...}}); the
-- def's own weapon is the package's blackjack row. One table: the main chunk is near Lua's 200-local cap.
local EQUIP = {
  BLACKJACK_ROW_ITEM = ART.blackjack_item,   -- (the package's weapon row: make_tomba_mod.py WEAPON_INDEX)
  BUTTONS = {[0] = ATTACK, [1] = GRAPPLE_BUTTON},   -- (X: word 0, the right hand; Y: word 1, the second hand)
  DEFAULTS = {[0] = "blackjack", [1] = "grapple"},  -- (a slot holding none of his weapons: v21's layout)
  -- (behaviour.items' local names = the weapon names. The blackjack is the package's row, BLACKJACK_ROW_ITEM: since
  -- v26 it is no item_slots item, because both showed in the equip list)
  NAMES = {"wood", "stone", "iron", "grapple"},
  RB_WORD = 12,           -- the equip screen's RB row (HoD Tools HOST_CARDS_RE.md G-c)
  SOUL_ITEM_BASE = 0x673, -- a soul's item id = 0x673 + its index (ITEM_SLOTS_SPEC section 3)
  of_item = {}, items = {},
}
do
  -- hod.data hands back a read-only userdata view, not a table (v22 test: type() == "table" dropped every item, so
  -- he got no weapons and both slots showed only the package's blackjack): read fields through pcall and copy them.
  local function field(view, key)
    local ok, value = pcall(function() return view[key] end)
    if ok then return value end
  end
  local ok, items = pcall(hod.data, "items")
  if ok and items ~= nil then
    for _, name in ipairs(EQUIP.NAMES) do
      local it = field(items, name)
      local id = it ~= nil and field(it, "id") or nil
      if math.type(id) == "integer" then
        EQUIP.of_item[id] = name
        EQUIP.items[#EQUIP.items + 1] = {id = id, type = field(it, "type"), index = field(it, "index"), name = name}
        if name == "grapple" then EQUIP.grapple = id end
      end
    end
  end
  hod.log("info", ("tomba equip: %d of %d weapons in the data file items"):format(#EQUIP.items, #EQUIP.NAMES))
  EQUIP.of_item[EQUIP.BLACKJACK_ROW_ITEM] = "blackjack"
end

-- ---- the Blue Evil Pig Bag (v24, user spec 2026-12-09): his sub-weapon. The big blue pig bag appears closed in front
-- of him, opens, and fires three spore shots in quick succession. It is the mod's own sub-weapon row
-- (make_tomba_mod.py PIGBAG_ITEM), cast by the game's own sub-weapon button (pressed 0x80, Simon's native path: the
-- script leaves that bit alone); the claim answers the cast "handled", so the game plays his throw pose and spends the
-- row's MP but makes no shot, and cast_fire gives the place and facing (HoD Tools examples/lua/thrown_subweapon).
-- Art: ART.pigbag (the boss bag of Tomba!'s AREA14; the spores are the mod's own). Each shot is the pig wizard's
-- spore in TombaBlueBoss.mp4 (user screenshots at 1.6 s and 6.1 s): a white flash at the mouth, then a big solid
-- spore, blue or lilac, flying straight ahead (v28; v27's see-through bubbles were wrong: "It's a spore launcher").
-- Draw order (v30, user test v28: still z-fighting): "before_body" only queues a draw before his body; the game then
-- sorts by depth, and a mod draw takes the body sprite's own depth (HoD Tools bh_art.h: the draw's depth is the larger
-- of `depth` and the body's), so the tie flickered. `depth` alone can only be raised, never put behind him (with `layer`
-- it can: draw_stretched, manifest 53), so the bag and its spores draw at a fixed depth in front of him (PIG.DEPTH), one step apart so they never tie with each other.
local PIG = {
  SUB_ITEM_BASE = 0x60F,  -- (sub-weapon item ids start at 0x60F: HoD Tools ITEM_SLOTS_SPEC section 3)
  SUB_ITEM_COUNT = 100,   -- (sub-weapon indexes 0-99: the same table)
  SUB_SLOT = 8,           -- the equip slot the sub-weapon button casts with no direction held (the exe's 82450C88:
                          -- HoD Tools SOMA_TEMPLATE_RE "Bullet", the path Simon shares)
  BAG_AHEAD = 34,         -- art px in front of the cast point where the bag's centre stands (v24, by eye) ...
  BAG_BACK = 0.5,         -- ... less this much of the closed bag's width (v28, user test v27: "move it back toward
                          -- tomba a bit more, half its width"; ART.pigbag.closed_width = 82, so 34 - 41 = -7 px)
  BAG_SCALE = 1.0,        -- the bag's size times its art (82 px long closed: about Tomba's height)
  POP_TIME = 0.12,        -- s it grows in from POP_FROM of its size
  POP_FROM = 0.3,
  OPEN_AT = 0.35,         -- s closed before it opens
  -- v41 (user 2026-12-10: "increase the number of spores shot out by 1 for each level"): SPORES0 at Lv1, one more a
  -- level (Lv9 11). The first leaves SHOT_FIRST s after the cast, the rest SHOT_GAP apart (v24-v40: 3 at 0.45, 0.6,
  -- 0.75), packed closer once there are more than fit in SHOT_WINDOW so the volley ends while the bag is still out
  -- (BAG_LIFE)
  SHOT_FIRST = 0.45,
  SHOT_GAP = 0.15,
  SHOT_WINDOW = 0.6,
  SPORES0 = 3,
  LEVEL_MAX = 8,          -- the cast level is 0-based (0 = Lv1, 8 = Lv9: HoD Tools hod.cast_skill level); every
                          -- level-scaled count below stops growing at Lv9
  -- v30 (user test v28: "randomize the height (within the bag) that the spores spawn at and the angle at which they
  -- shoot (within about 15 degrees)"): each spore starts at a random height inside the open bag and flies at a random
  -- angle up to SHOT_ANGLE off straight ahead. (Every machine rolls its own: a remote copy is only drawn, its strikes
  -- are the thrower's.)
  SHOT_Y_ROOM = 0.5,      -- the spore's centre stays this far inside the open bag's height (55 art px) ...
  SPORE_SIZE = 32,        -- ... less half the spore (32 art px across, make_tomba_mod.py SPORE_SIZE): +-11.5 px
  SHOT_ANGLE = math.rad(15),
  BAG_LIFE = 1.1,         -- s until it starts to fade ...
  BAG_FADE = 0.25,        -- ... and fades out over this
  -- v28 (user test v27): solid spores, not bubbles: no bob, no transparency
  SPORE_SPEED = 200,      -- art px/s forward (the video's: about 210 PS1 px/s)
  SPORE_LIFE = 2.0,       -- s before it goes on its own (the video's crosses most of the screen)
  SPORE_HALF = 14,        -- art px: half its hit box (the art is 32 across)
  SPORE_GROW = 0.1,       -- s it swells out of the mouth ...
  SPORE_GROW_FROM = 0.35, -- ... from this much of its size
  -- v30 (TombaBlueBoss_2.mp4 12.6-12.9 s): on a hit, a wall or the floor a spore bursts into a few small spheres of
  -- its colour that fly apart and vanish (about 7 PS1 px across, 130-220 px/s, no visible gravity, about 0.3 s)
  DROPS = 4,              -- droplets per burst, spread round a circle (a random turn, each +-0.4 rad)
  DROP_SPEED_MIN = 130,   -- art px/s
  DROP_SPEED_MAX = 220,
  DROP_LIFE = 0.3,        -- s, the last DROP_SHRINK of it shrinking away
  DROP_SHRINK = 0.1,
  SPORE_COLOURS = 3,      -- ART.pigbag.spores / drops: 1 blue, 2 lilac, 3 grey (v30: the video shows all three); each
                          -- shot picks one at random, never the previous shot's
  DEPTH = 40000,          -- draw depth: the HoD Tools familiars' (proof-familiars DEPTH: above enemies), in front of
                          -- his body (see the comment above PIG); spores +1, droplets +2, the flash +3
  -- v42 (user test v41: "Blue's spores do a lot of Z-fighting at max level because they overlap so much"): every spore
  -- drew at DEPTH + 1, so overlapping spores tied and the game's sort swapped them frame to frame. Now each spore takes
  -- its own even step SPORE_DEPTH0 + 2 x (serial mod SPORE_DEPTHS) above DEPTH, its droplets one step above it (each
  -- a tenth apart; depth is an f32, exact to ~0.004 at 40000), and the launch flash goes over them all.
  SPORE_DEPTH0 = 4,
  SPORE_DEPTHS = 24,      -- (Lv9 shoots 11 a cast: two casts' spores never share a step)
  SPORE_FLASH_DEPTH = 60, -- (above 4 + 2 x 23 + 1.9)
  FLASH_TIME = 0.15,      -- s the white launch flash lasts (blend "add") ...
  FLASH_SCALE = 1.5,      -- ... and its size at the start times its art (24 px), shrinking to nothing
  POWER_FACTOR = 1.0,     -- each blue spore's (and v44 wheel's) power: the row's own power (hod.skill_power at the
                          -- cast level) times this (the orange rock: ORANGE_POWER)
                          -- (v41: the blue row is Acidic Bubbles' with the user's 6 / 20: make_tomba_mod PIGBAG_STATS)
  -- v44 (user test v43: "Almost all of the pig bag attacks hit once on an enemy and then miss all the rest. Each
  -- projectile should have its own hitboxes that all trigger"): strikes with one hod.strike key share a target's
  -- repeat window (HoD Tools bh_strike.h; no key is the ordinary key 0, the blackjack's), so v41-v43's keyless
  -- shells / meteors and the spores' shared key 3 let only the first shot on an enemy land for 1 s / 0.1 s. Now every
  -- shot (spore, boulder, wheel, meteor and its blast, shell) takes its own key from KEY_FIRST..KEY_LAST in turn
  -- (PIG.next_key; 0 is the blackjack's, 1-3 the boomerangs'; keys over 3 need HoD Tools after 0.7.3).
  KEY_FIRST = 8,
  KEY_LAST = 127,         -- (hod.strike's top key)
  -- manifest 68 (user 2026-12-18: the blue bag "levels kind of quickly, base its mastery gain on another
  -- subweapon/spell that shoots a similar amount of projectiles"): one cast earns at most one point for each spore the
  -- game's Poison Spores would fire at that level (0x824BEA84, NOTES/skill-levels.md).
  -- manifest 69 (user 2026-12-19: "keep the lowered mastery gain for Lv1-4 ... leave it as it was at 5-9 including
  -- extra mastery for the wheel ... the latter half of the levels are a bit of a slog"): only Lv1-4 have the cap, 4.
  -- From Lv5 on every hit pays, as in v24-v67: each spore, each enemy it meets and all the Lv9 wheel's hits.
  MASTERY_A_CAST = {[0] = 4, 4, 4, 4},   -- (by PIG.level: 0 = Lv1; a level not here has no cap)
  -- manifest 70: the yellow shells and the green rock (PIG.pierce), the boomerangs' RANG_RETRY / RANG_REPEAT
  PIERCE_RETRY = 0.12,    -- s: a strike the game has not confirmed by now is made again (it lives 0.1)
  PIERCE_REPEAT = 0.15,   -- s: just over a strike's life: one hit per strike
  REPEAT = 0.1,           -- a spore's repeat window (it bursts on its first hit anyway)
  LOG_LINES = 60,          -- capped log per stage
  -- the Orange Evil Pig Bag (v31, user 2026-12-09: "it should spawn a boulder that rolls forward until it hits a
  -- wall"): the same bag in orange (ART.pigbag_orange: Tomba!'s AREA14 boss page, CLUT row 55); once open it lets out
  -- one boulder that rolls along the floor, down slopes and off ledges, hits every enemy it passes, turns back off
  -- walls and breaks (v32, v41: BOUNCES0 / BOULDER_LIFE0 below). Its look (manifest 60): the
  -- game's own 3D rock, rendered (tools/tomba_rock_model.py), one picture that spins as in the game. Speeds are first guesses
  -- (unverified: tune by eye); HoD's own rolling boulders were not measured.
  ROLL_AT = 0.45,         -- s after the cast the boulder leaves the mouth (the blue bag's first shot)
  ROLL_SPEED = 190,       -- art px/s along the floor
  BOULDER_SCALE = 0.8,    -- its size times its art (v32: 60 px art -> 48 px, the v31 boulder's 46 px the user liked)
  BOULDER_GRAVITY = 900,  -- px/s^2 off a ledge (a guess)
  BOULDER_MAX_FALL = 600, -- px/s
  BOULDER_STICK = 8,      -- px a floor may drop under it in one tick and it still rolls on it (down a 45 deg slope at
                          -- ROLL_SPEED it drops about 3 px a tick); more and it falls
  -- v32 (user test v31: "add in logic to allow the boulder to bounce against a few walls before breaking ... on a
  -- timer (10s) or number of bounces (3). If either of those happens, the boulder should break. It should also emit
  -- some smaller rock particles on each bounce like it does in the video"; TombaOrangeBossAttack_2.mp4)
  -- v41 (user 2026-12-10: "Ricochet Rock for Orange with the lvl 1 lifetime as 3s and the max lifetime at 15s"):
  -- its life grows by BOULDER_LIFE_STEP a level (Lv1 3 s ... Lv9 15 s); v32-v40 10 s at every level. The wall limit
  -- grows with it, one wall a level (Lv1 3 ... Lv9 11), so a long-lived rock is not cut short in a small room by the
  -- 3 walls v32 set.
  BOULDER_LIFE0 = 3,      -- s at Lv1: it breaks by then whatever it met
  BOULDER_LIFE_STEP = 1.5,
  BOUNCES0 = 3,           -- the wall it meets this many times (at Lv1) breaks it (it turns back off the ones before)
  -- v42 (user test v41: "rock bounce should grow to 6 bounces at max. Also make it like 1.3x bigger at max level"):
  -- the wall limit is BOUNCES0 + floor(BOUNCES_MORE x level / LEVEL_MAX) (Lv1-2 3, Lv3-5 4, Lv6-8 5, Lv9 6; v41 3 +
  -- level, 11 at Lv9) and the rock, its hit box and its chips grow to 1 + BOULDER_GROW times at Lv9, evenly by level
  BOUNCES_MORE = 3,
  BOULDER_GROW = 0.3,
  BOUNCE_CHIPS = 4,       -- small chips knocked off at each bounce ...
  BOUNCE_CHIP_SCALE = 0.7,-- ... this size times the chip art
  BREAK_CHIPS = 2,        -- chips of each of the three sizes at the break
  BREAK_PUFFS = 6,        -- white dust puffs at the break (the clip's dithered cloud), ...
  PUFF_LIFE = 0.7,        -- ... s they swell and fade over
  PUFF_SPEED = 40,        -- art px/s they drift apart
  STAFF_TIME = 0.6,       -- s the staff effect shows at the mouth from the cast (the clip: glow ~0.4 s, then the rock)
  STAFF_ARC_SPIN = 9,     -- rad/s the arc swoosh turns round the glow
  BOULDER_HALF = 0.85,    -- its hit box's half size times its radius
  BOULDER_REPEAT = 0.4,   -- s before it can hit the same enemy again (it rolls on through them)
  ORANGE_POWER = 0.9,     -- v44 (user test v43: "The orange bag should probably do like 10% less damage"): the
                          -- boulder's power is the row's times this (v31-v43 x1, POWER_FACTOR)
  -- manifest 59 (user 2026-12-16: "I'd like the boulder to get launched directly upwards and bounce in place. If its
  -- timer runs out, it should break on the next bounce. The bounce should spawn the small rock particles each time. It
  -- should be dive-kickable so we can bounce on it ourselves. And if we attack it, it should gain momentum based on
  -- which direction we hit it in"): the orange rock bounces (PIG.bounder_step); the blue wheel still rolls
  -- (PIG.boulder_step). The rolling rock's files: backups/orange_boulder_rolling_v58. Its life (BOULDER_LIFE0), size,
  -- power and repeat are the rolling rock's; the wall limit is gone (only the timer ends it). All speeds in art px/s,
  -- first guesses to tune by eye. Heights: speed^2 / (2 x BOULDER_GRAVITY).
  LAUNCH_SPEED = 480,     -- up out of the bag's mouth: 128 px (8 cells)
  -- manifest 64 (user test 63: "it should come out at a very minimal forward angle, maybe like 10 degrees"): how far
  -- its launch leans forward from straight up (83 px/s across, 124 px high)
  LAUNCH_TILT = math.rad(10),
  BOUNCE_SPEED = 400,     -- up off the floor at each bounce: 89 px, 0.9 s in the air
  REBOUND = 0.75,         -- ... or this much of the speed it came down with when that is more (knocked down hard)
  RISE_MAX = 620,         -- it never goes up faster than this (214 px)
  THUD = "SE_EN_FRANKEN_CHAKUTI",  -- its sound at the floor, walls and ceilings: HoD's Frankenstein landing, in SE_Presets.xsb,
                          -- which the game always has loaded (manifest 63, the user's pick; before, TOMBA_LAND)
  BOUNCE_KEEP = 0.85,     -- how much of its speed across each floor bounce leaves it, ...
  DRIFT_MIN = 15,         -- ... below this it bounces in place again
  BOUNDER_SPIN = 1.5,     -- rad/s it turns in the air at least, so it does not hang there like a picture
  CEILING_KEEP = 0.3,     -- how much of its speed it leaves a ceiling with, downwards
  -- manifest 64 (user test 63: "none of our SFX or effects or anything play when it hits a ceiling"): the floor's
  -- sound, chips, dust and freeze. px/s: slower than this it only brushes the ceiling at the top of its way (a guess)
  CEILING_SOFT = 60,
  -- manifest 60 (user test 59: "It feels too light, make it sort of freeze for a frame or two every time it hits the
  -- ground so it feels like it has an impact. Do the same when we hit it"): s it hangs still, then goes on with the
  -- speed it had. Manifest 61 (user test 60: the 2 ticks did "not feel heavy enough at all ...
  -- Maybe it needs to be longer with a little bit of rumble/shake to it"): longer, and its picture shakes meanwhile
  -- Manifest 62 (user test 61: "Reduce the freeze to maybe 75% during ground/wall hits", "Maybe a tiny bit more shake
  -- and freeze on hit", "Pause the rocks timer during the freeze"): 7 -> 5 ticks at the floor and now the walls too,
  -- 9 -> 11 at a hit, and its life waits while it hangs
  FREEZE_FLOOR = 5 / 60,
  FREEZE_HIT = 11 / 60,
  SHAKE_HIT = 4,          -- SHAKE at a hit
  SHAKE = 3,              -- art px its picture jumps to either side, a side a tick, dying down to 0 as the freeze ends
                          -- (across at the floor, up and down at a wall, along the blow at a hit; by eye, the rock is 48 px)
  ROCK_CHIP_LIFE = 1.3,   -- s the broken rock's chips fly (the clip: up, over and down in about 1.5 s)
  -- its crash dust (the clip, 60 fps): a spiky flash, then a ball of puffs, then flying specks: {picture's name in
  -- ART.pigbag_orange, s it is over by, its size when it starts and ends (times the rock's own scale)}
  DUST_STEPS = {{"flash", 0.08, 1.2, 1.5}, {"burst", 0.24, 1.2, 1.6}, {"specks", 0.5, 1.4, 1.9}},
  DUST_BOUNCE = 0.7,      -- size of the dust at a bounce or a hit (1 at the break)
  -- manifest 62 (user test 61: "a tiny bit of randomness to where they appear when hitting the ground"): how far each
  -- of the floor's three clouds may be off its place, times the rock's radius, and how much later it may come (s)
  DUST_STRAY_X = 0.2,
  DUST_STRAY_Y = 0.1,
  DUST_STRAY_TIME = 0.04,
  DUST_BREAK = 8,         -- clouds at the break ...
  DUST_BREAK_TIME = 0.7,  -- ... one after another over this many s, as in the clip
  OVERTIME = 4,           -- s past its life with no bounce (fell into a pit): it breaks where it is
  KNOCK_X = 220,          -- speed a hit adds, across ...
  KNOCK_UP = 480,         -- ... up ...
  KNOCK_DOWN = 450,       -- ... and down (a diagonal hit adds its share of both)
  KNOCK_FULL = 1.5,       -- times this from a fully charged weapon
  DRIFT_MAX = 400,        -- its top speed across
  -- manifest 62 (user test 61: "Boulder should build a bit of momentum with each hit ... it never reached any higher
  -- heights after hitting the ground. Not much mind you"): each hit adds this to every later floor bounce of that rock
  -- (times its strength), up to LIFT_MAX: 89 px, then 103, 118, 133, at most 150
  LIFT_HIT = 30,
  LIFT_MAX = 120,
  KNOCK_AGAIN = 0.4,      -- s before the same slide, kick or grapple can hit it again (a flail or boomerang: once a throw)
  -- the dive kick (state 22; HoD Tools CHARLOTTE_DIVE_KICK.md, read from Soma's code, unverified on Simon): on a hit the
  -- game sets vy -300 and goes to the jump state, whose enter keeps that speed when it comes from 22, turns gravity
  -- back on and gives the double jump back. The script does the same two writes. If the game does not carry him up
  -- (PIG.kick_watch), the script's own flight (flight_step) does.
  STATE_KICK = 22,
  KICK_BOUNCE = 420,      -- px/s up (the flight's double jump, AIR_JUMP_SPEED; the game's own kick bounce is 300)
  KICK_HW = 12,           -- half size of his feet's box against the rock (the kick's own attack boxes: 14 x 31 and
  KICK_HH = 12,           -- 21 x 21), ...
  KICK_AHEAD = 12,        -- ... the diagonal kick's is this far ahead of his feet
  KICK_BRAKE = 0.5,       -- manifest 64 (user test 63: "dive kicking it straight down should reduce the boulders forward
                          -- momentum"): how much of its speed across a straight kick leaves it (the diagonal one pushes)
  KICK_DRIFT = 60,        -- px/s across from which the kick is the diagonal one (the game: 0 or 260)
  KICK_CHECK1 = 4,        -- ticks after the bounce he must have risen KICK_RISE px, ...
  KICK_RISE = 8,          -- (420 px/s x 4/60 = 28 px when it works)
  KICK_CHECK2 = 15,       -- ... and by this tick gravity must have slowed him by KICK_SLOWED px/s since CHECK1
  KICK_SLOWED = 40,       -- (a velocity write in the air may leave his gravity off: v14)
  WHEEL_OF_BOULDER = 1 / 3, -- v48 (user test v47: "Double the spore wheel damage, it feels too weak now"): 2 x
                          -- v47's 1/6. v47 (user test v45: "make the spore wheel do about 1/6th the boulders damage.
                          -- Otherwise the move is just boulder but better"): the Lv9 blue wheel hits with the orange
                          -- boulder's power at the same level (row x ORANGE_POWER) times this; v44-v46 used the blue
                          -- row x POWER_FACTOR (Lv9 20 against the boulder's 43). Same repeat (BOULDER_REPEAT), so its
                          -- DPS is 1/6 of the boulder's too.
  -- v44 the Lv9 blue bag's spore wheel (user test v43: "Blue bag should also shoot the smaller spore wheel shown in
  -- this reference video when at max level. It should behave the same as one boulder like the orange bag";
  -- TombaBlueBossAttack_2.mp4 9-16 s: a ring of blue, yellow and white balls, a green spiky ball on each side, spinning).
  -- It rolls, turns off walls and breaks as a boulder of the same level (PIG.boulder_step: Lv9 15 s, 6 walls) with
  -- the blue row's power and elements. Drawn as a torus of balls (PIG.wheel_draw; art tomba_fx_art.wheel_parts),
  -- rolling in the screen plane and swaying about the upright axis so it shows its depth. Sizes are first guesses
  -- (the clip's ring is ~107 PS1 px across, balls ~12, spiky balls ~31): tune by eye.
  WHEEL_R = 30,           -- art px from the middle to the ring of balls' tube centre
  WHEEL_TUBE = 6,         -- art px: the tube's radius (balls sit round it)
  WHEEL_AROUND = 14,      -- balls round the ring ...
  WHEEL_ACROSS = 3,       -- ... and round the tube at each (staggered)
  WHEEL_SCALE = 0.8,      -- its size times the art (about 68 px across at x1 player scale)
  WHEEL_SWAY = 0.6,       -- rad it turns about the upright axis at most, ...
  WHEEL_SWAY_RATE = 2.2,  -- ... rad/s of that sway's phase
  WHEEL_EYE = 140,        -- art px to the eye: a ball this far nearer draws twice as big (perspective)
  WHEEL_DEPTH = 64,       -- depth steps over PIG.DEPTH (over the spores' 4..51 and their flash 60), ...
  WHEEL_DEPTH_SPAN = 6,   -- ... spread over this by nearness
  CHIP_SPEED = 160,       -- art px/s the chips fly apart at most, up to CHIP_UP up, falling at BOULDER_GRAVITY
  CHIP_UP = 240,
  CHIP_LIFE = 0.8,        -- s, fading over the last half
  -- v33 the Green Evil Pig Bag (user 2026-12-09: "It should summon a red glowing rock that raises into the air a bit
  -- and then turns into a giant flaming meteor and crashes down and explodes into a bunch of tiny rocks. It should do
  -- damage going up, then more damage coming down and then the explosion should have damage as well. It should ignore
  -- walls and ceilings until it comes back down to the starting height, then it should only ignore platforms and
  -- explode when it reaches anything else."; TombaGreenBossAttack_2.mp4: the meteor falls almost straight down in
  -- about 1 s, 6-8 red-hot chunks fly out at the crash). Art: tomba_fx_art.meteor_parts (ART.pigbag_green). Timings
  -- and sizes are first guesses (unverified: tune by eye).
  RISE_TIME = 0.5,        -- s the small glowing rock rises from the mouth (it leaves at ROLL_AT, as the boulder)
  RISE_HEIGHT = 110,      -- art px it rises, slowing to the top
  RISE_DRIFT = 30,        -- art px it drifts forward on the way up
  RISE_SCALE = 0.45,      -- its size times the meteor rock art (40 px -> 18 px)
  RISE_GLOW = 0xFF3020,   -- the red glow round it (hod.draw tint 0xRRGGBB, additive)
  METEOR_TURN = 0.2,      -- s it hangs at the top, swelling into the meteor in its flames
  METEOR_SCALE = 1.0,     -- the meteor: its art (rock 40 px in a 60 x 96 px flame)
  METEOR_HALF = 20,       -- art px: its hit box's half size, and how far below / ahead of its centre it meets things
  -- v35 (user: "angle the green pig bag attack meteor more forwards, maybe like 25 degrees"; v33 went 50 px/s forward,
  -- almost straight down as the clip): its path is METEOR_TILT from straight down (forward speed = fall speed x
  -- tan), and the flame leans back along it
  METEOR_TILT = math.rad(45),   -- (v36, user: "just make it a 45 degree angle"; v35 25)
  METEOR_TWIN_TILT = math.rad(10), -- v42: the Lv9 second meteor's path, this much further forward (PIG.meteor_twin)
  METEOR_FALL0 = 150,     -- art px/s down as it starts falling, ...
  METEOR_GRAVITY = 1500,  -- ... gaining this much a second ...
  METEOR_MAX_FALL = 900,  -- ... up to this
  METEOR_SPIN = 5,        -- rad/s it tumbles
  METEOR_LIFE = 3,        -- s from leaving the bag: it blows up by then (fallen into a pit)
  FLAME_FPS = 14,         -- the flame's flicker frames a second
  -- v41 (user 2026-12-10: "Dark inferno for Green, you can combine the rise and fall into one hitbox and have the
  -- majority of the damage come from the explosion"): the rock is one hit box (METEOR_HALF) from leaving the bag to
  -- the crash, hitting each enemy once (PIG.pierce); the blast hits each enemy in it once more. With the row's 12 / 72
  -- (Dark Inferno's) that is 6 + 18 at Lv1, 36 + 108 at Lv9, against the spell's 2 hits of 12 / 72. v33-v40: rising x1,
  -- falling x1.5 every 0.25 s, blast x2.
  BODY_POWER = 0.5,       -- powers: the row's own power times these, the rock ...
  BLAST_POWER = 1.5,      -- ... and the explosion
  BLAST_HALF = 52,        -- art px: the explosion's hit box's half size (one strike)
  BLAST_TIME = 0.4,       -- s the explosion's flash swells and fades
  BLAST_TINT = 0xFF8030,  -- its glow
  BLAST_RING_TINT = 0xFF4020,
  METEOR_CHUNKS = 8,      -- red-hot chunks flying apart (the clip's 6-8; PIG.chip's speeds and life)
  -- v36 the Yellow Evil Pig Bag (user 2026-12-10: "summons a seashell that fires straight forward and leaves a bubble
  -- trail behind it. It starts slow and gains speed as it moves. It explodes into a small blue puff on contact";
  -- TombaYellowBossAttack.mp4). Art: tomba_fx_art.shell_parts (ART.pigbag_yellow). Speeds and sizes are first
  -- guesses (unverified: tune by eye).
  -- v37 (user test v36: "It starts too fast ... It should be less than the default walk speed even at first"; walk
  -- is WALK.DEFAULT 150. The clip (work/v37_ref/yellow/track.txt) has it near 150 PS1 px/s mid-flight, near 200 at
  -- the end, so about 110 px/s each second; v36's 60 + 900/s passed walk speed in 0.1 s)
  SHELL_SPEED0 = 40,      -- art px/s as it leaves the mouth (well under walk), ...
  SHELL_ACCEL = 150,      -- ... gaining this much a second (walk speed after ~0.7 s) ...
  SHELL_MAX = 420,        -- ... up to this
  SHELL_LIFE = 5,         -- s before it bursts on its own whatever its run (v42: a backstop; v37-v41 2.5 s was the end)
  -- v42 (user test v41: "subsequent shells should start off at a slower speed so they're more spaced out"): shell k of
  -- a cast (0 = the first) runs at pace 1 - SHELL_SLOWER x k (not under SHELL_PACE_MIN) times the first's speed all
  -- the way, so the gaps keep opening (Lv9's 5th: 0.6, 24 px/s at the mouth). Each bursts after SHELL_RUN art px, the
  -- first one's run in v41's 2.5 s (100 + 75 x 2.5^2 = 569), so a slow one still goes as far (the 5th takes ~3.3 s).
  -- Each also draws 4 depth steps over the one before, so shells touching at the mouth never tie.
  -- v44 (user test v43: "The yellow bag shells should be more spaced out"): SHELL_GAP 0.15 -> 0.3 s and SHELL_SLOWER
  -- 0.1 -> 0.12; the bag stays out until its last shell has left (PIG.cast: bag.life)
  SHELL_RUN = 569,
  SHELL_SLOWER = 0.12,
  SHELL_PACE_MIN = 0.5,
  SHELL_SCALE = 1.0,      -- its size times the art (v37: 36 x 21 px, cut from the clip; v36's was 50 x 28)
  SHELL_GROW = 0.15,      -- s it grows out of the mouth from half size
  SHELL_HALF_W = 16,      -- art px: its hit box's half width (also where its tip and tail are) ...
  SHELL_HALF_H = 9,       -- ... and half height
  -- v41 (user 2026-12-10: "use Ice Needle for this one, spawn more shells consecutively in a straight line as it
  -- levels. And make it so that the shells don't explode when they hit an enemy, they should keep going"): the row is
  -- Ice Needle's (6 / 24, pierce + ice); SHELLS0 shells at Lv1 and one more every SHELL_LEVELS levels (Lv1 1, Lv3 2,
  -- Lv5 3, Lv7 4, Lv9 5), SHELL_GAP s apart from the same mouth, so they fly in one line. Each hits every enemy it
  -- passes once (PIG.pierce) and goes on; it still bursts at a wall or the end of its life.
  SHELL_POWER = 1.5,      -- its power: the row's own power times this (Lv9: 5 shells x 36 = 180 on each enemy in line,
                          -- Ice Needle's 6 needles x 24 = 144)
  SHELLS0 = 1,
  SHELL_LEVELS = 2,
  SHELL_GAP = 0.3,        -- s between shells (the last of 5 leaves at 1.65 s; v41-v43 0.15)
  SHELL_SPIN_FPS = 30,    -- spin poses a second (v37: the clip's pose repeats every 8 frames at 60 fps, 4 poses)
  SHELL_PUFF_TIME = 0.35, -- s the blue puff grows and fades over
  BUBBLE_EVERY = 16,      -- art px run per bubble left behind
  BUBBLE_MAX = 24,        -- bubbles alive at once
  BUBBLE_LIFE = 1.2,      -- s, fading (v37: the clip's linger; v36 0.8)
  BUBBLE_RISE = 30,       -- art px/s they float up
  BUBBLE_WOBBLE = 4,      -- rad/s they waver side to side (v37: the clip's drift almost straight up)
  -- v41: each bag's strikes carry its row's elements (make_tomba_mod PIGBAG_*_STATS: the row's bits are hod.elements'
  -- >> 5), so weaknesses, resistances and the poison status work as the spells' do (HoD Tools: hod.strike elements;
  -- each enemy's own table decides the status)
  ELEMENTS = {blue = hod.elements.strike | hod.elements.poison, orange = hod.elements.pierce,
              green = hod.elements.fire | hod.elements.dark, yellow = hod.elements.pierce | hod.elements.ice},
  bags = {}, by_strike = {}, orange = {}, green = {}, yellow = {},
}
-- one of his sub-weapon rows in the data file: its item id, sub-weapon index and kind number, claimed "handled" (the
-- game plays his throw pose and spends the MP; the script makes the shot). nil when the data file has no such item.
function PIG.lookup(name)   -- (a PIG field: the chunk is at Lua's 200-local cap)
  local ok, items = pcall(hod.data, "items")
  local okf, it = false, nil
  if ok and items ~= nil then okf, it = pcall(function() return items[name] end) end
  local okid, id = false, nil
  if okf and it ~= nil then okid, id = pcall(function() return it.id end) end
  local index, kind_type = nil, nil
  if okid and math.type(id) == "integer" then
    index = id - PIG.SUB_ITEM_BASE
    local okt, t = pcall(function() return it.type end)
    kind_type = okt and t or nil   -- (the data file's kind number)
    local okc, err = pcall(hod.claim_skill, {kind = "subweapon", index = index, result = "handled"})
    if not okc then hod.log("error", "tomba pig bag: claim " .. name .. ": " .. tostring(err)) end
  else
    id = nil
  end
  hod.log("info", ("tomba pig bag: %s item %s, sub-weapon index %s"):format(name, tostring(id), tostring(index)))
  return id, index, kind_type
end
PIG.item, PIG.index, PIG.type = PIG.lookup("pigbag")
PIG.orange.item, PIG.orange.index, PIG.orange.type = PIG.lookup("orangebag")   -- (make_tomba_mod.py PIGBAG_ORANGE_ITEM)
PIG.green.item, PIG.green.index, PIG.green.type = PIG.lookup("greenbag")   -- (make_tomba_mod.py PIGBAG_GREEN_ITEM)
PIG.yellow.item, PIG.yellow.index, PIG.yellow.type = PIG.lookup("yellowbag")   -- (v36 PIGBAG_YELLOW_ITEM)
for _, bag in ipairs({PIG, PIG.orange, PIG.green, PIG.yellow}) do   -- (v54: the GrappleJack's mastery read)
  if bag.index then EVOLVE.BAG_INDEXES[#EVOLVE.BAG_INDEXES + 1] = bag.index end
end

-- ---- the slide (v31, user 2026-12-09): Simon's slide (anim 7, "slykuti") shows Tomba's 66-67-66 (make_tomba_mod.py
-- TOMBA_ANIMS[7]), and the game slides him as it slides Simon. "If he slide kicks on a downward slope however, it
-- should start with 65 and keep sliding very quickly all the way down the slope until we reach the end and then hit
-- frames 66-67-66 again": once the floor ahead of a slide goes down, the script takes him (hod.anchor along the slope's
-- surface, frame 65 = ART.slide.downhill) to the slope's foot, then plays the kick there itself, slowing to a stop.
-- "It should be cancellable into any other move or simply not holding down anymore": letting go of down or pressing
-- any button ends it (a jump: the game's jump state). "And leave a dust trail": ART.dust puffs behind him.
-- The slide is told by its frames (ART.slide.kick) on the ground: Simon's slide state id is not known (the first
-- slides log the state they saw, capped).
local SLIDE = {
  DOWN_SPEED = 360,       -- px/s down a slope ("very quickly": a guess, tune by eye)
  END_TICKS = {4, 27, 31},-- the kick at the slope's foot: ART.slide.kick[k] until tick END_TICKS[k] (anim 7's 4/23/4)
  AHEAD = 8,              -- px ahead of his feet where the floor must be lower for "downhill"
  DROP = 1,               -- ... by more than this many px (the shallowest slope drops 2 px in 8)
  SCAN_UP = 20,           -- px above and below a y where SLIDE.surface looks for the floor
  SCAN_DOWN = 24,
  WALL_AHEAD = 7,         -- px in front of his middle a wall stops him (his box is about 12 wide: BOX_PROBES)
  WALL_PROBES = {-10, -30}, -- px above his feet the wall check looks
  -- Manifest 66 (user test 65: "I'd also like the hitbox for it expanded upwards a few pixels"): 25 px up from his
  -- feet, 20 before. The game's own slide: SLIDE_ATTACK_UP in make_tomba_mod.py
  HIT_AHEAD = 12,         -- the kick's hit box while the script slides him: its middle this far ahead, 10 px up ...
  HIT_UP = 12.5,
  HIT_HW = 14,            -- ... and this half size (a guess near Simon's slide box)
  HIT_HH = 12.5,
  HIT_REPEAT = 0.3,       -- s before it hits the same enemy again
  DUST_EVERY = 0.06,      -- s between puffs while he slides
  DUST_MAX = 12,          -- puffs at once
  DUST_LIFE = 0.35,       -- s a puff lasts: it grows from DUST_FROM to DUST_TO of its art, rises and fades ...
  DUST_FROM = 0.5,
  DUST_TO = 1.3,
  DUST_RISE = 20,         -- px/s
  DUST_BREAK_AT = 0.6,    -- ... and shows the breaking-up puff (ART.dust[3]) for the last 40 %
  DUST_BACK = 10,         -- px behind his middle and above his feet a puff starts
  DUST_UP = 4,
  STATE_STAND = 1,        -- the game's stand and crouch states (charhost simon.json "native": 1 stand, 7 crouch)
  STATE_CROUCH = 7,
  LOG_LINES = 80,          -- capped log per stage
  -- v33 (user test v32: "the slide is cancellable even when not going downhill. It should have a minimum time (same as
  -- default sliding on flat ground) before it becomes cancellable and it shouldn't be cancellable while stopping"):
  -- no cancel before this many ticks (the game's flat slide, anim 7 = 4/23/4 ticks) nor in the "end" phase
  MIN_CANCEL_TICKS = 31,
}

-- the weapon in equipment slot 0 (X) or 1 (Y)
function EQUIP.weapon(p, slot)
  return EQUIP.of_item[hod.get(p, "equip." .. slot)] or EQUIP.DEFAULTS[slot]
end

-- His starting equipment (v46, HoD Tools 0.9.0 hod.modify_item: user 2026-12-10 "award all the currently needed
-- equipment (including the Grapple soul) without the need of the shop"). Each of his items (behaviour.items: the four
-- weapons, the four pig bags and the RB "Grapple" soul) he owns no copy of is given once, through the game's own chest
-- give (permanent in the save; the Mod Loader backs saves up first). The give is queued and lands at his next drain,
-- and hod.equip refuses an item not owned, so it runs in two passes: "give" this update, "equip" a few updates later.
-- (The blackjack is the package's row: the game gives it itself as the def's start weapon, exe 82224DD0.)
EQUIP.STOCK_WAIT = 3        -- updates between the give pass and the equip pass ("read hod.owned on the next update")
EQUIP.STOCK_RETRY = 60      -- updates before a refused give is tried again (dead, or the save not there yet)
EQUIP.STOCK_TRIES = 10      -- give passes at most, per session

-- {name, id} of every item he should own (nil ids dropped: an item the data file doesn't have)
function EQUIP.wanted()
  local list = {}
  for _, it in ipairs(EQUIP.items) do list[#list + 1] = {it.name, it.id} end
  for _, b in ipairs({{"pigbag", PIG.item}, {"orangebag", PIG.orange.item}, {"greenbag", PIG.green.item},
                      {"yellowbag", PIG.yellow.item}}) do
    if b[2] then list[#list + 1] = b end
  end
  local ok, rb = pcall(function() return hod.data("items").rbgrapple.id end)
  if ok and math.type(rb) == "integer" then list[#list + 1] = {"rbgrapple", rb} end
  return list
end

-- the give pass: true when nothing is left to give (or nothing can be given), false to try again later
function EQUIP.give_missing(p, v)
  if type(hod.modify_item) ~= "function" then
    hod.log("info", "tomba equip: this HoD Tools has no hod.modify_item (0.9.0 or newer gives his items)")
    return true
  end
  local gave, missing, refused = {}, {}, {}
  for _, w in ipairs(EQUIP.wanted()) do
    local have = hod.owned(p, w[2])
    if have == nil then
      missing[#missing + 1] = w[1]              -- (no save yet: try again)
    elseif have < 1 then
      local ok, queued = pcall(hod.modify_item, p, w[2], 1)
      if ok and queued then gave[#gave + 1] = w[1] else refused[#refused + 1] = w[1] .. (ok and "" or ": " .. tostring(queued)) end
    end
  end
  hod.log("info", ("tomba equip: gave %s; refused %s; no save count for %s"):format(
    #gave > 0 and table.concat(gave, ", ") or "nothing", #refused > 0 and table.concat(refused, ", ") or "nothing",
    #missing > 0 and table.concat(missing, ", ") or "nothing"))
  return #missing == 0 and #refused == 0
end

-- the equip pass: the pig bag in the no-direction sub-weapon slot when that slot holds no sub-weapon, the RB soul in
-- equipment word 12, and the grapple in Y when Y holds none of his weapons
function EQUIP.equip_defaults(p)
  local bag_note = "no pig bag item"
  if PIG.item then
    local sub = hod.get(p, "equip." .. PIG.SUB_SLOT)
    local holds_sub = math.type(sub) == "integer" and sub >= PIG.SUB_ITEM_BASE
                      and sub < PIG.SUB_ITEM_BASE + PIG.SUB_ITEM_COUNT
    bag_note = ("sub slot %d was %s"):format(PIG.SUB_SLOT, tostring(sub))
    if not holds_sub and (hod.owned(p, PIG.item) or 0) >= 1 then
      hod.equip(p, PIG.SUB_SLOT, PIG.item)
      bag_note = bag_note .. " (now the pig bag)"
    end
  end
  local rb_note = "no rbgrapple item"
  local rb_ok, rb = pcall(function() return hod.data("items").rbgrapple.id end)
  if rb_ok and math.type(rb) == "integer" then
    local owned = (hod.owned(p, rb) or 0) >= 1
    local rb_now = hod.get(p, "equip." .. EQUIP.RB_WORD)
    if owned and rb_now ~= rb then hod.equip(p, EQUIP.RB_WORD, rb) end
    rb_note = ("item %d %s, word %d was %s"):format(rb, owned and "owned" or "NOT owned", EQUIP.RB_WORD,
                                                   tostring(rb_now))
  end
  local y = hod.get(p, "equip.1")
  local equipped = EQUIP.grapple and not EQUIP.of_item[y] and (hod.owned(p, EQUIP.grapple) or 0) >= 1
                   and hod.equip(p, 1, EQUIP.grapple)
  hod.log("info", ("tomba equip: pig bag: %s; RB row: %s; Y was %s%s; X is %s"):format(bag_note, rb_note,
    tostring(y), equipped and " (now the grapple)" or "", tostring(hod.get(p, "equip.0"))))
end

-- every update of his own machine's player, until the equip pass has run once this session
function EQUIP.stock(p)
  local v = hod.vars(p)
  if v.tomba_stock == "done" then return end
  local ok, err = pcall(function()
    v.tomba_stock_wait = (v.tomba_stock_wait or 0) - 1
    if v.tomba_stock_wait > 0 then return end
    if v.tomba_stock ~= "equip" then
      v.tomba_stock_tries = (v.tomba_stock_tries or 0) + 1
      local finished = EQUIP.give_missing(p, v) or v.tomba_stock_tries >= EQUIP.STOCK_TRIES
      v.tomba_stock = finished and "equip" or "give"
      v.tomba_stock_wait = finished and EQUIP.STOCK_WAIT or EQUIP.STOCK_RETRY
    else
      EQUIP.equip_defaults(p)
      v.tomba_stock = "done"
    end
  end)
  if not ok then
    v.tomba_stock = "done"                        -- (an error stops it for the session; logged once)
    hod.log("error", "tomba equip: " .. tostring(err))
  end
end

-- ---- input: attack and Y never reach the game; while either weapon is out he does not walk on the ground ------
hod.on("input", function(p, held, pressed, released)
  local s = state(p)
  local g = s.grapple
  s.held, g.held = held, held
  -- manifest 68 (user 2026-12-18: the skeleton "does the throw animation but never creates a bone projectile"): the
  -- bone is the game's own attack on X / Y, which v1-v67 took away from it here. A skeleton has none of our weapons.
  local form = NET.form(p)
  if form == "skeleton" then return {buttons = held, pressed = pressed, released = released} end
  local alive = hod.get(p, "alive") ~= false and not form     -- (stone: no weapon starts either)
  local in_x, in_y = EQUIP.weapon(p, 0), EQUIP.weapon(p, 1)
  -- the grapple's button this tick: RB always (v31), or X / Y when the equip menu put the grapple there
  local grapple_button = (bit(pressed, WEAPON_BUTTON) and WEAPON_BUTTON)
    or (in_y == "grapple" and bit(pressed, GRAPPLE_BUTTON) and GRAPPLE_BUTTON)
    or (in_x == "grapple" and bit(pressed, ATTACK) and ATTACK) or nil
  if g.phase == "hang" then                       -- hanging: jump or the grapple's button lets go (after_update does it)
    if bit(pressed, JUMP) then g.release = "jump" elseif bit(pressed, g.button or GRAPPLE_BUTTON) then g.release = "y" end
  elseif not g.phase and not s.phase and grapple_button and alive then
    g.phase, g.t, g.ticks, g.angle, g.full, g.full_t, g.whooshes = "charge", 0, 0, ABOVE, false, nil, nil
    g.button = grapple_button                     -- (its charge and its let-go follow the button it was thrown on)
    g.evolved = EVOLVE.has(p)                     -- (v39: the GrappleJack from RB too)
    local stance, on_rope = stance_of(p, held)
    g.stance, g.aim = stance, aim_of(held, stance, on_rope)
    g.dropped = false
  end
  -- X or Y holding the blackjack or a boomerang: that weapon's charge. Manifest 50 (user: "I'd also like to be able to
  -- attack while hanging ... any other weapon except for another weapon that can hook the ceiling like the grapple"):
  -- on the rope too; the grapple (its own button lets go) never. The GrappleJack is a flail from X/Y: it does not hook.
  if (not g.phase or g.phase == "hang") and alive then
    for slot = 0, 1 do
      local weapon, button = slot == 0 and in_x or in_y, EQUIP.BUTTONS[slot]
      if weapon ~= "grapple" and bit(pressed, button) and can_charge(s, weapon, button) then
        s.phase, s.t, s.ticks, s.angle, s.full, s.full_t, s.whooshes = "charge", 0, 0, ABOVE, false, nil, nil
        s.weapon, s.button = weapon, button
        s.evolved = weapon == "blackjack" and EVOLVE.has(p)   -- (v38: the GrappleJack)
        local stance, on_rope = stance_of(p, held)
        s.stance, s.aim = stance, aim_of(held, stance, on_rope)
        break
      end
    end
  end
  -- manifest 50 (user: "You shouldn't affect swing speed or climb up or down while charging or throwing the weapon, it
  -- should still be aim-able"): while a weapon is out on the rope the stick aims it (s.held) and the rope gets no
  -- way (g.rope_held: no pump, brake or climb; the swing runs free). g.held keeps the stick for a jump let-go's way.
  g.rope_held = (g.phase == "hang" and s.phase) and (held & ~DIRS) or held
  -- a slide ends when down is let go or any other button is pressed (after_update ends it: SLIDE.stop)
  local sl = s.slide
  if sl and not sl.cancel and sl.age >= SLIDE.MIN_CANCEL_TICKS and sl.phase ~= "end"
     and (pressed & ~DOWN ~= 0 or not bit(held, DOWN)) then
    sl.cancel = bit(pressed, JUMP) and STATE_JUMP or (bit(held, DOWN) and SLIDE.STATE_CROUCH or SLIDE.STATE_STAND)
  end
  local strip = ATTACK | GRAPPLE_BUTTON | WEAPON_BUTTON
  -- v33: while the slide may not be cancelled yet (younger than MIN_CANCEL_TICKS, or stopping), the jump does not
  -- reach the game either (the v33 mock: without this the game's own jump ended the flat slide at once)
  if sl and (sl.age < SLIDE.MIN_CANCEL_TICKS or sl.phase == "end") then strip = strip | JUMP end
  local let_through = 0
  if g.phase == "hang" then
    strip = strip | DIRS | JUMP                   -- (the rope has them: swing, climb, let go)
    -- manifest 54 (user test 53: "we can't attack behind us from the direction we were facing when we started the
    -- hang. And if we start charging we can't turn around"): with a weapon out, the way behind him turns him as on the
    -- ground. The press goes to the game for its own turn (the anchor holds his place); NET.rope_turn finishes it.
    g.turn_to = nil
    local way = held & SIDEWAYS
    if s.phase and (way == LEFT or way == RIGHT) then
      local to = way == RIGHT and 1 or -1
      if to ~= (s.facing or p.facing or 1) then g.turn_to, let_through = to, way end
    end
  elseif g.flight then
    -- v35: in the script's flight after letting go, jump is the flight's own double jump (flight_step); the game's
    -- would only change his frames, the anchor holds his position
    strip = strip | JUMP
    if bit(pressed, JUMP) then g.flight_jump = true end
  elseif (s.phase or g.phase) and hod.get(p, "grounded") then
    strip = strip | SIDEWAYS
    -- turning: the way he is not facing reaches the game while it is held, until he faces it (at most TURN_TICKS),
    -- so the game turns him; he is held in place meanwhile (v6: hod.facing did not turn him; v7 passed one tick
    -- of the press only, and he still did not turn). Facing is the one after_update saw (the input event's copy
    -- of p may not carry it).
    local facing = s.facing or p.facing or 1
    local back = facing > 0 and LEFT or RIGHT
    if bit(held, back) and not bit(held, SIDEWAYS & ~back) and (s.turn_ticks or 0) < TURN_TICKS then
      let_through = back
      s.turn_ticks = (s.turn_ticks or 0) + 1
      -- held where he is for this update, so the walk the press starts does not move him. Not hod.anchor(p, nil, nil):
      -- its "where he is now" reads the box centre (+0x8EC / +0x8F0) but writes the position words (+0x8D4 / +0x8D8),
      -- which on the Simon host sit at his feet, so v8 lifted him about half his height on every turn (user test v8).
      local x, feet_y = hod.get(p, "x"), hod.get(p, "feet_y")
      if x and feet_y then hod.anchor(p, x, feet_y + FEET_TO_POSITION, 1 / 60) end
    end
  end
  if not bit(held, SIDEWAYS) then s.turn_ticks = 0 end
  local keep = ~strip | let_through
  return {buttons = held & keep, pressed = pressed & keep, released = released & ~strip}
end, BY_CHARACTER)

-- ---- drawing: the body's pose through a one-entry frame map, then disc, string, trail, ball ------------------
-- Every frame the game may show meanwhile (ART.ground_frames / air_frames: wait, walk, crouch, stand up, jump, fall,
-- landing) is mapped to the pose at once, plus the frame it shows now if that is another one. (v7 mapped only the
-- frame seen last tick, so each new animation step showed for a tick: jitter on the first swing after a turn, on
-- crouch <-> stand, and a jump pose mixed in when jumping while charging.)
local MAX_MAP = 32             -- HoD Tools' limit (bh_rules.h kMaxBodyMap)

-- in_air: take the air frames first whatever the grounded flag says (hanging: user test v14 saw his jump frame flash
-- in and out on a hang hooked from the ground, where the flag may say grounded near the floor and the ground order
-- fills the 32 entries before the fall frames 70-74)
-- first: frames to map before the lists (the slide's: v32, user test v31 "he's definitely looping a wrong frame every
-- few frames during the slide": the game's own slide records 76-78 were in neither list, so each step of its slide
-- animation under the downhill pose showed for a tick before the map caught up). A new map is made only when the
-- pose changes or the game shows a frame the map does not hold (v31 also rebuilt on every grounded flip and frame
-- step, each rebuild a chance to show the game's frame for a tick).
local function set_body(p, s, want, in_air, first)
  if want and NET.form(p) then want = nil end    -- (manifest 68: a skeleton's or statue's picture is the game's)
  if p.is_local ~= true and NET.draw_body(p, s, want) then return end   -- (v48: a copy on or just off the rope)
  local v = hod.vars(p)
  if p.is_local ~= true and v.body_want == "hidden" then                 -- (v51 log: the game's body is back)
    v.net_unhides = (v.net_unhides or 0) + 1
  end
  if not want then
    if v.body_want == nil and v.body_stage == STAGE then return end
    v.body_want, v.body_map, v.body_stage = nil, nil, STAGE
    hod.body_override(p)
    return
  end
  local c = p.body and p.body.frame
  if c and ART.hand[c] then c = nil end       -- (a pose of ours read back: not a game frame)
  if v.body_want == want and v.body_stage == STAGE and (c == nil or c == want or v.body_map[c]) then return end
  local air = in_air or not hod.get(p, "grounded")
  local map, n = {}, 0
  local function add(f)
    if f and f ~= want and not map[f] and n < MAX_MAP then map[f], n = want, n + 1 end
  end
  add(c)
  for _, f in ipairs(first or {}) do add(f) end
  for _, f in ipairs(air and ART.air_frames or ART.ground_frames) do add(f) end
  for _, f in ipairs(air and ART.ground_frames or ART.air_frames) do add(f) end
  v.body_want, v.body_map, v.body_stage = want, map, STAGE
  hod.body_override(p, {frame_map = map})
end

-- hod.draw takes scale_x / scale_y only from 1/64 to 64 (HoD Tools HODMOD_REFERENCE_FOR_AI "hod.draw") and raises an
-- error outside it. v28 (user test v27: the pig bag "sometimes disappears before all the orbs leave"; hodproxy.log:
-- "hod.draw: scale_x must be a number from 0.015625 to 64.0" from its shrinking launch flash, and the error dropped
-- every bag): a part scaled below that is too small to see, so it is skipped; one above it is held at 64.
local DRAW_SCALE_MIN, DRAW_SCALE_MAX = 1 / 64, 64
local function draw_part(p, frame, x, y, o)
  if o then
    for _, key in ipairs({"scale_x", "scale_y"}) do
      local v = o[key]
      if v then
        if math.abs(v) < DRAW_SCALE_MIN then return end
        if math.abs(v) > DRAW_SCALE_MAX then o[key] = v < 0 and -DRAW_SCALE_MAX or DRAW_SCALE_MAX end
      end
    end
  end
  local sprite = hod.body_sprite(p)
  if sprite then hod.draw(sprite, frame, x, y, o) end
end

-- a string part stretched from (x0, y0) to (x1, y1); length: the part's art length (ART.string_out_length for the
-- straight one, ART.string_length for the wavy one)
-- manifest 53 (user test 52: "the string is constantly flickering in front of him when it should be behind him entirely"):
-- `relative` only orders equal depths, and the first mod draw ties with the game's own body, whose sort is not stable.
-- `layer` (HoD Tools v0.47) takes the list and `depth` exactly as given: "characters" is the players' and enemies' own
-- list (3, in front of the background tiles), where higher is nearer (HoD Tools GIMMICK_PARAMS.md "Draw layers").
-- 900: a depth HoD Tools saw drawn on that list in game (DRAW_TIEBREAK_RE.md); that his body is above it is unverified.
local function draw_stretched(p, frame, x0, y0, x1, y1, length)
  -- v21 (user test v20: the string still flickers and jitters, while the hand log matched the drawn hand within
  -- 1.5 px): both ends on whole pixels, so a thin rotated part does not shimmer as its ends move by sub-pixels each
  -- tick (a guess, unverified)
  x0, y0 = math.floor(x0 + 0.5), math.floor(y0 + 0.5)
  x1, y1 = math.floor(x1 + 0.5), math.floor(y1 + 0.5)
  local dx, dy = x1 - x0, y1 - y0
  local d = math.sqrt(dx * dx + dy * dy)
  if d < 2 then return end
  -- behind him and behind the ball or gem, which draw at his own depth (user test v19: it read as z-fighting where it
  -- crossed his hand and the ball; before_body alone, v19-52, did not stop it)
  draw_part(p, frame, x0, y0, {angle = draw_angle(dx, dy), scale_x = d / length, scale_y = p.scale_y or 1,
                               relative = "before_body", layer = "characters", depth = 900})
end

-- the slash arcs of a weapon (the blackjack's s, head at bx/by, or the grapple's g, head at gx/gy): w.slash_ticks counts
-- from the yank's start (nil: none playing; it starts at -SLASH_DELAY: nothing drawn below 0); set, set_m: the four
-- arcs and their mirrored copies (facing left). v17 (user test v15/v16: they should not travel with the weapon once
-- spawned): the arcs spawn where the weapon's head is on their first tick and then stay at that world point.
local function draw_slash(p, w, set, set_m)
  if not w.slash_ticks then return end
  if w.slash_ticks < 0 then
    w.slash_ticks = w.slash_ticks + 1
    if w.slash_ticks == 0 then w.slash_x, w.slash_y = w.gx or w.bx or w.slash_x, w.gy or w.by or w.slash_y end
    return
  end
  local k = math.floor(w.slash_ticks / SLASH_TICKS) + 1
  w.slash_ticks = w.slash_ticks + 1
  if k > #set then w.slash_ticks = nil return end
  -- v22 (user test v21: turning round before the flail came back flipped the arcs and the yank: they moved down,
  -- upside down): the facing of the throw, not the one he has now
  local facing = w.throw_facing or p.facing or 1
  local sc = (p.scale_x or 1) * SLASH_SCALE
  local ax, ay = w.dir_x * facing, w.dir_y          -- (the aim facing right: the art is drawn for that)
  -- the offset from where the yank starts, in the aim's frame: SLASH_BACK back along the aim and SLASH_BACK -
  -- SLASH_DOWN to its upper side (a forward throw: (-16, -8), as v17-v20). v21 (user test v20: a diagonal throw's arcs
  -- sat displaced): the offset turns with the aim (unverified). A straight-up throw keeps v20's (0, +SLASH_DOWN),
  -- which the user passed.
  local ox, oy = 0, SLASH_DOWN
  if ax ~= 0 then
    local side = SLASH_BACK - SLASH_DOWN
    ox, oy = -SLASH_BACK * ax + side * ay, -SLASH_BACK * ay - side * ax
  end
  draw_part(p, (facing < 0 and set_m or set)[k], w.slash_x + ox * facing * (p.scale_x or 1),
            w.slash_y + oy * (p.scale_y or 1),
            {angle = draw_angle(ax, ay) * facing, scale_x = sc, scale_y = sc, opacity = SLASH_OPACITY})
end

-- the trail behind a weapon's head at (bx, by) on its way out or back (its art runs back from its origin at the head;
-- not past the hand at (hx, hy)); w.move_x / move_y: the head's last step, w.u: how far through this leg in time (out
-- slows to a stop, back speeds up from one)
local function draw_trail(p, part, w, bx, by, hx, hy)
  local sx = p.scale_x or 1
  local mx, my = w.move_x or 0, w.move_y or 0
  local dx, dy = bx - hx, by - hy
  local room = math.sqrt(dx * dx + dy * dy) / (TRAIL_LENGTH * sx)
  local u = w.u or 0
  local speed = u
  if w.phase == "out" then
    local dist = 1 - (1 - u) * (1 - u)       -- (the share of the reach covered: the out leg's ease)
    speed = math.min(1, (1 - dist) / (1 - TRAIL_SHRINK_FROM))
  end
  local stretch = math.min((w.phase == "out" and TRAIL_STRETCH_OUT or TRAIL_STRETCH_BACK) * speed, room)
  if (mx ~= 0 or my ~= 0) and stretch > 0.1 then
    draw_part(p, part, bx, by, {angle = draw_angle(mx, my), scale_x = sx * stretch, scale_y = sx,
                                opacity = TRAIL_OPACITY})
  end
end

-- the yank's offset from the far point after share u of it: across the throw (up for a forward throw, in facing
-- space) and back toward him
local function yank_offset(p, w, u)
  local f, sx = w.throw_facing or p.facing or 1, p.scale_x or 1     -- (the throw's facing: v22, as draw_slash)
  local e = 1 - (1 - u) * (1 - u)
  local cx, cy = w.dir_y * f, -w.dir_x * f                 -- (the aim turned a quarter toward "up")
  return (cx * YANK_DRIFT - w.dir_x * YANK_PULL) * sx * e, (cy * YANK_DRIFT - w.dir_y * YANK_PULL) * sx * e
end

-- the ball on its swing round the back hand (charge and wind-up)
local function swing_ball(p, s, hx, hy)
  local r = (s.full and SWING_RADIUS_FULL or SWING_RADIUS) * (p.scale_x or 1)
  return hx + r * math.cos(s.angle) * (p.facing or 1), hy + r * math.sin(s.angle)
end

-- the glow disc's look for a weapon (the blackjack's s or the grapple's g): it grows and flashes once fully charged
local function disc_look(p, w)
  local sx = p.scale_x or 1
  local grow = w.full_t and math.min(1, w.full_t / DISC_GROW_TIME) or 0
  local ds = sx * (1 + (DISC_SCALE_FULL - 1) * grow)
  local opacity = DISC_OPACITY
  if w.full_t then opacity = w.full_t < DISC_FLASH_TIME and 1 or DISC_OPACITY_FULL end
  return {scale_x = ds, scale_y = ds, opacity = opacity}
end

-- one tick of a weapon's charge or wind-up (the blackjack's s or the grapple's g; w.t and w.ticks already counted);
-- true when the wind-up ends and it is thrown. Released (or tapped), it winds up over and behind the back hand.
local function charge_step(p, w, button, dt)
  local held = w.held or 0
  if w.phase == "charge" then
    -- (the aim follows the stick while held; the release tick keeps it, so up and the button let go together still
    -- throw up: offline mock v11. Another machine's copy of him has no stick: the messages set stance and aim, NET)
    if bit(held, button) and p.is_local == true then
      local stance, on_rope = stance_of(p, held)
      w.stance, w.aim = stance, aim_of(held, stance, on_rope)
    end
    w.full = w.t >= CHARGE_FULL
    if w.full then w.full_t = (w.full_t or 0) + dt end
    w.angle = w.angle - (w.full and SPIN_FULL or SPIN) * dt      -- (backwards over the top, like the video)
    -- v32 (user test v31: "Flail charge SFX should apply to boomerangs as well. I should've said weapon charge", and
    -- the v31 pitches "sound bad"): every weapon's charge repeats the throw whoosh every CHARGE_TICK, as the user's
    -- recording TombaChargeSFXnHitFX does: TOMBA_CHARGE1 (x0.855) until fully charged, then TOMBA_CHARGE2 (x1.02)
    -- (tomba_sounds.py CUES)
    local ticks = math.floor(w.t / CHARGE_TICK)
    if ticks ~= w.whooshes then
      w.whooshes = ticks
      hod.sound(w.full and "TOMBA_CHARGE2" or "TOMBA_CHARGE1", p.feet_x or 0, p.feet_y or 0)
    end
    if not bit(held, button) then
      local sweep = (w.angle - BEHIND) % (2 * math.pi)            -- (on to the next "behind" point)
      w.phase, w.t, w.windup_from, w.windup_to = "windup", 0, w.angle, w.angle - sweep
    end
  elseif w.phase == "windup" then
    local u = math.min(1, w.t / WINDUP_TIME)
    w.angle = w.windup_from + (w.windup_to - w.windup_from) * u
    return u >= 1
  end
  return false
end

-- The blackjack's art, or (v38) the GrappleJack's: its red head points away from the hand (the sheet draws it pointing
-- right, the same in all four frames, like the gem) where the ball tumbles through ART.ball
local function draw_blackjack(p, s, pose)
  local hx, hy = hand(p, pose)
  local sx = p.scale_x or 1
  local art = s.evolved and ART.grapplejack or ART
  local disc = disc_look(p, s)
  local function head(x, y, ux, uy)
    if s.evolved then
      if ux * ux + uy * uy < 0.01 then ux, uy = s.throw_facing or p.facing or 1, 0 end
      draw_part(p, art.head, x, y, {angle = draw_angle(ux, uy), scale_x = sx, scale_y = sx})
    else
      draw_part(p, ART.ball[math.floor(s.ticks / BALL_TICKS) % #ART.ball + 1], x, y, {scale_x = sx, scale_y = sx})
    end
  end
  if s.phase == "charge" or s.phase == "windup" then
    local bx, by = swing_ball(p, s, hx, hy)
    draw_part(p, ART.disc, hx, hy, disc)
    head(bx, by, bx - hx, by - hy)
  elseif s.phase == "catch" then
    draw_slash(p, s, art.slash, art.slash_m)
    head(hx, hy, 0, -1)                          -- (held up in the raised fist)
  elseif s.phase == "yank" then
    draw_part(p, ART.disc, hx, hy, disc)
    draw_stretched(p, art.string_back, hx, hy, s.bx, s.by, ART.string_length)   -- (wavy: it goes slack)
    draw_slash(p, s, art.slash, art.slash_m)
    head(s.bx, s.by, s.bx - hx, s.by - hy)
  elseif s.phase == "out" or s.phase == "back" then
    local bx, by = s.bx, s.by
    draw_part(p, ART.disc, hx, hy, disc)
    draw_stretched(p, art.string_out, hx, hy, bx, by, ART.string_out_length)
    if s.phase == "back" then draw_slash(p, s, art.slash, art.slash_m) end
    draw_trail(p, art.trail, s, bx, by, hx, hy)
    head(bx, by, bx - hx, by - hy)
  end
end

local function move_ball(s, x, y)
  if s.bx then s.move_x, s.move_y = x - s.bx, y - s.by end
  s.bx, s.by = x, y
end

-- ---- the grapple (Y): a blue gem on a string that hooks ceilings and platforms; he hangs, climbs and swings -----
-- User spec 2026-12-08: the gem flies 1.5x the blackjack's reach along the aim; where it meets a ceiling or a platform
-- above his hand it hooks, otherwise it comes back like the blackjack (no damage either way). It charges like the
-- blackjack (user test v10): a tap throws it GRAPPLE_REACH, held CHARGE_FULL it throws GRAPPLE_REACH_CHARGED; while
-- charging it circles his back hand round a blue glow disc.
-- Hooked from the ground he is reeled up until his feet are just above the floor; hooked at an angle he swings.
-- Holding the way he swings pumps the swing, holding against it brakes it until it stops (STOP_AMPLITUDE); up / down
-- climb and descend the rope; jump lets go with the swing's speed and a hop, Y lets go with the swing's speed only.
-- Terrain: hod.cell(x, y) -> the cell's attribute byte (HoD Tools ref 10.3: 0x03 solid, 0x01 ledge, 0 empty, 0x03 off
-- the map; NOTES/tomba-mod.md "Grapple"). The pendulum is the script's own: hod.anchor holds his body where it says.
local GRAPPLE_REACH = 108      -- art px the gem flies on a tap: 1.5x the blackjack's REACH 72 (user spec)
local GRAPPLE_REACH_CHARGED = 162      -- fully charged: 1.5x the blackjack's REACH_CHARGED 108
local GRAPPLE_OUT_TIME = 0.25  -- s out (a bit longer than the blackjack's 0.2: it goes 1.5x as far) ...
local GRAPPLE_OUT_TIME_CHARGED = 0.3   -- ... and charged (half as far again)
local GRAPPLE_BACK_TIME = 0.2  -- s back on a miss or after letting go
local GEM_LENGTH = 14          -- art px from the gem's tip (its origin, make_tomba_mod.py GRAPPLE_PARTS) back to where
                               -- the string meets it (art x 1 of 15): the string ends there, not under the gem (user
                               -- test v10: drawn to the gem's centre it z-fought with it)
local RAY_STEP = 4             -- px between terrain samples along the gem's path (cells are 16 px)
local HOOK_ABOVE = 0           -- (manifest 49: was 8) art px the hook must be above his hand: a wall hit level with him does not hold him
local SWING_GRAVITY = 1050     -- px/s^2 of the pendulum: Tomba!'s swing in the user's video (2026-12-08) takes about
                               -- 1.35 s a full swing on a rope of about 42 px at about 60 deg (NOTES tomba-grapple.md
                               -- "Swing video"; an estimate, unverified). v10-v11 used 1600 (a swing 1.23x as fast).
local SWING_DAMPING = 0.15     -- 1/s: a swing left alone dies down slowly
local PUMP_ACCEL = 340         -- px/s^2 along the swing while he holds the way he swings (or any way at rest): v10's
                               -- 520 scaled with SWING_GRAVITY (1050 / 1600), so pumping feels as strong as tested
local BRAKE_RATE = 2.5         -- 1/s: holding against the swing takes this share of its speed away each second. (A
                               -- fixed brake force stronger than gravity's pull held him still part way up the swing
                               -- in the offline mock; a share of the speed always lets him swing back through.)
local STOP_AMPLITUDE = math.rad(12)    -- braked below this swing he stops and hangs still (user spec: a threshold)
local MAX_SWING = math.rad(70)         -- the swing goes at most this far from straight down (user test v12: about 20
                                       -- deg short of the ceiling line; v10-v12: 100). Pumping stops there.
local CLIMB_SPEED = 60         -- art px/s up and down the rope
local CLIMB_TICKS = 8          -- ticks per climbing pose (185 <-> 186)
local ROPE_MIN = 16            -- art px: the shortest he climbs to (his hand just below the gem)
local REEL_SPEED = 240         -- art px/s he is pulled up when he hooks from the ground
local LIFT = 24                -- art px his position (the hang pose's origin = his drawn feet) hangs above the floor
                               -- after a hook from the ground. v12-v17 had 2 with the origin 7 px under 184's feet
                               -- (feet shown 9 px up, user: just above), but that put his position 1 px above the floor,
                               -- his standing y: the game kept landing him (user test v16/v17: hum and string jitter;
                               -- log: hang y 2351 = his standing y, states 15 <-> 17). 8 shows the feet as before and
                               -- holds his position 6 px over standing: not enough (user test v19: still the hum and
                               -- stuck to the floor; log: y 2345, floor 2352, states 15 <-> 17). 24 (user: push him up
                               -- more) holds it about 22 px over standing (unverified: clear of the game's landing snap)
local HANG_FEET = 50           -- art px from his hand down to his position (the origin, y 0) in the hang poses:
                               -- make_tomba_mod HANG_HAND_Y, the pose's origin at 184's drawn feet. Must match it
                               -- (v12's first mock had 50 here with the origin at -57 and reeled the box into the floor)
local BOUNCE = 0.3             -- a swing into a wall comes back this share of its speed
-- The game's own state while he hangs and after he lets go (Simon template, HoD Tools charhost simon.json "states":
-- 11 jump, 15 fall, 26-31 hurt and death). User test v13: hooked from the ground the game kept him in its stand
-- state, so near the floor its update stood him on the floor each tick (drawn there until the swing took him far
-- enough up: "magneted to the ground"), and after letting go a stand state in the air never pulled him down (frozen in
-- the jump pose). So while he hangs he is kept in the fall state; a drop stays in it (the game's own gravity), and a
-- jump let-go asks for the game's jump state (a normal jump from where he is, instead of being stood on the floor).
-- (STATE_JUMP, STATE_FALL, STATE_HURT_FIRST, STATE_DEATH: at the top, the sounds use them too)
-- After letting go. Every hod.set of velocity.x / .y also zeroes the body's acceleration words (+344 / +348, HoD
-- Tools BEHAVIOUR_API_SPEC Q5), and the swing writes both each tick; Simon's jump state moves him by +348, which only
-- its entry sets (jump enter rva 0x19130: vy -290, +348 = ctrl+708 313.6; HoD Tools SIMON_TEMPLATE_RE.md). v12-v15
-- handed him back to the game after letting go and it never moved him right (v12 an endless rise, v14 a freeze at
-- the top, v15 a jump out of a hang that only dropped him and a jump out of a swing that lost all its speed). Since
-- v16 the script flies him itself until he lands (flight_step): position by hod.anchor, the game only draws its
-- jump / fall frames.
local AIR_GRAVITY = 1200       -- px/s^2 of the script's flight (a guess: tune by eye)
local JUMP_SPEED = 420         -- px/s up a jump off the rope adds (a guess: about 73 px high at AIR_GRAVITY; Simon's
                               -- own jump object says 290 with gravity 313.6, units unverified)
local MAX_FALL = 600           -- px/s: the flight never falls faster (a guess)
local FLIGHT_MAX_SPEED = 900   -- px/s: the most speed a let-go keeps from the swing (a cap on a runaway swing)
-- v35 (user: "tomba gains his jump momentum out of a hang/swing. Right now it's mostly based off his momentum which
-- makes it hard to get anywhere. He needs more horizontal movement when jumping out, and it should refresh his double
-- jump"). v16-v34 flew him with the swing's hand speed only, so a jump from a still hang went straight up.
local AIR_STEER_ACCEL = 1400   -- px/s^2: holding a direction in the flight pulls his speed across to his walking speed
                               -- at this rate (it never slows a faster launch the way he holds)
local AIR_JUMP_SPEED = 420     -- px/s up: the flight's double jump (as JUMP_SPEED), once per flight, a jump or a drop
local FLIGHT_MAX_TIME = 5      -- s: a flight that has not landed by then goes back to the game (a pit, a stuck box)
local FLIGHT_FEET = {0, -5, 5} -- px across from his position where his feet look for a floor to land on (box 12 wide)
local STATE_LOG_LINES = 300     -- capped log per stage while he hangs: his state, grounded flag, speed and frame
local FLIGHT_LOG_LINES = 40     -- (manifest 51: was 400, which filled HoD Tools' log within a minute)
                               -- ... and its own cap for the flights after letting go (v15: the hang used them all)
-- manifest 44 (user test 2026-12-14: "if Tomba jumps or falls out of a hang or swing, he floats above the ground instead of
-- landing. Jumping again fixes it. Happens in chapter 14, not chapter 1"; the per-tick flight log above was used up
-- before the floating flights): each flight's start and end get their own cap, and the ticks after a landing are
-- watched and logged (state, grounded, his y, the cell code and shape kind under his feet)
-- (one table: the script is at Lua's 200 locals in its main chunk)
local LAND = {
  END_LOG_LINES = 240,   -- capped per stage: a line when a flight starts and one when it ends
  WATCH_TICKS = 20,     -- ticks after a landing the game is watched
  LOG_LINES = 600,       -- capped per stage: a line per watched tick whose state/grounded/y changed
  STUCK_TICKS = 4,      -- watched ticks with no grounding and no fall before he counts as floating
  STRING_IN = 28,       -- art px above his feet place the rope ends at while a weapon is out on it: his seat in the
                        -- crouched poses, 12 px over their feet (m51), plus the ~16 px those are raised (m53)
  HEAD_TOP = 38,        -- art px from his feet to his head's top (the highest of BOX_PROBES)
  HEAD_IN = 8,          -- art px his head's top may be inside a ceiling and the throw still hooks it (manifest 55)
  ROOM_STEP = math.rad(10),   -- hook_room's steps when it looks for an angle with room for his box
  NUDGE_VY = 60,        -- px/s down given to a floating body, with the fall state (unverified in game)
}

-- the gem met a block at height ly: high enough to hold him? It must be HOOK_ABOVE over the hand the throw left
-- from (g.from_y, fixed in the world as the gem's path is) and not under his hand now. v10-v56 measured from his hand
-- now only, so a throw up while he still rose (after an air jump) bounced off the ceiling once his hand came within
-- HOOK_ABOVE of it (manifest 47, user test of 46 case B). Used by fly() and NET.fly() alike.
-- Manifest 49 (user test 48: "I don't like how he doesn't hook if he's too close to the ceiling. It should just hook
-- and move him the minimum distance away so long as there's room"): HOOK_ABOVE is 0, any block above both hands holds;
-- LAND.hook_room then puts him ROPE_MIN under it, or refuses the hook when his body has no room there.
function LAND.hook_high_enough(p, g, ly)
  local _, hy = hand(p, ART.throw[g.stance][g.aim])
  local from_y = g.from_y or hy
  -- manifest 51: a hand that has risen past the block's face while the gem flew still hooks it, down to his head's top
  -- (manifest 55: and HEAD_IN past it, the same as throw_start allows)
  if p.feet_y then hy = math.max(hy, p.feet_y - (LAND.HEAD_TOP - LAND.HEAD_IN) * (p.scale_y or 1)) end
  return ly <= from_y - HOOK_ABOVE * (p.scale_y or 1) and ly <= hy   -- (from_below() keeps out a wall level with him)
end
-- While he hangs his speed up is written as HANG_VY, not 0: falling at 0 on a floor, the game grounded him and went
-- fall -> landing -> fall each tick (user test v15 log: states 15 <-> 17, grounded; his landing sound repeating as a
-- hum, the rope shaking). Rising a little, the game should not land him (unverified).
local HANG_VY = -1             -- px/s
local PIERCE = 8               -- art px the gem's tip is drawn into the block it hooks (user test v12: more pierce)
-- The turn at a swing's peak (the swing video, re-matched 2026-12-08: 176 -> 177 about 3 ticks -> 178 facing out about
-- 6-12 ticks -> the other side's 169/171; user test v15: the slow swings lacked them). After the swing changes way he
-- shows TURN_POSE for TURN_POSE_TICKS, then FACE_POSE for FACE_TICKS.
local TURN_POSE, TURN_POSE_TICKS = 177, 3
local FACE_POSE, FACE_TICKS = 178, 8
local HAND_LOG_LINES = 60       -- capped log per stage: the string's start vs his drawn hand, when they differ
local MAX_SPIN = 4             -- rad/s: the most swing a hook from the air starts with
local FLOOR_SCAN = 400         -- px under the hook the reel looks for the floor
local CELL = 16                -- px of a terrain cell
-- The hanging poses (make_tomba_mod.py HANG_POSES; Tomba!'s own, matched in the user's swing video 2026-12-08: NOTES
-- tomba-grapple.md "Swing video"): still 184, climbing 185 <-> 186, swinging 169 .. 176 by how far along the swing he
-- is (169 curled at the peak behind him, 173 straight down, 176 legs out toward the peak ahead), facing the way he
-- swings (ART.hang[-k]: the mirrored copy, when that is not the way he faces).
local HANG_REST, HANG_CLIMB = 184, {185, 186}
local SWING_FIRST, SWING_POSES = 169, 8
local SWING_STILL = math.rad(6)        -- a swing left alone that dies below this settles straight down and shows
                                       -- the still pose 184 (user test v14: the slow rocking never reached v14's 2
                                       -- deg, so 184 never showed)
-- Every swing above SWING_STILL goes through all of 169 .. 176, however small, and turns through 177 and 178 at its
-- peaks (user test v16/v17: a low swing should still show the full leg swing; v13-v17 scaled small swings down to
-- the middle poses only, below 50 deg. v15 turned only above 15 deg: the slow swings had none, user test v15)
-- The game's own collision box: the hang poses are turned about the hand, so his position (and the box round it)
-- always sits straight below the hand, unturned, whatever the rope's angle. v10 probed down the rope instead; at an
-- angle the real box sank into the floor first and the game pushed him out sideways (user test v10: once shunted
-- through the floor and out of the stage). Points (x, y from the position) that must stay out of blocks: the box is
-- taken as about 12 x 40 px above the position like Soma's (-40..-1) and Jonathan's (-43..-1) (HoD Tools bh_game.h
-- PF_FEET_Y); Simon's own box is not measured (unverified).
local BOX_PROBES = {{0, -2}, {-6, -2}, {6, -2}, {-6, -20}, {6, -20}, {0, -38}}

local function cell_at(x, y)
  local c = hod.cell(x, y)
  return c or 0
end
local function solid(c) return c == 0xFF or c & 0x03 == 0x03 or c & 0x05 == 0x05 end   -- (a full block)
local function hookable(c) return c == 0xFF or c & 0x03 ~= 0 end   -- (a block, a ceiling or a ledge)
local function floor_at(c) return solid(c) or c & 0x01 ~= 0 end     -- (something he stands on)

local function sign(v) return v > 0 and 1 or v < 0 and -1 or 0 end

-- the swing's size (rad from straight down) from its energy
local function swing_amp(g)
  local cos_amp = math.cos(g.theta) - g.len * g.omega * g.omega / (2 * SWING_GRAVITY)
  return math.acos(math.max(-1, math.min(1, cos_amp)))
end

-- the grapple's hand and pose: the hanging pose turned so his arm lies along the rope
local function hang_pose(p, g)
  local k = HANG_REST
  if g.climb_ticks then
    k = HANG_CLIMB[math.floor(g.climb_ticks / CLIMB_TICKS) % 2 + 1]
  elseif not g.stopped and g.len then
    -- the swing's size from its energy (the same sum the brake uses), and how far along it he is the way he moves:
    -- u = -1 at the peak behind him, 0 straight down, 1 at the peak ahead. Fitted to the video (NOTES tomba-grapple.md
    -- "Swing video": 169 at the peak behind, 171 by 45 deg behind, 173 at the bottom, 175 by 30 deg ahead). Leaving
    -- the peak the poses go by time, not angle (it hardly turns there): 8 * acos(-u) / pi is the swing's share of
    -- the half period gone, + 0.7 to land on the video's poses; ahead of the bottom they go by angle, 4.5 + 4 u.
    -- (A plain 169 + floor((u + 1) * 4) ran a pose behind the video on the way down: first v12 mock.)
    local amp = g.net_amp or swing_amp(g)     -- (v52: a copy's smoothed size, NET.hang)
    if amp >= SWING_STILL then
      local moving = sign(g.omega)
      if moving == 0 then moving = -sign(g.theta) end   -- (at a peak: about to swing back down)
      local dir = g.swing_dir or (moving ~= 0 and moving) or (p.facing or 1)
      if (g.turn_ticks or 0) > FACE_TICKS then         -- (just turned at a peak: 177, still the old way)
        k, dir = TURN_POSE, g.turn_dir
      elseif (g.turn_ticks or 0) > 0 then               -- (then facing out: 178)
        k = FACE_POSE
      else
        local u = math.max(-1, math.min(1, g.theta * dir / amp))
        local step = u < 0 and SWING_POSES * math.acos(-u) / math.pi + 0.7 or 4.5 + 4 * u
        k = SWING_FIRST + math.max(0, math.min(SWING_POSES - 1, math.floor(step)))
      end
      if dir ~= (g.copy_facing or p.facing or 1) then k = -k end
    end
  end
  local deg = -math.deg(g.theta) * (g.copy_facing or p.facing or 1)   -- (clockwise on screen, facing right: builder)
  deg = math.floor(deg / ART.hang_step + 0.5) * ART.hang_step
  deg = math.max(-ART.hang_max, math.min(ART.hang_max, deg))
  g.pose_facing = p.facing              -- (the facing this pose is for: grapple_update)
  g.pose_k = k                          -- (v52: the pose number, for the copy swing log and mock_online 3e)
  return ART.hang[k][deg]
end

local function rope_hand(g)            -- where the pendulum puts his hand
  return g.ax + g.len * math.sin(g.theta), g.ay + g.len * math.cos(g.theta)
end

-- his position (the words hod.anchor writes, less x_off) when the rope is len long at angle theta. Every hang record
-- has its hand at (0, -HANG_FEET) (make_tomba_mod.py HANG_HAND_Y), so the pose does not move him (v12 used each
-- pose's own hand point: each pose change moved his box, user test v12)
local function body_at(p, g, len, theta)
  local sy = p.scale_y or 1
  local hx, hy = g.ax + len * math.sin(theta), g.ay + len * math.cos(theta)
  return hx, hy + HANG_FEET * sy + FEET_TO_POSITION
end

local function rope_clear(p, g, len, theta)   -- his box would be out of every block
  local x, y = body_at(p, g, len, theta)
  for _, o in ipairs(BOX_PROBES) do
    if solid(cell_at(x + o[1], y + o[2])) then return false end
  end
  return true
end

-- manifest 49: room to hang from a hook at (ax, ay) his hand is under? Returns false when it is closer than ROPE_MIN
-- and his body has no room at ROPE_MIN under it (fly() then yanks the gem back); true, theta when it is closer: the
-- rope's angle that moves him the least (his hand's own angle, held to MAX_SWING, else straight down); true when the
-- rope is long enough already (hook() as before). Used by hook() and NET.fly() alike.
function LAND.hook_room(p, g, ax, ay)
  local sy = p.scale_y or 1
  local hx, hy = hand(p, ART.throw[g.stance][g.aim])
  -- (manifest 51: the hand was in a wall and the gem left from over himself: the rope's angle is measured from there,
  -- else it would swing his box into that wall)
  if g.from_self then hx = p.feet_x end
  local dx, dy = hx - ax, hy - ay
  local at = {ax = ax, ay = ay}
  -- (manifest 51: a hook level with his hand or under it has no angle of its own: straight down)
  local theta = dy > 0 and math.max(-MAX_SWING, math.min(MAX_SWING, math.atan(dx, dy))) or 0
  if dy > 0 and dx * dx + dy * dy >= (ROPE_MIN * sy) ^ 2 then return true, g.from_self and theta or nil end
  if rope_clear(p, at, ROPE_MIN * sy, theta) then return true, theta end
  -- manifest 51: then the clear angle nearest straight down. The throwing hand is in front of him, so beside a wall
  -- straight down from the hook puts his box in that wall: he hangs a little to his own side of it instead
  local own_side = p.feet_x < ax and -1 or 1
  for a = 0, MAX_SWING, LAND.ROOM_STEP do
    if rope_clear(p, at, ROPE_MIN * sy, own_side * a) then return true, own_side * a end
    if rope_clear(p, at, ROPE_MIN * sy, -own_side * a) then return true, -own_side * a end
  end
  return false
end

-- manifest 51 (user test 50: "the occasional time where grappling the ceiling doesn't trigger a hook when I'm right up
-- against it even when there's enough space"): the raised throwing hand is 41-51 px over his feet and his box only
-- 38, so close under a ceiling the gem started inside the block and from_below() never saw it enter. A throw up that
-- starts in a block now starts under that block's face instead, at most down to his head's top, over his hand or else
-- over himself (a wall in front of him). From there it flies as any other: it meets the ceiling from below at once.
-- Where his head is in the block too (a ledge he is passing through) the start stays, and the gem comes back.
-- Manifest 55 (user test 54, log 2026-12-14_21-38-05: three misses, all with his head's top at the ceiling's face or
-- under a pixel inside it): pressed against a ceiling his head does not stop exactly at its face, so "his head is in
-- the block" starts HEAD_IN px past his head's top.
-- Used for his own throw and the copies' alike (grapple_update), so NET.hook_bits measures from the same start.
function LAND.throw_start(p, g)
  local x, y = g.from_x, g.from_y
  g.from_self = nil
  if g.dir_y >= 0 or not hookable(cell_at(x, y)) then return end
  local head = p.feet_y - (LAND.HEAD_TOP - LAND.HEAD_IN) * (p.scale_y or 1)
  for _, try_x in ipairs({x, p.feet_x}) do
    for try_y = math.ceil(y), math.floor(head) do
      if not hookable(cell_at(try_x, try_y)) then
        g.from_x, g.from_y, g.from_self = try_x, try_y, try_x ~= x or nil   -- (from_self: see hook_room)
        return
      end
    end
  end
end

-- the floor top under (x, y) (nil if none within FLOOR_SCAN): past the hook's own cell, the first cell he stands on
local function floor_under(x, y)
  local seen_empty = false
  for d = 2, FLOOR_SCAN, RAY_STEP do
    local c = cell_at(x, y + d)
    if c == 0 then seen_empty = true
    elseif seen_empty and floor_at(c) then return math.floor((y + d) / CELL) * CELL end
  end
  return nil
end

-- The hook's sparkle burst (user 2026-12-08, Tomba! swing video: the hook shows a burst of blue streak sparkles): blue
-- streaks fly out from the hook point all round and fade, a four-point star flashes on it and small stars twinkle
-- round it (art: make_tomba_mod.py SPARKLE_BOXES, Tomba!'s own effect page). Timing and sizes are a first guess, not
-- read off the video (unverified).
local BURST_TICKS = 16         -- ticks the burst lasts
local BURST_STREAKS = 8        -- streaks round the hook, evenly spaced, long and thin ones by turns
local BURST_FROM, BURST_TO = 4, 22     -- art px from the hook to a streak's middle, at the start and the end
local BURST_LENGTH = {0.5, 0.35}       -- a streak's length times its art (40 px), long and thin ones, at the start
local BURST_STARS = 3          -- small twinkling stars round the hook
local BURST_UP = draw_angle(0, -1)     -- (the streak art stands upright: turned from "up" to its way out)

local function draw_burst(p, g)
  local b = g.burst
  if not b then return end
  b.ticks = b.ticks + 1
  if b.ticks > BURST_TICKS then g.burst = nil return end
  local sx = p.scale_x or 1
  local u = b.ticks / BURST_TICKS
  local e = 1 - (1 - u) * (1 - u)                -- (fast out, slowing)
  local fade = 1 - u * u
  for i = 1, BURST_STREAKS do
    local a = (i - 0.5) * 2 * math.pi / BURST_STREAKS
    local ca, sa = math.cos(a), math.sin(a)
    local long = i % 2 == 1
    local r = (BURST_FROM + (BURST_TO - BURST_FROM) * e) * (long and 1 or 0.75) * sx
    local len = (long and BURST_LENGTH[1] or BURST_LENGTH[2]) * (1 - 0.6 * u)
    draw_part(p, long and ART.sparkle.streak or ART.sparkle.streak_thin, b.x + ca * r, b.y + sa * r,
              {angle = draw_angle(ca, sa) - BURST_UP, scale_x = sx, scale_y = sx * len, opacity = fade})
  end
  local flash = u < 0.25 and 0.6 + 3.2 * u or 1.4 * (1 - u) + 0.2   -- (grows fast, then shrinks away)
  draw_part(p, ART.sparkle.star_big, b.x, b.y, {scale_x = sx * flash, scale_y = sx * flash, opacity = fade})
  for i = 1, BURST_STARS do
    if (b.ticks + 2 * i) % 6 < 4 then           -- (twinkling: on 4 ticks of 6, each star at its own time)
      local a = (i + 0.3) * 2 * math.pi / BURST_STARS
      local r = (8 + 14 * e) * sx
      draw_part(p, i == 1 and ART.sparkle.star or ART.sparkle.star_small, b.x + math.cos(a) * r,
                b.y + math.sin(a) * r, {scale_x = sx, scale_y = sx, opacity = fade})
    end
  end
end

-- ---- v32: the hit effect of every weapon (user test v31: "the hit effects that all the weapons should have when they
-- hit an enemy or wall as well as the SFX for that"). Art: tomba_fx_art.py (ART.fx). The strikes of the blackjack, the
-- grapple and the boomerangs go through HITFX.strike, which keeps where each was made; the "hit" event then starts
-- the effect there.
-- v38 (user test v37: "the shape in the center is definitely wrong"): re-read frame by frame at 60 fps (= our ticks)
-- from TombaChargeSFXnHitFX.mp4 1.43-1.62 s (work/v38_ref/hitfx_zoom.png; 4.5 video px = 1 PS1 px = 1 art px).
-- Flat colours, no fading; each phase is a fixed picture held for its ticks:
--   1-2  a white burst (ring 31 px across, diagonal X, small disc)       3  the same, small, with a red dot
--   4-5  a ring 50 px across, a green four-point star, 16 red dashes 11-21 px out (the four on the axes longer, thicker)
--   6-7  green dashes 19-31 px out round a blue/purple dot               8-9  blue/purple dashes 28-38 px out
--   10-11 white dashes 38-48 px out                                     12-13 every other one, lavender, falling
local HITFX = {
  -- v49: every weapon of his (blackjack, grapplejack, boomerangs) hits for his ATK x this. User test v48 with the
  -- DebugMenu bag: the blackjack tap measured 95 DPS (the model's ~96 at ATK 60), about 56% of Simon's Vampire Killer
  -- (171, NOTES/weapon-dps.md). x1.75 puts the tap and the stone / iron boomerang near Simon on a neutral enemy (~168).
  -- v52 (user bag test v51, every weapon at max mastery, no damage gear: blackjack 166, iron 159-169; Simon's whip
  -- 50.4 at min mastery and 180 at max; Soma's best 313, Valmanway 243): Tomba at max mastery ~230 (between Simon's
  -- and Soma's best), and at min mastery as Simon. His ATK (p.atk) is the growing row ATK (10 -> 60, Simon's whip
  -- row) plus a STR term; Simon's 50.4 / 180 put that term at ~9.4 ATK. A hit is (p.atk - ATK_TRIM) x WEAPON_POWER:
  -- min (19.4 - 5) / max (69.4 - 5) = 0.224 of 230 = ~51.5; max x (64.4 x 2.6) / (69.4 x 1.75) = 1.38 -> ~229.
  -- The ATK the status screen shows stays Simon's. (NOTES/weapon-dps.md "v51 bag test / v52")
  -- v56 (user 2026-12-14: "reduce the starting dps of all of tomba's weapons (at 0 mastery) by about half. They should
  -- still scale to reach the current final dps at max mastery"): with Attack 19.0 at min and 68.3 at max
  -- (NOTES/damage-formula.md), trim 13 makes min/max (19 - 13) / (68.3 - 13) = 0.108, half of v52's 0.221, and
  -- power 2.97 keeps the max hit: 55.3 x 2.97 = 164.2 vs v52's 63.3 x 2.6 = 164.6. Blackjack ~50 -> ~25 at min, 230 kept.
  WEAPON_POWER = 2.97,
  ATK_TRIM = 13,
  TICKS = 13,             -- its life (the clip: 13 frames at 60 fps)
  DASHES = 16,            -- (the clip: 16, on the axes and every 22.5 deg)
  -- 0xRRGGBB tints of the white art (v33: hod.draw's tint is 0xRRGGBB); colours sampled from the clip
  -- (work/v38_ref/fx_colours.py: red 208,80,80, green 96,208,96, white 224,224,232, lavender 176,176,224)
  RED = 0xD85050, GREEN = 0x60D060, PURPLE = 0x5A5AF0, WHITE = 0xE0E0E8, LAVENDER = 0xB0B0E0,
  -- per phase of dashes: first tick, last tick, art px from the middle (start), tint, dash length scale
  DASH_PHASES = {{4, 5, 16, "RED", 0.85}, {6, 7, 25, "GREEN", 0.85}, {8, 9, 33, "PURPLE", 0.8},
                 {10, 11, 43, "WHITE", 0.7}, {12, 13, 50, "LAVENDER", 0.6}},
  DASH_STEP = 2,          -- art px further out on the phase's second tick
  FALL = 3,               -- art px the last phase's dashes drop per tick
  LOG_LINES = 60,          -- capped log per stage of hit sounds played and not played
  MAX = 8,                -- effects alive per player at once (an enemy crowd)
  KEEP_TICKS = 30,        -- ticks a strike's place is kept for its hit event (a strike lives 0.05 s = 3 ticks)
  lists = {}, at = {}, tick = 0,
}

-- cue: TOMBA_HIT on an enemy (the default), TOMBA_WALL on a block (v38: two different sounds in the user's clips)
-- defer: play the cue on the player's next HITFX.draw instead of now. v40: the hit event has no game context, so
-- hod.sound there always fails (v39 log: every "TOMBA_HIT not played" came from "- hit"; HoD Tools game_sound returns
-- -1 without t->game_ctx); after_update has one (its TOMBA_WALL lines say "played").
function HITFX.add(p, x, y, cue, defer)
  cue = cue or "TOMBA_HIT"
  local list = HITFX.lists[p] or {}
  HITFX.lists[p] = list
  if #list >= HITFX.MAX then return end
  local e = {x = x, y = y, ticks = 0, cue = cue}
  list[#list + 1] = e
  if not defer then HITFX.play(p, e) end
end

-- the effect's sound, once, with a capped log line per stage
function HITFX.play(p, e)
  local cue = e.cue
  e.cue = nil
  if not cue then return end
  local played = hod.sound(cue, e.x, e.y)
  local v = hod.vars(p)
  if v.hit_log_stage ~= STAGE then v.hit_log_stage, v.hit_log = STAGE, 0 end
  if v.hit_log < HITFX.LOG_LINES then
    v.hit_log = v.hit_log + 1
    hod.log("info", string.format("tomba hit: effect at (%.0f, %.0f), %s %s", e.x, e.y, cue,
                                  played and "played" or "not played"))
  end
end

-- hod.strike, keeping where it was made (the hit event gives the strike, not a place)
function HITFX.strike(p, t)
  if p.is_local ~= true then return nil end   -- (online: only his own machine strikes; the others draw: NET)
  local h = hod.strike(t)
  if h then HITFX.at[h] = {p = p, x = t.x, y = t.y, tick = HITFX.tick} end
  return h
end

-- v55 (user test v54: "most of my hitboxes with the iron boomerang aren't registering on the punching bag"): a weapon
-- that hits each enemy once (the boomerangs' r.seen) counted an enemy as hit when its strike was made, so a strike
-- the game then refused (the target's repeat window, a guarding box) used up that throw's one hit. HITFX.confirm
-- marks the enemy in `seen` only when the game's hit event names the strike.
HITFX.confirm = {}   -- strike handle -> {seen = table, enemy = e, tick}

-- the longest repeat window hod.strike takes: it raises "repeat must be a number from 0 to 2" past it (HoD Tools
-- bh_strike; manifest 44's boomerang candle strike asked for 3 s and the error dropped every throw, test 2026-12-14c)
HITFX.REPEAT_MAX = 2

-- manifest 45: a strike at a place, untargeted, so a candle (sconce) there can take it. Candles only answer untargeted
-- player strikes (tomba-landing-candles.md); a strike aimed at an enemy (target = e) never meets one. Made only where
-- the shot meets no enemy box this tick, with the shot's own key (PIG.next_key: 1-3 share key 0's byte range) and a
-- repeat window of HITFX.REPEAT_MAX, so an enemy that steps into it takes at most one such hit per window on top of its
-- aimed one (unverified in game). shot: the boomerang or shell (holds candle_key).
function HITFX.candle_strike(p, shot, x, y, hw, hh, power, elements)
  shot.candle_key = shot.candle_key or PIG.next_key()
  return HITFX.strike(p, {owner = p, x = x, y = y, hw = hw, hh = hh, power = power, life = 0.05, key = shot.candle_key,
                          ["repeat"] = HITFX.REPEAT_MAX, elements = elements})
end

function HITFX.strike_once(p, t, seen)
  local h = HITFX.strike(p, t)
  if h then HITFX.confirm[h] = {seen = seen, enemy = t.target, tick = HITFX.tick} end
  return h
end

function HITFX.on_hit(strike)
  local c = strike and HITFX.confirm[strike]
  if c then
    HITFX.confirm[strike] = nil
    c.seen[c.enemy] = true
  end
  local e = strike and HITFX.at[strike]
  if not e then return end
  HITFX.at[strike] = nil
  HITFX.add(e.p, e.x, e.y, "TOMBA_HIT", true)   -- (deferred: no sound in the hit event, see HITFX.add)
end

-- v52 (user 2026-12-12: "make it so that all of Tombas weapons can hit through platforms"): what stops a weapon or
-- a shot. Only walls: off the map (0xFF) or a non-slope code with the wall / ceiling bit 0x02 (solid 0x03, half blocks
-- 0x23/0x33, water 0x0B/0x2B/0x3B), the rule of HoD Tools' hod.ray_cell (HODMOD_REFERENCE_FOR_AI.md; codes:
-- README_DETAILS.md hit2, BEHAVIOUR_API_SPEC.md collision_shapes). Platforms 0x01/0x21/0x31/0x35, hazard-platform
-- 0x05 and slopes 0x41+ let them through; solid() above counted every code with bits 0x05 (0x05, 0x35, rising
-- slopes) as a block. His own moves (slide, grapple, box) keep solid().
-- his weapons' ATK before WEAPON_POWER (v52: ATK_TRIM off p.atk, at least 1)
function HITFX.atk(p)
  return math.max(1, (p.atk or 1) - HITFX.ATK_TRIM)
end

function HITFX.blocks(c)
  return c == 0xFF or (c < 0x40 and c & 0x02 ~= 0)
end

-- v53 (user test v52: "the platforms are still blocking the boomerangs"): the code rule above only knows stock cells.
-- A HoD Tools collision shape (Level Editor shapes, the half/quarter block mod) has a room code 0x11-0x1F
-- (BEHAVIOUR_API_SPEC.md collision_shapes "codes"), and 0x12/0x13/0x16/0x17/0x1A/0x1B/0x1E/0x1F carry the 0x02 bit,
-- so v52 took such platforms for walls (unverified that this is the user's case: the wall log below tells). For a
-- shape cell hod.cell_mask gives its kind and 16 row masks (rows[1] the top row, bit n = column n,
-- HODMOD_REFERENCE_FOR_AI.md): only a "solid" shape stops a weapon, and only where its body has that pixel.
HITFX.WALL_LOG_LINES = 60   -- capped per stage: which cell turned a weapon (code, shape kind)
function HITFX.blocks_at(x, y)
  local c = cell_at(x, y)
  if c == 0xFF then return true, c end
  local kind, _, rows = nil, nil, nil
  if hod.cell_mask then kind, _, rows = hod.cell_mask(x, y) end
  if kind then
    if kind ~= "solid" or not rows then return false, c, kind end
    local col, row = math.floor(x) % 16, math.floor(y) % 16
    return (rows[row + 1] or 0) & (1 << col) ~= 0, c, kind
  end
  return HITFX.blocks(c), c
end

-- a weapon's point went into a wall: the effect there
function HITFX.wall(p, x, y)
  local blocked, c, kind = HITFX.blocks_at(x, y)
  if not blocked then return false end
  HITFX.add(p, x, y, "TOMBA_WALL")
  local v = hod.vars(p)
  if v.wall_log_stage ~= STAGE then v.wall_log_stage, v.wall_log = STAGE, 0 end
  if v.wall_log < HITFX.WALL_LOG_LINES then
    v.wall_log = v.wall_log + 1
    hod.log("info", string.format("tomba wall: weapon stopped at (%d, %d), cell 0x%02X, shape %s",
                                  math.floor(x), math.floor(y), c or 0, tostring(kind or "stock")))
  end
  return true
end

function HITFX.draw(p)
  HITFX.tick = HITFX.tick + 1
  for h, e in pairs(HITFX.at) do
    if HITFX.tick - e.tick > HITFX.KEEP_TICKS then HITFX.at[h] = nil end
  end
  for h, c in pairs(HITFX.confirm) do
    if HITFX.tick - c.tick > HITFX.KEEP_TICKS then HITFX.confirm[h] = nil end
  end
  local list = HITFX.lists[p]
  if not list or #list == 0 then return end
  local sx = p.scale_x or 1
  local keep = {}
  for _, e in ipairs(list) do
    if e.cue then HITFX.play(p, e) end   -- (a deferred enemy-hit sound)
    e.ticks = e.ticks + 1
    local t = e.ticks
    if t <= HITFX.TICKS then
      keep[#keep + 1] = e
      if t <= 3 then                               -- the white burst; small with a red dot on its last tick
        local burst = (t == 3 and 0.4 or 1) * sx
        draw_part(p, ART.fx.burst, e.x, e.y, {scale_x = burst, scale_y = burst})
        if t == 3 then draw_part(p, ART.fx.dot, e.x, e.y, {scale_x = 0.75 * sx, scale_y = 0.75 * sx, tint = HITFX.RED}) end
      elseif t <= 5 then                           -- the big ring and the green star
        draw_part(p, ART.fx.ring, e.x, e.y, {scale_x = 1.05 * sx, scale_y = 1.05 * sx})
        draw_part(p, ART.fx.star, e.x, e.y, {scale_x = sx, scale_y = sx, tint = HITFX.GREEN})
      elseif t <= 7 then
        draw_part(p, ART.fx.dot, e.x, e.y, {scale_x = sx, scale_y = sx, tint = HITFX.PURPLE})
      end
      for _, ph in ipairs(HITFX.DASH_PHASES) do
        if t >= ph[1] and t <= ph[2] then
          local r = (ph[3] + (t - ph[1]) * HITFX.DASH_STEP) * sx
          local fall = t >= 12 and (t - 11) * HITFX.FALL * sx or 0
          for i = 0, HITFX.DASHES - 1 do
            if t < 12 or i % 2 == 0 then
              local a = i * 2 * math.pi / HITFX.DASHES
              local ca, sa = math.cos(a), math.sin(a)
              local axis = i % 4 == 0 and ph[4] == "RED"   -- (the red ones on the axes: longer, thicker bars)
              draw_part(p, ART.fx.dash, e.x + ca * r, e.y + sa * r + fall,
                        {angle = draw_angle(ca, sa) - BURST_UP, scale_x = (axis and 1.6 or 1) * sx,
                         scale_y = (axis and 1.0 or ph[5]) * sx, tint = HITFX[ph[4]]})
            end
          end
        end
      end
    end
  end
  HITFX.lists[p] = keep
end

-- the game's state for a hanging body: fall, unless it is already falling or hurt / dying (set_state is deferred to the
-- next update, through the game's own next-state word)
local function keep_falling(p)
  local st = hod.get(p, "state")
  if st and st ~= STATE_FALL and not (st >= STATE_HURT_FIRST and st <= STATE_DEATH) then
    hod.set_state(p, STATE_FALL)
  end
end

-- v22: no room to hang where the rope holds him now: his position is less than ROOM_LIFT above the floor under him,
-- where the game grounds him each tick (the hum: states 15 <-> 17, user tests v16-v21). LIFT (24) was clear of it, 6 px
-- was not (user test v19); 20 lets a swing pass a little under the hang height before he drops (unverified in game).
-- Returns it, the floor top and his y.
local ROOM_LIFT = 20
local function no_room(p, g)
  local sy = p.scale_y or 1
  local x, y = body_at(p, g, g.len, g.theta)
  local top = floor_under(x, y - HANG_FEET * sy)
  return top ~= nil and y > top - ROOM_LIFT * sy, top, y
end

local function room_log(p, g, what, no_rope)       -- (capped: 60 lines per stage)
  local v = hod.vars(p)
  if v.room_log_stage ~= STAGE then v.room_log_stage, v.room_log = STAGE, 0 end
  if v.room_log >= 60 then return end
  v.room_log = v.room_log + 1
  if no_rope or not (g.len and g.theta) then       -- (manifest 49: a hook refused before the rope was set up)
    hod.log("info", string.format("tomba room: %s (feet y %.0f)", what, p.feet_y or 0))
    return
  end
  local _, top, y = no_room(p, g)
  hod.log("info", string.format("tomba room: no room to hang (y %.0f, floor %s, rope %.0f): %s", y, tostring(top),
                                g.len, what))
end

local let_go                                       -- (defined below hook(), which calls it)

-- start hanging: from the gem at (ax, ay) and his hand now. Every hook holds (v22; v21 refused one with no room to hang
-- under it, so a low corridor's ceiling could not be grappled at all: user test v21). Where he cannot hang clear of
-- the floor he lets go: here when he stands in that space (he stays standing), in swing() when the rope takes him
-- into one (he drops).
local function hook(p, g, ax, ay)
  local sx, sy = p.scale_x or 1, p.scale_y or 1
  local room, short_theta = LAND.hook_room(p, g, ax, ay)
  if not room then                               -- (manifest 49: too close to hang and no room to move him: no hook)
    room_log(p, g, "too close, no room under the hook: gem comes back", true)
    return false
  end
  local top = floor_under(ax, ay)
  local throw = ART.throw[g.stance][g.aim]
  local hx, hy = hand(p, throw)
  local dx, dy = hx - ax, hy - ay
  g.phase, g.ax, g.ay, g.ticks, g.climb_ticks, g.stopped = "hang", ax, ay, 0, nil, false
  g.flight, g.flight_jump, g.land_watch = nil, nil, nil   -- (manifest 47: hooked mid-flight, the rope has him now)
  g.burst = {ticks = 0, x = ax, y = ay}          -- (the sparkle burst on the hook point)
  hod.sound("TOMBA_WALL", ax, ay)                -- (v38: the wall sound; v33, user test v32: "when the grapple hooks the ceiling ... no sound")
  g.swing_dir, g.turn_ticks, g.turn_dir = nil, 0, nil   -- (swing(): the way he last swung, the turn pose's ticks)
  g.len = math.max(ROPE_MIN * sy, math.min(g.reach * sx, math.sqrt(dx * dx + dy * dy)))
  g.theta, g.omega = short_theta or math.atan(dx, dy), 0   -- (from straight down; + = right of the hook)
  g.body_hx, g.body_hy, g.body_pose, g.next_pose = hx, hy, throw, nil   -- (his body this tick: still where it stood)
  -- the rope never hangs his feet lower than LIFT above the floor under the hook: from the ground he is reeled up to
  -- there (user spec), from the air too when the rope is longer (v10 let him swing into the floor)
  local reel = top and math.max(ROPE_MIN * sy, math.min(g.reach * sx, top - (LIFT + HANG_FEET) * sy - ay))
  local grounded = hod.get(p, "grounded")
  g.reel_to, g.reel_swing = nil, not grounded
  if grounded then
    g.reel_to = reel
  else                                           -- from the air: his speed across the rope starts the swing
    if reel and g.len > reel then g.reel_to = reel end
    local vx, vy = hod.get(p, "velocity.x") or 0, hod.get(p, "velocity.y") or 0
    local across = vx * math.cos(g.theta) - vy * math.sin(g.theta)
    g.omega = math.max(-MAX_SPIN, math.min(MAX_SPIN, across / g.len))
  end
  g.x_off = (hod.get(p, "x") or p.feet_x) - p.feet_x     -- (the position word vs the feet x the draw uses)
  -- hooked standing, 184's hand is higher above its origin than the throw pose's: the rope at the throw hand's length
  -- would put his box in the floor for the first ticks of the reel (v12 mock: 3 ticks), so it starts short enough
  for _ = 1, 64 do
    if g.len <= ROPE_MIN * sy or rope_clear(p, g, g.len, g.theta) then break end
    g.len = math.max(ROPE_MIN * sy, g.len - 1)
  end
  -- hooked standing, he is lifted to the reel's height at once (user tests v15-v17: on the floor the game kept him
  -- grounded, states 15 <-> 17 each tick, the landing sound humming, the string jittering). The reel then only lets
  -- him down to that height, never below it (v16's 4 px lift was undone by the reel lengthening the rope again).
  -- v22 (user test v21: hooked from the ground with a lower ceiling over him, he rose into it and hummed): only as far
  -- as his box stays out of every block (v18-v21 set the reel's length at once, unchecked); the reel goes on from
  -- there in swing() and stops at the ceiling.
  if grounded and reel and g.len > reel then
    local len = g.len
    while len - 1 >= reel and rope_clear(p, g, len - 1, g.theta) do len = len - 1 end
    g.len = len
  end
  if grounded and no_room(p, g) then             -- (he stands where he cannot hang: he stays on his feet)
    room_log(p, g, "stays standing")
    let_go(p, g, false, "stand")
    return true
  end
  keep_falling(p)                                -- (not the stand state: it stands him on the floor, user test v13)
  return true
end

-- capped log (STATE_LOG_LINES per stage): what the game does with him while he hangs, a line when his state, grounded
-- flag or frame changes (user test v14: frames flashed in a ground hang; v15: the game kept him grounded, states 15
-- <-> 17)
local function state_log(p)
  local v = hod.vars(p)
  if v.state_log_stage ~= STAGE then v.state_log_stage, v.state_log, v.state_log_key = STAGE, 0, nil end
  if v.state_log >= STATE_LOG_LINES then return end
  local st, grounded = hod.get(p, "state"), hod.get(p, "grounded")
  local vy = hod.get(p, "velocity.y")
  local frame = p.body and p.body.frame
  local key = string.format("%s/%s/%s", tostring(st), tostring(grounded), tostring(frame))
  if key == v.state_log_key then return end
  v.state_log_key, v.state_log = key, v.state_log + 1
  -- y: his position word; floor: the floor top under his feet (v18: to see how high the lift holds him)
  local y = hod.get(p, "y")
  local top = p.feet_x and p.feet_y and floor_under(p.feet_x, p.feet_y - HANG_FEET * (p.scale_y or 1))
  hod.log("info", string.format("tomba state: hang state %s grounded %s vy %s frame %s y %s floor %s", tostring(st),
                                tostring(grounded), tostring(vy and math.floor(vy)), tostring(frame),
                                tostring(y and math.floor(y)), tostring(top and math.floor(top))))
end

-- capped log (FLIGHT_LOG_LINES per stage) of a flight after letting go: every tick, with why it ended. A line with a
-- why (start, landing, end) has its own cap, LAND.END_LOG_LINES, so late flights still show how they ended (manifest 44)
local function flight_log(p, why, f)
  local v = hod.vars(p)
  if v.flight_log_stage ~= STAGE then v.flight_log_stage, v.flight_log, v.flight_end_log = STAGE, 0, 0 end
  if why then
    if v.flight_end_log >= LAND.END_LOG_LINES then return end
    v.flight_end_log = v.flight_end_log + 1
  else
    if v.flight_log >= FLIGHT_LOG_LINES then return end
    v.flight_log = v.flight_log + 1
  end
  local frame = p.body and p.body.frame
  hod.log("info", string.format("tomba flight: %s t %.2f pos (%.0f, %.0f) v (%.0f, %.0f) state %s grounded %s frame %s",
                                why or "fly", f.t, f.x, f.y, f.vx, f.vy, tostring(hod.get(p, "state")),
                                tostring(hod.get(p, "grounded")), tostring(frame)))
end

-- let go of the rope. The script flies him from here (flight_step): the swing's hand speed, plus JUMP_SPEED up for a
-- jump, under AIR_GRAVITY, until he lands. v15 left the flight to the game: a jump out of a hang dropped him in the
-- fall frame, and a jump out of a swing lost all its speed (user test v15). landed: the reel put him on the floor (no
-- flight). The gem then flies back to his hand, no catch pose (user test v15: the catch pose on a drop is wrong).
function let_go(p, g, jump, landed)               -- (the local declared above hook())
  local vx = g.len * g.omega * math.cos(g.theta)          -- (the hand's speed along the swing)
  local vy = -g.len * g.omega * math.sin(g.theta)
  vx, vy = math.max(-FLIGHT_MAX_SPEED, math.min(FLIGHT_MAX_SPEED, vx)), math.max(-FLIGHT_MAX_SPEED, math.min(MAX_FALL, vy))
  local x, y = body_at(p, g, g.len, g.theta)              -- (where the last swing tick anchored him)
  g.flight, g.flight_jump = nil, nil
  if landed == "hurt" or landed == "stand" then   -- (hurt: a heavy hit, the game's own knock-back, untouched; stand:
    hod.anchor(p, nil)                              --  hooked standing where he cannot hang, v22: he stays as he is)
  elseif landed then
    hod.anchor(p, nil)
    hod.set(p, "velocity.x", 0)
    keep_falling(p)
  else
    if jump then
      vy = math.min(vy, 0) - JUMP_SPEED
      -- v35: the jump's own push across, the way he holds: the higher of his walk and the swing's speed that way
      -- (v36). v42 (user test v41: "when I jump straight up out of a hang, I still go horizontally, it should be
      -- dependent on which direction I'm pushing the stick"): with no way held there is no push, only the swing's own
      -- speed, so a still hang jumps straight up (v35-v41 pushed the way he swung, else the way he faced)
      local held = g.held or 0
      local way = (bit(held, RIGHT) and 1 or 0) - (bit(held, LEFT) and 1 or 0)
      if way ~= 0 then vx = way * math.max(WALK.speed(p), vx * way) end
      hod.set_state(p, STATE_JUMP)                 -- (the game's jump frames while he rises)
      play(p, "TOMBA_JUMP")
    else
      keep_falling(p)
    end
    g.flight = {x = x, y = y, vx = vx, vy = vy, t = 0, jump = jump, x_off = g.x_off or 0, top = false}
    flight_log(p, jump and string.format("jump (walk %.0f)", WALK.speed(p)) or "drop", g.flight)
  end
  g.phase, g.t, g.turn_x, g.turn_y, g.dropped, g.jumped = "back", 0, g.ax, g.ay, true, jump
  g.gx, g.gy, g.last_gx, g.last_gy = g.ax, g.ay, nil, nil
end

local function box_clear(x, y)                     -- his box (BOX_PROBES) at position (x, y) is out of every block
  for _, o in ipairs(BOX_PROBES) do
    if solid(cell_at(x + o[1], y + o[2])) then return false end
  end
  return true
end

-- a cell he can land on at (x, y): a stock floor code, or a HoD Tools collision shape (Level Editor shapes, the
-- half/quarter block mod: room codes 0x11-0x1F, BEHAVIOUR_API_SPEC.md collision_shapes) whose kind is solid or a
-- platform. Returns it and the cell code (and the shape kind, for the logs)
function LAND.cell(x, y)
  local c = cell_at(x, y)
  local kind = nil
  if c ~= 0 and hod.cell_mask then kind = hod.cell_mask(x, y) end
  if kind then return kind ~= "hazard", c, kind end
  return floor_at(c), c
end

-- his feet row standing on the floor in the cell whose top is top, at x: the game's own floor push-out from the cell's
-- bottom row (hod.floor_push: below 0 = the floor is that far up; HODMOD_REFERENCE_FOR_AI.md "The floor below a
-- point"), so a slope or a half block lands him on its real surface. A full block pushes -CELL from its bottom row,
-- which is top - 1: the row above the block, where his feet stand (his position is one lower: FEET_TO_POSITION).
-- Manifests 44-47 took this row for his position, so every landing on a full block held him 1 px up with no speed;
-- the game lifted him a cell and the float recovery showed the fall frames (PC log 2026-12-14_19-29-22: "landed ...
-- 2351", then y 2335, "floating at y 2336"; user test 47: "he will freeze into his falling pose for a frame or two
-- after landing"). No push there (nil or 0): the row above the cell top, as v15-v43 stood him.
function LAND.surface(x, top)
  local push = hod.floor_push and hod.floor_push(x, top + CELL - 1)
  if push and push < 0 and push >= -CELL then return top + CELL - 1 + push end
  return top - 1
end

-- the landing position (his position, not his feet: LAND.surface + FEET_TO_POSITION) he crosses falling from position
-- y to ny at x (under his middle or either side of his box; the highest of them), else nil. Every cell from y down to
-- ny is looked at (v15-v43 only ny's cell, so a surface lower in the cell above was missed). A full block gives its
-- cell top, the position the climb and v15-v43 stood him at.
-- Second result: that surface's cell top when it lies inside the cell (a slope or part block), else nil.
local function floor_crossed(x, y, ny)
  local best, best_top = nil, nil
  for _, ox in ipairs(FLIGHT_FEET) do
    local fx = x + ox
    for top = math.floor(y / CELL) * CELL, math.floor(ny / CELL) * CELL, CELL do
      if LAND.cell(fx, top) then
        if not solid(cell_at(fx, top - 1)) then
          local pos = LAND.surface(fx, top) + FEET_TO_POSITION
          if pos >= y and pos <= ny and (not best or pos < best) then
            best, best_top = pos, (pos > top) and top or nil
          end
        end
        break                                       -- (this foot's first floor going down)
      end
    end
  end
  return best, best_top
end

-- manifest 45 (PC log 2026-12-14_01-15-39, all 6 chapter 14 landings): held on a surface inside a slope cell (codes
-- 0x81/0xA1/0x31/0x03, surfaces 255-295, never a cell top), the game lifted him exactly one cell (16 px) on its next
-- update, into the empty cell above, and he floated there until LAND.watch_step's recovery (fall state + speed down)
-- let the game's own fall land him: it did every time ("he lands fine now", user). So a landing on such a surface is
-- handed to the game the same way at once: him at the empty row just above the slope cell (top - 1, checked not
-- solid by floor_crossed), the fall state, his own fall speed, no anchor hold. Why the game lifts him is not known.
function LAND.hand_to_game(p, f, top)
  f.y = top - 1
  hod.anchor(p, f.x + f.x_off, f.y, 1 / 60)
  keep_falling(p)
  hod.set(p, "velocity.x", 0)
  hod.set(p, "velocity.y", math.max(LAND.NUDGE_VY, f.vy))
end

-- manifest 44: the ticks after a landing (LAND.WATCH_TICKS): a capped log of what the game does with him, and if he neither
-- grounds nor falls for LAND.STUCK_TICKS once the anchor is gone (the chapter 14 float), the fall state and a little
-- speed down so the game's own fall lands him (a recovery for a cause not yet found: the log says which cell it was)
function LAND.watch_step(p, g)
  local w = g.land_watch
  w.ticks = w.ticks + 1
  local st, grounded = hod.get(p, "state"), hod.get(p, "grounded")
  local x, y, vy, vx = hod.get(p, "x"), hod.get(p, "y"), hod.get(p, "velocity.y"), hod.get(p, "velocity.x")
  local fx = p.feet_x or w.x
  local _, code, kind = LAND.cell(fx, (y or w.y) + 1)
  local v = hod.vars(p)
  if v.land_log_stage ~= STAGE then v.land_log_stage, v.land_log, v.land_log_key = STAGE, 0, nil end
  local key = string.format("%s/%s/%s/%s", tostring(st), tostring(grounded), tostring(y and math.floor(y)),
                            tostring(x and math.floor(x / 4)))   -- (x to 4 px: a slide shows, a 1 px wobble does not)
  if key ~= v.land_log_key and v.land_log < LAND.LOG_LINES then
    v.land_log_key, v.land_log = key, v.land_log + 1
    hod.log("info", string.format("tomba land: tick %d state %s grounded %s x %s (landed %.0f) y %s vx %s vy %s "
                                  .. "surface %.0f cell 0x%02X %s held 0x%X", w.ticks, tostring(st), tostring(grounded),
                                  tostring(x and math.floor(x)), w.x, tostring(y and math.floor(y)),
                                  tostring(vx and math.floor(vx)), tostring(vy and math.floor(vy)), w.y, code or 0,
                                  kind or "stock", g.held or 0))
  end
  if st and st >= STATE_HURT_FIRST and st <= STATE_DEATH then g.land_watch = nil return end
  if grounded then w.grounded = true end
  if w.grounded then                               -- (grounded: only watched, for the log, until WATCH_TICKS)
    if w.ticks >= LAND.WATCH_TICKS then g.land_watch = nil end
    return
  end
  if w.ticks > 2 and y and w.last_y and math.abs(y - w.last_y) < 0.5 then w.still = w.still + 1 else w.still = 0 end
  w.last_y = y
  if w.still >= LAND.STUCK_TICKS then
    hod.log("info", string.format("tomba land: floating at y %.0f (state %s): fall state and %d px/s down", y,
                                  tostring(st), LAND.NUDGE_VY))
    keep_falling(p)
    hod.set(p, "velocity.y", LAND.NUDGE_VY)
    g.land_watch = nil
    return
  end
  if w.ticks >= LAND.WATCH_TICKS then g.land_watch = nil end
end

-- the script's flight after letting go: each tick his position (hod.anchor, applied after the game's own update) and
-- speed (for the game's frames) from the script's own sum. Ends on landing (a floor crossed from above, or the game
-- grounding him while he falls: the anchor goes, the game stands him there), on a hit or death (the game's own
-- knock-back), or after FLIGHT_MAX_TIME. Walls stop his speed across, a ceiling his speed up.
local function flight_step(p, g, dt)
  if g.land_watch then LAND.watch_step(p, g) end
  local f = g.flight
  if not f then return end
  local st = hod.get(p, "state")
  local hurt = st and st >= STATE_HURT_FIRST and st <= STATE_DEATH
  f.t = f.t + dt
  if hurt or hod.get(p, "alive") == false or f.t > FLIGHT_MAX_TIME then
    flight_log(p, hurt and "hurt" or "timeout", f)
    hod.anchor(p, nil)
    g.flight = nil
    return
  end
  if f.vy >= 0 and hod.get(p, "grounded") and f.t > dt then   -- (the game found the floor first)
    flight_log(p, "grounded", f)
    hod.anchor(p, nil)
    hod.set(p, "velocity.x", 0)
    g.flight = nil
    return
  end
  -- v35: the stick steers him, and jump (held back from the game meanwhile: input) is the flight's double jump
  local held = g.held or 0
  local way = (bit(held, RIGHT) and 1 or 0) - (bit(held, LEFT) and 1 or 0)
  local steer = WALK.speed(p)
  if way ~= 0 and f.vx * way < steer then
    f.vx = way * math.min(steer, f.vx * way + AIR_STEER_ACCEL * dt)
  end
  if g.flight_jump and not f.air_jumped then
    f.air_jumped, f.top = true, false
    f.vy = -AIR_JUMP_SPEED
    if way ~= 0 and f.vx * way < steer then f.vx = way * steer end
    hod.set_state(p, STATE_AIR_JUMP)               -- (the game's double jump frames while he rises)
    play(p, "TOMBA_JUMP")
    flight_log(p, "air jump", f)
  end
  g.flight_jump = nil
  local nvy = math.min(MAX_FALL, f.vy + AIR_GRAVITY * dt)
  local nx = f.x + f.vx * dt
  if not box_clear(nx, f.y) then nx, f.vx = f.x, 0 end            -- (a wall)
  local ny = f.y + (f.vy + nvy) / 2 * dt
  if nvy < 0 and not box_clear(nx, ny) then ny, nvy = f.y, 0 end   -- (a ceiling)
  local landed, slope_top = nil, nil
  if nvy >= 0 then landed, slope_top = floor_crossed(nx, f.y, ny) end
  if slope_top then                                -- (manifest 45: a slope surface: the game's own fall lands him)
    f.x, f.vy = nx, nvy
    LAND.hand_to_game(p, f, slope_top)
    flight_log(p, "handed to the game's fall", f)
    g.flight = nil
    g.land_watch = {ticks = 0, still = 0, x = f.x + f.x_off, y = landed}
    return
  end
  if landed then ny = landed end
  f.x, f.y, f.vy = nx, ny, nvy
  if not f.top and f.vy >= 0 then                 -- (past the top of the jump: the game's fall frames)
    f.top = true
    keep_falling(p)
  end
  hod.anchor(p, f.x + f.x_off, f.y, 2 / 60)
  hod.set(p, "velocity.x", f.vx)
  hod.set(p, "velocity.y", f.vy)
  flight_log(p, landed and "landed" or nil, f)
  if landed then                                   -- (on the floor: the anchor holds him there this update, then the
    hod.set(p, "velocity.y", 0)                    -- game's own landing takes him)
    hod.set(p, "velocity.x", 0)
    g.flight = nil
    g.land_watch = {ticks = 0, still = 0, x = f.x + f.x_off, y = f.y}
  end
end

-- the swing itself: input, pendulum, walls (his box: rope_clear)
local function pendulum(p, g, dt, dir)
  if g.stopped then
    if dir ~= 0 and dir ~= g.stop_dir then g.stopped = false end
    g.stop_dir = dir
  end
  if g.stopped then
    g.omega = 0
    local theta = g.theta * (1 - math.min(1, 8 * dt))       -- (settles straight down)
    if rope_clear(p, g, g.len, theta) then g.theta = theta end
    return
  end
  if dir == 0 and swing_amp(g) < SWING_STILL then        -- left alone and nearly still: settle (the still pose)
    g.stopped, g.stop_dir, g.omega = true, 0, 0
    return
  end
  local accel = -(SWING_GRAVITY / g.len) * math.sin(g.theta) - SWING_DAMPING * g.omega
  local moving = sign(g.omega)
  if dir ~= 0 and (moving == 0 or moving == dir) and swing_amp(g) < MAX_SWING then
    accel = accel + dir * PUMP_ACCEL / g.len
  end
  g.omega = g.omega + accel * dt
  if dir ~= 0 and moving ~= 0 and moving ~= dir then    -- braking: the swing loses speed until it stops
    g.omega = g.omega * math.max(0, 1 - BRAKE_RATE * dt)
    if swing_amp(g) < STOP_AMPLITUDE then
      g.stopped, g.stop_dir, g.omega = true, dir, 0
    end
  end
  local theta = g.theta + g.omega * dt
  if math.abs(theta) > MAX_SWING then theta, g.omega = sign(theta) * MAX_SWING, 0 end
  if rope_clear(p, g, g.len, theta) then g.theta = theta else g.omega = -BOUNCE * g.omega end
end

-- one tick of the rope: reel, climb, swing; then hold his body where the rope puts it
local function swing(p, g, dt)
  local sx, sy = p.scale_x or 1, p.scale_y or 1
  local held = g.rope_held or g.held or 0         -- (manifest 50: no way while a weapon is out: input)
  local dir = (bit(held, RIGHT) and 1 or 0) - (bit(held, LEFT) and 1 or 0)
  g.ticks = g.ticks + 1
  keep_falling(p)                                -- (a game state change, hurt aside, puts him back in the fall state)
  -- the body the game draws this tick stands where last tick's anchor put it (hod.anchor's position is written after
  -- the native update, before after_update: HoD Tools features.h behaviour_anchor), so the string starts at that hand
  if g.next_pose then g.body_hx, g.body_hy, g.body_pose = g.next_hx, g.next_hy, g.next_pose end
  if g.reel_to then                              -- reeling to just above the floor
    local step = REEL_SPEED * sy * dt
    local len = g.len > g.reel_to and math.max(g.reel_to, g.len - step) or math.min(g.reel_to, g.len + step)
    -- (a shorter rope is taken while the present one leaves his box in a block too: hooked standing, 184's hand is
    -- higher above its origin than the throw pose's, so the rope at the throw hand's length starts him in the floor)
    if rope_clear(p, g, len, g.theta) or (len < g.len and not rope_clear(p, g, g.len, g.theta)) then
      g.len = len
    else
      g.reel_to = nil
    end
    if g.len == g.reel_to then g.reel_to = nil end
    if g.reel_swing then pendulum(p, g, dt, 0) end    -- (from the air the swing goes on meanwhile)
  else
    local climb = (bit(held, DOWN) and 1 or 0) - (bit(held, UP) and 1 or 0)
    if climb ~= 0 then
      local len = math.max(ROPE_MIN * sy, math.min(g.reach * sx, g.len + climb * CLIMB_SPEED * sy * dt))
      local x, y = body_at(p, g, len, g.theta)
      if climb > 0 and floor_at(cell_at(x, y)) then
        -- his feet reach a floor: he is put on its top for one tick, then let go standing (v10 let go part way into
        -- it at the rope's angle, and the game pushed him out: user test v10, janky, once shunted out of the stage)
        g.phase, g.omega = "land", 0
        hod.anchor(p, x + g.x_off, math.floor(y / CELL) * CELL, 2 / 60)
        hod.set(p, "velocity.x", 0)
        hod.set(p, "velocity.y", 0)
        return
      end
      if len ~= g.len and rope_clear(p, g, len, g.theta) then
        g.climb_ticks = (g.climb_ticks or 0) + 1
        g.len = len
      end
    else
      g.climb_ticks = nil
    end
    pendulum(p, g, dt, dir)
  end
  -- the way he swings, and the turn pose when it changes at a peak (hang_pose)
  g.turn_ticks = math.max(0, (g.turn_ticks or 0) - 1)
  local moving = sign(g.omega)
  if moving ~= 0 then
    if g.swing_dir and moving ~= g.swing_dir and not g.stopped and swing_amp(g) >= SWING_STILL then
      g.turn_ticks, g.turn_dir = TURN_POSE_TICKS + FACE_TICKS, g.swing_dir
    end
    g.swing_dir = moving
  end
  -- v22: the rope holds him where he cannot hang clear of the floor (a swing or a climb down into a low space, a reel
  -- stopped short by a ceiling): he drops (user test v21: there the game grounded him each tick, the hum)
  if not g.reel_to and no_room(p, g) then
    room_log(p, g, "drops")
    let_go(p, g, false)
    return
  end
  -- his body: the pose's hand on the rope's end (applies at the next update; velocity cleared so gravity does not
  -- build up behind the anchor)
  local x, y = body_at(p, g, g.len, g.theta)
  hod.anchor(p, x + g.x_off, y, 2 / 60)
  hod.set(p, "velocity.x", 0)
  hod.set(p, "velocity.y", HANG_VY)
  g.next_hx, g.next_hy = rope_hand(g)
  g.next_pose = hang_pose(p, g)
end

-- The hook face: the gem holds only on the underside of a block (a ceiling or a platform seen from below), never on
-- a wall's side or a floor's top (user test v19: a wall hit at an upward angle hooked, "check the normal"). The gem
-- went from (lx, ly) (outside) to (x, y) (inside). It came in through the bottom face when it moved up and the move
-- up alone, from (lx, ly) to (lx, y), already enters the block, while the move across alone, to (x, ly), does not.
-- (Tested on the points, not on cell edges: whether hod.cell's grid is world-aligned is unverified.)
local function from_below(lx, ly, x, y)
  if y >= ly then return false end
  return hookable(cell_at(lx, y)) and not hookable(cell_at(x, ly))
end

-- ---- magnet (Magnes) points: always hookable, whatever the face (user spec v19) --------------------------------
-- The magnetHook gimmick's points (NOTES/foosty-qol.md "Feature 4"), from a build-time table (magnet_scan below).
-- px from a point's centre the gem's path must pass to take it (its radius is 0). v33 24 (was 12; user test v32:
-- "double the diameter at which we hit magnes points with grapple, I want the grapple to magnet to the point")
local MAGNET_REACH = 24
local MAGNET_LOG_LINES = 60       -- capped log per stage: how many candidates the scan sees, and hooks on them

local function magnet_log(p, what, x, y)
  local v = hod.vars(p)
  if v.magnet_log_stage ~= STAGE then v.magnet_log_stage, v.magnet_log = STAGE, 0 end
  if v.magnet_log >= MAGNET_LOG_LINES then return end
  v.magnet_log = v.magnet_log + 1
  hod.log("info", string.format("tomba magnet: %s (%.0f, %.0f)", what, x or 0, y or 0))
end

-- the running stage's Magnes points into g.magnets ({{x, y}, ...}, world px). v21: from ART.magnes, read from the
-- stage files at build time (make_tomba_mod.py, magnes_points.py), keyed by the stage file's name. The game registers
-- a Magnes point's shape once, so hod.collision_boxes never listed one (user test v20 log: 0 candidates). Looked up
-- by hod.stage(): the exact name, else a table name the stage's name contains (whether hod.stage()'s names match
-- the stage file names is unverified: the log line says which name it got).
local function magnet_scan(p, g)
  local name = hod.stage()
  if g.magnets and g.magnets_stage == name then return end
  g.magnets_stage = name
  local flat = name and ART.magnes[name]
  if name and not flat then
    for key, pts in pairs(ART.magnes) do
      if string.find(name, key, 1, true) then flat = pts break end
    end
  end
  local found = {}
  for i = 1, #(flat or {}) - 1, 2 do found[#found + 1] = {flat[i], flat[i + 1]} end
  g.magnets = found
  magnet_log(p, string.format("stage %s: %d point(s), first at", tostring(name), #found),
             found[1] and found[1][1], found[1] and found[1][2])
end

-- the first magnet point within MAGNET_REACH of the segment (x0, y0) -> (x1, y1), or nil
local function magnet_near(g, x0, y0, x1, y1)
  local dx, dy = x1 - x0, y1 - y0
  local len2 = dx * dx + dy * dy
  for _, m in ipairs(g.magnets or {}) do
    local t = len2 > 0 and math.max(0, math.min(1, ((m[1] - x0) * dx + (m[2] - y0) * dy) / len2)) or 0
    local ex, ey = x0 + dx * t - m[1], y0 + dy * t - m[2]
    if ex * ex + ey * ey <= MAGNET_REACH * MAGNET_REACH then return m[1], m[2] end
  end
  return nil
end

-- the gem out: it flies along the aim, fixed in the world; a magnet point near its path, or the first hookable cell
-- it enters from below, catches it
local function fly(p, g, dt)
  local sx, sy = p.scale_x or 1, p.scale_y or 1
  local u = math.min(1, g.t / g.out_time)
  local f = 1 - (1 - u) * (1 - u)
  local reach = g.reach * sx
  local nx, ny = g.from_x + g.dir_x * reach * f, g.from_y + g.dir_y * reach * f
  local x0, y0 = g.gx, g.gy
  local dx, dy = nx - x0, ny - y0
  local steps = math.max(1, math.ceil(math.sqrt(dx * dx + dy * dy) / RAY_STEP))
  for i = 1, steps do
    local x, y = x0 + dx * i / steps, y0 + dy * i / steps
    local lx, ly = x0 + dx * (i - 1) / steps, y0 + dy * (i - 1) / steps     -- (the gem's tip rests on the surface)
    local mx, my = magnet_near(g, lx, ly, x, y)
    if mx and hook(p, g, mx, my) then              -- (manifest 49: hook() may refuse one with no room: it yanks back)
      magnet_log(p, "hooked", mx, my)
      return
    end
    if mx or hookable(cell_at(x, y)) then
      if not mx and g.dir_y < 0 then                 -- (manifest 51: each refusal says why, within room_log's cap)
        local high, below = LAND.hook_high_enough(p, g, ly), from_below(lx, ly, x, y)
        if high and below then
          if hook(p, g, lx, ly) then return end
        else
          room_log(p, g, string.format("no hook at (%.0f, %.0f): %s; thrown from (%.0f, %.0f)", lx, ly,
                   high and "not met from below" or "under his head", g.from_x, g.from_y), true)
        end
      end
      g.gx, g.gy = lx, ly
      g.phase, g.t, g.turn_x, g.turn_y = "yank", 0, lx, ly        -- (a wall or a floor: it comes back)
      HITFX.add(p, lx, ly, "TOMBA_WALL")                           -- (v32: the hit effect on a wall too)
      g.slash_ticks, g.slash_x, g.slash_y = -SLASH_DELAY, lx, ly
      return
    end
  end
  g.gx, g.gy = nx, ny
  if u >= 1 then
    g.phase, g.t, g.turn_x, g.turn_y = "yank", 0, nx, ny
    g.slash_ticks, g.slash_x, g.slash_y = -SLASH_DELAY, nx, ny
  end
end

-- the gem with its tip at (x, y) pointing along (ux, uy) (a unit vector); evolved (v39) the GrappleJack's red head
-- instead, whose origin is its centre (gj_head = the blackjack's 16x16 ball0 box, make_tomba_mod.py), so it is drawn
-- GJ_HEAD_HALF back from the tip
local GJ_HEAD_HALF = 8
local function draw_gem(p, g, x, y, ux, uy)
  local sx = p.scale_x or 1
  if g.evolved then
    draw_part(p, ART.grapplejack.head, x - ux * GJ_HEAD_HALF * sx, y - uy * GJ_HEAD_HALF * sx,
              {angle = draw_angle(ux, uy), scale_x = sx, scale_y = sx})
  else
    draw_part(p, ART.grapple.gem, x, y, {angle = draw_angle(ux, uy), scale_x = sx, scale_y = sx})
  end
end

local function draw_grapple(p, g, hx, hy)
  local sx = p.scale_x or 1
  local art = g.evolved and ART.grapplejack or ART.grapple   -- (v39: the GrappleJack's red string, trail, slash)
  local disc_art = g.evolved and ART.disc or art.disc  -- (the evolved blackjack's disc)
  if g.phase == "charge" or g.phase == "windup" then  -- circling the back hand, tip outwards, round the blue disc
    local bx, by = swing_ball(p, g, hx, hy)
    local ux, uy = bx - hx, by - hy
    local d = math.sqrt(ux * ux + uy * uy)
    ux, uy = ux / d, uy / d
    draw_part(p, disc_art, hx, hy, disc_look(p, g))
    draw_gem(p, g, bx + ux * GEM_LENGTH / 2 * sx, by + uy * GEM_LENGTH / 2 * sx, ux, uy)   -- (its middle on the swing)
    return
  end
  if g.phase == "catch" then                         -- (held up in the raised fist, tip up)
    draw_slash(p, g, art.slash, art.slash_m)
    draw_gem(p, g, hx, hy - GEM_LENGTH / 2 * sx, 0, -1)
    draw_burst(p, g)
    return
  end
  local gx, gy = g.gx, g.gy
  local hooked = g.phase == "hang" or g.phase == "land"
  if hooked then gx, gy = g.ax, g.ay end
  if not gx then return end
  -- manifest 51 (user test 50: "the string does float above his head while he charges, lets just extend it downward
  -- more into his sprite, just make sure he renders in front of it"): no weapon pose holds the rope, so it runs on
  -- down to his seat; draw_stretched queues it before his body, so he covers it. (hx, hy): the hang hand, HANG_FEET up
  if hooked and state(p).phase then hy = hy + (HANG_FEET - LAND.STRING_IN) * (p.scale_y or 1) end
  local ux, uy = gx - hx, gy - hy
  if g.phase == "out" then ux, uy = g.dir_x, g.dir_y end
  local d = math.sqrt(ux * ux + uy * uy)
  if d < 0.01 then return end
  ux, uy = ux / d, uy / d
  if hooked then gx, gy = gx + ux * PIERCE * sx, gy + uy * PIERCE * sx end   -- (its tip into the block)
  if (g.phase == "out" or g.phase == "yank" or g.phase == "back") and not g.dropped then
    draw_part(p, disc_art, hx, hy, disc_look(p, g))   -- (as the blackjack's: it hides the string's start;
  end                                                         --  not after a drop: user test v12)
  local back_x, back_y = gx - ux * GEM_LENGTH * sx, gy - uy * GEM_LENGTH * sx
  if (back_x - hx) * ux + (back_y - hy) * uy > 0 then      -- (the gem's back is past the hand: string to it)
    if g.phase == "yank" then
      draw_stretched(p, art.string_back, hx, hy, back_x, back_y, ART.string_length)
    else
      draw_stretched(p, art.string_out, hx, hy, back_x, back_y, ART.string_out_length)
    end
  end
  if g.phase == "yank" or g.phase == "back" then draw_slash(p, g, art.slash, art.slash_m) end
  if g.phase == "out" or g.phase == "back" then     -- (as the blackjack's, behind the gem's middle)
    draw_trail(p, art.trail, g, gx - ux * GEM_LENGTH / 2 * sx, gy - uy * GEM_LENGTH / 2 * sx, hx, hy)
  end
  draw_gem(p, g, gx, gy, ux, uy)
  draw_burst(p, g)
end

-- capped log: the string starts at the rope hand of last tick's anchor (g.body_hx, g.body_hy); his drawn hand is
-- his position less HANG_FEET. Logged when they differ by more than 1.5 px (to find what still misses: user test v12)
local function hand_check(p, g)
  local v = hod.vars(p)
  if v.hand_log_stage ~= STAGE then v.hand_log_stage, v.hand_log = STAGE, 0 end
  if v.hand_log >= HAND_LOG_LINES or not g.body_hx or not p.feet_x then return end
  local hx, hy = p.feet_x, p.feet_y - HANG_FEET * (p.scale_y or 1)
  local dx, dy = hx - g.body_hx, hy - g.body_hy
  if dx * dx + dy * dy > 1.5 * 1.5 then
    v.hand_log = v.hand_log + 1
    hod.log("info", string.format("tomba hand: drawn (%.1f, %.1f) string (%.1f, %.1f) frame %s len %.1f",
                                  hx, hy, g.body_hx, g.body_hy, tostring(p.body and p.body.frame), g.len or 0))
  end
end

-- one update of the grapple; returns the body pose it wants (nil: none)
-- On another machine (p not local) NET.grapple runs the hang and the hook itself and calls this for the rest, which
-- then only draws: no anchor, state or speed writes, and the gem's flight stops at a block without hooking (NET.fly).
local function grapple_update(p, g, dt)
  if not g.phase then return nil end
  local own = p.is_local == true
  g.t = (g.t or 0) + dt
  if g.phase == "charge" or g.phase == "windup" or g.phase == "out" then magnet_scan(p, g) end
  if g.phase == "charge" or g.phase == "windup" then
    g.ticks = g.ticks + 1
    if charge_step(p, g, g.button or GRAPPLE_BUTTON, dt) then  -- thrown: from the throw pose's hand along the aim, fixed in the world
      local v = AIM_VECTOR[g.aim]
      g.phase, g.t = "out", 0
      g.reach = g.evolved and EVOLVE.reach(g.full) or (g.full and GRAPPLE_REACH_CHARGED or GRAPPLE_REACH)
      g.out_time = g.full and GRAPPLE_OUT_TIME_CHARGED or GRAPPLE_OUT_TIME
      g.dir_x, g.dir_y = v[1] * (p.facing or 1), v[2]
      g.throw_facing = p.facing or 1               -- (the arcs and the yank keep it if he turns: v22)
      g.from_x, g.from_y = hand(p, ART.throw[g.stance][g.aim])
      LAND.throw_start(p, g)
      g.gx, g.gy = g.from_x, g.from_y
      g.move_x, g.move_y, g.last_gx, g.last_gy, g.slash_ticks, g.burst = nil, nil, nil, nil, nil, nil
      -- manifest 47 (user test of 46: hang, jump, air jump, grapple the ceiling: sometimes no hook and he floated
      -- slowly down or up in the fall pose): a throw in the air no longer ends the script's flight. Ending it left
      -- the game with the flight's last speed written and no fall of its own (the MOCK_FROZEN case: a written speed
      -- stops the game's gravity), so he drifted at that speed. The flight goes on until he lands or hook() ends it.
      g.jumped = false
      play(p, "TOMBA_THROW")
    end
  elseif g.phase == "hang" then
    -- v21 (user test v20: a heavy hit while hanging left him hurt but still anchored; on letting go the hit and its
    -- knock-back played again, then he froze and drifted up). On a hurt state's first tick the game's own knock-back
    -- speed tells the hit's weight: a heavy hit (knocked back, or a hurt state past the first, 26) lets go of the
    -- rope with no flight of ours, so the game's knock-back plays; a light one is powered through (back to the fall
    -- state, still swinging). The 60 px/s line is a first guess: the capped "tomba hurt" log shows the speeds.
    local st = hod.get(p, "state")
    local hurt_now = st and st >= STATE_HURT_FIRST and st < STATE_DEATH
    local heavy = false
    if hurt_now and not g.hurt_seen then
      g.hurt_seen = true
      local vx, vy = hod.get(p, "velocity.x") or 0, hod.get(p, "velocity.y") or 0
      heavy = (math.abs(vx) > 60 and not g.turned_now) or vy < -60 or st > STATE_HURT_FIRST
      local v = hod.vars(p)
      if v.hurt_log_stage ~= STAGE then v.hurt_log_stage, v.hurt_log = STAGE, 0 end
      if v.hurt_log < 60 then
        v.hurt_log = v.hurt_log + 1
        hod.log("info", string.format("tomba hurt: hanging, state %d v (%.0f, %.0f): %s", st, vx, vy,
                                      heavy and "let go" or "powered through"))
      end
      if not heavy then hod.set_state(p, STATE_FALL) end
    elseif not hurt_now then
      g.hurt_seen = nil
    end
    if hod.get(p, "alive") == false then let_go(p, g, false)
    elseif heavy then let_go(p, g, false, "hurt")
    elseif g.release then let_go(p, g, g.release == "jump")
    else swing(p, g, dt) state_log(p) end
  elseif g.phase == "land" then
    let_go(p, g, false, true)                    -- (the anchor put him on the floor last tick)
  elseif g.phase == "out" then
    if own then fly(p, g, dt) else NET.fly(p, g, dt) end
  end
  g.release = nil
  if own and g.phase ~= "hang" and g.phase ~= "land" and hod.get(p, "grounded") then hod.set(p, "velocity.x", 0) end
  local pose
  if g.phase == "charge" or g.phase == "windup" then
    pose = pose_of(g)
  elseif g.phase == "hang" or g.phase == "land" then
    pose = g.body_pose
    -- (manifest 54: last tick's pose was picked for the facing he had then; turned since, it would show mirrored)
    if not pose or g.pose_facing ~= p.facing then pose = hang_pose(p, g) end
    hand_check(p, g)
    draw_grapple(p, g, g.body_hx, g.body_hy)       -- (from the hand of the body drawn now: v10's gap, user test)
    return pose
  elseif g.phase == "yank" then                    -- (a miss: the blackjack's yank, without the slash arcs)
    local u = math.min(1, g.t / YANK_TIME)
    local ox, oy = yank_offset(p, g, u)
    g.gx, g.gy = g.turn_x + ox, g.turn_y + oy
    if u >= 1 then g.phase, g.t, g.turn_x, g.turn_y = "back", 0, g.gx, g.gy end
    pose = ART.throw[g.stance][g.aim]
  end
  if g.phase == "back" then
    -- to the raised fist of the catch pose. After letting go of the rope the pose follows him (crouched or not) and
    -- reaches toward the gem (up, or diagonal when it is well ahead of him); v13 drew no pose and ran the string to
    -- where the throw pose's hand would be, so it missed his hand standing or crouched (user test v13)
    if g.dropped then
      -- after letting go (a jump or a drop): the game's own jump / fall frames, the gem to his hand (the default hand
      -- point: his frames have no hand point of ours), no catch pose (user tests v14 jump, v15 drop)
      local u = math.min(1, g.t / GRAPPLE_BACK_TIME)
      local hx, hy = hand(p, nil)
      local e = u * u
      g.gx, g.gy = g.turn_x + (hx - g.turn_x) * e, g.turn_y + (hy - g.turn_y) * e
      if g.last_gx then g.move_x, g.move_y = g.gx - g.last_gx, g.gy - g.last_gy end
      g.last_gx, g.last_gy, g.u = g.gx, g.gy, u
      if u >= 1 then g.phase = nil return nil end
      draw_grapple(p, g, hx, hy)
      return nil
    end
    local u = math.min(1, g.t / BACK_TIME)
    local pose_now = ART.catch[g.stance][g.aim]
    local hx, hy = hand(p, pose_now)
    local e = u * u
    g.gx, g.gy = g.turn_x + (hx - g.turn_x) * e, g.turn_y + (hy - g.turn_y) * e
    if u >= 1 then g.phase, g.ticks = "catch", 0 end
    pose = pose_now
  elseif g.phase == "out" or g.phase == "wait" then   -- (wait: another machine's copy, NET.fly)
    pose = ART.throw[g.stance][g.aim]
  end
  if g.phase == "catch" then
    g.ticks = g.ticks + 1
    if g.ticks >= CATCH_TICKS then g.phase = nil return nil end
    pose = ART.catch[g.stance][g.aim]
  end
  -- the gem's last step and how far through its leg (out / back) it is, for the trail
  -- (no gem position yet during the wind-up, before the throw sets gx/gy)
  if g.last_gx and g.gx then g.move_x, g.move_y = g.gx - g.last_gx, g.gy - g.last_gy end
  g.last_gx, g.last_gy = g.gx, g.gy
  if g.phase == "out" then g.u = math.min(1, g.t / g.out_time)
  elseif g.phase == "back" then g.u = math.min(1, g.t / BACK_TIME) end
  draw_grapple(p, g, hand(p, pose or ART.throw.stand.forward))
  return pose
end

-- ---- each update: the grapple, then the blackjack's charge, wind-up, throw, fly, catch -------------------------
(function()   -- (a function of its own, not a do block: Lua's 200-locals cap counts a do block's locals in the main chunk)
  -- ---- boomerangs (the attack button, with the weapon picked on RB) ----------------------------------------------
  -- User spec v19 (2026-12-08): wood (2 points), stone (3), iron (4). They charge and throw like the blackjack, with no
  -- string, no glow disc and no hook; they fly a little farther than the blackjack, out to their full reach, then a small
  -- curve upward and back to him. Wood: one out at a time, no trail. Stone: two, a blue sparkly trail. Iron: three
  -- (thrown in quick succession), a flame trail, which it keeps while charging (the only one that does).
  -- Art: the Tomba! item icons on SYSTEM/A00000.GAM (make_tomba_mod.py RANG_BOXES; no in-flight sprite exists on the
  -- disc, NOTES tomba-mod.md), spun as they fly. The flame is the grapplejack's red swing trail (A006 TIM 2).
  local RANG = {
    wood = {points = 2, max_out = 1},
    stone = {points = 3, max_out = 3},   -- (v53, user: "make the stone boomerang work the same way" as iron)
    iron = {points = 4, max_out = 3},
    -- v53 (user test v52: "pressing one attack button throws 2 iron boomerangs at a time ... it should only create
    -- one at a time with the ability to have up to 3 out at once per equipped weapon"): v52's pair (the other slot's
    -- boomerang thrown alongside) is gone; max_out now counts per button (r.slot), so iron in X and in Y can have
    -- three out each, one per press.
  }
  -- v27 (user: "Have all the new weapons mimic the old simon whip ATK stats for now"): every boomerang hits for his
  -- attack x 1, as the blackjack; their rows keep Simon's whip ATK (make_tomba_mod.ITEM_STATS_KEPT). The old per-kind
  -- factor (wood 1x, stone 1.5x, iron 2x from "points") is off for now: points only name the kinds' order.
  -- v48 (user test v47: at max mastery the stone boomerang does strike+ice and the iron strike+fire, each the
  -- highest DPS of his weapons on an enemy weak to its element, and "very similar" to the rest on one weak to
  -- neither). Every throw hits an enemy once (RANG_REPEAT 2 s per key, three keys), so any boomerang hits one enemy
  -- at most 1.5 times a second: stone and iron reach that cap, the wood (one out) about 1.25 a second, the
  -- blackjack's tap about 1.6 (NOTES/weapon-dps.md "Tomba weapons"). POWER x 1.5 hits = the blackjack's 1.6: the
  -- same DPS on a neutral enemy, more on a weak one. The wood stays the weakest (x1).
  local RANG_POWER_FACTOR = 1.0
  -- v50 (user test v49: iron 203 DPS on the bag while every other throw was refused by the 1.5 hits/s cap): each
  -- throw now hits (mock 10b: up to 3 throws a second, 12 hits where v49 gave 7), so stone/iron per hit x 0.42
  -- (1.07 -> 0.45) aims at Simon's ~171 (NOTES/weapon-dps.md). Wood (one out, ~1.25 a second) was not capped: kept.
  -- v53 (user test v52: spamming iron reached ~260 on the bag, "it doesn't need to change"; each press then threw
  -- an iron plus a pair at x0.65 = x1.65 a press). With one boomerang a press, iron x1.65 (0.45 -> 0.74) keeps a
  -- press's damage, so the same spam stays ~260. Stone (now three out too) "slightly less": 0.70 (~245).
  local RANG_KIND_POWER = {wood = 1.0, stone = 0.70, iron = 0.74}
  local RANG_ELEMENTS = {wood = hod.elements.strike, stone = hod.elements.strike | hod.elements.ice,
                         iron = hod.elements.strike | hod.elements.fire}
  local RANG_REACH = 83          -- art px on a tap: "only slightly farther than the blackjack" (REACH 72 x 1.15)
  local RANG_REACH_CHARGED = 124 -- fully charged (REACH_CHARGED 108 x 1.15)
  local RANG_OUT_TIME = 0.2      -- s out (the blackjack 0.15 for 72 px; a boomerang floats a little more)
  local RANG_OUT_TIME_CHARGED = 0.26
  local RANG_CURVE_TIME = 0.16   -- s of the curve at the far end ...
  local RANG_CURVE_RISE = 18     -- ... art px it rises over it ...
  local RANG_CURVE_ON = 10       -- ... and art px it carries on along the throw at its middle before turning back
  local RANG_BACK_SPEED = 420    -- px/s it flies home (at most: it starts from rest at the curve's end) ...
  local RANG_BACK_ACCEL = 2400   -- ... px/s^2 up to that speed
  local RANG_CATCH = 10          -- art px from his chest that catches it
  local RANG_CHEST = 26          -- art px his chest (where it homes) sits above his feet
  local RANG_MAX_TIME = 3        -- s: one still out by then (he warped away?) is dropped
  local RANG_SPIN = 2 * math.pi * 4      -- rad/s it spins in flight
  local RANG_HIT_HALF = 8        -- half size of its hit box (the icons are 16 to 19 px)
  -- hod.strike keys (strikes with one key share an enemy's repeat window; the blackjack and the slide have 0, the
  -- pig bags 8-127: PIG.KEY_FIRST). v21's 101-132 raised under the old 0-3 limit (user test v21). Each throw takes
  -- the next of 1-7 not in the air. v50 (user test v49: "skipping every other throw ... Each boomerang should be a
  -- unique hitbox"): RANG_REPEAT was 2 s over three keys, so a throw reusing a key within 2 s of its last hit was
  -- refused by the game. Now the script alone keeps a throw to one hit per enemy (r.seen); the window only has to
  -- outlast the strike's own life (0.1 s), and seven keys leave every throw in the air a key of its own.
  local RANG_KEY_FIRST, RANG_KEY_LAST = 1, 7
  local RANG_REPEAT = 0.15       -- s: just over a strike's life (rang_strike: life 0.1): one hit per strike
  local RANG_RETRY = 0.12        -- s: a strike the game has not confirmed (HITFX.confirm) by now is made again (its
                                 -- life is 0.1; under RANG_REPEAT, so a late-confirmed hit's key still refuses a copy)
  local RANG_TRAIL_FULL = 6      -- px a tick (360 px/s) at which the trail is full length; slower, shorter (v22)
  local RANG_TRAIL_STRETCH = 1.2 -- the stone's blue trail's length times its art
  local SPARKLE_EVERY = 2        -- ticks between the stone's sparkles ...
  local SPARKLE_LIFE = 14        -- ... each twinkling this many ticks as it fades
  -- iron's fire (v26, user test v25 "the wrong effect"; their capture TombaIronBoomerang.mp4): round orange puffs left
  -- behind it, in flight and while it circles his hand, each swelling as it fades (about 1/3 s in the capture)
  local FLAME_EVERY = 3          -- ticks between puffs
  local FLAME_LIFE = 20          -- ticks a puff lasts
  local FLAME_SCALE_FROM, FLAME_SCALE_TO = 0.7, 1.5   -- its size (times the 18 px glow) when new and when gone
  local FLAME_OPACITY = 0.8      -- a new puff's opacity (the capture's puffs are see-through)
  local RANG_LOG_LINES = 80       -- capped log per stage: weapon picks, throws and catches

  local function rang_log(p, fmt, ...)
    local v = hod.vars(p)
    if v.rang_log_stage ~= STAGE then v.rang_log_stage, v.rang_log = STAGE, 0 end
    if v.rang_log >= RANG_LOG_LINES then return end
    v.rang_log = v.rang_log + 1
    hod.log("info", "tomba weapon: " .. string.format(fmt, ...))
  end

  -- X's weapon (what RB shows)
  function weapon_of(p)
    return EQUIP.weapon(p, 0)
  end

  -- boomerangs of this kind in the air from this button (v53: each equipped slot has its own max_out)
  local function rangs_out(s, kind, slot)
    local n = 0
    for _, r in ipairs(s.rangs or {}) do
      if r.phase and r.kind == kind and r.slot == slot then n = n + 1 end
    end
    return n
  end

  -- a weapon may start its charge: the blackjack while he holds nothing, a boomerang while fewer than its count are out
  function can_charge(s, weapon, button)
    if weapon == "blackjack" then return not s.phase end
    return (not s.phase or s.phase == "thrown") and rangs_out(s, weapon, button) < RANG[weapon].max_out
  end

  
  -- (iron is Tomba!'s 3D model, leaning towards the viewer: rotating one picture would turn its lean too, so it
  -- picks the spin frame for the angle instead; the cross repeats every quarter turn, ART.rang_iron_spin)
  local QUARTER_TURN = math.pi / 2
  local function draw_rang(p, kind, x, y, spin)
    local sx = p.scale_x or 1
    if kind == "iron" then
      local frames = ART.rang_iron_spin
      local k = math.floor((spin % QUARTER_TURN) / QUARTER_TURN * #frames) % #frames + 1
      draw_part(p, frames[k], x, y, {scale_x = sx, scale_y = sx})
      return
    end
    draw_part(p, ART.rang[kind], x, y, {angle = spin, scale_x = sx, scale_y = sx})
  end

  -- its trail (stone: the blue streak) behind it along its motion (mx, my)
  -- (length: its share of the full trail, v22: scaled with the speed in flight, as the blackjack's trail is)
  local function draw_rang_trail(p, kind, x, y, mx, my, length)
    local part = kind == "stone" and ART.grapple.trail     -- (iron leaves fire puffs instead: draw_puffs)
    if not part or (mx == 0 and my == 0) then return end
    local sx = p.scale_x or 1
    draw_part(p, part, x, y, {angle = draw_angle(mx, my), scale_x = sx * RANG_TRAIL_STRETCH * length, scale_y = sx,
                              opacity = TRAIL_OPACITY})
  end

  local function draw_sparkles(p, r)
    local sx = p.scale_x or 1
    for _, k in ipairs(r.sparks) do
      local u = k.ticks / SPARKLE_LIFE
      if (k.ticks + k.phase) % 4 < 3 then        -- (twinkling: on 3 ticks of 4)
        draw_part(p, k.big and ART.sparkle.star or ART.sparkle.star_small, k.x, k.y,
                  {scale_x = sx * (1 - 0.5 * u), scale_y = sx * (1 - 0.5 * u), opacity = 1 - u * u})
      end
    end
  end

  local function add_puff(s, x, y)
    s.puffs = s.puffs or {}
    s.puffs[#s.puffs + 1] = {x = x, y = y, ticks = 0}
  end

  local function draw_puffs(p, s)
    local sx = p.scale_x or 1
    for _, k in ipairs(s.puffs or {}) do
      local u = k.ticks / FLAME_LIFE
      local size = sx * (FLAME_SCALE_FROM + (FLAME_SCALE_TO - FLAME_SCALE_FROM) * u)
      draw_part(p, ART.rang.flame, k.x, k.y, {scale_x = size, scale_y = size, opacity = FLAME_OPACITY * (1 - u) * (1 - u)})
    end
  end

  -- thrown: a new boomerang from the throw pose's hand along the aim (s: the charge just finished)
  function throw_rang(p, s, pose)
    local v = AIM_VECTOR[s.aim]
    local hx, hy = hand(p, pose)
    local f = p.facing or 1
    RANG.add(p, s, s.weapon, hx, hy, v[1] * f, v[2], s.button)
  end

  -- one boomerang into the air (kind, from the hand along dx/dy; slot: the button that threw it, v53)
  function RANG.add(p, s, kind, hx, hy, dx, dy, slot)
    local in_air, span = {}, RANG_KEY_LAST - RANG_KEY_FIRST + 1
    for _, o in ipairs(s.rangs or {}) do if o.phase then in_air[o.key] = true end end
    local last = (s.rang_key or RANG_KEY_LAST) - RANG_KEY_FIRST
    local key = (last + 1) % span + RANG_KEY_FIRST          -- (all in the air: the next one round anyway)
    for i = 1, span do
      local k = (last + i) % span + RANG_KEY_FIRST
      if not in_air[k] then key = k break end
    end
    s.rang_key = key
    local r = {kind = kind, phase = "out", t = 0, ticks = 0, life = 0, x = hx, y = hy, from_x = hx, from_y = hy,
               dir_x = dx, dir_y = dy, mx = 0, my = 0, vel = 0, sparks = {}, slot = slot,
               reach = s.full and RANG_REACH_CHARGED or RANG_REACH,
               out_time = s.full and RANG_OUT_TIME_CHARGED or RANG_OUT_TIME, key = key, full = s.full}
    s.rangs = s.rangs or {}
    s.rangs[#s.rangs + 1] = r
    rang_log(p, "threw %s (%d out from button %s, %s)", r.kind, rangs_out(s, r.kind, slot), tostring(slot),
             s.full and "charged" or "tap")
  end

  -- one tick of a boomerang in the air; false once caught (or dropped)
  -- v49 (user test v48, DebugMenu bag: the iron boomerang 544 DPS, about 8 hits a second: the game's repeat window
  -- did not hold a strike re-made every tick to one hit), so the script counts its own hits, as PIG.pierce does: each
  -- throw strikes an enemy once (r.seen), aimed at it. v50: v49 also let one enemy take only one of his boomerang
  -- hits every 2/3 s across all boomerangs, which dropped every other throw (user test v49): gone, each throw is its
  -- own hit box. The thrower's machine only (HITFX.strike checks too).
  -- v55: an enemy counts as hit only once the game confirms it (HITFX.strike_once); until then a strike is made again
  -- every RANG_RETRY while the boomerang meets it, and guarding boxes (no damage) are passed over.
  local function rang_strike(p, s, r, x, y, half, power)
    if p.is_local ~= true then return end
    r.seen, r.tried = r.seen or {}, r.tried or {}
    local boxes = hod.enemy_boxes{x = x, y = y, hw = half, hh = half} or {}
    -- manifest 44 (user test 2026-12-14: weapons do not break candles): a strike aimed at an enemy (target = e) hits only
    -- that enemy, so the boomerangs never met a candle. Where the boomerang meets no enemy box this tick it also
    -- strikes the place, untargeted, for a candle to find (HITFX.candle_strike; manifest 45: 2 s window, 44's 3 s
    -- made hod.strike raise and no boomerang was thrown)
    -- manifest 71: also over a guard with no open box, for the game's guard reaction (an aimed strike makes none)
    local open = false
    for _, box in ipairs(boxes) do open = open or not box.guard end
    if not open then HITFX.candle_strike(p, r, x, y, half, half, power, RANG_ELEMENTS[r.kind]) end
    for _, box in ipairs(boxes) do
      local e = box.enemy
      if e and not box.guard and not r.seen[e] and (r.tried[e] or -1) <= r.life then
        r.tried[e] = r.life + RANG_RETRY
        HITFX.strike_once(p, {owner = p, x = x, y = y, hw = half, hh = half, power = power, life = 0.1, target = e,
                              key = r.key, ["repeat"] = RANG_REPEAT, elements = RANG_ELEMENTS[r.kind]}, r.seen)
      end
    end
  end

  local function rang_step(p, s, r, dt)
    local sx, sy = p.scale_x or 1, p.scale_y or 1
    r.t, r.life, r.ticks = r.t + dt, r.life + dt, r.ticks + 1
    local x, y = r.x, r.y
    if r.phase == "out" then
      local u = math.min(1, r.t / r.out_time)
      local f = 1 - (1 - u) * (1 - u)             -- (eases out: slows at the far end)
      x, y = r.from_x + r.dir_x * r.reach * sx * f, r.from_y + r.dir_y * r.reach * sx * f
      if u >= 1 then r.phase, r.t, r.turn_x, r.turn_y = "curve", 0, x, y end
      if HITFX.wall(p, x, y) then r.phase, r.t, r.vel = "back", 0, 0 end   -- (v32: a wall turns it home, with the effect)
    elseif r.phase == "curve" then                -- on a little along the throw while rising, then hanging back
      local u = math.min(1, r.t / RANG_CURVE_TIME)
      local on = RANG_CURVE_ON * sx * math.sin(math.pi * u)
      local rise = RANG_CURVE_RISE * sy * (1 - math.cos(math.pi * u)) / 2
      x, y = r.turn_x + r.dir_x * on, r.turn_y + r.dir_y * on - rise
      if u >= 1 or HITFX.wall(p, x, y) then r.phase, r.t, r.vel = "back", 0, 0 end
    else                                           -- home on his chest wherever he went
      local cx, cy = (p.feet_x or x), (p.feet_y or y) - RANG_CHEST * sy
      local dx, dy = cx - x, cy - y
      local d = math.sqrt(dx * dx + dy * dy)
      r.vel = math.min(RANG_BACK_SPEED * sx, r.vel + RANG_BACK_ACCEL * sx * dt)
      local step = r.vel * dt
      if d <= RANG_CATCH * sx + step then
        rang_log(p, "caught %s", r.kind)
        return false
      end
      x, y = x + dx / d * step, y + dy / d * step
    end
    r.mx, r.my, r.x, r.y = x - r.x, y - r.y, x, y
    if r.life > RANG_MAX_TIME then rang_log(p, "dropped %s (out %.1f s)", r.kind, r.life) return false end
    rang_strike(p, s, r, x, y, RANG_HIT_HALF * sx,
                math.max(1, math.floor(HITFX.atk(p) * HITFX.WEAPON_POWER * RANG_POWER_FACTOR
                                       * (RANG_KIND_POWER[r.kind] or 1) * (r.full and CHARGED_POWER or 1))))
    if r.kind == "iron" and r.ticks % FLAME_EVERY == 0 then add_puff(s, x, y) end
    if r.kind == "stone" and r.ticks % SPARKLE_EVERY == 0 then
      r.sparks[#r.sparks + 1] = {x = x, y = y, ticks = 0, phase = r.ticks % 4, big = r.ticks % 6 == 0}
    end
    return true
  end

  -- every boomerang in the air, and the stone's sparkles (which outlive a caught one: they fade where they were)
  function rangs_update(p, s, dt)
    for i = #(s.puffs or {}), 1, -1 do           -- (puffs outlive the boomerang that left them: they fade in place)
      local k = s.puffs[i]
      k.ticks = k.ticks + 1
      if k.ticks >= FLAME_LIFE then table.remove(s.puffs, i) end
    end
    if (s.phase == "charge" or s.phase == "windup") and s.weapon == "iron" and s.charge_x then
      s.charge_ticks = (s.charge_ticks or 0) + 1
      if s.charge_ticks % FLAME_EVERY == 0 then add_puff(s, s.charge_x, s.charge_y) end
    else
      s.charge_x, s.charge_ticks = nil, 0
    end
    local keep = {}
    for _, r in ipairs(s.rangs or {}) do
      if r.phase and not rang_step(p, s, r, dt) then r.phase = nil end
      for i = #r.sparks, 1, -1 do
        local k = r.sparks[i]
        k.ticks = k.ticks + 1
        if k.ticks >= SPARKLE_LIFE then table.remove(r.sparks, i) end
      end
      if r.phase or #r.sparks > 0 then keep[#keep + 1] = r end
    end
    s.rangs = keep
  end

  function draw_rangs(p, s)
    draw_puffs(p, s)
    for _, r in ipairs(s.rangs or {}) do
      if r.kind == "stone" then draw_sparkles(p, r) end
      if r.phase then
        local speed = math.sqrt(r.mx * r.mx + r.my * r.my) / (p.scale_x or 1)
        draw_rang_trail(p, r.kind, r.x, r.y, r.mx, r.my, math.max(0.2, math.min(1, speed / RANG_TRAIL_FULL)))
        draw_rang(p, r.kind, r.x, r.y, -RANG_SPIN * r.life * (r.dir_x < 0 and -1 or 1))
      end
    end
  end

  -- a boomerang circling his back hand while charging (no disc; iron leaves fire puffs)
  function draw_rang_charge(p, s, pose)
    local hx, hy = hand(p, pose)
    local bx, by = swing_ball(p, s, hx, hy)
    s.charge_x, s.charge_y = bx, by                    -- (iron's fire puffs start here: rangs_update)
    draw_rang(p, s.weapon, bx, by, -RANG_SPIN * s.t * (p.facing or 1))
  end
end)()

-- ---- online (v34) -------------------------------------------------------------------------------------------------
-- Every machine runs its own copy of each player. The game sends the others his position, state and frame, and his
-- pig bag (an item the game casts), but none of this script's work: the input event is his own machine's only, and
-- the strikes, the anchor and state writes act on the owner's copy only (HoD Tools). So v33 showed him standing idle
-- on the other machines (user test v33). His machine now sends each weapon's changes as hod.net messages (16 bits),
-- and the others replay the drawing from them (NET.tick with own false): charge, throw, the flight, the hook, the
-- swing (his synced position on the rope gives its angle and speed), letting go. hod.net allows 4 a second per player
-- per mod (HoD Tools bh_net.h kNetPerSecond), so only changes go, queued; a tap (the charge not sent yet when he
-- throws) goes as one message. Not sent: the slide (his position and the game's frames show it), hits on enemies'
-- effects (his machine's hit event only).
-- A message: bits 13-15 its kind, bits 0-12 its payload:
--   CHARGE 1, THROW 2, QUICK 6 (charge and throw at once): bits 0-2 the weapon (NET.WEAPONS), bit 3 crouched,
--     bits 4-5 the aim (NET.AIMS), bit 6 fully charged (THROW, QUICK), bit 7 the blackjack or the grapple is the GrappleJack (v38, grapple v39); bits 8-9
--     unused (v52's boomerang pair, removed in v53; a v52 sender's bits are ignored)
--   HOOK 3: where the gem hooked, from the throw's start: bits 0-6 along its direction, bits 7-12 across it (signed),
--     both in NET.UNIT px (the reach is at most 162 px charged; a magnet point is at most MAGNET_REACH 24 off the line)
--   LET_GO 4: bit 0 jumped
--   CANCEL 5: bits 0-2 the weapon (a charge that ended with no throw)
--   POSE 7 (manifest 57): bits 0-5 as CHARGE: he crouched, stood up or aimed another way while charging (older builds
--     ignore kind 7)
--   LAUGH 0 (manifest 59): payload 1: he laughs (older builds ignore kind 0)
--     bit 1 set (manifest 65): the sender, of any character, hit the orange rock nearest to him: bit 2 a slide (else a
--     dive kick), bits 3-4 the way + 1 (0 left, 1 straight down, 2 right). 59-64 laugh at it: same build on all machines
NET = {
  NAME = "tw",
  CHARGE = 1, THROW = 2, HOOK = 3, LET_GO = 4, CANCEL = 5, QUICK = 6, POSE = 7, LAUGH = 0,
  WEAPONS = {[0] = "blackjack", "wood", "stone", "iron", "grapple"},
  CODE = {blackjack = 0, wood = 1, stone = 2, iron = 3, grapple = 4},
  AIMS = {[0] = "forward", "diagonal", "up"},
  AIM_CODE = {forward = 0, diagonal = 1, up = 2},
  THROWN = {windup = true, out = true, thrown = true},   -- a weapon's phases once the button was let go
  QUEUE_MAX = 16,      -- messages waiting to go (a burst of boomerangs; 4 a second go out)
  QUEUE_TICKS = 150,   -- a message waiting longer (2.5 s at 60 ticks/s) is dropped: too late to show
  -- manifest 57: a charge's new pose goes out only once it held this long, and at most 2 a second, so that waving the
  -- stick leaves half of hod.net's 4 a second for the throw and the let-go (both values chosen, not measured)
  POSE_BITS = 0x38,    -- (NET.weapon_bits: crouched, aim)
  POSE_HOLD = 4,       -- ticks
  POSE_GAP = 30,       -- ticks between two POSE messages
  UNIT = 2,            -- px per HOOK unit (along 0-127 -> 254 px, across -32..31 -> -64..62 px)
  WAIT_TIME = 0.4,     -- s a copy's gem waits where it met a block for the owner's HOOK before it comes back
  CHARGE_LIMIT = 12,   -- s a copy's charge may last with no THROW (a lost message) before it is dropped
  SWING_FOLLOW = 0.3,        -- v47: share of the gap to each new measured angle the copy's pendulum takes at once
  SWING_SPEED_FOLLOW = 0.15, -- v47: share of that gap, over the time since the last new position, added to its speed
  SWING_SNAP = 0.8,          -- v47: rad: a copy further out of step than this is set to the measured angle
  LEN_FOLLOW = 0.5,          -- v47: share of the gap to each new measured rope length taken at once (shorter)
  -- v48 (user test v47, the other screen: "Even if I just don't move while hanging, it still shakes in place ...
  -- super choppy when I jump out of a hang or a swing as well but not when jumping like normal"). The copy runs its
  -- synced state's own update (SIMON_TEMPLATE_RE R8): his machine keeps him in the fall state on the rope and flies
  -- him by script after a let-go, so the copy falls by the game's gravity between network positions and snaps back
  -- at each one. A copy can't be anchored, so while he hangs, and for a while after a rope let-go, the copy hides the
  -- game's body and draws his frame itself at a smoothed place (NET.draw_body): on the rope the copy's pendulum,
  -- in the air a filter over the network positions (NET.fly_track).
  LEN_GROW_FOLLOW = 0.08,    -- v48: share taken of a longer measured length (the copy's fall lengthens it between
                             -- network positions; his climbing down is slow, so a slow follow keeps up)
  FLY_POS = 0.35,            -- v48: share of the gap to the measured place the drawn place takes each tick ...
  FLY_VEL = 0.07,            -- ... and share of it (over a tick) added to the drawn speed
  FLY_SNAP = 64,             -- v48: px: further out than this, the drawn place jumps to the measured one
  FLY_TIME = 1.5,            -- v48: s the copy draws him itself after a let-go, at most
  FLY_GROUND_TICKS = 2,      -- v48: ticks grounded that end it (he landed: the game's body again)
  FACING_HOLD = 6,     -- v50: ticks a copy's synced facing must hold a new way before its hang pose turns (the
                       -- synced facing may flicker; user test v49: frames still swap on the other screen)
  -- v51 diagnostic (user test v50: "still looks crazy as he swings for the other players"): the copy's own
  -- drawn body is tinted this colour (0xRRGGBB), so the other screen shows which Tomba is ours (tinted) and
  -- whether the game's body still shows too (untinted). nil turns it off. Remove once the swing is right.
  DEBUG_TINT_COPY = nil,     -- v52: off (v51 showed the blue copy is the drawn one; v52 fixed its poses)
  -- v52 (user test v51, video TombaCrazyBlueSwing.mp4: only the blue copy shows, its poses jump between the leg
  -- swing, curled and climb/turn poses near every peak). The copy's synced position falls by the game's gravity
  -- between network positions (log: vy 27..76 on the rope) and its measured rope length jumps ~4 px a tick, so
  -- the per-tick length speed read 100+ px/s (climb poses whenever the swing was slow, i.e. at every peak), and the
  -- pendulum's speed sign wobbled at the peaks and bottom (each wobble a turn pose 177/178 and a mirrored pose).
  CLIMB_SPEED = 25,    -- px/s the SMOOTHED rope length must change, with a slow swing, for the climb poses (his
                       -- climb is 60 art px/s: CLIMB_SPEED in the grapple constants)
  CLIMB_LEN_SMOOTH = 0.15, -- v52: share of each new measured length the smoothed length takes
  CLIMB_RATE_SMOOTH = 0.1, -- v52: share of each new length speed (of the smoothed length) the climb speed takes
  CLIMB_HOLD = 6,      -- v52: ticks the climb test must pass in a row before the climb poses show
  DIR_MIN_OMEGA = 0.3, -- v52: rad/s: the copy's pendulum must move faster than this for its way to count
  DIR_HOLD = 4,        -- v52: ticks a new swing way must hold before the copy turns (turn pose, mirror)
  AMP_SMOOTH = 0.08,   -- v52: share of each tick's swing size (from the pendulum's energy) the shown size takes
  LOG_LINES = 160,      -- capped log per stage: messages sent and received (each machine's hodproxy.log)
}

-- v50: the copy's facing for its hang pose and draw: the synced facing, taken only once it has held a new way for
-- NET.FACING_HOLD ticks (hang_pose mirrors the pose and turns its angle by the facing, so a flickering synced
-- facing would swap mirrored poses). Flips of the synced facing are counted for the copy swing log.
function NET.latch_facing(p, g)
  local f = p.facing or 1
  local v = hod.vars(p)
  if v.net_facing_seen and f ~= v.net_facing_seen then v.net_facing_flips = (v.net_facing_flips or 0) + 1 end
  v.net_facing_seen = f
  if not g.copy_facing or f == g.copy_facing then
    g.copy_facing, g.copy_facing_ticks = g.copy_facing or f, 0
    return
  end
  g.copy_facing_ticks = (g.copy_facing_ticks or 0) + 1
  if g.copy_facing_ticks >= NET.FACING_HOLD then g.copy_facing, g.copy_facing_ticks = f, 0 end
end

function NET.log(p, fmt, ...)
  local v = hod.vars(p)
  if v.net_log_stage ~= STAGE then v.net_log_stage, v.net_log = STAGE, 0 end
  if v.net_log >= NET.LOG_LINES then return end
  v.net_log = v.net_log + 1
  hod.log("info", "tomba net: " .. string.format(fmt, ...))
end

-- ---- his own machine: what changed this tick, queued, then sent at hod.net's pace

-- each tick, before the weapon is drawn: crouched <-> the raised rope poses as he takes or leaves the rope. A throw that
-- outlasts his let-go must not stay raised, and another machine's copy only hears "crouched" (NET.weapon_bits).
-- Manifest 57 (user test 56: "On the other players screen, if I jump/drop out of a hang while charging a weapon, I stay
-- in the crouched charging pose for them"): his own charge_step picks the stance again each tick (stance_of: standing in
-- the air), a copy's does not, so a copy still charging stands up here at once; a POSE follows if he lands crouched.
function NET.rope_stance(w, hanging, own)
  if hanging and w.stance == "crouch" then w.stance = "rope"
  elseif not hanging and w.stance == "rope" then
    w.stance = not own and w.phase == "charge" and "stand" or "crouch"
  end
end

-- manifest 54: his own machine, each tick before anything reads his facing: the turn asked for on the rope (input:
-- g.turn_to). Whether the game turns him by itself in the fall state is not known, so hod.facing writes the facing word
-- (ctrl+592, the one p.facing reads) when it did not. The capped log tells which of the two it was.
function NET.rope_turn(p, g)
  local to = g.turn_to
  g.turn_to, g.turned_now = nil, to ~= nil       -- (turned_now: the press gave him a speed: the hurt test skips it)
  if not to or g.phase ~= "hang" then return end
  local by = "the game"
  if p.facing ~= to then by = hod.facing(p, to) and "hod.facing" or "nothing (hod.facing refused)" end
  g.turn_logs = (g.turn_logs or 0) + 1
  if g.turn_logs > 20 then return end            -- (the net log has 80 lines a stage: leave it the rest)
  NET.log(p, "rope turn to %d by %s, facing now %s", to, by, tostring(p.facing))
end

function NET.weapon_bits(w, code)
  return code | (w.stance ~= "stand" and 8 or 0) | ((NET.AIM_CODE[w.aim] or 0) << 4) | (w.full and 64 or 0)
         | (w.evolved and 128 or 0)
end

function NET.push(n, kind, payload)
  local q = n.queue
  local last = q[#q]
  if (kind == NET.THROW or kind == NET.CANCEL) and last and last.kind == NET.POSE
     and last.payload & 7 == payload & 7 then
    table.remove(q)                                -- (the throw carries the pose itself; a cancel needs none)
    last = q[#q]
  end
  if kind == NET.THROW and last and last.kind == NET.CHARGE and last.payload & 7 == payload & 7 then
    last.kind, last.payload = NET.QUICK, payload   -- (its charge has not gone yet: one message for both)
    return
  end
  if #q >= NET.QUEUE_MAX then table.remove(q, 1) end
  q[#q + 1] = {kind = kind, payload = payload & 0x1FFF, tick = n.tick}
end

-- manifest 57: a charge's stance or aim that changed since the last message about it (key as NET.track's)
function NET.track_pose(n, key, w, code)
  local bits = NET.weapon_bits(w, code)
  local pose = bits & NET.POSE_BITS
  local seen = n.poses[key]
  if pose == seen.sent then seen.new = nil return end
  if pose ~= seen.new then seen.new, seen.since = pose, n.tick end
  if n.tick - seen.since < NET.POSE_HOLD then return end
  local last = n.queue[#n.queue]
  if last and (last.kind == NET.CHARGE or last.kind == NET.POSE) and last.payload & 7 == code then
    last.payload = bits                            -- (still waiting to go: it takes the new pose along)
  elseif n.tick - (n.pose_tick or -NET.POSE_GAP) >= NET.POSE_GAP then
    n.pose_tick = n.tick
    NET.push(n, NET.POSE, bits)
  else
    return                                         -- (too soon after the last one: tried again next tick)
  end
  seen.sent, seen.new = pose, nil
end

-- a weapon's phase change (key: the field of n keeping its phase last tick), or a new pose within its charge
function NET.track(n, key, w, code)
  local was, now = n[key], w.phase
  if was == now then
    if now == "charge" then NET.track_pose(n, key, w, code) end
    return
  end
  n[key] = now
  if now == "charge" then n.poses[key] = {sent = NET.weapon_bits(w, code) & NET.POSE_BITS} end
  if now == "charge" then
    NET.push(n, NET.CHARGE, NET.weapon_bits(w, code))
  elseif now and NET.THROWN[now] and (was == nil or was == "charge") then
    if was == nil then NET.push(n, NET.CHARGE, NET.weapon_bits(w, code)) end
    NET.push(n, NET.THROW, NET.weapon_bits(w, code))
  elseif now == nil and (was == "charge" or was == "windup") then
    NET.push(n, NET.CANCEL, code)
  end
end

function NET.hook_bits(g)
  local dx, dy = g.ax - g.from_x, g.ay - g.from_y
  local along = math.floor((dx * g.dir_x + dy * g.dir_y) / NET.UNIT + 0.5)
  local across = math.floor((dy * g.dir_x - dx * g.dir_y) / NET.UNIT + 0.5)
  along = math.max(0, math.min(127, along))
  across = math.max(-32, math.min(31, across))
  return along | ((across & 63) << 7)
end

function NET.track_grapple(n, g)
  local was = n.g
  NET.track(n, "g", g, NET.CODE.grapple)
  local now = g.phase
  if was == now then return end
  local hung_was, hung_now = was == "hang" or was == "land", now == "hang" or now == "land"
  local stood = was == "out" and now == "back" and g.dropped   -- (hooked where he cannot hang: let go at once)
  if (hung_now and not hung_was or stood) and g.ax and g.from_x then NET.push(n, NET.HOOK, NET.hook_bits(g)) end
  if hung_was and not hung_now or stood then NET.push(n, NET.LET_GO, g.jumped and 1 or 0) end
end

-- a message went out (PIG.sync_send leaves room for the weapons' own)
function NET.sent(n)
  n.sent = n.sent or {}
  n.sent[#n.sent + 1] = n.tick
  if #n.sent > 8 then table.remove(n.sent, 1) end
end

-- after his own update: queue what changed, send the oldest waiting message (hod.net.send refuses past 4 a second)
function NET.watch(p, s)
  if not (hod.net and hod.net.send) then return end
  local n = s.net
  if not n then n = {queue = {}, tick = 0, poses = {}} s.net = n end
  n.tick = n.tick + 1
  NET.track(n, "w", s, NET.CODE[s.weapon] or 0)
  NET.track_grapple(n, s.grapple)
  if s.rest and s.rest.send then
    s.rest.send = nil
    NET.push(n, NET.LAUGH, 1)
  end
  local q = n.queue
  while q[1] and n.tick - q[1].tick > NET.QUEUE_TICKS do table.remove(q, 1) end
  local m = q[1]
  if not m then return end
  local ok, sent = pcall(hod.net.send, p, NET.NAME, (m.kind << 13) | m.payload)
  if ok and sent then
    table.remove(q, 1)
    NET.sent(n)
    NET.log(p, "sent kind %d payload %d (%d waiting)", m.kind, m.payload, #q)
  elseif not ok and not n.error_logged then
    n.error_logged = true
    hod.log("error", "tomba net send: " .. tostring(sent))
  end
end

-- ---- the other machines: a message from his machine, then each update of their copy of him

function NET.start(w, name)
  w.phase, w.t, w.ticks, w.angle, w.full, w.full_t, w.whooshes = "charge", 0, 0, ABOVE, false, nil, nil
  if name == "grapple" then
    w.button, w.dropped, w.net_hook, w.net_let_go, w.climb_ticks = GRAPPLE_BUTTON, false, nil, nil, nil
  else
    w.weapon, w.button = name, ATTACK
  end
  w.held = w.button                                   -- (charge_step: the button is down until THROW)
end

function NET.rock_bits(slide, way)
  return 2 | (slide and 4 or 0) | (way + 1) << 3
end

function NET.receive(sender, value)
  if not sender or sender.is_local == true then return end   -- (his own message comes back to his machine too)
  if math.type(value) ~= "integer" or value < 0 or value > 0xFFFF then return end
  local kind, bits = value >> 13, value & 0x1FFF
  if kind == NET.LAUGH and bits & 2 ~= 0 then
    local way = ((bits >> 3) & 3) - 1
    if way <= 1 then PIG.told(sender, bits & 4 ~= 0, way) end
    return
  end
  local s = state(sender)
  NET.log(sender, "got kind %d payload %d", kind, bits)
  if kind == NET.HOOK then
    local across = (bits >> 7) & 63
    if across >= 32 then across = across - 64 end
    s.grapple.net_hook = {(bits & 127) * NET.UNIT, across * NET.UNIT}
    return
  elseif kind == NET.LET_GO then
    s.grapple.net_let_go = {jump = bits & 1 ~= 0}
    return
  elseif kind == NET.LAUGH then
    s.rest = s.rest or {t = 0, up = 0}
    s.rest.start = true
    return
  end
  local name = NET.WEAPONS[bits & 7]
  if not name then return end
  local w = name == "grapple" and s.grapple or s
  if kind == NET.CANCEL then
    if name == "grapple" or w.weapon == name then w.phase = nil end
    return
  elseif kind == NET.POSE then                       -- (only a charge still running here takes it)
    if w.phase == "charge" and (name == "grapple" or w.weapon == name) then
      w.stance = bits & 8 ~= 0 and "crouch" or "stand"
      w.aim = NET.AIMS[(bits >> 4) & 3] or "forward"
    end
    return
  elseif kind ~= NET.CHARGE and kind ~= NET.THROW and kind ~= NET.QUICK then
    return
  end
  if kind ~= NET.THROW or w.phase ~= "charge" or (name ~= "grapple" and w.weapon ~= name) then NET.start(w, name) end
  w.stance = bits & 8 ~= 0 and "crouch" or "stand"
  if name == "blackjack" or name == "grapple" then w.evolved = bits & 128 ~= 0 end
  w.aim = NET.AIMS[(bits >> 4) & 3] or "forward"
  if kind ~= NET.CHARGE then                         -- the button let go: charge_step winds up and throws
    w.held = 0
    w.full = bits & 64 ~= 0
    w.t = w.full and math.max(w.t, CHARGE_FULL) or math.min(w.t, CHARGE_FULL - 0.1)   -- (charge_step reads full off t)
  end
end

if hod.net and hod.net.on then
  hod.net.on(NET.NAME, function(sender, value)
    local ok, err = pcall(NET.receive, sender, value)
    if not ok and not NET.receive_error_logged then
      NET.receive_error_logged = true
      hod.log("error", "tomba net receive: " .. tostring(err))
    end
  end)
end

-- a lost THROW leaves a copy charging: dropped after CHARGE_LIMIT
function NET.guard(p, s)
  if (s.phase == "charge" or s.phase == "windup") and (s.t or 0) > NET.CHARGE_LIMIT then s.phase = nil end
  local g = s.grapple
  if (g.phase == "charge" or g.phase == "windup") and (g.t or 0) > NET.CHARGE_LIMIT then g.phase = nil end
end

-- the copy's gem flies as his own (fly) but never hooks: it stops at a block or a magnet point and waits there for
-- his machine's HOOK (NET.grapple), or comes back after WAIT_TIME
function NET.fly(p, g, dt)
  local u = math.min(1, g.t / g.out_time)
  local f = 1 - (1 - u) * (1 - u)
  local reach = g.reach * (p.scale_x or 1)
  local nx, ny = g.from_x + g.dir_x * reach * f, g.from_y + g.dir_y * reach * f
  local x0, y0 = g.gx, g.gy
  local dx, dy = nx - x0, ny - y0
  local steps = math.max(1, math.ceil(math.sqrt(dx * dx + dy * dy) / RAY_STEP))
  for i = 1, steps do
    local x, y = x0 + dx * i / steps, y0 + dy * i / steps
    local lx, ly = x0 + dx * (i - 1) / steps, y0 + dy * (i - 1) / steps
    local mx, my = magnet_near(g, lx, ly, x, y)
    if mx and LAND.hook_room(p, g, mx, my) then   -- (manifest 49: as fly(), no hook where he has no room)
      g.gx, g.gy, g.phase, g.t = mx, my, "wait", 0
      return
    end
    if hookable(cell_at(x, y)) then
      -- v53 (user test v52: "if I throw the grapple at a wall ... it lingers at the wall for a while before coming
      -- back. This only happens on the spare test instance"): v34-v52 waited WAIT_TIME at every block, but his
      -- machine (fly) only hooks a block above his hand met from below; a wall or a floor yanks at once there and
      -- sends no message. The copy now runs the same test: only a place his machine could hook waits for HOOK.
      if LAND.hook_high_enough(p, g, ly) and from_below(lx, ly, x, y) and LAND.hook_room(p, g, lx, ly) then
        g.gx, g.gy, g.phase, g.t = lx, ly, "wait", 0
      else
        g.gx, g.gy = lx, ly
        g.phase, g.t, g.turn_x, g.turn_y = "yank", 0, lx, ly
        HITFX.add(p, lx, ly, "TOMBA_WALL")
        g.slash_ticks, g.slash_x, g.slash_y = -SLASH_DELAY, lx, ly
      end
      return
    end
  end
  g.gx, g.gy = nx, ny
  if u >= 1 then
    g.phase, g.t, g.turn_x, g.turn_y = "yank", 0, nx, ny
    g.slash_ticks, g.slash_x, g.slash_y = -SLASH_DELAY, nx, ny
  end
end

function NET.hook(p, g)
  local h = g.net_hook
  g.net_hook = nil
  local ax = g.from_x + g.dir_x * h[1] - g.dir_y * h[2]
  local ay = g.from_y + g.dir_y * h[1] + g.dir_x * h[2]
  g.phase, g.ax, g.ay, g.gx, g.gy, g.t, g.ticks = "hang", ax, ay, ax, ay, 0, 0
  g.climb_ticks, g.stopped, g.swing_dir, g.turn_ticks, g.turn_dir = nil, false, nil, 0, nil
  g.len, g.theta, g.omega, g.net_x, g.net_y, g.net_dt = nil, nil, 0, nil, nil, 0
  g.net_amp, g.net_len_slow, g.net_len_rate, g.net_climb_hold, g.net_dir_ticks, g.net_turns = nil, nil, 0, 0, 0, 0
  g.burst = {ticks = 0, x = ax, y = ay}
  hod.sound("TOMBA_WALL", ax, ay)
end

function NET.let_go(p, g)
  local jump = g.net_let_go and g.net_let_go.jump or false
  g.net_let_go, g.climb_ticks = nil, nil
  if jump then play(p, "TOMBA_JUMP") end
  if g.len and g.theta and p.feet_x then       -- (v48: the drawn flight starts where the drawn hang left him)
    local hx, hy = rope_hand(g)
    local vx, vy = g.len * math.cos(g.theta) * (g.omega or 0), -g.len * math.sin(g.theta) * (g.omega or 0)
    if jump then vy = math.min(vy, 0) - JUMP_SPEED end
    g.net_fly = {x = hx, y = hy + HANG_FEET * (p.scale_y or 1), vx = vx, vy = vy, t = 0, ground = 0}
  end
  g.phase, g.t, g.turn_x, g.turn_y, g.dropped, g.jumped = "back", 0, g.ax, g.ay, true, jump
  g.gx, g.gy, g.last_gx, g.last_gy = g.ax, g.ay, nil, nil
end

-- v48: the copy's drawn place in the air after a let-go: predicted by its speed and AIR_GRAVITY (his machine's
-- flight), pulled toward each measured place (NET.FLY_POS, NET.FLY_VEL); false when it is over
function NET.fly_track(p, g, dt)
  local f = g.net_fly
  if not f or dt <= 0 or not p.feet_x then return false end
  f.t = f.t + dt
  if g.phase == "hang" or f.t > NET.FLY_TIME then g.net_fly = nil return false end
  if hod.get(p, "grounded") then f.ground = f.ground + 1 else f.ground = 0 end
  if f.ground >= NET.FLY_GROUND_TICKS then g.net_fly = nil return false end
  f.vy = math.min(f.vy + AIR_GRAVITY * dt, MAX_FALL)
  local px, py = f.x + f.vx * dt, f.y + f.vy * dt
  local rx, ry = p.feet_x - px, p.feet_y - py
  if rx * rx + ry * ry > NET.FLY_SNAP * NET.FLY_SNAP then
    f.x, f.y = p.feet_x, p.feet_y
  else
    f.x, f.y = px + rx * NET.FLY_POS, py + ry * NET.FLY_POS
    f.vx, f.vy = f.vx + rx * NET.FLY_VEL / dt, f.vy + ry * NET.FLY_VEL / dt
  end
  return true
end

-- v48: draw the copy's body ourselves at s.grapple.net_draw ({frame, x, y}: feet place) with the game's body hidden;
-- true when it did (set_body then has nothing more to do). The body_override "hide" keeps the body's update and its
-- frames running; only its draw is skipped (HoD Tools features.h body hide).
function NET.draw_body(p, s, want)
  local d = s.grapple and s.grapple.net_draw
  if not d then return false end
  s.grapple.net_draw = nil
  -- manifest 50: a weapon out on the rope shows its pose (want) at the hang's feet place, the way he faces
  local weapon_out = s.phase ~= nil and want ~= nil
  local frame = weapon_out and want or d.frame or want or (p.body and p.body.frame)
  if not frame then return false end
  local v = hod.vars(p)
  if v.body_want ~= "hidden" or v.body_stage ~= STAGE then
    v.body_want, v.body_map, v.body_stage = "hidden", nil, STAGE
    hod.body_override(p, {hide = true})
  end
  if frame ~= v.net_drawn_frame then v.net_pose_changes = (v.net_pose_changes or 0) + 1 end   -- (v51 log)
  v.net_drawn_frame = frame
  local facing = weapon_out and p.facing or d.facing or p.facing or 1
  draw_part(p, frame, d.x, d.y, {flip = facing < 0, scale_x = p.scale_x or 1, scale_y = p.scale_y or 1,
                                 relative = "after_body", tint = NET.DEBUG_TINT_COPY})
  return true
end

-- the copy on the rope: its hand is his synced position less HANG_FEET (every hang record's hand, body_at), which
-- gives the rope's measured length and angle. v47 (user test v46, two Tombas online: "the animation becomes super
-- jittery and horrible when Tomba is swinging. It looks fine on the swingers screen"): v34-v46 took the swing speed
-- from the measured angle's change each tick, but the game moves a remote player in steps (some ticks the same
-- spot, then a jump), so the speed read 0 then double: the speed's sign picks the pose's way (hang_pose mirrors
-- it) and its size the pose, so he flipped and jumped between poses. Now the copy runs its own pendulum (the same
-- gravity as his machine's, no input) and only pulls it toward each new measured angle (NET.SWING_FOLLOW,
-- NET.SWING_SPEED_FOLLOW); ticks where his position did not change only run the pendulum. Far out of step
-- (NET.SWING_SNAP) it is set to the measured angle. The way he swings and the turn poses as on his machine.
function NET.hang(p, g, dt)
  local sy = p.scale_y or 1
  local dx, dy = p.feet_x - g.ax, p.feet_y - HANG_FEET * sy - g.ay
  local len = math.max(1, math.sqrt(dx * dx + dy * dy))
  local theta = math.atan(dx, dy)
  g.ticks = g.ticks + 1
  if dt <= 0 then return end
  local fresh = p.feet_x ~= g.net_x or p.feet_y ~= g.net_y       -- (a new position from the network this tick)
  NET.latch_facing(p, g)
  g.net_x, g.net_y = p.feet_x, p.feet_y
  if not g.theta then
    g.len, g.theta, g.omega, g.net_dt = len, theta, 0, 0
    return
  end
  -- predict: the pendulum's own step (his machine's gravity and damping; no pumping, it is not known here)
  g.omega = g.omega + (-(SWING_GRAVITY / g.len) * math.sin(g.theta) - SWING_DAMPING * g.omega) * dt
  g.theta = g.theta + g.omega * dt
  g.net_dt = g.net_dt + dt
  local climbing = false
  if fresh then
    local miss = theta - g.theta
    if math.abs(miss) > NET.SWING_SNAP then
      g.theta, g.omega = theta, 0
    else
      g.theta = g.theta + miss * NET.SWING_FOLLOW
      g.omega = g.omega + miss / math.max(dt, g.net_dt) * NET.SWING_SPEED_FOLLOW
    end
    -- v52: the climb test reads a smoothed length's smoothed speed and must pass NET.CLIMB_HOLD ticks in a row
    -- (v34-v51 read the raw per-position speed: the drift's ~4 px steps passed it at every slow peak)
    local step_dt = math.max(dt, g.net_dt)
    local slow = g.net_len_slow or len
    g.net_len_slow = slow + (len - slow) * NET.CLIMB_LEN_SMOOTH
    g.net_len_rate = (g.net_len_rate or 0) + ((g.net_len_slow - slow) / step_dt - (g.net_len_rate or 0))
                     * NET.CLIMB_RATE_SMOOTH
    -- (no slow-swing test since v52: his machine shows the climb poses whenever he climbs, and a copy's pendulum
    -- wobbles hardest on a short rope, where the same noise is the biggest angle: mock_online 3e real climb)
    climbing = math.abs(g.net_len_rate) > NET.CLIMB_SPEED
    g.net_climb_hold = climbing and (g.net_climb_hold or 0) + 1 or 0
    g.len = g.len + (len - g.len) * (len < g.len and NET.LEN_FOLLOW or NET.LEN_GROW_FOLLOW)
    g.net_dt = 0
    g.climb_ticks = g.net_climb_hold >= NET.CLIMB_HOLD and (g.climb_ticks or 0) + 1 or nil
  elseif g.climb_ticks then
    g.climb_ticks = g.climb_ticks + 1                              -- (a held position keeps the climb going)
  end
  -- the way he swings, and the turn pose when it changes at a peak (as grapple_update on his machine). v52: the
  -- copy's way changes only once its pendulum moves the new way faster than NET.DIR_MIN_OMEGA for NET.DIR_HOLD
  -- ticks, and the swing size the pose is picked by is smoothed (both wobbled with the synced position's noise)
  g.net_amp = (g.net_amp or swing_amp(g)) + (swing_amp(g) - (g.net_amp or swing_amp(g))) * NET.AMP_SMOOTH
  g.turn_ticks = math.max(0, (g.turn_ticks or 0) - 1)
  local moving = math.abs(g.omega) > NET.DIR_MIN_OMEGA and sign(g.omega) or 0
  if moving ~= 0 and moving ~= g.swing_dir then
    g.net_dir_ticks = (g.net_dir_ticks or 0) + 1
    if not g.swing_dir or g.net_dir_ticks >= NET.DIR_HOLD then
      if g.swing_dir and g.net_amp >= SWING_STILL then
        g.turn_ticks, g.turn_dir = TURN_POSE_TICKS + FACE_TICKS, g.swing_dir
        g.net_turns = (g.net_turns or 0) + 1
      end
      g.swing_dir, g.net_dir_ticks = moving, 0
    end
  else
    g.net_dir_ticks = 0
  end
  local v = hod.vars(p)                                            -- (capped: 8 lines a stage, every 15th tick)
  if v.hang_log_stage ~= STAGE then v.hang_log_stage, v.hang_log, v.hang_fresh = STAGE, 0, 0 end
  if fresh then v.hang_fresh = v.hang_fresh + 1 end
  if g.ticks % 15 == 0 and v.hang_log < 60 then
    v.hang_log = v.hang_log + 1
    hod.log("info", string.format("tomba net: copy swing tick %d: %d new positions so far, measured %.0f deg, "
            .. "shown %.0f deg, speed %.2f rad/s; v48 feet y %.1f, len measured %.1f shown %.1f, state %s, vy %s; "
            .. "v51 drawn pose changes %d (now %s), body unhides %d, facing %s latched %s, facing flips %d; "
            .. "v52 pose %s, turns %d, climb hold %d, len rate %.1f",
            g.ticks, v.hang_fresh, math.deg(theta), math.deg(g.theta), g.omega, p.feet_y, len, g.len,
            tostring(hod.get(p, "state")), tostring(hod.get(p, "velocity.y")), v.net_pose_changes or 0,
            tostring(v.net_drawn_frame), v.net_unhides or 0, tostring(p.facing), tostring(g.copy_facing),
            v.net_facing_flips or 0, tostring(g.pose_k), g.net_turns or 0, g.net_climb_hold or 0,
            g.net_len_rate or 0))
  end
  if len > 2 * GRAPPLE_REACH_CHARGED * sy then NET.let_go(p, g) end   -- (out of step: far from the hook)
end

-- the copy's grapple, one update: the messages first, then the hang here, the rest through grapple_update (which
-- only draws for a copy); returns the body pose it wants
function NET.grapple(p, g, dt)
  if g.net_hook then
    local ph = g.phase
    if ph == "out" or ph == "wait" or ph == "yank" or (ph == "back" and not g.dropped) then NET.hook(p, g)
    elseif ph == nil or ph == "charge" or ph == "hang" or ph == "catch" then g.net_hook = nil end
  end
  if g.net_let_go then
    local ph = g.phase
    if ph == "hang" then NET.let_go(p, g)
    elseif not g.net_hook and ph ~= "windup" and ph ~= "out" and ph ~= "wait" then g.net_let_go = nil end
  end
  if g.phase == "hang" and p.feet_x then
    NET.hang(p, g, dt)
    if g.phase == "hang" then
      -- v48: rope and body from the copy's pendulum, not the synced place (which falls and snaps back: NET above)
      local hx, hy = rope_hand(g)
      local pose = hang_pose(p, g)
      draw_grapple(p, g, hx, hy)
      g.net_draw = {frame = pose, x = hx, y = hy + HANG_FEET * (p.scale_y or 1), facing = g.copy_facing}
      return pose
    end
  end
  g.copy_facing, g.copy_facing_ticks = nil, nil
  if NET.fly_track(p, g, dt) then g.net_draw = {x = g.net_fly.x, y = g.net_fly.y} end
  if g.phase == "wait" then
    g.t = g.t + dt
    if g.t < NET.WAIT_TIME then
      local pose = ART.throw[g.stance][g.aim]
      draw_grapple(p, g, hand(p, pose))
      return pose
    end
    HITFX.add(p, g.gx, g.gy, "TOMBA_WALL")           -- (no hook came: it met a wall, as fly's yank)
    g.phase, g.t, g.turn_x, g.turn_y = "yank", 0, g.gx, g.gy
    g.slash_ticks, g.slash_x, g.slash_y = -SLASH_DELAY, g.gx, g.gy
  end
  return grapple_update(p, g, dt)
end

-- the slide's functions (SLIDE above) ------------------------------------------------------------------------------
function SLIDE.log(p, fmt, ...)
  local v = hod.vars(p)
  if v.slide_log_stage ~= STAGE then v.slide_log_stage, v.slide_log = STAGE, 0 end
  if v.slide_log >= SLIDE.LOG_LINES then return end
  v.slide_log = v.slide_log + 1
  hod.log("info", "tomba slide: " .. string.format(fmt, ...))
end

function SLIDE.is_kick(frame)
  for _, r in ipairs(ART.slide.kick) do if r == frame then return true end end
  return false
end

-- a slope cell (HoD Tools aiscenarios.py floor_q): a floor bit, a slope kind in the top two bits, no ceiling bit
function SLIDE.is_slope(c)
  return c ~= 0xFF and c & 0x01 ~= 0 and c & 0xC0 ~= 0 and c & 0x02 == 0
end
-- a block that stops him or a boulder (solid() counts a slope rising to the right as a block: its bits 1 and 4)
function SLIDE.wall(c) return solid(c) and not SLIDE.is_slope(c) end

-- the floor's surface y at x near y: the first floor from SCAN_UP above to SCAN_DOWN below (a slope cell's surface
-- row, HoD Tools aiscenarios.py floor_q: lx = x within the cell, mirrored when bit 4 is set (rising to the right),
-- row = (lx >> (kind - 1)) + bits 2-3 times 4; a flat floor's top), else nil. The cells are taken to be CELL px from
-- the world's origin (unverified).
function SLIDE.surface(x, y)
  local top = math.floor((y - SLIDE.SCAN_UP) / CELL)
  local above = cell_at(x, top * CELL - CELL / 2)
  for cy = top, math.floor((y + SLIDE.SCAN_DOWN) / CELL) do
    local c = cell_at(x, cy * CELL + CELL / 2)
    if SLIDE.is_slope(c) then
      local lx = math.floor(x) & 15
      if c & 0x04 ~= 0 then lx = 15 - lx end
      return cy * CELL + (lx >> ((c >> 6) - 1)) + ((c >> 2) & 0x0C)
    end
    if floor_at(c) and not floor_at(above) then return cy * CELL end
    above = c
  end
  return nil
end

-- the floor goes down ahead of feet at (x, y), facing dir
function SLIDE.downhill(x, y, dir)
  local here, ahead = SLIDE.surface(x, y), SLIDE.surface(x + dir * SLIDE.AHEAD, y)
  return here ~= nil and ahead ~= nil and ahead > here + SLIDE.DROP
end

-- a puff of dust behind him every DUST_EVERY while he slides
function SLIDE.puff(p, s, sl, x, y, dt)
  sl.dust_t = sl.dust_t + dt
  if sl.dust_t < SLIDE.DUST_EVERY then return end
  sl.dust_t = 0
  s.dust = s.dust or {}
  if #s.dust >= SLIDE.DUST_MAX then return end
  s.dust[#s.dust + 1] = {x = x - sl.dir * SLIDE.DUST_BACK, y = y - SLIDE.DUST_UP, age = 0,
                         kind = hod.rand_int(1, 2), flip = sl.dir > 0}
end

function SLIDE.dust_step(p, s, dt)
  if not s.dust or #s.dust == 0 then return end
  local sx = p.scale_x or 1
  local keep = {}
  for _, d in ipairs(s.dust) do
    d.age = d.age + dt
    if d.age < SLIDE.DUST_LIFE then
      d.y = d.y - SLIDE.DUST_RISE * dt
      local u = d.age / SLIDE.DUST_LIFE
      local size = (SLIDE.DUST_FROM + (SLIDE.DUST_TO - SLIDE.DUST_FROM) * u) * sx
      local part = u >= SLIDE.DUST_BREAK_AT and ART.dust[3] or ART.dust[d.kind]
      draw_part(p, part, d.x, d.y, {scale_x = size, scale_y = size, flip = d.flip, opacity = 1 - u * u})
      keep[#keep + 1] = d
    end
  end
  s.dust = keep
end

-- move him speed px/s along the floor: "wall", "ledge" (no floor under the next step) or nil (moved)
function SLIDE.move(p, sl, speed, dt)
  local nx = sl.x + sl.dir * speed * dt
  for _, up in ipairs(SLIDE.WALL_PROBES) do
    if SLIDE.wall(cell_at(nx + sl.dir * SLIDE.WALL_AHEAD, sl.y + up)) then return "wall" end
  end
  local ny = SLIDE.surface(nx, sl.y)
  if not ny then return "ledge" end
  sl.x, sl.y = nx, ny - 1                          -- (sl.y is his feet: the row above the floor's top, as the game's)
  hod.anchor(p, nx, sl.y + FEET_TO_POSITION, 2 / 60)
  return nil
end

-- the slide ends: the script lets go of him, and the game's state goes to want (a state id), or to stand / crouch
-- after a slide the script moved; 0 leaves the state alone (hurt)
function SLIDE.stop(p, s, want)
  local sl = s.slide
  s.slide = nil
  local driven = sl.phase == "down" or sl.phase == "end"
  if driven then
    hod.anchor(p, nil)
    hod.set(p, "velocity.x", 0)
  end
  if want == nil and driven then want = bit(s.held or 0, DOWN) and SLIDE.STATE_CROUCH or SLIDE.STATE_STAND end
  if want and want ~= 0 then hod.set_state(p, want) end
  SLIDE.log(p, "end: %s, %s", sl.phase, tostring(want))
end

-- each tick (this machine's player): the dust, then the slide. Returns the body pose to show, or nil (the game's own).
function SLIDE.update(p, s, dt)
  SLIDE.dust_step(p, s, dt)
  local st = hod.get(p, "state")
  local hurt = st and st >= STATE_HURT_FIRST and st <= STATE_DEATH   -- (hurt or dying: the game's knock-back)
  local frame = p.body and p.body.frame
  local kicking = frame ~= nil and SLIDE.is_kick(frame) and hod.get(p, "grounded") == true
  local sl = s.slide
  if not sl then
    -- a new slide: its frames on the ground, no weapon out; not the frames of one that just ended (slide_seen)
    local start = kicking and not s.slide_seen and not s.phase and not s.grapple.phase and not hurt
    s.slide_seen = kicking
    if not start then return nil end
    sl = {phase = "watch", ticks = 0, age = 0, dir = (p.facing or 1) > 0 and 1 or -1, dust_t = SLIDE.DUST_EVERY}
    s.slide = sl
    local played = play(p, "TOMBA_SLIDE")
    SLIDE.log(p, "start: state %s, frame %s, facing %d, sound %s", tostring(st), tostring(frame), sl.dir,
              played and "played" or "NOT played")
  end
  sl.age = sl.age + 1
  if hurt then SLIDE.stop(p, s, 0) return nil end
  if sl.cancel or s.phase or s.grapple.phase then SLIDE.stop(p, s, sl.cancel) return nil end
  local x, feet_y = hod.get(p, "x"), hod.get(p, "feet_y")
  if sl.phase == "watch" then                      -- the game's own slide, until the floor ahead goes down
    if not kicking then s.slide = nil return nil end
    if not (x and feet_y) then return nil end
    SLIDE.puff(p, s, sl, x, feet_y, dt)
    local y = SLIDE.surface(x, feet_y)
    if not (y and SLIDE.downhill(x, y, sl.dir)) then return nil end
    sl.phase, sl.x, sl.y = "down", x, y - 1          -- (feet: the row above the floor's top)
    -- v33: the slide sound again as the fast downhill part starts (v32: "I also don't hear the slide SFX"; Tomba!'s
    -- own slide plays SND_INI 0_16 once, 0.34 s, near the slide: work/v33_ref/slide_matches.txt)
    local played = play(p, "TOMBA_SLIDE")
    SLIDE.log(p, "downhill at (%.0f, %.0f), age %d, sound %s", x, y, sl.age, played and "played" or "NOT played")
  end
  local pose, speed = nil, SLIDE.DOWN_SPEED
  if sl.phase == "down" then
    local why = SLIDE.move(p, sl, speed, dt)
    if why == "ledge" then SLIDE.stop(p, s, STATE_FALL) return nil end
    if why == "wall" then hod.anchor(p, sl.x, sl.y + FEET_TO_POSITION, 2 / 60) end   -- (held where he stopped)
    if why == "wall" or not SLIDE.downhill(sl.x, sl.y, sl.dir) then   -- the slope's foot: the kick
      sl.phase, sl.ticks, sl.stopped = "end", 0, why == "wall"
    end
    pose = ART.slide.downhill
  end
  if sl.phase == "end" then
    sl.ticks = sl.ticks + 1
    local u = sl.ticks / SLIDE.END_TICKS[#SLIDE.END_TICKS]
    if u >= 1 then SLIDE.stop(p, s, nil) return nil end
    speed = sl.stopped and 0 or SLIDE.DOWN_SPEED * (1 - u)
    local why = SLIDE.move(p, sl, speed, dt)
    if why == "ledge" then SLIDE.stop(p, s, STATE_FALL) return nil end
    if why == "wall" then
      sl.stopped, speed = true, 0
      hod.anchor(p, sl.x, sl.y + FEET_TO_POSITION, 2 / 60)
    end
    for k, last in ipairs(SLIDE.END_TICKS) do
      if sl.ticks <= last then pose = ART.slide.kick[k] break end
    end
  end
  if speed ~= 0 then SLIDE.puff(p, s, sl, sl.x, sl.y, dt) end
  sl.key = sl.key or PIG.next_key()                -- (manifest 44: a key of its own, not 0, as the flail: candles)
  hod.strike{owner = p, x = sl.x + sl.dir * SLIDE.HIT_AHEAD, y = sl.y - SLIDE.HIT_UP, hw = SLIDE.HIT_HW,
             hh = SLIDE.HIT_HH, power = math.max(1, math.floor(p.atk or 1)), life = 0.05, key = sl.key,
             ["repeat"] = SLIDE.HIT_REPEAT}
  return pose
end

-- the boulder (the Orange Evil Pig Bag's shot): rolls along the floor, falls off ledges, breaks at a wall --------------
function PIG.chip(b, x, y, art, scale, sx, away)
  local vx = (hod.rand() * 2 - 1) * PIG.CHIP_SPEED * sx + away * 60 * sx
  local vy = -PIG.CHIP_UP * (0.5 + 0.5 * hod.rand()) * sx
  if not b.chips then scale = scale * ART.pigbag_orange.chip_draw end   -- (the rock's chips are drawn finer)
  b.bits[#b.bits + 1] = {x = x, y = y, vx = vx, vy = vy, art = art, scale = scale, age = 0,
                         life = b.bounder and b.ending and PIG.ROCK_CHIP_LIFE or PIG.CHIP_LIFE,
                         spin = (hod.rand() * 2 - 1) * 12, angle = 0}
end

-- manifest 60: the orange rock's crash dust (PIG.DUST_STEPS): one cloud, after a delay
function PIG.dust(b, x, y, size, delay)
  b.dust = b.dust or {}
  b.dust[#b.dust + 1] = {x = x, y = y, size = size * (0.85 + 0.3 * hod.rand()), age = -(delay or 0),
                         angle = hod.rand() * 2 * math.pi}
end

-- manifest 61: the rock stops dead for `time` s and shakes `far` art px along (dx, dy), a direction of length 1
function PIG.freeze(b, time, far, dx, dy)
  b.freeze, b.freeze_all, b.shake_x, b.shake_y = time, time, dx * far, dy * far
end

-- how far its picture is off its place this tick (only the picture: its hits and knocks use b.x, b.y)
function PIG.shake(b, sx)
  local left = b.freeze or 0
  if left <= 0.001 or b.ending then return 0, 0 end
  local side = math.floor(left * 60 + 0.5) % 2 == 0 and -1 or 1
  local far = side * sx * left / b.freeze_all
  return far * b.shake_x, far * b.shake_y
end

function PIG.dust_step(b, dt)
  local keep, over = {}, PIG.DUST_STEPS[#PIG.DUST_STEPS][2]
  for _, d in ipairs(b.dust or {}) do
    d.age = d.age + dt
    if d.age < over then keep[#keep + 1] = d end
  end
  b.dust = keep
end

function PIG.dust_draw(p, b, scale)
  for _, d in ipairs(b.dust or {}) do
    local from = 0
    for k, step in ipairs(PIG.DUST_STEPS) do
      if d.age >= from and d.age < step[2] then
        local u = (d.age - from) / (step[2] - from)
        local size = scale * d.size * (step[3] + (step[4] - step[3]) * u)
        draw_part(p, ART.pigbag_orange[step[1]], d.x, d.y,
                  {angle = d.angle, scale_x = size, scale_y = size, opacity = k == #PIG.DUST_STEPS and 1 - u or 1,
                   blend = "add", depth = PIG.DEPTH + 3})
      end
      from = step[2]
    end
  end
end

-- small chips fly off where it meets a wall (all the chips' own steps: PIG.chips_step)
function PIG.boulder_bounce(b, sx)
  local chips = b.chips or ART.pigbag_orange.chips   -- (v44: the wheel sheds its own balls)
  for k = 1, PIG.BOUNCE_CHIPS do
    PIG.chip(b, b.x + b.dir * b.r * 0.8, b.y + (hod.rand() - 0.5) * b.r, chips[(k - 1) % #chips + 1],
             PIG.BOUNCE_CHIP_SCALE, sx, -b.dir)
  end
  if b.bounder then
    for k = 0, 1 do PIG.dust(b, b.x + b.dir * b.r, b.y + (k - 0.5) * b.r * 0.8, PIG.DUST_BOUNCE, k * 0.05) end
  end
end

function PIG.boulder_break(b, sx)
  b.ending, b.puffs = 0, {}
  local chips = b.chips or ART.pigbag_orange.chips
  for k = 1, PIG.BREAK_CHIPS * #chips do
    PIG.chip(b, b.x + (hod.rand() - 0.5) * b.r, b.y + (hod.rand() - 0.5) * b.r, chips[(k - 1) % #chips + 1], 1, sx,
             -b.dir)
  end
  if b.bounder then                                      -- (manifest 60: the game's own dust, scattered over the spot)
    for k = 0, PIG.DUST_BREAK - 1 do
      PIG.dust(b, b.x + (hod.rand() * 2 - 1) * b.r * (k == 0 and 0.2 or 1.1),
               b.y + (hod.rand() * 2 - 1) * b.r * (k == 0 and 0.2 or 0.8), 1,
               k * PIG.DUST_BREAK_TIME / PIG.DUST_BREAK)
    end
  end
  for k = 1, b.bounder and 0 or PIG.BREAK_PUFFS do
    local a = (k + hod.rand()) * 2 * math.pi / PIG.BREAK_PUFFS
    b.puffs[k] = {x = b.x + math.cos(a) * b.r * 0.4, y = b.y + math.sin(a) * b.r * 0.4,
                  vx = math.cos(a) * PIG.PUFF_SPEED * sx, vy = math.sin(a) * PIG.PUFF_SPEED * sx - 10 * sx,
                  size = 1 + hod.rand() * 0.6}
  end
  hod.sound("TOMBA_BOULDER", b.x, b.y)
end

function PIG.chips_step(b, dt)
  local keep = {}
  for _, c in ipairs(b.bits) do
    c.age = c.age + dt
    c.vy = c.vy + PIG.BOULDER_GRAVITY * dt
    c.x, c.y, c.angle = c.x + c.vx * dt, c.y + c.vy * dt, c.angle + c.spin * dt
    if c.age < (c.life or PIG.CHIP_LIFE) then keep[#keep + 1] = c end
  end
  b.bits = keep
end

-- its hit this tick (the thrower's machine only). The orange rock: its row x ORANGE_POWER; v47 the blue wheel: that x
-- WHEEL_OF_BOULDER, blue elements
function PIG.boulder_strike(p, bag, b)
  if p.is_local ~= true then return end
  b.power = b.power or hod.skill_power(p, "subweapon", PIG.orange.index, bag.level)
  local factor = PIG.ORANGE_POWER * (b.wheel and PIG.WHEEL_OF_BOULDER or 1)
  local power = math.max(1, math.floor(math.abs(b.power or p.atk or 1) * factor))
  local half = b.r * PIG.BOULDER_HALF
  local strike = hod.strike{owner = p, x = b.x, y = b.y, hw = half, hh = half, power = power, life = 0.05,
                            key = b.key, ["repeat"] = PIG.BOULDER_REPEAT,
                            elements = b.wheel and PIG.ELEMENTS.blue or PIG.ELEMENTS.orange}
  if strike then PIG.by_strike[strike] = b end
end

-- manifest 59: small chips off the floor under the bouncing rock, flying out to both sides, and the dust there.
-- way: 1 the floor under it, -1 (manifest 64) the ceiling over it, whose chips fall
function PIG.impact_chips(b, sx, way)
  local chips = ART.pigbag_orange.chips
  for k = 1, PIG.BOUNCE_CHIPS do
    local side = k % 2 == 0 and 1 or -1
    PIG.chip(b, b.x + side * b.r * (0.2 + 0.5 * hod.rand()), b.y + way * b.r * 0.8, chips[(k - 1) % #chips + 1],
             PIG.BOUNCE_CHIP_SCALE, sx, side)
    if way < 0 then b.bits[#b.bits].vy = -b.bits[#b.bits].vy * PIG.CEILING_KEEP end
  end
  -- manifest 61 (user test 60: "it needs another point of dust when bouncing on the ground"): one under its middle,
  -- then one at each side (the sides were at 0.7 of its radius: further out, so the three do not run into one)
  for k, side in ipairs({0, -1, 1}) do
    PIG.dust(b, b.x + (side + (hod.rand() * 2 - 1) * PIG.DUST_STRAY_X) * b.r,
             b.y + way * (0.9 + (hod.rand() * 2 - 1) * PIG.DUST_STRAY_Y) * b.r, PIG.DUST_BOUNCE,
             k == 1 and 0 or 0.02 + PIG.DUST_STRAY_TIME * hod.rand())
  end
end

-- ---- manifest 66: the rock's place online (user test 65: "I saw the rock's position get desynced maybe twice ...
-- seemed to happen more easily when platforms were involved. But it did make it into a totally different room").
-- Every machine moves its own copy. A copy can miss a hit (the Deck missed a flail hit the PC had), and then a few px
-- decide whether it lands on a platform. So the machine of the rock's own Tomba sends where it is as it leaves the
-- floor: after a hit, and now and then without one. The others put theirs there. A copy runs late by about as long as a
-- message takes, so it is near its own bounce when the message comes.
-- Two messages, sent in the same tick (a message is 16 bits, 4 a second with the weapons' own):
--   bit 15 clear: x mod 2048 px (bits 4-14), its lift (bits 1-3), the highest bit of the floor's row (bit 0)
--   bit 15 set:   the floor's cell row mod 128 (its low 6 bits: 9-14), speed across (bits 3-8, signed), which rock
--                 (bits 1-2), hits on it so far, odd or even (bit 0)
-- The speed up is not sent: each machine works it out from the lift, as PIG.bounder_step does.
PIG.SYNC_NAME = "tr"
PIG.SYNC_DRIFT = 0.8     -- s at the least between places sent while it travels (a bounce takes about 1 s) ...
PIG.SYNC_STILL = 3       -- ... and while it bounces in place
PIG.SYNC_WINDOW = 66     -- ticks: the messages sent in this many count against the 4 a second
PIG.SYNC_OTHERS = 1      -- others in it that still leave room for the two, and one for a weapon ...
PIG.SYNC_OTHERS_HIT = 2  -- ... or only for the two, once the place after a hit has waited ...
PIG.SYNC_WAIT_HIT = 1.5  -- ... this many s (he keeps throwing: a late throw on the copies is put right by the place)
PIG.SYNC_X = 2048        -- px: the x meant is the one of these nearest to the copy
PIG.SYNC_ROWS = 128      -- cells: the same for the floor's row
PIG.SYNC_VX = 14         -- px/s a step of the speed across (31 steps each way: past DRIFT_MAX)
PIG.SYNC_LIFT = PIG.LIFT_MAX / 7   -- px/s a step of the lift
PIG.SYNC_MINE = 0.6      -- s after this machine's own player hit it in which a place from before that hit is refused
PIG.SYNC_EASE = 0.12     -- s the picture takes to the new place, when that is within ...
PIG.SYNC_EASE_MAX = 48   -- ... this many px (further: at once)
PIG.SYNC_LOGS = 40       -- capped log per stage: copies that were moved by 4 px or more

-- the two messages for the rock b as it left the floor (at: PIG.bounder_step's note of it)
function PIG.sync_bits(b, at, sx)
  local x = math.floor(at.x + 0.5) % PIG.SYNC_X
  local lift = math.max(0, math.min(7, math.floor(b.lift / PIG.SYNC_LIFT + 0.5)))
  local across = math.max(-31, math.min(31, math.floor(at.vx / sx / PIG.SYNC_VX + 0.5)))
  local row = math.floor(at.floor / CELL) % PIG.SYNC_ROWS
  return x << 4 | lift << 1 | row >> 6, 0x8000 | (row & 63) << 9 | (across & 63) << 3 | b.id << 1 | b.hits & 1
end

-- each tick of this machine's Tomba, after NET.watch (n: his NET state): a rock of his that just left the floor
function PIG.sync_send(p, n)
  if not (n and hod.net and hod.net.send) then return end
  for _, bag in ipairs(PIG.bags[p] or {}) do
    for _, b in ipairs(bag.spores) do
      local at = b.landed
      b.landed = nil
      if at and not b.ending then
        local wait = b.vx ~= 0 and PIG.SYNC_DRIFT or PIG.SYNC_STILL
        local others = 0
        for _, t in ipairs(n.sent or {}) do if n.tick - t < PIG.SYNC_WINDOW then others = others + 1 end end
        if (b.unsent or b.age - (b.sent_age or 0) >= wait) and not n.queue[1]
           and others <= (b.unsent and b.age - b.unsent > PIG.SYNC_WAIT_HIT and PIG.SYNC_OTHERS_HIT
                          or PIG.SYNC_OTHERS) then
          local first, second = PIG.sync_bits(b, at, p.scale_x or 1)
          if hod.net.send(p, PIG.SYNC_NAME, first) then
            NET.sent(n)
            if hod.net.send(p, PIG.SYNC_NAME, second) then   -- (else: again at its next bounce)
              NET.sent(n)
              b.unsent, b.sent_age = nil, b.age
            end
          end
        end
      end
    end
  end
end

-- the number with this remainder (mod size) that is nearest to here
function PIG.sync_near(rest, size, here)
  return here + (rest - here + size // 2) % size - size // 2
end

-- sender's bouncing rock with this id (or his only one), else nil
function PIG.sync_rock(sender, id)
  local only, count = nil, 0
  for _, bag in ipairs(PIG.bags[sender] or {}) do
    for _, b in ipairs(bag.spores) do
      if b.bounder and not b.ending then
        if b.id == id then return b end
        only, count = b, count + 1
      end
    end
  end
  return count == 1 and only or nil
end

-- another machine's Tomba says where his rock left the floor
function PIG.sync_got(sender, value)
  if not sender or sender.is_local == true then return end   -- (his own message comes back to his machine too)
  if math.type(value) ~= "integer" or value < 0 or value > 0xFFFF then return end
  local v = hod.vars(sender)
  if value < 0x8000 then
    v.rock_sync = value
    return
  end
  local first = v.rock_sync
  v.rock_sync = nil
  local b = first and PIG.sync_rock(sender, (value >> 1) & 3)
  if not b then return end                               -- (broken here already, or not out yet)
  local odd = value & 1
  if b.mine and b.age - b.mine < PIG.SYNC_MINE and odd ~= b.hits & 1 then return end
  local sx, r = sender.scale_x or 1, b.r
  local x = PIG.sync_near(first >> 4, PIG.SYNC_X, math.floor(b.x + 0.5))
  local row = PIG.sync_near((value >> 9) & 63 | (first & 1) << 6, PIG.SYNC_ROWS, math.floor((b.y + r) / CELL))
  local floor = row * CELL
  for _, aside in ipairs({0, 1, -1}) do                  -- (a slope's height; x was rounded: an edge may be a px away)
    local at = SLIDE.surface(x + aside, row * CELL + SLIDE.SCAN_UP)   -- (its scan then starts at this row)
    if at and math.floor(at / CELL) == row then
      floor = at
      break
    end
  end
  local across = (value >> 3) & 63
  if across >= 32 then across = across - 64 end
  across = across * PIG.SYNC_VX * sx
  local dx, dy = x - b.x, floor - r - b.y
  b.x, b.y = x, floor - r
  local up = b.up or PIG.BOUNCE_SPEED * sx               -- (its own bounce a moment ago: the same speed but the lift)
  if b.age - (b.bounced_age or -1) > 0.25 then           -- (its own bounce had not come yet, or was elsewhere)
    up = math.max(PIG.BOUNCE_SPEED * sx, b.vy * PIG.REBOUND)
    PIG.impact_chips(b, sx, 1)
    hod.sound(PIG.THUD, x, floor)
  end
  b.bounced_age = b.age
  if across == 0 or math.abs(across - b.vx) > PIG.SYNC_VX * sx / 2 + 0.01 then b.vx = across end   -- (else the same)
  local lift = ((first >> 1) & 7) * PIG.SYNC_LIFT
  if math.abs(lift - b.lift) > PIG.SYNC_LIFT / 2 + 0.01 then b.lift = lift end   -- (else the same)
  b.up, b.vy = up, -math.min(PIG.RISE_MAX * sx, up + b.lift * sx)
  PIG.freeze(b, PIG.FREEZE_FLOOR, PIG.SHAKE, 1, 0)
  b.hits = odd
  local far = math.max(math.abs(dx), math.abs(dy))
  b.ease = far <= PIG.SYNC_EASE_MAX and {x = -dx, y = -dy, t = 0} or nil
  if far < 4 then return end
  if v.sync_log_stage ~= STAGE then v.sync_log_stage, v.sync_log = STAGE, 0 end
  if v.sync_log >= PIG.SYNC_LOGS then return end
  v.sync_log = v.sync_log + 1
  hod.log("info", ("tomba rock sync: moved by %.0f, %.0f to %.0f, %.0f, speed %.0f, %.0f"):format(dx, dy, b.x, b.y,
                                                                                                b.vx, b.vy))
end

-- how far its picture still is from its place
function PIG.ease_offset(b)
  if not b.ease then return 0, 0 end
  local left = math.max(0, 1 - b.ease.t / PIG.SYNC_EASE)
  return b.ease.x * left, b.ease.y * left
end

-- (an error is logged once and stops only the sync)
function PIG.sync_safe(fn, ...)
  if PIG.sync_error then return end
  local ok, err = pcall(fn, ...)
  if not ok then
    PIG.sync_error = true
    hod.log("error", "tomba rock sync: " .. tostring(err))
  end
end

if hod.net and hod.net.on then
  hod.net.on(PIG.SYNC_NAME, function(sender, value) PIG.sync_safe(PIG.sync_got, sender, value) end)
end

-- manifest 59: the orange rock: up out of the bag, then bouncing in place (or the way it was knocked) until its life
-- is over; the next bounce then breaks it. Every machine runs it (the hits too: PIG.knock_step).
function PIG.bounder_step(p, bag, b, dt, sx)
  local frozen = not b.ending and (b.freeze or 0) > 0.001   -- (a hit, the floor or a wall stopped it: PIG.freeze)
  if not frozen then b.age = b.age + dt end              -- (manifest 62: its life waits meanwhile)
  PIG.chips_step(b, dt)
  PIG.dust_step(b, dt)
  if b.ease then
    b.ease.t = b.ease.t + dt
    if b.ease.t >= PIG.SYNC_EASE then b.ease = nil end
  end
  if b.ending then return #b.bits > 0 or #b.dust > 0 end   -- (until the last chip and the last dust are gone)
  local life = PIG.BOULDER_LIFE0 + PIG.BOULDER_LIFE_STEP * PIG.level(bag)
  local over = b.age >= life
  if b.age >= life + PIG.OVERTIME then
    PIG.boulder_break(b, sx)
    return true
  end
  if frozen then
    b.freeze = b.freeze - dt
    PIG.boulder_strike(p, bag, b)
    return true
  end
  local r = b.r
  -- across: it turns back off a wall
  local step = b.vx * dt
  if step ~= 0 then
    local side = step > 0 and 1 or -1
    b.dir = side
    local front = b.x + step + side * r
    if HITFX.blocks_at(front, b.y) or HITFX.blocks_at(front, b.y - r / 2) then
      PIG.boulder_bounce(b, sx)
      if over then
        PIG.boulder_break(b, sx)
        return true
      end
      hod.sound(PIG.THUD, b.x + side * r, b.y)
      b.vx, b.dir, step = -b.vx, -side, 0
      PIG.freeze(b, PIG.FREEZE_FLOOR, PIG.SHAKE, 0, 1)
    end
  end
  -- up and down: the mean of the old and new speed, so a bounce is as high at any frame time
  local vy = math.max(-PIG.RISE_MAX * sx, math.min(PIG.BOULDER_MAX_FALL * sx, b.vy + PIG.BOULDER_GRAVITY * sx * dt))
  local nx, ny = b.x + step, b.y + (b.vy + vy) / 2 * dt
  if vy < 0 then
    if HITFX.blocks_at(nx, ny - r) then                  -- (a ceiling; platforms pass)
      local speed = -vy
      ny, vy = b.y, speed * PIG.CEILING_KEEP
      if speed >= PIG.CEILING_SOFT * sx then
        PIG.impact_chips(b, sx, -1)
        if not b.ceiling_logged then
          b.ceiling_logged = true                        -- (once a rock: it can meet one at every bounce)
          PIG.log(p, "rock met a ceiling at %.0f, %.0f, speed %.0f", b.x, b.y - r, speed)
        end
        if over then
          PIG.boulder_break(b, sx)
          return true
        end
        hod.sound(PIG.THUD, b.x, b.y - r)
        PIG.freeze(b, PIG.FREEZE_FLOOR, PIG.SHAKE, 1, 0)
      end
    end
  else
    local feet = b.y + r
    local floor = SLIDE.surface(nx, feet)
    -- (only a floor its bottom crosses this tick: 2 px + its step across for a slope going up)
    if floor and floor >= feet - 2 - math.abs(step) and ny + r >= floor then
      ny = floor - r
      b.x, b.y = nx, ny
      b.bounces = b.bounces + 1
      PIG.impact_chips(b, sx, 1)
      if over then
        PIG.boulder_break(b, sx)
        return true
      end
      hod.sound(PIG.THUD, b.x, b.y + r)
      b.up = math.max(PIG.BOUNCE_SPEED * sx, vy * PIG.REBOUND)
      vy = -math.min(PIG.RISE_MAX * sx, b.up + b.lift * sx)
      b.vx = b.vx * PIG.BOUNCE_KEEP
      PIG.freeze(b, PIG.FREEZE_FLOOR, PIG.SHAKE, 1, 0)
      if math.abs(b.vx) < PIG.DRIFT_MIN * sx then b.vx = 0 end
      b.bounced_age = b.age
      if p.is_local == true then b.landed = {x = nx, floor = floor, vx = b.vx} end   -- (PIG.sync_send)
    end
  end
  b.x, b.y, b.vy = nx, ny, vy
  local turn, least = step / r, PIG.BOUNDER_SPIN * dt
  if math.abs(turn) < least then turn = b.dir * least end
  b.angle = b.angle - turn                               -- (clockwise going right, as the rolling rock)
  PIG.boulder_strike(p, bag, b)
  return true
end

-- a hit on the rock: it gains speed the way the hit goes (dx, dy: a direction of any length), strength times KNOCK_*
function PIG.knock(b, dx, dy, strength, sx)
  local length = math.sqrt(dx * dx + dy * dy)
  if length < 0.01 then return false end
  dx, dy = dx / length, dy / length
  local top = PIG.DRIFT_MAX * sx
  b.vx = math.max(-top, math.min(top, b.vx + dx * PIG.KNOCK_X * strength * sx))
  if dy < -0.2 then                                      -- (up: what it was falling with does not count against it)
    b.vy = math.max(-PIG.RISE_MAX * sx, math.min(b.vy, 0) + dy * PIG.KNOCK_UP * strength * sx)
  elseif dy > 0.2 then
    b.vy = math.min(PIG.BOULDER_MAX_FALL * sx, math.max(b.vy, 0) + dy * PIG.KNOCK_DOWN * strength * sx)
  end
  return true
end

-- a box (middle x, y, half sizes) against the rock's circle
function PIG.touches(b, x, y, hw, hh)
  local dx = math.max(0, math.abs(b.x - x) - hw)
  local dy = math.max(0, math.abs(b.y - y) - hh)
  return dx * dx + dy * dy <= b.r * b.r
end

-- a hit on the rock at x, y going dx, dy: knock, effect, freeze, lift and dust (p: whose effect list draws it, a Tomba)
function PIG.hit(p, b, name, x, y, dx, dy, strength, sx)
  if not PIG.knock(b, dx, dy, strength, sx) then return end
  HITFX.add(p, (x + b.x) / 2, (y + b.y) / 2, "TOMBA_HIT")
  b.hits, b.unsent = b.hits + 1, b.unsent or b.age     -- (its place goes out at its next bounce: PIG.sync_send)
  local blow = math.sqrt(dx * dx + dy * dy)            -- (never 0: PIG.knock refused that)
  PIG.freeze(b, PIG.FREEZE_HIT, PIG.SHAKE_HIT, dx / blow, dy / blow)
  b.lift = math.min(PIG.LIFT_MAX, b.lift + PIG.LIFT_HIT * strength)
  local far = math.max(1, math.sqrt((x - b.x) ^ 2 + (y - b.y) ^ 2))   -- (dust on the side that was struck)
  local out = math.min(1, b.r * 0.8 / far)
  for k = 0, 1 do
    PIG.dust(b, b.x + (x - b.x) * out + (hod.rand() - 0.5) * b.r * 0.6,
             b.y + (y - b.y) * out + (hod.rand() - 0.5) * b.r * 0.6, PIG.DUST_BOUNCE, k * 0.05)
  end
  PIG.log(p, "rock hit by %s: way %.1f, %.1f, speed now %.0f, %.0f, lift %.0f", name, dx, dy, b.vx,
          b.vy, b.lift)
end

-- a dive kick on it: straight down (way 0) brakes it, the diagonal one pushes it along (the game: 260 across, 450 down)
function PIG.kick_hit(p, b, name, x, y, way, sx)
  if way == 0 then
    b.vx = b.vx * PIG.KICK_BRAKE
    if math.abs(b.vx) < PIG.DRIFT_MIN * sx then b.vx = 0 end
  end
  PIG.hit(p, b, name, x, y, way * 0.58, 1, 1, sx)
end

-- ---- manifest 65: the other characters' dive kicks (user: "any players bounce ... Look at Soma's yorick skull soul").
-- The skull is a hurt box on the player's side that each machine has its own copy of; the kicker's own machine lets him
-- bounce off it, and the game syncs his jump. A teammate's hurt box does the same (8244B018 / 8244B258 / 8244C6E4: a
-- kick on another machine's player gives the kicker his bounce and does no damage). So on the kicker's machine the hurt
-- box of that machine's COPY of the rock's Tomba sits on the rock while the kicker is near it. His real one, on his own
-- machine, never moves: only that one can hurt him. What the rock does about the kick goes out as a message.
PIG.perch = {}                                           -- handle, owner, idle (ticks since it was last renewed)
PIG.PERCH_NEAR = 64      -- px past the rock's side, and ...
PIG.PERCH_ABOVE = 200    -- ... above its middle, from which the box is there (a kick falls 7.5 px a tick)
PIG.PERCH_IDLE = 5       -- ticks without a renewal (the kicker died or left) after which it goes back
PIG.PERCH_REACH = 512    -- (hod.hurtbox takes sides within this of the owner's feet)
PIG.FOE_FALL = 4         -- px a tick down: faster than this can be a kick (the game's is 450 px/s = 7.5) ...
PIG.FOE_JUMP = 40        -- ... and past this he was moved (a door), not falling
PIG.FOE_MEMORY = 3       -- ticks a fast fall counts on: his bounce is seen one tick before the box that made it
PIG.FOE_SLIDE = 2        -- px a tick along the ground with a kick's box out: a slide kick (a guess: slower than any) ...
PIG.FOE_SLIDE_AFTER = 12 -- ... this many ticks after a fast fall at the least (a dive kick's landing is none)
PIG.FOE_REACH = 40       -- px from his feet his kick's box may be (Soma's: 14 x 31 and 21 x 21)
PIG.FOE_SLACK = 4        -- px the kick's box may miss the rock by (the rock moves while the box is a frame old)
PIG.KICK_BITS = 0x80000004 -- a kick's box in hod.collision_boxes: the players' side and the kick / slide bit
PIG.SEND_TICKS = 30      -- a message that could not go yet (4 a second) is dropped after this

function PIG.perch_off()
  local h = PIG.perch.handle
  PIG.perch = {}
  if h then pcall(hod.withdraw, h) end
end

-- the hurt box of owner (another machine's Tomba) onto the rock b, where it will be next tick
function PIG.perch_on(owner, b)
  if not (rawget(hod, "hurtbox") and owner.feet_x and owner.feet_y) then return end
  local moving = (b.freeze or 0) <= 0.001 and 1 / 60 or 0
  local x, y = b.x + b.vx * moving - owner.feet_x, b.y + b.vy * moving - owner.feet_y
  if (owner.facing or 1) < 0 then x = -x end             -- (HoD Tools mirrors the box while he faces left)
  local far = PIG.PERCH_REACH - b.r
  if math.abs(x) > far or math.abs(y) > far then return PIG.perch_off() end
  local h = hod.hurtbox{owner = owner, box = {x - b.r, y - b.r, x + b.r, y + b.r}, mode = "replace"}
  if not h then return end                               -- (none free: the last one stays)
  local old = PIG.perch.handle
  if not old then PIG.log(owner, "rock can be kicked by this machine's player, at %.0f, %.0f", b.x, b.y) end
  PIG.perch = {handle = h, owner = owner, idle = 0}
  if old then hod.withdraw(old) end
end

-- the bouncing rock nearest to p, and its Tomba
function PIG.nearest(p)
  local best, whose, least
  for owner, list in pairs(PIG.bags) do
    for _, bag in ipairs(list) do
      for _, b in ipairs(bag.spores) do
        if b.bounder and not b.ending then
          local d = (b.x - p.feet_x) ^ 2 + (b.y - p.feet_y) ^ 2
          if not least or d < least then best, whose, least = b, owner, d end
        end
      end
    end
  end
  return best, whose
end

-- this machine's player's kick on the rock, off the boxes the game used last frame
function PIG.kick_box(p, b)
  for _, c in ipairs(hod.collision_boxes() or {}) do
    local bits = math.tointeger(c.flags) or 0
    if c.owner == "player" and bits & PIG.KICK_BITS == PIG.KICK_BITS and c.x0 and c.y1 then
      local x, y = (c.x0 + c.x1) / 2, (c.y0 + c.y1) / 2
      local hw, hh = math.abs(c.x1 - c.x0) / 2 + PIG.FOE_SLACK, math.abs(c.y1 - c.y0) / 2 + PIG.FOE_SLACK
      if math.abs(x - p.feet_x) <= PIG.FOE_REACH and math.abs(y - p.feet_y) <= PIG.FOE_REACH
         and math.abs(b.x - x) <= hw + b.r and math.abs(b.y - y) <= hh + b.r then   -- (a square, as its hurt box)
        return x, y
      end
    end
  end
end

-- each tick of this machine's player when he is not Tomba (Tomba's own kick: PIG.knock_by)
function PIG.guest_step(p)
  local v = hod.vars(p)
  local f = v.rock_guest
  if not f or f.stage ~= STAGE then
    f = {stage = STAGE, t = 0, fast = -99, across = 0}
    v.rock_guest = f
  end
  f.t = f.t + 1
  if f.send then
    if hod.net.send(p, NET.NAME, f.send) or f.t - f.send_t > PIG.SEND_TICKS then f.send = nil end
  end
  local x, y = p.feet_x, p.feet_y
  if not (x and y) then return end
  local down, across = y - (f.y or y), x - (f.x or x)
  f.x, f.y = x, y
  if math.abs(down) > PIG.FOE_JUMP then down = 0 end
  local b, owner = PIG.nearest(p)
  local near = b and owner.is_local ~= true and math.abs(x - b.x) <= b.r + PIG.PERCH_NEAR
               and y >= b.y - PIG.PERCH_ABOVE and y <= b.y + b.r + PIG.PERCH_NEAR
  if not near then
    if PIG.perch.handle then PIG.perch_off() end
    return
  end
  if PIG.perch.owner and PIG.perch.owner ~= owner then PIG.perch_off() end
  PIG.perch_on(owner, b)
  if down >= PIG.FOE_FALL then f.fast, f.across = f.t, across end
  local fast = f.t - f.fast <= PIG.FOE_MEMORY
  if not rawget(hod, "collision_boxes") then return end
  local kx, ky = PIG.kick_box(p, b)                      -- (asked each tick: the first answer after a pause is empty)
  -- manifest 66: a slide kick: the same kind of box while he goes along the ground
  local speed = math.abs(across)
  local slide = not fast and f.t - f.fast > PIG.FOE_SLIDE_AFTER and math.abs(down) < PIG.FOE_FALL
                and speed >= PIG.FOE_SLIDE and speed <= PIG.FOE_JUMP
  local last = b.hit_by[p]
  if not (kx and (fast or slide)) or last and b.age - last < PIG.KNOCK_AGAIN then return end
  b.hit_by[p], b.mine = b.age, b.age
  local way, sx = 0, owner.scale_x or 1
  if slide then
    way = across > 0 and 1 or -1
    PIG.hit(owner, b, "another player's slide", kx, ky, way, 0, 1, sx)
  else
    way = math.abs(f.across) * 60 >= PIG.KICK_DRIFT and (f.across > 0 and 1 or -1) or 0
    PIG.kick_hit(owner, b, "another player's dive kick", kx, ky, way, sx)
  end
  if hod.net and hod.net.send then
    f.send, f.send_t = (NET.LAUGH << 13) | NET.rock_bits(slide, way), f.t
    if hod.net.send(p, NET.NAME, f.send) then f.send = nil end
  end
end

-- a message: sender kicked or slid into the rock nearest to him, on his own machine
function PIG.told(sender, slide, way)
  if not (sender.feet_x and sender.feet_y) then return end
  local b, owner = PIG.nearest(sender)
  if not b then return end
  local sx = owner.scale_x or 1
  if slide then
    PIG.hit(owner, b, "another machine's slide", b.x - way * b.r, b.y + b.r * 0.5, way, 0, 1, sx)
  else
    PIG.kick_hit(owner, b, "another machine's dive kick", b.x - way * b.r * 0.5, b.y - b.r, way, sx)
  end
end

-- what p's weapons do to the rock b this tick. Every machine runs it for every Tomba: the copies of another machine's
-- player fly the same throws (NET), so the rock goes the same way there without a message. His slide only his own
-- machine sees: it goes out as a message (manifest 65).
function PIG.knock_by(p, s, b, sx)
  local function once(what, again)                       -- (what: this throw's own table; again: s until it may repeat)
    local last = b.hit_by[what]
    if last and (not again or b.age - last < again) then return false end
    b.hit_by[what] = b.age
    return true
  end
  local function hit(name, x, y, dx, dy, strength)
    PIG.hit(p, b, name, x, y, dx, dy, strength, sx)
    if p.is_local == true then b.mine = b.age end        -- (PIG.SYNC_MINE)
  end
  local flying = s.phase == "out" or s.phase == "yank" or s.phase == "back"
  if flying and s.bx and s.hits and PIG.touches(b, s.bx, s.by, HIT_HALF, HIT_HALF) and once(s.hits) then
    local dx, dy = s.move_x or 0, s.move_y or 0
    if s.phase == "out" or dx * dx + dy * dy < 0.01 then dx, dy = s.dir_x or p.facing or 1, s.dir_y or 0 end
    hit("flail", s.bx, s.by, dx, dy, s.full and PIG.KNOCK_FULL or 1)
  end
  for _, r in ipairs(s.rangs or {}) do
    if r.phase and r.x and r.mx and PIG.touches(b, r.x, r.y, HIT_HALF, HIT_HALF) and once(r) then
      hit("boomerang", r.x, r.y, r.mx, r.my, r.full and PIG.KNOCK_FULL or 1)
    end
  end
  local g = s.grapple
  if g.phase == "out" and g.gx and PIG.touches(b, g.gx, g.gy, HIT_HALF, HIT_HALF) and once(g, PIG.KNOCK_AGAIN) then
    hit("grapple", g.gx, g.gy, g.dir_x or p.facing or 1, g.dir_y or 0, g.full and PIG.KNOCK_FULL or 1)
  end
  -- (manifest 66, user test 65: "that doesn't affect the rock at all": sl.x and sl.y are only set once he slides
  -- downhill. On flat ground the game slides him: his own feet)
  local sl = s.slide
  local slide_x, slide_y = sl and (sl.x or p.feet_x), sl and (sl.y or p.feet_y)
  if slide_x and slide_y then
    slide_x, slide_y = slide_x + sl.dir * SLIDE.HIT_AHEAD, slide_y - SLIDE.HIT_UP   -- (its box's middle)
  end
  if slide_x and slide_y and PIG.touches(b, slide_x, slide_y, SLIDE.HIT_HW, SLIDE.HIT_HH) and once(sl) then
    hit("slide", slide_x, slide_y, sl.dir, 0, 1)
    if p.is_local == true and s.net then NET.push(s.net, NET.LAUGH, NET.rock_bits(true, sl.dir)) end
  end
  if hod.get(p, "state") == PIG.STATE_KICK and p.feet_x and p.feet_y then
    local across = hod.get(p, "velocity.x") or 0
    local way = math.abs(across) >= PIG.KICK_DRIFT and (across > 0 and 1 or -1) or 0
    local x, y = p.feet_x + way * PIG.KICK_AHEAD * sx, p.feet_y - 4   -- (4: the box's middle just above his soles)
    if PIG.touches(b, x, y, PIG.KICK_HW * sx, PIG.KICK_HH * sx) and once(s, PIG.KNOCK_AGAIN) then
      PIG.kick_hit(p, b, "dive kick", x, y, way, sx)
      if p.is_local == true then
        b.mine = b.age
        PIG.kick_bounce(p, s)
      end
    end
  end
end

function PIG.knock_step(p, s)
  local sx = p.scale_x or 1
  for _, list in pairs(PIG.bags) do                      -- (anyone's rock, his own and the others')
    for _, bag in ipairs(list) do
      for _, b in ipairs(bag.spores) do
        if b.bounder and not b.ending then PIG.knock_by(p, s, b, sx) end
      end
    end
  end
  if p.is_local == true and s.kick_watch then PIG.kick_step(p, s) end
end

-- the dive kick met the rock: up he goes, as off an enemy (STATE_KICK above)
function PIG.kick_bounce(p, s)
  hod.set(p, "velocity.x", 0)
  hod.set(p, "velocity.y", -PIG.KICK_BOUNCE)
  hod.set_state(p, STATE_JUMP)
  s.kick_watch = {ticks = -1, y = p.feet_y}              -- (-1: kick_step runs once more this very tick)
end

-- the ticks after it: did the game carry him up, with its gravity? If not, the script's flight takes him over (as after
-- a jump off the rope: stick steering, double jump, walls, landing). One log line says which.
function PIG.kick_step(p, s)
  local w, g = s.kick_watch, s.grapple
  w.ticks = w.ticks + 1
  if w.ticks == 0 then return end
  local st, vy, y = hod.get(p, "state"), hod.get(p, "velocity.y") or 0, p.feet_y
  local other = st == STATE_AIR_JUMP or (st and st >= STATE_HURT_FIRST) or g.phase or g.flight
                or (w.ticks > 1 and (st == PIG.STATE_KICK or hod.get(p, "grounded")))
  if other or not y then
    PIG.log(p, "kick bounce: over at tick %d, state %s, rose %.0f px", w.ticks, tostring(st), w.y - (y or w.y))
    s.kick_watch = nil
    return
  end
  local speed
  if w.ticks == PIG.KICK_CHECK1 then
    w.vy = vy
    if w.y - y < PIG.KICK_RISE then speed = -PIG.KICK_BOUNCE end
  elseif w.ticks >= PIG.KICK_CHECK2 then
    if vy - w.vy < PIG.KICK_SLOWED then                  -- (still as fast as at CHECK1: no gravity)
      speed = math.min(0, vy + AIR_GRAVITY * PIG.KICK_CHECK2 / 60)
    else
      PIG.log(p, "kick bounce: the game's own jump, rose %.0f px, speed %.0f", w.y - y, vy)
      s.kick_watch = nil
      return
    end
  end
  if not speed then return end
  local x = hod.get(p, "x")
  PIG.log(p, "kick bounce: the script's flight takes over at tick %d (rose %.0f px, speed %.0f, state %s)", w.ticks,
          w.y - y, vy, tostring(st))
  s.kick_watch = nil
  if not x then return end
  if st ~= STATE_JUMP then hod.set_state(p, STATE_JUMP) end
  g.flight_jump, g.land_watch = nil, nil
  g.flight = {x = x, y = y + FEET_TO_POSITION, vx = 0, vy = speed, t = 0, jump = true, x_off = 0, top = false}
end

function PIG.boulder_step(p, bag, b, dt, sx)
  b.age = b.age + dt
  PIG.chips_step(b, dt)
  if b.ending then
    b.ending = b.ending + dt
    for _, f in ipairs(b.puffs) do f.x, f.y = f.x + f.vx * dt, f.y + f.vy * dt end
    return b.ending < math.max(PIG.CHIP_LIFE, PIG.PUFF_LIFE)
  end
  if b.age >= PIG.BOULDER_LIFE0 + PIG.BOULDER_LIFE_STEP * PIG.level(bag) then
    PIG.boulder_break(b, sx)
    return true
  end
  local r = b.r
  local front = b.x + b.dir * (PIG.ROLL_SPEED * sx * dt + r)
  if HITFX.blocks_at(front, b.y) or HITFX.blocks_at(front, b.y - r / 2) then   -- (v52: platforms pass)
    b.bounces = b.bounces + 1
    PIG.boulder_bounce(b, sx)
    if b.bounces >= PIG.BOUNCES0 + math.floor(PIG.BOUNCES_MORE * PIG.level(bag) / PIG.LEVEL_MAX) then
      PIG.boulder_break(b, sx)
      return true
    end
    hod.sound("TOMBA_LAND", b.x + b.dir * r, b.y)  -- (a thud; the clip's rock breaks at its first wall, no sound kept)
    b.dir = -b.dir                                  -- (it turns back off the wall)
  end
  local step = b.dir * PIG.ROLL_SPEED * sx * dt
  local nx = b.x + step
  b.angle = b.angle - step / r                    -- (rolling: clockwise going right)
  local floor = SLIDE.surface(nx, b.y + r)
  if not b.air and floor and floor <= b.y + r + PIG.BOULDER_STICK then
    b.x, b.y = nx, floor - r                       -- (on the floor, up or down a slope too)
  else
    b.air = true
    b.vy = math.min(PIG.BOULDER_MAX_FALL, b.vy + PIG.BOULDER_GRAVITY * dt)
    local ny = b.y + b.vy * dt
    if floor and ny + r >= floor then ny, b.vy, b.air = floor - r, 0, false end   -- (landed)
    b.x, b.y = nx, ny
  end
  PIG.boulder_strike(p, bag, b)
  return true
end

function PIG.boulder_draw(p, b, sx)
  local scale = sx * PIG.BOULDER_SCALE * (b.grow or 1)
  for _, c in ipairs(b.bits) do
    local fade = math.min(1, 2 * (1 - c.age / (c.life or PIG.CHIP_LIFE)))
    draw_part(p, c.art, c.x, c.y, {angle = c.angle, scale_x = scale * c.scale, scale_y = scale * c.scale,
                                   opacity = fade, depth = PIG.DEPTH + 2})
  end
  PIG.dust_draw(p, b, scale)
  if b.ending then
    local u = math.min(1, b.ending / PIG.PUFF_LIFE)
    if u < 1 then
      for _, f in ipairs(b.puffs) do
        local size = scale * f.size * (0.7 + 0.8 * u)
        draw_part(p, ART.fx.puff, f.x, f.y, {scale_x = size, scale_y = size, opacity = 1 - u * u,
                                             depth = PIG.DEPTH + 1})
      end
    end
    return
  end
  if b.wheel then return PIG.wheel_draw(p, b, sx) end
  -- one picture, spun flat to the screen with its dark side, as the game does (TombaOrangeBossAttack_2.mp4)
  local size = scale * ART.pigbag_orange.boulder_draw
  local shake_x, shake_y = PIG.shake(b, sx)
  local ease_x, ease_y = PIG.ease_offset(b)
  draw_part(p, ART.pigbag_orange.boulder[1], b.x + shake_x + ease_x, b.y + shake_y + ease_y,
            {angle = b.angle % (2 * math.pi), scale_x = size, scale_y = size, depth = PIG.DEPTH + 1})
end

-- v32 the staff effect at the mouth (user test v31: "I want the staff effect to play where the boulder comes out of
-- the bag"; the boss clip 1.4-1.9 s): a glowing ball that swells and dies down, an orange arc swooshing round it
function PIG.staff_draw(p, bag, mouth_x, sx)
  local u = bag.age / PIG.STAFF_TIME
  if u >= 1 then return end
  local glow = sx * (u < 0.3 and 0.4 + 2 * u or 1.0 - 0.8 * (u - 0.3) / 0.7)
  draw_part(p, ART.fx.glow, mouth_x, bag.y, {scale_x = glow, scale_y = glow, blend = "add", depth = PIG.DEPTH + 3})
  local fade = u < 0.7 and 1 or (1 - u) / 0.3
  draw_part(p, ART.fx.arc, mouth_x, bag.y, {angle = -bag.dir * bag.age * PIG.STAFF_ARC_SPIN, scale_x = sx,
                                           scale_y = sx, opacity = fade, blend = "add", depth = PIG.DEPTH + 3})
end

-- the boulder leaves the open orange bag's mouth: up, leaning forward (manifest 64; 59-63 straight up, v31-v58 rolled
-- off along the floor). Cast at a wall, it comes out back towards him, where it has room, and goes straight up
function PIG.roll_out(p, bag, mouth_x, sx)
  local v = hod.vars(p)                                  -- (his rocks this stage, counted alike on every machine)
  if v.rock_count_stage ~= STAGE then v.rock_count_stage, v.rock_count = STAGE, 0 end
  v.rock_count = v.rock_count + 1
  local grow = 1 + PIG.BOULDER_GROW * PIG.level(bag) / PIG.LEVEL_MAX   -- (v42: Lv1 x1 ... Lv9 x1.3)
  local r = ART.pigbag_orange.boulder_size / 2 * PIG.BOULDER_SCALE * grow * sx
  local b = {boulder = true, bounder = true, x = mouth_x + bag.dir * r, y = bag.y, r = r, dir = bag.dir, age = 0,
             angle = 0, vx = bag.dir * PIG.LAUNCH_SPEED * math.sin(PIG.LAUNCH_TILT) * sx,
             vy = -PIG.LAUNCH_SPEED * math.cos(PIG.LAUNCH_TILT) * sx, bounces = 0, bits = {}, grow = grow, key = PIG.next_key(),
             hit_by = {}, lift = 0,   -- (hit_by: which throws have hit it: PIG.knock_by; lift: PIG.LIFT_HIT)
             id = v.rock_count & 3, hits = 0, unsent = 0}   -- (PIG.sync_send: first sent at its first bounce)
  for _ = 1, 6 do                                        -- (6 x half its radius: past the bag, back to him)
    if not HITFX.blocks_at(b.x + bag.dir * r, b.y) then break end
    b.x, b.vx = b.x - bag.dir * r / 2, 0
  end
  local floor = SLIDE.surface(b.x, bag.y + r)
  if floor and floor < b.y + r then b.y = floor - r end
  bag.spores[#bag.spores + 1] = b
end

-- v44 the Lv9 blue bag's spore wheel: a boulder (PIG.boulder_step rolls it) that draws as a ring of balls
function PIG.wheel_out(p, bag, mouth_x, sx)
  local look = ART.pigbag_wheel
  local r = (PIG.WHEEL_R + PIG.WHEEL_TUBE + look.ball_size / 2) * PIG.WHEEL_SCALE * sx   -- (its outer edge)
  local b = {boulder = true, wheel = true, x = mouth_x + bag.dir * r, y = bag.y, r = r, dir = bag.dir, age = 0,
             angle = 0, vy = 0, bounces = 0, bits = {}, grow = 1, key = PIG.next_key(), chips = look.balls, bag = bag}
  local floor = SLIDE.surface(b.x, bag.y + r)
  if floor then b.y = floor - r else b.air = true end
  bag.spores[#bag.spores + 1] = b
  PIG.log(p, "blue Lv9 spore wheel out at %.0f, %.0f", b.x, b.y)
end

-- the wheel's balls: a torus (ring radius WHEEL_R, tube WHEEL_TUBE) turned by its roll in the screen plane, then
-- swayed about the upright axis; nearer balls draw bigger and over farther ones. The two spiky balls ride the ring
-- on opposite sides. (WHEEL_AROUND x WHEEL_ACROSS + 2 draws a frame)
function PIG.wheel_draw(p, b, sx)
  local look = ART.pigbag_wheel
  local scale = sx * PIG.WHEEL_SCALE
  local sway = PIG.WHEEL_SWAY * math.sin(b.age * PIG.WHEEL_SWAY_RATE)
  local cos_s, sin_s = math.cos(sway), math.sin(sway)
  local reach = PIG.WHEEL_R + PIG.WHEEL_TUBE
  local function put(art, around, tube_angle, tube, spin, front)
    local ring = PIG.WHEEL_R + tube * math.cos(tube_angle)
    local a = around - b.angle                     -- (b.angle falls as it rolls right: clockwise on screen)
    local x, y, z = ring * math.cos(a), ring * math.sin(a), tube * math.sin(tube_angle)
    x, z = x * cos_s + z * sin_s, z * cos_s - x * sin_s   -- (z: towards the viewer)
    local near = PIG.WHEEL_EYE / math.max(PIG.WHEEL_EYE * 0.3, PIG.WHEEL_EYE - z)
    local size = scale * near
    draw_part(p, art, b.x + x * scale, b.y + y * scale,
              {angle = spin, scale_x = size, scale_y = size,
               depth = PIG.DEPTH + PIG.WHEEL_DEPTH
                       + (front and PIG.WHEEL_DEPTH_SPAN + 1 or PIG.WHEEL_DEPTH_SPAN * (z + reach) / (2 * reach))})
  end
  for i = 0, PIG.WHEEL_AROUND - 1 do
    local around = i * 2 * math.pi / PIG.WHEEL_AROUND
    for j = 0, PIG.WHEEL_ACROSS - 1 do
      local tube_angle = (j + 0.5 * (i % 2)) * 2 * math.pi / PIG.WHEEL_ACROSS
      put(look.balls[(i + j) % #look.balls + 1], around, tube_angle, PIG.WHEEL_TUBE, 0)
    end
  end
  for k = 0, 1 do   -- (the spiky balls: on the ring, opposite each other, turning with it, over the balls as in the clip)
    put(look.spike, (k + 0.25) * math.pi, 0, 0, -b.angle * 2, true)
  end
end

-- v33 the green bag's meteor: "rise" (a small glowing rock), "turn" (it hangs and swells into the meteor), "fall",
-- "blast". It leaves the open bag's mouth; y0 is the height it started at (below it only platforms let it through).
function PIG.meteor_out(bag, mouth_x)
  bag.spores[#bag.spores + 1] = {meteor = true, phase = "rise", x = mouth_x, y = bag.y, x0 = mouth_x, y0 = bag.y,
                                 dir = bag.dir, age = 0, top = 0, vy = 0, angle = 0, bits = {}, key = PIG.next_key()}
end

-- v42 (user test v41: "should spawn a 2nd meteor from the lava rock that angles itself about 10 degrees more forwards
-- at the max level"): at Lv9, as the meteor starts to fall, a second one leaves the same spot METEOR_TWIN_TILT further
-- forward, with its own blast.
-- v44 (user test v43: "Green bag should be two distinct attacks after splitting into meteors"; v42-v43 the twin skipped
-- the enemies the rock hit on the way up, and both shared key 0 with the rock): at the split both falling meteors
-- start afresh, each with its own key and its own list of enemies hit, so each hits every enemy in its path once.
function PIG.meteor_twin(bag, m)
  m.seen, m.key = {}, PIG.next_key()
  bag.spores[#bag.spores + 1] = {meteor = true, twin = true, phase = "fall", x = m.x, y = m.y, x0 = m.x0, y0 = m.y0,
                                 dir = m.dir, age = m.age, top = m.top, vy = m.vy, angle = m.angle + math.pi / 3,
                                 bits = {}, seen = {}, key = PIG.next_key(),
                                 tilt = PIG.METEOR_TILT + PIG.METEOR_TWIN_TILT, dz = 4}
end

-- what stops the falling meteor below its start height: a block, a slope or a wall (a platform does not)
function PIG.meteor_meets(m, sx)
  local reach = PIG.METEOR_HALF * sx
  local below = cell_at(m.x, m.y + reach)
  return HITFX.blocks_at(m.x, m.y + reach) or SLIDE.is_slope(below) or HITFX.blocks_at(m.x + m.dir * reach, m.y)   -- (v52)
end

function PIG.meteor_blast(p, m, sx, why)
  m.phase, m.ending = "blast", 0
  local chunks = ART.pigbag_green.chunks
  for k = 1, PIG.METEOR_CHUNKS do
    PIG.chip(m, m.x + (hod.rand() - 0.5) * 16 * sx, m.y + (hod.rand() - 0.5) * 16 * sx, chunks[(k - 1) % #chunks + 1],
             1, sx, 0)
  end
  hod.sound("TOMBA_BOULDER", m.x, m.y)   -- (a rock breaking; the clip's own crash sound not found: unverified)
  PIG.log(p, "green meteor blast at %.0f, %.0f after %.2f s (%s)", m.x, m.y, m.age, why)
  if p.is_local == true then
    local power = math.max(1, math.floor(math.abs(m.power or p.atk or 1) * PIG.BLAST_POWER))
    local half = PIG.BLAST_HALF * sx
    -- (v44: a key of its own, so the rock's hit a moment before cannot keep the blast off that enemy; v41-v43 had no
    -- key, which is key 0 and shared the rock's window)
    local strike = hod.strike{owner = p, x = m.x, y = m.y, hw = half, hh = half, power = power, life = 0.05,
                              key = PIG.next_key(), elements = PIG.ELEMENTS.green}
    if strike then PIG.by_strike[strike] = m end
  end
end

function PIG.meteor_step(p, bag, m, dt, sx)
  m.age = m.age + dt
  PIG.chips_step(m, dt)
  if m.phase == "blast" then
    m.ending = m.ending + dt
    return m.ending < math.max(PIG.CHIP_LIFE, PIG.BLAST_TIME)
  end
  if p.is_local == true then m.power = m.power or hod.skill_power(p, "subweapon", PIG.green.index, bag.level) end
  if m.phase == "rise" then
    local u = math.min(1, m.age / PIG.RISE_TIME)
    local ease = 1 - (1 - u) * (1 - u)             -- (slowing to the top)
    m.x = m.x0 + m.dir * PIG.RISE_DRIFT * sx * ease
    m.y = m.y0 - PIG.RISE_HEIGHT * sx * ease
    m.angle = m.angle + m.dir * PIG.METEOR_SPIN * dt
    if u >= 1 then m.phase = "turn" end
  elseif m.phase == "turn" then
    m.top = m.top + dt
    if m.top >= PIG.METEOR_TURN then
      m.phase, m.vy = "fall", PIG.METEOR_FALL0 * sx
      if not m.twin and PIG.level(bag) >= PIG.LEVEL_MAX then PIG.meteor_twin(bag, m) end
    end
  else
    m.vy = math.min(PIG.METEOR_MAX_FALL * sx, m.vy + PIG.METEOR_GRAVITY * sx * dt)
    m.x = m.x + m.dir * m.vy * math.tan(m.tilt or PIG.METEOR_TILT) * dt
    m.y = m.y + m.vy * dt
    m.angle = m.angle + m.dir * PIG.METEOR_SPIN * dt
    -- above its start height it goes through walls and ceilings; from there down it blows up on anything but a
    -- platform
    if m.y >= m.y0 and PIG.meteor_meets(m, sx) then
      PIG.meteor_blast(p, m, sx, "landed")
      return true
    end
  end
  if m.age >= PIG.METEOR_LIFE then
    PIG.meteor_blast(p, m, sx, "timed out")
    return true
  end
  if p.is_local == true then   -- (one hit box from the bag to the crash: each enemy once)
    local half = PIG.METEOR_HALF * sx
    PIG.pierce(p, m, m.x, m.y, half, half, math.max(1, math.floor(math.abs(m.power or p.atk or 1) * PIG.BODY_POWER)),
               PIG.ELEMENTS.green)
  end
  return true
end

function PIG.meteor_draw(p, m, sx)
  local dz = m.dz or 0   -- (v42: the Lv9 twin draws a few steps over the first, so the two never tie)
  for _, c in ipairs(m.bits) do
    local fade = math.min(1, 2 * (1 - c.age / PIG.CHIP_LIFE))
    draw_part(p, c.art, c.x, c.y, {angle = c.angle, scale_x = sx * c.scale, scale_y = sx * c.scale, opacity = fade,
                                   depth = PIG.DEPTH + 2 + dz})
  end
  if m.phase == "blast" then
    local u = m.ending / PIG.BLAST_TIME
    if u < 1 then
      local glow = sx * (1.5 + 4 * u)
      draw_part(p, ART.fx.glow, m.x, m.y, {scale_x = glow, scale_y = glow, opacity = 1 - u, tint = PIG.BLAST_TINT,
                                           blend = "add", depth = PIG.DEPTH + 3 + dz})
      local ring = sx * (0.6 + 2.6 * u)
      draw_part(p, ART.fx.ring, m.x, m.y, {scale_x = ring, scale_y = ring, opacity = 1 - u,
                                           tint = PIG.BLAST_RING_TINT, blend = "add", depth = PIG.DEPTH + 3 + dz})
    end
    return
  end
  local look = ART.pigbag_green
  local size = PIG.METEOR_SCALE
  if m.phase == "rise" then
    size = PIG.RISE_SCALE
  elseif m.phase == "turn" then
    local u = math.min(1, m.top / PIG.METEOR_TURN)
    size = PIG.RISE_SCALE + (PIG.METEOR_SCALE - PIG.RISE_SCALE) * u
  end
  local s = sx * size
  if m.phase == "rise" then                       -- (the red glow round the small rock, pulsing)
    local glow = s * (1.6 + 0.3 * math.sin(m.age * 20))
    draw_part(p, ART.fx.glow, m.x, m.y, {scale_x = glow, scale_y = glow, tint = PIG.RISE_GLOW, blend = "add",
                                         depth = PIG.DEPTH + 1 + dz})
  else
    local flame = look.flame[math.floor(m.age * PIG.FLAME_FPS) % #look.flame + 1]
    -- (v35: the flame's tail, up in its art, leans back along the tilted path; it tips over while the meteor swells.
    -- A + angle turns counter-clockwise on screen (draw_angle), so + leans the tail back when he faces right)
    local lean = m.phase == "turn" and math.min(1, m.top / PIG.METEOR_TURN) or 1
    draw_part(p, flame, m.x, m.y, {angle = m.dir * (m.tilt or PIG.METEOR_TILT) * lean, scale_x = s, scale_y = s,
                                   opacity = m.phase == "turn" and size or nil, depth = PIG.DEPTH + 1 + dz})
  end
  local frames = look.rock
  local step = 2 * math.pi / #frames
  local turn = m.angle % (2 * math.pi)
  local k = math.floor(turn / step)
  local residue = turn - k * step
  k = k % #frames
  draw_part(p, frames[k + 1], m.x, m.y, {angle = residue, scale_x = s, scale_y = s, depth = PIG.DEPTH + 2 + dz})
end

-- v36 the yellow bag's seashell: out of the open bag's mouth, straight ahead, slow then faster, a bubble trail behind
-- it; at a wall or the end of its life it bursts into a small blue puff (v36-v40 on a hit too; v41 it goes on)
function PIG.shell_out(bag, mouth_x)
  local k = math.max(0, (bag.shot or 1) - 1)   -- (0 = the first shell of the cast)
  bag.spores[#bag.spores + 1] = {shell = true, x = mouth_x, y = bag.y, dir = bag.dir, age = 0, v = 0, run = 0,
                                 trail = 0, bubbles = {}, pace = math.max(PIG.SHELL_PACE_MIN, 1 - PIG.SHELL_SLOWER * k),
                                 dz = 4 * k, key = PIG.next_key()}
end

function PIG.shell_pop(p, s, why)
  s.ending = 0
  hod.sound("TOMBA_BOULDER", s.x, s.y)   -- (no puff sound found in the clip's set yet: unverified)
  -- (the thrower's machine: strikes made at enemies and hits the game confirmed)
  PIG.log(p, "yellow shell burst at %.0f, %.0f after %.2f s, %.0f px/s (%s), %d strikes, %d hits, %d guards", s.x, s.y,
          s.age, s.v, why, s.strikes or 0, s.hits or 0, s.guards or 0)
end

function PIG.shell_step(p, bag, s, dt, sx)
  s.age = s.age + dt
  for _, b in ipairs(s.bubbles) do
    b.age = b.age + dt
    b.y = b.y - PIG.BUBBLE_RISE * sx * dt
  end
  local bubbles = {}
  for _, b in ipairs(s.bubbles) do if b.age < PIG.BUBBLE_LIFE then bubbles[#bubbles + 1] = b end end
  s.bubbles = bubbles
  if s.ending then
    s.ending = s.ending + dt
    return s.ending < math.max(PIG.SHELL_PUFF_TIME, PIG.BUBBLE_LIFE)
  end
  s.v = math.min(PIG.SHELL_MAX, (s.pace or 1) * (PIG.SHELL_SPEED0 + PIG.SHELL_ACCEL * s.age))
  local step = s.v * sx * dt
  s.x = s.x + s.dir * step
  s.run = s.run + step
  s.trail = s.trail + step
  local tail = s.x - s.dir * PIG.SHELL_HALF_W * sx
  while s.trail >= PIG.BUBBLE_EVERY * sx and #s.bubbles < PIG.BUBBLE_MAX do   -- (one bubble per BUBBLE_EVERY px run)
    s.trail = s.trail - PIG.BUBBLE_EVERY * sx
    s.bubbles[#s.bubbles + 1] = {x = tail + (hod.rand() - 0.5) * 6 * sx, y = s.y + (hod.rand() - 0.5) * 12 * sx,
                                 age = 0, size = hod.rand_int(1, #ART.pigbag_yellow.bubbles),
                                 wobble = hod.rand() * 2 * math.pi}
  end
  if s.trail >= PIG.BUBBLE_EVERY * sx then s.trail = 0 end
  local front = s.x + s.dir * PIG.SHELL_HALF_W * sx
  if HITFX.blocks_at(front, s.y) then                -- (v52: platforms and slopes let the shell through)
    PIG.shell_pop(p, s, "wall")
  elseif s.run >= PIG.SHELL_RUN * sx or s.age >= PIG.SHELL_LIFE then
    PIG.shell_pop(p, s, "timed out")
  else
    local hw, hh = PIG.SHELL_HALF_W * sx, PIG.SHELL_HALF_H * sx
    if p.is_local == true then
      s.power = s.power or hod.skill_power(p, "subweapon", PIG.yellow.index, bag.level)
      PIG.pierce(p, s, s.x, s.y, hw, hh,
                 math.max(1, math.floor(math.abs(s.power or p.atk or 1) * PIG.SHELL_POWER)), PIG.ELEMENTS.yellow)
    end
  end
  return true
end

function PIG.shell_draw(p, s, sx)
  local look = ART.pigbag_yellow
  for _, b in ipairs(s.bubbles) do
    local fade = 1 - b.age / PIG.BUBBLE_LIFE
    draw_part(p, look.bubbles[b.size], b.x + math.sin(b.wobble + b.age * PIG.BUBBLE_WOBBLE) * 2 * sx, b.y,
              {scale_x = sx, scale_y = sx, opacity = fade, depth = PIG.DEPTH + 1 + (s.dz or 0)})
  end
  if s.ending then
    local u = s.ending / PIG.SHELL_PUFF_TIME
    if u < 1 then
      local frame = look.puffs[math.min(#look.puffs, math.floor(u * #look.puffs) + 1)]
      draw_part(p, frame, s.x, s.y, {scale_x = sx, scale_y = sx, opacity = 1 - u * u, depth = PIG.DEPTH + 3 + (s.dz or 0)})
    end
    return
  end
  -- (it spins at a steady SHELL_SPIN_FPS, as in the clip, so the opening comes round even while it is slow; it grows
  -- out of the mouth over SHELL_GROW s)
  local frame = look.shell[math.floor(s.age * PIG.SHELL_SPIN_FPS) % #look.shell + 1]
  local size = sx * PIG.SHELL_SCALE * (0.5 + 0.5 * math.min(1, s.age / PIG.SHELL_GROW))
  draw_part(p, frame, s.x, s.y, {flip = s.dir < 0, scale_x = size, scale_y = size,
                                 depth = PIG.DEPTH + 2 + (s.dz or 0)})
end

-- the pig bag's actors ----------------------------------------------------------------------------------------------
-- v41: the cast level, 0 (Lv1) to LEVEL_MAX (Lv9)
function PIG.level(bag)
  local level = type(bag.level) == "number" and math.floor(bag.level) or 0
  return math.max(0, math.min(PIG.LEVEL_MAX, level))
end

-- v44: the next shot's hod.strike key, KEY_FIRST..KEY_LAST in turn (see KEY_FIRST). A key comes round again after
-- 120 shots, by when its shot is long gone (one Lv9 blue cast takes 12)
function PIG.next_key()
  local key = (PIG.key_at or PIG.KEY_LAST) + 1
  if key > PIG.KEY_LAST then key = PIG.KEY_FIRST end
  PIG.key_at = key
  return key
end

-- v41: a shot that goes through enemies and hits each one once (the yellow shells, the green rock): the enemies whose
-- boxes meet its box this tick (HoD Tools hod.enemy_boxes, those the game registered in the last 100 ms) that it has
-- not hit yet get one strike each aimed at them (`target`: re-centred on that enemy's box, so it lands even if the shot
-- moved on). v44: the shot's own key (PIG.next_key), so another shell of the same line still hits that enemy (v41-v43
-- had no key: all shared key 0's 1 s window, and only the first landed). The thrower's machine only (the caller checks
-- p.is_local).
-- manifest 70 (user test 69: "If the first hits, the second misses for no reason. Shooting through a guard seems to just
-- remove the hitbox altogether"): an enemy counted as hit as soon as a strike was made at it, whether or not the game
-- took it, and a guarding box counted too. Now as the boomerangs since v55 (rang_strike): hit only once the game
-- confirms it (HITFX.confirm); until then a strike is made again every PIERCE_RETRY while the shot meets it.
-- A guarding box is not aimed at: with no open box there the shot strikes the place (candle_strike), which makes the
-- game's guard reaction as the blue spores' strikes do.
-- manifest 71 (user 2026-12-19: "the only bag that should burst on hit is the blue bag. Everything else should count the
-- hit but keep going"): the shot flies on through a guard. A guard it meets alone is its one hit on that enemy, so it
-- does not hurt him from behind his shield.
function PIG.pierce(p, shot, x, y, hw, hh, power, elements)
  shot.seen, shot.tried = shot.seen or {}, shot.tried or {}
  shot.key = shot.key or PIG.next_key()
  local boxes = hod.enemy_boxes{x = x, y = y, hw = hw, hh = hh} or {}
  -- manifest 45 (user test 2026-12-14c: every subweapon breaks candles but the yellow bag): these strikes are all aimed
  -- (target = e), so a shell never met a candle; where it meets no enemy it also strikes the place
  local open = false
  for _, box in ipairs(boxes) do open = open or not box.guard end
  if not open then
    HITFX.candle_strike(p, shot, x, y, hw, hh, power, elements)
    for _, box in ipairs(boxes) do   -- (all guards here)
      if box.enemy and not shot.seen[box.enemy] then
        shot.seen[box.enemy] = true
        shot.guards = (shot.guards or 0) + 1
      end
    end
  end
  for _, box in ipairs(boxes) do
    local e = box.enemy
    if e and not box.guard and not shot.seen[e] and (shot.tried[e] or -1) <= shot.age then
      shot.tried[e] = shot.age + PIG.PIERCE_RETRY
      shot.strikes = (shot.strikes or 0) + 1
      local strike = hod.strike{owner = p, x = x, y = y, hw = hw, hh = hh, power = power, life = 0.1, target = e,
                                key = shot.key, ["repeat"] = PIG.PIERCE_REPEAT, elements = elements}
      if strike then
        PIG.by_strike[strike] = shot
        HITFX.confirm[strike] = {seen = shot.seen, enemy = e, tick = HITFX.tick}
      end
    end
  end
end

-- manifest 68: does a blue spore's box meet a guard and nothing that can be hurt? (every machine)
function PIG.guarded(x, y, hw, hh)
  local guarded = false
  for _, box in ipairs(hod.enemy_boxes{x = x, y = y, hw = hw, hh = hh} or {}) do
    if not box.guard then return false end
    guarded = true
  end
  return guarded
end

function PIG.log(p, fmt, ...)
  local v = hod.vars(p)
  if v.pig_log_stage ~= STAGE then v.pig_log_stage, v.pig_log = STAGE, 0 end
  if v.pig_log >= PIG.LOG_LINES then return end
  v.pig_log = v.pig_log + 1
  hod.log("info", "tomba pig bag: " .. string.format(fmt, ...))
end

-- the cast reached its throw frame (every machine that ran it): a bag in front of him, facing his way
function PIG.cast(p, kind, index, level, x, y, dir)
  local list = PIG.bags[p] or {}
  PIG.bags[p] = list
  -- (v37, user test v36: no cap on bags out at once. v24-v36 had MAX_BAGS 2 and returned here, after the game had
  -- already spent the MP: a cast that took MP and made nothing. HoD Tools allows 512 draws a frame and 768 strikes
  -- per mod: bh_drawlist.h kMaxDraws, bh_strike.h kStrikesPerMod)
  local sx = p.scale_x or 1
  dir = (dir == 1) and 1 or -1
  local ahead = PIG.BAG_AHEAD - PIG.BAG_BACK * ART.pigbag.closed_width * PIG.BAG_SCALE
  local orange = PIG.orange.index ~= nil and index == PIG.orange.index
  local green = PIG.green.index ~= nil and index == PIG.green.index
  local yellow = PIG.yellow.index ~= nil and index == PIG.yellow.index
  list[#list + 1] = {x = x + dir * ahead * sx, y = y, dir = dir, level = level, age = 0, shot = 0,
                     spores = {}, orange = orange, green = green, yellow = yellow,
                     single = orange or green or yellow}   -- (single: shots from ROLL_AT, not the blue bag's spores)
  local bag = list[#list]
  if yellow then
    bag.shots = PIG.SHELLS0 + math.floor(PIG.level(bag) / PIG.SHELL_LEVELS)
    -- (v44: out until a little after its last shell leaves, so no shell comes out of a faded bag)
    bag.life = math.max(PIG.BAG_LIFE, PIG.ROLL_AT + (bag.shots - 1) * PIG.SHELL_GAP + 0.15)
  elseif bag.single then bag.shots = 1
  else
    bag.shots = PIG.SPORES0 + PIG.level(bag)
    bag.gap = math.min(PIG.SHOT_GAP, PIG.SHOT_WINDOW / math.max(1, bag.shots - 1))
    bag.wheel_due = PIG.level(bag) >= PIG.LEVEL_MAX and ART.pigbag_wheel ~= nil   -- (v44: Lv9 adds the wheel)
  end
  EVOLVE.note(p, level)                                     -- (v38: a Lv9 cast evolves the blackjack)
  PIG.log(p, "%s cast at %.0f, %.0f facing %d, level %s, %d shot(s)",
          yellow and "yellow" or green and "green" or orange and "orange" or "blue", x, y, dir, tostring(level),
          bag.shots)
  -- the pigs' cast sound on every bag (v32 orange; v33, user test v32: "blue pig bag attack should also get the same
  -- casting SFX. Turns out all the pigs use that same SFX so use it for the other bags")
  hod.sound("TOMBA_STAFF", x, y)
end
if PIG.index then
  hod.on("cast_fire", PIG.cast, {filter = {kind = "subweapon", index = PIG.index}})
end
if PIG.orange.index then
  hod.on("cast_fire", PIG.cast, {filter = {kind = "subweapon", index = PIG.orange.index}})
end
if PIG.green.index then
  hod.on("cast_fire", PIG.cast, {filter = {kind = "subweapon", index = PIG.green.index}})
end
if PIG.yellow.index then
  hod.on("cast_fire", PIG.cast, {filter = {kind = "subweapon", index = PIG.yellow.index}})
end

-- a strike of a ball hit (the thrower's machine only): mastery, and that ball bursts
hod.on("hit", function(attacker, target, hp, elements, strike)
  HITFX.on_hit(strike)
  local ball = strike and PIG.by_strike[strike]
  if not ball then return end
  PIG.by_strike[strike] = nil
  ball.hits = (ball.hits or 0) + 1                          -- (for the yellow shell's log line)
  -- (a spore bursts; a boulder, a meteor and (v41) a shell go on)
  if not (ball.shell or ball.meteor or ball.boulder) then ball.hit = true end
  local index = (ball.wheel and PIG.index) or (ball.shell and PIG.yellow.index) or (ball.meteor and PIG.green.index)
                or (ball.boulder and PIG.orange.index) or PIG.index
  local bag = ball.bag                                      -- (the blue bag's spores and wheel: MASTERY_A_CAST)
  if bag then
    bag.paid = (bag.paid or 0) + 1
    local cap = PIG.MASTERY_A_CAST[PIG.level(bag)]
    if cap and bag.paid > cap then return end
  end
  if attacker and attacker.is_local and index then hod.add_mastery(attacker, "subweapon", index, 1) end
end)

-- the burst: PIG.DROPS droplets of the spore's colour flying apart from where it was
function PIG.burst(ball, sx)   -- (a PIG field: the chunk is at Lua's 200-local cap)
  local turn = hod.rand() * 2 * math.pi
  ball.drops = {}
  for k = 1, PIG.DROPS do
    local a = turn + (k - 1) * 2 * math.pi / PIG.DROPS + (hod.rand() - 0.5) * 0.8
    local v = (PIG.DROP_SPEED_MIN + hod.rand() * (PIG.DROP_SPEED_MAX - PIG.DROP_SPEED_MIN)) * sx
    ball.drops[k] = {x = ball.x, y = ball.y, vx = math.cos(a) * v, vy = math.sin(a) * v}
  end
  ball.ending = 0
end

local function pig_spore_step(p, bag, ball, dt, sx)
  ball.age = ball.age + dt
  if ball.ending then
    ball.ending = ball.ending + dt
    for _, d in ipairs(ball.drops) do d.x, d.y = d.x + d.vx * dt, d.y + d.vy * dt end
    return ball.ending < PIG.DROP_LIFE
  end
  ball.x = ball.x + ball.vx * PIG.SPORE_SPEED * sx * dt
  ball.y = ball.y + ball.vy * PIG.SPORE_SPEED * sx * dt
  local half = PIG.SPORE_HALF * sx
  if ball.hit or ball.age >= PIG.SPORE_LIFE
     or (function(x, y) return HITFX.blocks_at(x, y) or SLIDE.is_slope(cell_at(x, y)) end)(ball.x + ball.vx * half, ball.y + ball.vy * half) then
    -- (its leading edge: a wall or a slope; v52: platforms let it through)
    PIG.burst(ball, sx)
    return true
  end
  if p.is_local == true then
    ball.power = ball.power or hod.skill_power(p, "subweapon", PIG.index, bag.level)
    local power = math.max(1, math.floor(math.abs(ball.power or p.atk or 1) * PIG.POWER_FACTOR))
    local strike = hod.strike{owner = p, x = ball.x, y = ball.y, hw = half, hh = half, power = power, life = 0.05,
                              key = ball.key, ["repeat"] = PIG.REPEAT, elements = PIG.ELEMENTS.blue}
    if strike then PIG.by_strike[strike] = ball end
  end
  -- manifest 68 (user 2026-12-18: the spores "are hitting passed enemies when they're guarding"): a guarded hit does no
  -- damage, so no "hit" event bursts the spore. On a guard alone it bursts next tick, on every machine (this tick's
  -- strike still makes the game's guard reaction); a box that can be hurt under it is left to the hit itself.
  if PIG.guarded(ball.x, ball.y, half, half) then ball.hit = true end
  return true
end

-- one shot: the launch flash at the mouth, then the spore, swelling out of the mouth; at its end its droplets
local function pig_draw_spore(p, bag, ball, sx)
  if ball.age < PIG.FLASH_TIME then
    local f = PIG.FLASH_SCALE * sx * (1 - ball.age / PIG.FLASH_TIME)
    draw_part(p, ART.pigbag.flash, ball.mouth_x, ball.mouth_y, {scale_x = f, scale_y = f, blend = "add",
                                                                depth = PIG.DEPTH + PIG.SPORE_FLASH_DEPTH})
  end
  local depth = ball.depth or PIG.DEPTH + 1
  if ball.ending then
    local left = PIG.DROP_LIFE - ball.ending
    local size = sx * math.min(1, left / PIG.DROP_SHRINK)
    for i, d in ipairs(ball.drops) do   -- (one spore's droplets: a tenth of a step apart, so they never tie either)
      draw_part(p, ART.pigbag.drops[ball.colour], d.x, d.y, {scale_x = size, scale_y = size,
                                                             depth = depth + 1 + 0.1 * (i % 10)})
    end
    return
  end
  local size = PIG.SPORE_GROW_FROM + (1 - PIG.SPORE_GROW_FROM) * math.min(1, ball.age / PIG.SPORE_GROW)
  draw_part(p, ART.pigbag.spores[ball.colour], ball.x, ball.y,
            {scale_x = sx * size, scale_y = sx * size, depth = depth})
end

-- every bag of this player and its balls: open, shoot, fly, hit, draw (every machine; strikes on his own only)
function PIG.update(p, dt)
  local list = PIG.bags[p]
  if not list or #list == 0 then return end
  local sx = p.scale_x or 1
  local keep = {}
  for _, bag in ipairs(list) do
    bag.age = bag.age + dt
    local scale = PIG.BAG_SCALE * sx
    local mouth_x = bag.x - bag.dir * ART.pigbag.mouth_x * scale   -- (the art faces left: mouth_x < 0 is ahead)
    -- (v41: the yellow bag's shells leave SHELL_GAP apart, in one line)
    while bag.single and bag.shot < bag.shots and bag.age >= PIG.ROLL_AT + bag.shot * PIG.SHELL_GAP do
      bag.shot = bag.shot + 1
      if bag.yellow then PIG.shell_out(bag, mouth_x)
      elseif bag.green then PIG.meteor_out(bag, mouth_x) else PIG.roll_out(p, bag, mouth_x, sx) end
    end
    while not bag.single and bag.shot < bag.shots and bag.age >= PIG.SHOT_FIRST + bag.shot * bag.gap do
      bag.shot = bag.shot + 1
      local room = math.max(0, PIG.SHOT_Y_ROOM * ART.pigbag.open_height - PIG.SPORE_SIZE / 2) * scale
      local y0 = bag.y + (hod.rand() * 2 - 1) * room
      local a = (hod.rand() * 2 - 1) * PIG.SHOT_ANGLE
      local colour = hod.rand_int(1, PIG.SPORE_COLOURS - (bag.colour and 1 or 0))
      if bag.colour and colour >= bag.colour then colour = colour + 1 end   -- (never the previous shot's colour)
      bag.colour = colour
      -- (v42: each spore its own depth step, so overlapping spores never tie: user, v41 "Blue's spores do a lot of
      -- Z-fighting at max level")
      PIG.spore_serial = (PIG.spore_serial or 0) + 1
      bag.spores[#bag.spores + 1] = {x = mouth_x, y = y0, mouth_x = mouth_x, mouth_y = y0, age = 0,
                                     vx = bag.dir * math.cos(a), vy = math.sin(a), colour = colour, key = PIG.next_key(),
                                     bag = bag, depth = PIG.DEPTH + PIG.SPORE_DEPTH0 + 2 * (PIG.spore_serial % PIG.SPORE_DEPTHS)}
    end
    if bag.wheel_due and bag.age >= PIG.ROLL_AT then   -- (v44: the Lv9 wheel rolls out under the spores)
      bag.wheel_due = nil
      PIG.wheel_out(p, bag, mouth_x, sx)
    end
    local balls = {}
    for _, ball in ipairs(bag.spores) do
      local alive
      if ball.shell then alive = PIG.shell_step(p, bag, ball, dt, sx)
      elseif ball.meteor then alive = PIG.meteor_step(p, bag, ball, dt, sx)
      elseif ball.bounder then alive = PIG.bounder_step(p, bag, ball, dt, sx)
      elseif ball.boulder then alive = PIG.boulder_step(p, bag, ball, dt, sx)
      else alive = pig_spore_step(p, bag, ball, dt, sx) end
      if alive then balls[#balls + 1] = ball end
    end
    bag.spores = balls
    -- the bag: grows in closed, opens, fades once its balls are out
    local grow = math.min(1, bag.age / PIG.POP_TIME)
    local s = scale * (PIG.POP_FROM + (1 - PIG.POP_FROM) * grow)
    local life = bag.life or PIG.BAG_LIFE
    local fade = bag.age > life and math.max(0, 1 - (bag.age - life) / PIG.BAG_FADE) or 1
    if fade > 0 then
      local look = bag.yellow and ART.pigbag_yellow or bag.green and ART.pigbag_green
                   or bag.orange and ART.pigbag_orange or ART.pigbag
      local frame = bag.age < PIG.OPEN_AT and look.closed or look.open
      draw_part(p, frame, bag.x, bag.y, {flip = bag.dir > 0, scale_x = s, scale_y = s,
                                         opacity = fade < 1 and fade or nil, depth = PIG.DEPTH})
    end
    if bag.single then PIG.staff_draw(p, bag, mouth_x, sx) end
    for _, ball in ipairs(bag.spores) do
      if ball.shell then PIG.shell_draw(p, ball, sx)
      elseif ball.meteor then PIG.meteor_draw(p, ball, sx)
      elseif ball.boulder then PIG.boulder_draw(p, ball, sx) else pig_draw_spore(p, bag, ball, sx) end
    end
    if fade > 0 or #bag.spores > 0 then keep[#keep + 1] = bag end
  end
  PIG.bags[p] = keep
  if #keep == 0 and p.is_local == true then PIG.by_strike = {} end   -- (his balls are all gone: their strikes too)
end

-- ---- v35 the dive kick's landing (user: "His dive kick should use animation frame 47 and the landing for it should
-- be 43"). The kick itself is the game's (Simon's anims 8 / 9 show 47: make_tomba_mod DIVE_ANIMS). Simon has no
-- landing of his own after it, so when a kick's frames give way on the ground the script shows ART.dive.land for
-- the landing (v36 below), ending early if he leaves the ground, the game's state changes (he walks, jumps, is hit) or a weapon,
-- the grapple or a slide starts.
-- v36 (user test v35: "he does the crouching frame after standing back up for a moment"; log: he lands in state 19
-- or 20, whose frame is the idle one, and a dive kick is down + attack, so the game then crouches him while down is
-- still held, crouch frame 50): the landing pose now lasts as long as the game's landing state, and goes on over the
-- crouch that follows it (state 7 / ART.dive.crouch), at most MAX_TICKS; any other state (walk, jump, hit) ends it.
local DIVE = {
  MAX_TICKS = 45,        -- ... and at most (held down longer, he is crouching: the game's crouch shows)
  STATE_CROUCH = 7,      -- (charhost simon.json "native": 7 crouch)
  LOG_LINES = 60,         -- capped log per stage: each landing's state (to see which state the game lands him in)
  -- manifest 49, the heavy landing (user test 48; manifest 48 put it on the game's anim 6, which never played it):
  -- after a fall of HEAVY_FALL_PX or more, 134 (the squat) at once for HEAVY_SQUAT_TICKS, then 135 (rising) for
  -- HEAVY_RISE_TICKS, then the game's own frame (idle). A walk, jump, crouch, hit or weapon ends it early.
  HEAVY_FALL_PX = 112,      -- art px from the top of the fall to the floor: 7 cells, above a ground jump's fall
                            -- (about 73-85 px in game logs; a guess, tune from the "tomba heavy landing" lines)
  HEAVY_SQUAT_TICKS = 10,   -- (a guess)
  HEAVY_RISE_TICKS = 6,     -- (a guess)
  -- manifest 50 (user test 49: "he still flickers for a single frame in the crouched position afterwards"): the
  -- game's own landing (state 17/18, or a crouch frame 55/56) can outlast squat + rise by a tick or more, and its
  -- crouch frame showed. Past squat + rise, 135 stays up while the game is still landing (not standing: state 1 with
  -- a stand frame), at most HEAVY_MAX_TICKS in all. Each end is logged (capped) with the state and frame it ended on.
  HEAVY_MAX_TICKS = 40,
  HEAVY_LOG_MIN_PX = 32,    -- landings from at least this high are logged (2 cells: not every step off a slope)
  HEAVY_LOG_LINES = 60,     -- capped log per stage
  -- the game's states a heavy landing shows over (charhost simon.json: 1 stand, 15 fall (its first grounded tick),
  -- 17/18 landing, 19/20 landing after a dive kick or knock-back)
  HEAVY_STATES = {[1] = true, [15] = true, [17] = true, [18] = true, [19] = true, [20] = true},
}

-- manifest 49: each tick (every machine: it reads his position, grounded flag and state): the heavy landing's pose,
-- or nil. The fall is measured from the highest point since he last stood or hung on the rope.
function DIVE.heavy(p, s)
  local st = hod.get(p, "state")
  local grounded = hod.get(p, "grounded") == true
  local y = p.feet_y
  local hanging = s.grapple.phase == "hang" or s.grapple.phase == "land"
  local busy = s.phase or s.grapple.phase or s.slide or s.dive_land or (st and st >= STATE_HURT_FIRST)
  if hanging or not y then
    s.heavy_top, s.heavy = nil, nil
    return nil
  end
  if not grounded then
    s.heavy_top, s.heavy = math.min(s.heavy_top or y, y), nil
    return nil
  end
  local h = s.heavy
  if h then
    h.ticks = h.ticks + 1
    local frame = p.body and p.body.frame
    local still_landing = (st ~= 1 and st ~= 15) or (frame and DIVE.crouch_frame(frame))
    local over = h.ticks > DIVE.HEAVY_SQUAT_TICKS + DIVE.HEAVY_RISE_TICKS and not still_landing
    if over or h.ticks > DIVE.HEAVY_MAX_TICKS or busy or not DIVE.HEAVY_STATES[st] then
      s.heavy = nil
      if p.is_local == true then
        local v = hod.vars(p)
        if (v.heavy_end_log or 0) < DIVE.HEAVY_LOG_LINES then
          v.heavy_end_log = (v.heavy_end_log or 0) + 1
          hod.log("info", string.format("tomba heavy landing end: tick %d, state %s, frame %s: %s", h.ticks,
                                        tostring(st), tostring(frame), over and "stood up" or
                                        (h.ticks > DIVE.HEAVY_MAX_TICKS and "max ticks" or (busy and "busy" or "state"))))
        end
      end
      return nil
    end
    return h.ticks <= DIVE.HEAVY_SQUAT_TICKS and ART.heavy.squat or ART.heavy.rise
  end
  local top = s.heavy_top
  s.heavy_top = nil
  if not top then return nil end
  local fall = y - top
  local heavy = fall >= DIVE.HEAVY_FALL_PX * (p.scale_y or 1) and not busy and DIVE.HEAVY_STATES[st] == true
  if p.is_local == true and fall >= DIVE.HEAVY_LOG_MIN_PX then
    local v = hod.vars(p)
    if v.heavy_log_stage ~= STAGE then v.heavy_log_stage, v.heavy_log, v.heavy_end_log = STAGE, 0, 0 end
    if v.heavy_log < DIVE.HEAVY_LOG_LINES then
      v.heavy_log = v.heavy_log + 1
      hod.log("info", string.format("tomba heavy landing: fall %.0f px (heavy from %d), state %s, frame %s: %s",
                                    fall, DIVE.HEAVY_FALL_PX, tostring(st), tostring(p.body and p.body.frame),
                                    heavy and "plays 134/135" or (busy and "busy" or "light")))
    end
  end
  if not heavy then return nil end
  s.heavy = {ticks = 1}
  return ART.heavy.squat
end

-- manifest 59: what he does standing about (user 2026-12-16, TombaIdleAndLaugh.mp4, 60 fps, matched frame by frame with
-- work/v59/match_idle_laugh.py): {bank frame (the key of ART.rest), ticks}
DIVE.REST = {
  IDLE_AFTER = 7,         -- s he stands still first (user test 59: "maybe 7s"; 10 before)
  SIT = {{269, 6}, {270, 6}},   -- he sits down (the clip starts with him seated: these ticks are a guess)
  -- the nod, over and over (the clip: 136 ticks; 272 is 271's picture one px lower; 273 never shows; 276 and 277 are
  -- 270's and 269's pictures, the getting up, which the clip does not show either: any button ends the idle at once)
  NOD = {{271, 48}, {272, 6}, {274, 6}, {275, 64}, {274, 6}, {272, 6}},
  LAUGH = {{190, 4}, {191, 4}},
  LAUGH_TICKS = 41,       -- (the clip: five pairs and one tick; one laugh a push of the stick)
  -- manifest 60 (user test 59: "Taunt never happens no matter how long I hold UP ... it doesn't feel like anything is
  -- *going* to happen while holding up, make him do frame 105 until the laugh happens"). Every character has a state
  -- of its own while up is held, 33 (HoD Tools' player state list); 59 only laughed in state 1, so never.
  STATES = {[1] = true, [33] = true},   -- standing, standing with up held
  UP_STATE = 33,
  WAIT = 105,             -- the bank frame while up is held, ...
  WAIT_AFTER = 4 / 60,    -- ... from this many s on, so up + a weapon does not flash it
  UP_HOLD = 1,            -- s up is held, with nothing else going on, before he laughs (our pick: tune by feel)
  STILL = 0.5,            -- px he may move in a tick and still stand still
  LOG_LINES = 20,         -- capped log per stage
}

-- the bank frame of a looping list at a tick
function DIVE.step_of(list, ticks)
  local all = 0
  for _, e in ipairs(list) do all = all + e[2] end
  ticks = ticks % all
  for _, e in ipairs(list) do
    if ticks < e[2] then return e[1] end
    ticks = ticks - e[2]
  end
  return list[1][1]
end

function DIVE.rest_log(p, fmt, ...)
  if p.is_local ~= true then return end
  local v = hod.vars(p)
  if v.rest_log_stage ~= STAGE then v.rest_log_stage, v.rest_log = STAGE, 0 end
  if v.rest_log >= DIVE.REST.LOG_LINES then return end
  v.rest_log = v.rest_log + 1
  hod.log("info", "tomba rest: " .. string.format(fmt, ...))
end

-- each tick (every machine: a copy stands still when his player does; the laugh comes by message, NET.LAUGH): the
-- pose to show, or nil. busy: another pose of the script's is up.
function DIVE.rest(p, s, own, dt, busy)
  local R = DIVE.REST
  local r = s.rest
  if not r then r = {t = 0, up = 0} s.rest = r end
  local st, x = hod.get(p, "state"), p.feet_x
  local moved = not x or not r.x or math.abs(x - r.x) > R.STILL
  r.x = x
  local stands = R.STATES[st] and hod.get(p, "grounded") and not busy and not s.phase and not s.grapple.phase
                 and not s.grapple.flight and not s.slide and not moved
  local held = own and (s.held or 0) & (DIRS | JUMP | ATTACK | GRAPPLE_BUTTON | WEAPON_BUTTON) or 0
  local up = held == UP or (not own and st == R.UP_STATE)   -- (a copy: his player's state says so)
  if not up then
    r.up, r.up_done, r.refused = 0, nil, nil
  elseif not stands then                                 -- (an aim, the grapple, a landing: it counts from 0 after it)
    r.up = 0
    r.refused = (r.refused or 0) + dt
    if r.refused >= R.UP_HOLD and r.refused - dt < R.UP_HOLD then
      DIVE.rest_log(p, "up held, no laugh: state %s", tostring(st))
    end
  else
    r.up = r.up + dt
    if own and r.up >= R.UP_HOLD - 0.001 and not r.up_done then r.start = true end
  end
  if r.start then
    r.start = nil
    if stands then
      r.laugh, r.up_done = 0, true                       -- (one laugh a push of the stick)
      play(p, "TOMBA_LAUGH")
      if own then
        r.send = true
        DIVE.rest_log(p, "laughs")
      end
    end
  end
  -- (0.001: a sum of sixtieths may fall a hair short of a whole tick)
  if r.laugh then
    local ticks = math.floor(r.laugh * 60 + 0.001)
    r.laugh, r.t, r.sat = r.laugh + dt, 0, nil
    if stands and ticks < R.LAUGH_TICKS and held & ~UP == 0 then return ART.rest[DIVE.step_of(R.LAUGH, ticks)] end
    r.laugh = nil
  end
  if up and stands and not r.up_done then                -- (he gets ready)
    if r.sat then DIVE.rest_log(p, "idle over: up held") end
    r.t, r.sat = 0, nil
    if r.up > R.WAIT_AFTER then return ART.rest[R.WAIT] end
    return nil
  end
  if not stands or up or held ~= 0 then
    if r.sat then DIVE.rest_log(p, "idle over: state %s", tostring(st)) end
    r.t, r.sat = 0, nil
    return nil
  end
  r.t = r.t + dt
  if r.t < R.IDLE_AFTER - 0.001 then return nil end
  if not r.sat then
    r.sat = true
    DIVE.rest_log(p, "sits down")
  end
  local ticks = math.floor((r.t - R.IDLE_AFTER) * 60 + 0.001)
  for _, e in ipairs(R.SIT) do
    if ticks < e[2] then return ART.rest[e[1]] end
    ticks = ticks - e[2]
  end
  return ART.rest[DIVE.step_of(R.NOD, ticks)]
end

function DIVE.crouch_frame(frame)
  for _, r in ipairs(ART.dive.crouch or {}) do if r == frame then return true end end
  return false
end

function DIVE.is_kick(frame)
  for _, r in ipairs(ART.dive.kick) do if r == frame then return true end end
  return false
end

-- each tick (every machine: it only reads his frame, grounded flag and state): the body pose to show, or nil
function DIVE.update(p, s)
  local st = hod.get(p, "state")
  local grounded = hod.get(p, "grounded") == true
  local busy = s.phase or s.grapple.phase or s.slide or (st and st >= STATE_HURT_FIRST)
  local land = s.dive_land
  if land then
    land.ticks = land.ticks + 1
    local frame = p.body and p.body.frame
    local landing = st == land.state or st == DIVE.STATE_CROUCH or (frame and DIVE.crouch_frame(frame))
    if land.ticks > DIVE.MAX_TICKS or not grounded or busy or not landing then
      s.dive_land = nil
      return nil
    end
    return ART.dive.land
  end
  local frame = p.body and p.body.frame
  if frame and DIVE.is_kick(frame) then
    if not grounded then s.dive_kicking = true end
    return nil
  end
  local was = s.dive_kicking
  if not grounded then s.dive_kicking = nil end     -- (the kick ended in the air: a bounce, a hit)
  if not (was and grounded) then return nil end
  s.dive_kicking = nil
  if busy then return nil end
  s.dive_land = {ticks = 0, state = st}
  local v = hod.vars(p)
  if v.dive_log_stage ~= STAGE then v.dive_log_stage, v.dive_log = STAGE, 0 end
  if v.dive_log < DIVE.LOG_LINES then
    v.dive_log = v.dive_log + 1
    hod.log("info", string.format("tomba dive: landed, state %s, frame %s", tostring(st), tostring(frame)))
  end
  return ART.dive.land
end

-- manifest 68: "skeleton", "stone" or nil. The game's skeleton form has no field in the API, but its form switch
-- (sub_8244ECE0) sets the base max HP (stats + 16) to the value at 0x821C4464, 100.0, and the equipment's part to 0, so
-- a skeleton's max HP is exactly 100 whatever he wears (NOTES/tomba-forms.md). Manifest 68-69 looked for a max under 1
-- (a misread constant), so it never saw one (user test 69: "still does his regular attack except it's invisible").
NET.SKELETON_HP_MAX = 100
NET.SKELETON_HP_SLACK = 0.5  -- (a float compare)
NET.FORM_LOG_LINES = 12      -- capped per session: a line when his form changes
function NET.skeleton_hp(p)
  local most = hod.get(p, "hp_max")
  return type(most) == "number" and math.abs(most - NET.SKELETON_HP_MAX) < NET.SKELETON_HP_SLACK, most
end

-- manifest 70: once a tick: is he a skeleton? A living Tomba whose gear adds up to exactly 100 must not count, so it
-- takes a fall to 100 from another max HP, either with the same gear on or after he died. He stays one until his max HP
-- is another again (the cure).
function NET.skeleton_step(p)
  local v = hod.vars(p)
  local at_100, most = NET.skeleton_hp(p)
  if type(most) ~= "number" then return end
  if at_100 and v.skeleton then return end
  local worn = {}
  for slot = 0, 14 do worn[#worn + 1] = tostring(hod.get(p, "equip." .. slot)) end   -- (hod.get's equip.0 - equip.14)
  worn = table.concat(worn, ",")
  if hod.get(p, "alive") == false then v.form_died = true end
  if not at_100 then
    v.skeleton, v.form_worn = nil, worn
    if hod.get(p, "alive") ~= false then v.form_died = nil end
  elseif v.form_worn and (v.form_worn == worn or v.form_died) then
    v.skeleton = true
  else
    v.form_worn = nil        -- (his own max HP is 100 in this gear)
  end
end

function NET.form(p)
  if hod.vars(p).skeleton and NET.skeleton_hp(p) then return "skeleton" end
  if hod.has_status(p, "stone") == true then return "stone" end
  return nil
end

-- this machine's Tomba became a skeleton or a statue: every weapon of ours is gone and the game has him back
function NET.drop_weapons(p, s)
  local g = s.grapple
  if g.phase == "hang" or g.phase == "land" then let_go(p, g, false, "hurt") end   -- (releases him, no flight)
  if g.flight then hod.anchor(p, nil) end
  if s.slide then SLIDE.stop(p, s, 0) end
  g.phase, g.flight, g.release, g.land_watch = nil, nil, nil, nil
  s.phase, s.flail_key, s.dust, s.rest = nil, nil, nil, nil
  s.dive_land, s.dive_kicking, s.heavy, s.heavy_top = nil, nil, nil, nil
  s.rangs = {}
end

-- one update of his weapons and poses. own: this machine's player (input, strikes, the anchor, the slide); not own:
-- another machine's copy of him, drawn from the messages (NET): v34, user test v33 "I just stand idle for everyone
-- else in the session. They can see my pig bag attacks but my grapple and flails and boomerangs are all still broken"
function NET.tick(p, dt, own)
  local s = state(p)
  local grapple_pose
  NET.skeleton_step(p)
  if own then
    local form, v = NET.form(p), hod.vars(p)
    if form ~= v.tomba_form then
      v.tomba_form, v.form_log = form, (v.form_log or 0) + 1
      if v.form_log <= NET.FORM_LOG_LINES then
        hod.log("info", string.format("tomba form: %s (max hp %s)", form or "himself", tostring(hod.get(p, "hp_max"))))
      end
    end
    if form then
      NET.drop_weapons(p, s)
      set_body(p, s, nil)
      return
    end
    EQUIP.stock(p)
    NET.rope_turn(p, s.grapple)
    s.facing = p.facing
    flight_step(p, s.grapple, dt)
    step_sounds(p, s, dt)
    grapple_pose = grapple_update(p, s.grapple, dt)
  else
    NET.guard(p, s)
    grapple_pose = NET.grapple(p, s.grapple, dt)
  end
  local hanging = s.grapple.phase == "hang" or s.grapple.phase == "land"
  NET.rope_stance(s, hanging, own)
  -- v21 (user test v20: an error in the boomerangs turned the whole script off, every attack was then Simon's whip):
  -- an error there is logged once and drops the boomerangs in the air; the rest of Tomba keeps running
  local rang_ok, rang_err = pcall(function() rangs_update(p, s, dt) draw_rangs(p, s) end)
  if not rang_ok then
    if not s.rang_error_logged then
      s.rang_error_logged = true
      hod.log("error", "tomba boomerang: " .. tostring(rang_err))
    end
    s.rangs = {}
  end
  -- the slide (v31): an error is logged once and drops the slide (as the boomerangs'). Own machine only (not synced)
  local slide_ok, slide_pose = true, nil
  if own then slide_ok, slide_pose = pcall(SLIDE.update, p, s, dt) end
  if not slide_ok then
    if not s.slide_error_logged then
      s.slide_error_logged = true
      hod.log("error", "tomba slide: " .. tostring(slide_pose))
    end
    if s.slide then pcall(hod.anchor, p, nil) end
    s.slide, s.dust, slide_pose = nil, nil, nil
  end
  -- v32: the weapons' hit effects (an error is logged once and drops them, as the boomerangs')
  local fx_ok, fx_err = pcall(HITFX.draw, p)
  if not fx_ok then
    if not s.fx_error_logged then
      s.fx_error_logged = true
      hod.log("error", "tomba hit effect: " .. tostring(fx_err))
    end
    HITFX.lists[p] = nil
  end
  -- v35 the dive kick's landing pose (an error is logged once and drops it, as the slide's)
  local dive_ok, dive_pose = pcall(DIVE.update, p, s)
  if not dive_ok then
    if not s.dive_error_logged then
      s.dive_error_logged = true
      hod.log("error", "tomba dive: " .. tostring(dive_pose))
    end
    s.dive_land, s.dive_kicking, dive_pose = nil, nil, nil
  end
  local heavy_ok, heavy_pose = pcall(DIVE.heavy, p, s)   -- (manifest 49: the heavy landing, logged and dropped as the dive's)
  if not heavy_ok then
    if not s.heavy_error_logged then
      s.heavy_error_logged = true
      hod.log("error", "tomba heavy landing: " .. tostring(heavy_pose))
    end
    s.heavy, s.heavy_top, heavy_pose = nil, nil, nil
  end
  -- manifest 59: the idle and the laugh (logged and dropped as the dive's)
  local rest_ok, rest_pose = pcall(DIVE.rest, p, s, own, dt, grapple_pose or slide_pose or dive_pose or heavy_pose)
  if not rest_ok then
    if not s.rest_error_logged then
      s.rest_error_logged = true
      hod.log("error", "tomba rest: " .. tostring(rest_pose))
    end
    s.rest, rest_pose = nil, nil
  end
  if not s.phase then
    set_body(p, s, grapple_pose or slide_pose or dive_pose or heavy_pose or rest_pose, hanging,
             not grapple_pose and slide_pose and ART.slide.kick or nil)
    return
  end
  s.t, s.ticks = s.t + dt, s.ticks + 1
  if own and hod.get(p, "grounded") and not hanging then hod.set(p, "velocity.x", 0) end   -- (the rope holds him)
  if s.phase == "charge" or s.phase == "windup" then
    local thrown = charge_step(p, s, s.button or ATTACK, dt)
    if thrown and s.weapon ~= "blackjack" then   -- a boomerang: it flies on its own (rangs_update); he holds the throw
      s.phase, s.ticks = "thrown", 0
      throw_rang(p, s, ART.throw[s.stance][s.aim])
      play(p, "TOMBA_THROW")
    elseif thrown then  -- throw: the ball leaves the front hand along the aim, fixed in the world
      local v = AIM_VECTOR[s.aim]
      s.phase, s.t, s.hits = "out", 0, {}
      s.reach = s.evolved and EVOLVE.reach(s.full) or (s.full and REACH_CHARGED or REACH)
      s.dir_x, s.dir_y = v[1] * (p.facing or 1), v[2]
      s.throw_facing = p.facing or 1               -- (the arcs and the yank keep it if he turns: v22)
      s.from_x, s.from_y = hand(p, pose_of(s))
      s.bx, s.by, s.move_x, s.move_y, s.slash_ticks = nil, nil, nil, nil, nil
      play(p, "TOMBA_THROW")
    end
  end
  local pose = pose_of(s)
  if s.phase == "out" or s.phase == "yank" or s.phase == "back" then
    if s.phase == "out" then
      local u = math.min(1, s.t / OUT_TIME)
      s.u = u
      local f = 1 - (1 - u) * (1 - u)           -- (eases out: slows at the far end)
      local reach = s.reach * (p.scale_x or 1)
      move_ball(s, s.from_x + s.dir_x * reach * f, s.from_y + s.dir_y * reach * f)
      if u < 1 and HITFX.wall(p, s.bx, s.by) then u = 1 end   -- (v32: a wall stops it, with the hit effect)
      if u >= 1 then
        s.phase, s.t, s.u, s.turn_x, s.turn_y = "yank", 0, 0, s.bx, s.by
        s.slash_ticks, s.slash_x, s.slash_y = -SLASH_DELAY, s.bx, s.by
      end
    elseif s.phase == "yank" then
      local u = math.min(1, s.t / YANK_TIME)
      local ox, oy = yank_offset(p, s, u)
      move_ball(s, s.turn_x + ox, s.turn_y + oy)
      if u >= 1 then s.phase, s.t, s.u, s.turn_x, s.turn_y = "back", 0, 0, s.bx, s.by end
    else
      local u = math.min(1, s.t / BACK_TIME)
      s.u = u
      local g = u * u                           -- (eases in: speeds up coming home)
      local hx, hy = hand(p, pose_of(s))        -- (his raised fist now: the ball homes in on him wherever he went)
      move_ball(s, s.turn_x + (hx - s.turn_x) * g, s.turn_y + (hy - s.turn_y) * g)
      if u >= 1 then s.phase, s.ticks = "catch", 0 end
    end
    if s.phase ~= "catch" then
      -- manifest 44 (user test 2026-12-14: "Tomba's weapons can't break sconces (candles). His subweapons still can"): the
      -- pig bags' shots, which break them, take a key of their own from PIG.next_key; v15-v43's flail struck with key
      -- 0 (byte 0xFC, HoD Tools bh_strike.h), the one thing the two untargeted strikes still differed in (the
      -- candle's own query, 823C5098 mode 1 from 82381638, takes any player-side record with power >= 0:
      -- NOTES/tomba-mod.md "Candles"). Each throw now has its own key (unverified that the key was the cause)
      s.flail_key = s.flail_key or PIG.next_key()
      HITFX.strike(p, {owner = p, x = s.bx, y = s.by, hw = HIT_HALF, hh = HIT_HALF,
                       power = math.max(1, math.floor(HITFX.atk(p) * HITFX.WEAPON_POWER * (s.full and CHARGED_POWER or 1))), life = 0.05,
                       key = s.flail_key, ["repeat"] = OUT_TIME + YANK_TIME + BACK_TIME + 0.1,
                       elements = s.evolved and FLAIL_ELEMENTS.grapplejack or FLAIL_ELEMENTS.blackjack})   -- (one hit per enemy per throw)
    end
    pose = pose_of(s)
  elseif (s.phase == "catch" and s.ticks >= CATCH_TICKS) or (s.phase == "thrown" and s.ticks >= RANG_THROW_TICKS) then
    s.phase, s.flail_key = nil, nil               -- (the next throw takes a new key)
    -- manifest 50: on the rope straight back to the hang / swing pose (no game frame for a tick between)
    set_body(p, s, hanging and grapple_pose or nil, hanging)
    return
  end
  set_body(p, s, pose, hanging)                  -- (on the rope the raised crouched poses: rope_stance)
  if s.weapon == "blackjack" or not s.weapon then draw_blackjack(p, s, pose)
  elseif s.phase == "charge" or s.phase == "windup" then draw_rang_charge(p, s, pose) end
end

hod.on("after_update", function(p, dt)
  -- the pig bag first, on every machine (a remote player's cast draws there too); an error is logged once and drops
  -- the bags, the rest of Tomba keeps running (as the boomerangs')
  local pig_ok, pig_err = pcall(PIG.update, p, dt)
  if not pig_ok then
    local v = hod.vars(p)
    if not v.pig_error_logged then
      v.pig_error_logged = true
      hod.log("error", "tomba pig bag: " .. tostring(pig_err))
    end
    PIG.bags[p] = nil
  end
  -- manifest 59: his weapons and dive kick against the bouncing rocks (the weapons where they were last tick); an error
  -- is logged once and only the knocks stop
  local vars = hod.vars(p)
  if not vars.knock_error then
    local knock_ok, knock_err = pcall(PIG.knock_step, p, state(p))
    if not knock_ok then
      vars.knock_error = true
      hod.log("error", "tomba rock knock: " .. tostring(knock_err))
    end
  end
  if p.is_local == true then
    NET.tick(p, dt, true)
    NET.watch(p, state(p))      -- (what changed this tick goes to the other machines)
    PIG.sync_safe(PIG.sync_send, p, state(p).net)   -- (and where his rock is)
    return
  end
  -- (manifest 65: his hurt box back on him if the kicker stopped asking for it on the rock)
  if PIG.perch.owner == p then
    PIG.perch.idle = PIG.perch.idle + 1
    if PIG.perch.idle > PIG.PERCH_IDLE then PIG.perch_off() end
  end
  -- another machine's Tomba: drawn from its messages; an error is logged once and drops his weapons there
  local ok, err = pcall(NET.tick, p, dt, false)
  if not ok then
    local v = hod.vars(p)
    if not v.net_error_logged then
      v.net_error_logged = true
      hod.log("error", "tomba online copy: " .. tostring(err))
    end
    v.blackjack, v.blackjack_stage = nil, nil   -- (state() starts him afresh next tick)
  end
end, BY_CHARACTER)

-- manifest 65: every character: this machine's player, when he is not Tomba, against the rocks of the others' Tombas
hod.on("after_update", function(p)
  if p.is_local ~= true or PIG.guest_error or hod.character(p) then return end
  local ok, err = pcall(PIG.guest_step, p)
  if not ok then                                         -- (logged once; only this stops)
    PIG.guest_error = true
    PIG.perch_off()
    hod.log("error", "tomba rock, other characters: " .. tostring(err))
  end
end)

hod.on("stage_start", function()
  STAGE = STAGE + 1
  PIG.bags, PIG.by_strike = {}, {}
  PIG.perch = {}                                         -- (the game's stage end took the box)
  hod.log("info", "tomba: blackjack and grapple on the Simon host, seat 12")
end)
