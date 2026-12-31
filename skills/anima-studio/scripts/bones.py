"""Finds out which bone of a model is which. Names of the usual tools are known; the rest is told by the shape of the skeleton.
When it is not sure it leaves the bone out, and says so: a wrong bone is worse than a missing one."""
import re

from skeleton import ARM, FINGERS, LEG, NEEDED, SEGMENTS, SIDES

IGNORE = re.compile(r"twist|roll|(^|[^a-z])ik([^a-z]|$)|ctrl|control|pole|helper|target|socket|weapon|prop|dummy|nub|(^|[^a-z])(end|sec|org|mch|tip)([^a-z]|$)", re.I)
FILLER = {"bip", "j", "def", "c", "bind", "jnt", "joint", "bone", "rig", "skel", "b", "m", "base", "center", "mixamorig", "valvebiped"}
MIDDLE = {"Hips": {"hips", "pelvis", "hip"}, "Neck": {"neck"}, "Head": {"head", "skull"}, "Root": {"root"}}
LIMB = {"Shoulder": {"shoulder", "clavicle", "collar", "collarbone", "clav"}, "UpperArm": {"upperarm", "arm", "uparm", "armupper", "bicep"},
        "LowerArm": {"lowerarm", "forearm", "armlower", "lowarm", "elbow"}, "Hand": {"hand", "wrist", "palm"},
        "UpperLeg": {"upperleg", "upleg", "thigh", "legupper", "hip"}, "LowerLeg": {"lowerleg", "leg", "calf", "shin", "knee", "leglower", "lowleg"},
        "Foot": {"foot", "ankle"}, "Toes": {"toe", "toes", "ball", "toebase", "football"}}
DIGIT = {"thumb": "Thumb", "index": "Index", "point": "Index", "pointer": "Index", "middle": "Middle", "mid": "Middle", "ring": "Ring", "little": "Little", "pinky": "Little", "pinkie": "Little"}
VRM_THUMB = {"ThumbMetacarpal": "ThumbProximal", "ThumbProximal": "ThumbIntermediate"}


def _words(name):
    name = re.sub(r"^.*[:|]", "", name)
    return [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)]


def _read(name):
    """(side, word, number, is it a palm bone)"""
    words = _words(name)
    side = next((s for s, w in zip(SIDES, (("left", "l"), ("right", "r"))) if any(x in words for x in w)), None)
    number = next((w for w in reversed(words) if w.isdigit()), "")
    core = "".join(w for w in words if not w.isdigit() and w not in FILLER and w not in ("left", "l", "right", "r"))
    return side, core.replace("metacarpal", ""), number, "metacarpal" in words


def _vrm(g):
    """A VRM file says it by itself."""
    x = g.get("extensions", {})
    old, new = x.get("VRM", {}).get("humanoid", {}).get("humanBones"), x.get("VRMC_vrm", {}).get("humanoid", {}).get("humanBones")
    pairs = [(b["bone"], b["node"]) for b in old or []] + [(b, v["node"]) for b, v in (new or {}).items()]
    out = {}
    for bone, node in pairs:
        bone = bone[0].upper() + bone[1:]
        if new:
            for a, b in VRM_THUMB.items():
                if bone.endswith(a):
                    bone = bone.replace(a, b)
                    break
        out[bone] = node
    return out


def guess(skel):
    """{standard bone: node number}, and the bones that had more than one candidate."""
    depth = {i: len(list(skel.above(i))) for i in skel.order}
    out, doubt = _vrm(skel.g), []
    if out:
        return {k: v for k, v in out.items() if k != "Jaw" and not k.endswith("Eye")}, doubt
    joints = {j for s in skel.g.get("skins", []) for j in s["joints"]}
    found, fingers = {}, {}
    for i in skel.order:
        name = skel.names[i]
        if "mesh" in skel.g["nodes"][i] or (i not in joints and _read(name)[1] != "root") or IGNORE.search(name):
            continue
        side, core, number, palm = _read(name)
        if side:
            bare = re.sub(r"^(hand|finger|f)(?=.)|proximal|intermediate|distal|phalanx|phalange", "", core)
            digit = DIGIT.get(bare)
            if core == "finger" and number:
                digit = FINGERS[int(number[0])] if number[0] in "01234" else None
            if digit:
                if not palm or digit == "Thumb":
                    fingers.setdefault(side + digit, []).append(i)
                continue
            bone = next((side + b for b, words in LIMB.items() if core in words), None)
        else:
            bone = next((b for b, words in MIDDLE.items() if core in words), None)
        if bone:
            found.setdefault(bone, []).append(i)
    for bone, c in found.items():
        c.sort(key=lambda i: depth[i])
        # Twist pieces and copies hang below the real one; two at the same height is a real doubt
        if len(c) > 1 and depth[c[0]] == depth[c[1]]:
            doubt.append(bone)
        else:
            out[bone] = c[0]
    for finger, c in fingers.items():
        c = sorted(c, key=lambda i: depth[i])[:3]
        if all(a in skel.above(b) for a, b in zip(c, c[1:])):
            out.update({finger + s: i for s, i in zip(SEGMENTS, c)})
    legs = [out.get(s + "UpperLeg") for s in SIDES]
    if "Hips" not in out and None not in legs:          # the bone both legs hang from
        other = set(skel.above(legs[1]))
        both = next((i for i in skel.above(legs[0]) if i in other), None)
        if both is not None:
            out["Hips"] = both
    arms = [out.get(s + "UpperArm") for s in SIDES]
    if "Hips" in out and None not in arms:              # the trunk is what lies between the hips and both arms
        other = set(skel.above(arms[1]))
        trunk = [i for i in skel.above(arms[0]) if i in other]
        trunk = trunk[:trunk.index(out["Hips"])][::-1] if out["Hips"] in trunk else []
        if trunk:
            n = len(trunk)
            out.update({"Chest": trunk[0]} if n == 1 else {"Spine": trunk[0], "Chest": trunk[1]} if n == 2 else {"Spine": trunk[0], "Chest": trunk[n // 2], "UpperChest": trunk[-1]})
    return out, doubt


def check(skel, who):
    """What is missing or out of place."""
    wrong = [b for b in NEEDED if b not in who]
    for s in SIDES:
        for limb in (LEG, ARM):
            for a, b in zip(limb, limb[1:]):
                a, b = s + a, s + b
                if a in who and b in who and who[a] not in skel.above(who[b]):
                    wrong.append(b)
    if "Hips" in who:
        wrong += [s + "UpperLeg" for s in SIDES if s + "UpperLeg" in who and who["Hips"] not in skel.above(who[s + "UpperLeg"])]
    return list(dict.fromkeys(wrong))
