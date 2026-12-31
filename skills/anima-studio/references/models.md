# Bringing a model

## What works

A **GLB** or **VRM** file of a character on two legs, with bones and skin. Any size, any direction, any resting pose, and the bone names of the usual tools.

| They have | What to do |
|---|---|
| `.glb`, `.vrm` | Go on |
| `.fbx`, `.blend`, `.dae`, `.gltf` | It has to become a GLB first. In the program where it was made, export as "glTF Binary (.glb)". In Blender, free: open or import it, then File, Export, glTF 2.0, format "glTF Binary" |
| Only a model, no bones | It cannot be animated yet. Bones are added before, in Blender or in an automatic rigging tool. Say so, and offer to work with the dummy meanwhile |
| An animal, a vehicle, four legs | Not for this studio |
| A compressed GLB | The tool says so. Export again without compression |

**Whenever something is missing, write the message that gets it**, ready to paste, for whoever or whatever will make it: the person who made the model, another AI, or a step by step for the program they use. "The file has no bones" alone leaves them stuck.

## Prepare it

Copy the file to `originals/`, with a name they will recognise. Several models? One folder for each inside `originals/`. The page shows which ones are still waiting.

```
python SKILL/scripts/character.py inspect "originals/hero.glb" --project "FOLDER"
python SKILL/scripts/character.py add "originals/hero.glb" --project "FOLDER" --name "Hero"
```

`inspect` changes nothing. Read its answer:

| Field | Meaning |
|---|---|
| `bones` | Which bone of the model is which. **Read it**: is the left hand really a left hand? |
| `missing` | Not found, and needed. `add` refuses until you say which they are |
| `more_than_one` | Two bones could be this one. Check the choice |
| `not_used` | Bones nobody recognised. Hair and clothes are normal here. A finger or a chest here should have been recognised: name it |
| `own_animations` | Movements the model already had. They stay in the final file |
| `notes`, `height` | What was corrected in the copy. A height of 180 or 0.02 is a wrong size: use `--scale` |

`add` makes a copy that faces the front, in metres, standing on the floor. The original is only read.

## When names are not understood

Find out from the names and from who is the child of whom, write a file with the ones that are missing, and repeat with `--bones names.json`. If you are not sure, ask the person; do not guess.

```json
{"Hips": "quadril", "LeftUpperLeg": "coxa.E", "LeftLowerLeg": "canela.E", "LeftFoot": "pe.E"}
```

On the left, always the studio's names. **Left is the character's left.**

- Needed: `Hips`, and for `Left` and `Right`: `UpperLeg`, `LowerLeg`, `Foot`, `UpperArm`, `LowerArm`, `Hand`
- Better with: `Spine`, `Chest`, `UpperChest`, `Neck`, `Head`, and for each side `Shoulder`, `Toes`
- Fingers, for each side: `Thumb`, `Index`, `Middle`, `Ring`, `Little`, each with `Proximal`, `Intermediate`, `Distal`, from the hand to the tip (`LeftIndexProximal`)
- A bone understood wrongly: give the right one, or `null` to leave it out

A model that is already there is prepared again only with `--replace`. Its movements are made again too.

## Then look

`photo.py` with the run, all views, both hands and the feet. What usually goes wrong:

| You see | Why | What to do |
|---|---|---|
| It runs backwards, or the knees bend the wrong way | Left and right are swapped in the names | Swap them with `--bones` |
| A hand turned inside out | A finger bone was taken for another | Read `bones` again |
| Hands inside a wide skirt or a coat | The clothes are wider than the body the movement was made for | Movements you make: open the arms more (`upper` further out). The run cannot be changed: tell the person |
| Something tears at the shoulder or the hip | The skin of the model itself | Say so. It is corrected in the program where the model was made |
