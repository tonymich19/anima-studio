// Plain names for the part of the body a bone moves.
const KNOWN = [[/^(Hips|Root)$/, 'hips'], [/^(Spine|Chest|UpperChest)$/, 'torso'], [/^Neck$/, 'neck'], [/^Head$/, 'head'],
  [/^Shoulder$/, 'shoulder'], [/^UpperArm$/, 'upper arm'], [/^LowerArm$/, 'forearm'], [/^Hand$/, 'hand'],
  [/^UpperLeg$/, 'thigh'], [/^LowerLeg$/, 'shin'], [/^(Foot|Toes)$/, 'foot'],
  [/^Thumb/, 'thumb'], [/^Index/, 'index finger'], [/^Middle/, 'middle finger'], [/^Ring/, 'ring finger'], [/^Little/, 'little finger']]

/** bones: standard name -> name in this character's file. */
export function partName(bone, bones = {}) {
  const standard = Object.keys(bones).find(k => bones[k] === bone) ?? bone
  const [, side = '', rest] = standard.match(/^(Left|Right)?(.*)$/)
  const known = KNOWN.find(([is]) => is.test(rest))?.[1]
  if (known) return `${side.toLowerCase()} ${known}`.trim()
  return bone.replace(/^.*:/, '').replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_.\s]+/g, ' ').trim().toLowerCase() || bone
}
