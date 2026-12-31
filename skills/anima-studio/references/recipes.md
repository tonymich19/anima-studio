# Writing a movement

A recipe says where the body is at a few instants. The tool does everything in between: smooth curves, legs that reach the feet, weight in the air, breathing, fingers that are never dead. Save it anywhere in the project, for example `movements/wave.json`.

```json
{"name": "Hello", "duration": 2.6,
 "keys": [
   {"t": 0,    "right_arm": {"upper": [0.2, -1, 0], "fore": [0.15, -1, 0.3], "palm": [-1, 0, 0]}, "right_fingers": {"curl": 0.3}, "head": {"lean": 0}},
   {"t": 0.3,  "right_arm": {"upper": [0.45, -0.8, 0.4], "fore": [0.3, 0.1, 0.95]}, "chest": {"lean": 0}},
   {"t": 0.6,  "right_arm": {"upper": [0.75, -0.35, 0.4], "fore": [0.1, 1, 0.3], "palm": [0, 0, 1]}, "right_fingers": {"curl": 0.08}, "chest": {"lean": 3}, "head": {"lean": -6}},
   {"t": 0.85, "right_arm": {"fore": [0.6, 1, 0.3]}},
   {"t": 1.1,  "right_arm": {"fore": [0.05, 1, 0.3]}},
   {"t": 1.35, "right_arm": {"fore": [0.55, 1, 0.3]}},
   {"t": 1.65, "right_arm": {"upper": [0.75, -0.35, 0.4], "fore": [0.15, 1, 0.35], "palm": [0, 0, 1]}, "right_fingers": {"curl": 0.12}, "chest": {"lean": 3}, "head": {"lean": -5}},
   {"t": 2.0,  "right_arm": {"upper": [0.4, -0.85, 0.3], "fore": [0.3, 0, 0.95], "palm": [-0.9, 0, 0.3]}},
   {"t": 2.6,  "right_arm": {"upper": [0.2, -1, 0], "fore": [0.15, -1, 0.3], "palm": [-1, 0, 0]}, "right_fingers": {"curl": 0.3}, "chest": {"lean": 0}, "head": {"lean": 0}}
 ]}
```

Metres, degrees, seconds.

## At the top

| Field | Meaning |
|---|---|
| `name`, `duration`, `keys` | Needed. The name is what the person sees |
| `loop` | The end meets the beginning by itself. Do not repeat the first key at the end |
| `speed` | Only in loops: metres per second the body advances. The feet stay in floor places and the tool does the rest |
| `mirror` | Only in loops: give the first half, the second is the same with the sides changed. Ideal for walking |
| `air` | `[[0.5, 0.9]]`: from and to, nothing touches the floor. Gravity makes the height |
| `events` | `[{"name": "land", "time": 0.9}]`: instants the game will want to know |
| `breath` | 1 is normal, 0 is a statue |
| `note` | One line shown on the page |

## The body

Each field has a life of its own. It goes from one key that mentions it to the next one that does, and holds before the first and after the last. What no key mentions stays as in a person standing.

| Part | Fields |
|---|---|
| `root` | `move` [left, up, forward], `turn`. The whole character travels |
| `hips` | `move` [left, up, forward] from standing; `bend` forward; `lean` and `turn` to the character's left |
| `chest` | `bend`, `lean`, `turn`, added to the hips |
| `head` | `bend`, `lean`, `turn`. 0 looks ahead whatever the body does. `free`: 1 goes with the chest instead |
| `arms` | `upper` and `fore`: the direction each half points, [out, up, forward], seen from the chest. `palm`: where the palm faces. Leave it out of the whole recipe and it is natural; if one key has it, the first and the last need it too (hanging beside the body it is `[-1, 0, 0]`) |
| `wrists` | `bend` to the palm, `side` to the thumb |
| `fingers` | `curl`: 0 open, 1 fist. One number, or five from thumb to little |
| `feet` | `at` [out, forward] on the floor; standing is `[0.12, 0]`. `up`; `heel`: raised, or toes raised when negative; `turn` and `knee`: outwards |

`arms`, `wrists`, `fingers` and `feet` mean both sides, mirrored. `left_arm`, `right_foot` and so on mean one side, and win over both. "Out" is away from the body on either side.

**A foot that carries weight** has the same `at` in two keys, with `up` 0. Between them it does not move at all. To change its place, raise it (`up`) in a key in between.

**In the air**, the hips need a key at the exact beginning and end of `air`. `up` then counts from the body that rises: 0.1 is a leg bent by ten centimetres. 0.4 s rises 20 cm; 0.5 s, 31 cm; 0.6 s, 44 cm.

## Pieces to start from

A walk. One second is two steps, 1.3 m/s, and only the first half is written. The left foot arrives in front and stays at 0.33 while the body passes over it; the right one leaves the floor and goes to 0.95:

```json
{"name": "Walk", "duration": 1, "loop": true, "speed": 1.3, "mirror": true, "keys": [
  {"t": 0, "hips": {"move": [0, -0.04, 0], "turn": -5}, "chest": {"turn": 9},
   "left_foot": {"at": [0.1, 0.33], "up": 0, "heel": -18}, "right_foot": {"at": [0.1, -0.32], "up": 0, "heel": 26},
   "left_arm": {"upper": [0.2, -1, -0.4], "fore": [0.12, -1, -0.05]}, "right_arm": {"upper": [0.2, -1, 0.3], "fore": [0.05, -0.9, 0.6]}},
  {"t": 0.1, "hips": {"move": [0.015, -0.065, 0]}, "left_foot": {"heel": 0}, "right_foot": {"at": [0.1, -0.32], "up": 0, "heel": 56}},
  {"t": 0.28, "hips": {"move": [0.025, -0.015, 0]}, "right_foot": {"at": [0.1, 0.3], "up": 0.06, "heel": 34}},
  {"t": 0.32, "left_foot": {"at": [0.1, 0.33], "up": 0, "heel": 0}},
  {"t": 0.45, "right_foot": {"at": [0.1, 0.95], "up": 0.025, "heel": -14}}]}
```

One step to the side, and stop:

```json
{"name": "Side step", "duration": 1.1, "keys": [
  {"t": 0, "hips": {"move": [0, -0.012, 0], "lean": 0}, "left_foot": {"at": [0.12, 0], "up": 0}},
  {"t": 0.2, "hips": {"move": [-0.05, -0.05, 0], "lean": 4}, "left_foot": {"at": [0.12, 0], "up": 0}},
  {"t": 0.4, "left_foot": {"at": [0.28, 0.02], "up": 0.07, "heel": 15}},
  {"t": 0.6, "hips": {"move": [0.17, -0.06, 0], "lean": -4}, "left_foot": {"at": [0.42, 0], "up": 0, "heel": 0}},
  {"t": 1.1, "hips": {"move": [0.15, -0.03, 0], "lean": 0}, "left_foot": {"at": [0.42, 0], "up": 0}}]}
```

## What makes it look alive

- **Before going one way, go a little the other way.** Down before up, back before forward. Without it, everything looks like a machine.
- **Not everything at once.** The hips start, the chest follows, then the arm, the hand, the head. Give each part its own keys at its own times. The same time for every part is the look of a beginner.
- **Weight goes over the foot that carries it.** Before a foot leaves the floor, move the hips over the other one.
- **Fast in the middle, slow at the ends, and time to settle.** A landing needs 0.2 s going down and 0.4 s coming back. When someone says "stiff" or "robotic", this and the previous points are usually the answer.
- **Hands are what people look at.** Say what they do in every main pose. Relaxed is `curl` 0.25 to 0.4, not 0. Tension in the body shows in the fingers.
- **The two sides are never equal**, except in a jump. One arm a little higher, one foot a little ahead.
- **Few keys.** Four to eight main poses. A key added to correct another one is usually the wrong correction.
- **Ask what this character is like.** An old wizard and a child do not wave in the same way. A generic movement is a failed one.
- **Wide clothes:** `upper` starting with 0.4 or more, instead of 0.2, keeps the hands out of a skirt.

## What the warnings say

| Warning | What to do |
|---|---|
| leg too short to reach | Lower the hips, bring the foot nearer, or raise the `heel`. Two centimetres are enough to see the leg snap |
| foot slides | The same `at` while it is down; raise it (`up`) while it changes place |
| foot inside the floor | A negative `up`, or toes pointing down too close to the floor |
| hand inside the body, or a thigh | `upper` further out, or `fore` less inwards |
| turns too much between two keys | The arm has two ways to get there. Add a key that says which |
| jerks | Too far in too little time. Move the keys apart |
| forearm turns more than a person can | Another `palm`, or leave it out |
| palm is first given at | Write `palm` in the first key of that arm as well |
| palm cannot face along its own forearm | `palm` has to be across the forearm, not along it |
| height in the air was not used | Take the hips `move` out of the keys inside `air`, or change the length of `air` |
| key at the end is different | In a loop, delete the last key |
