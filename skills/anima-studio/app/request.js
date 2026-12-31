// What a request is about: which version, when and which part.
import { localTime } from './clip.js'

const NOTHING = { character: null, movement: null, version: null, time: null, part: null, bone: null, point: null, camera: null }

/** Keeps, at the click, everything the request needs: changing version later does not change what it is about. */
export function markOf(touch, sides, t, character, camera) {
  const s = sides[touch.side]
  return { character, movement: s.movement, version: s.version, time: localTime(t, s.info), part: touch.part, bone: touch.bone, point: touch.point, camera }
}

/** A new movement, the clicked part, the paused moment or, while playing, the whole movement. */
export function subject({ sides, mark, isNew, playing, t, character, camera }) {
  const s = sides[0]
  if (isNew || (!mark && !s)) return { ...NOTHING, character }
  if (mark) return { ...mark }
  return { ...NOTHING, character, movement: s.movement, version: s.version, time: playing ? null : localTime(t, s.info), camera }
}

/** On which side the marked point can be seen now; -1 when its character, version or moment is not on screen. */
export const sideOf = (mark, sides, t, character) => sides.findIndex(s =>
  mark && s && character === mark.character && s.movement === mark.movement && s.version === mark.version && Math.abs(localTime(t, s.info) - mark.time) < 1e-3)
