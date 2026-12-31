// Time and pose of one movement.
import * as THREE from 'three'

/** What the screen needs to know about a clip. The extras of the animation say how it is used. */
export function describe(clip) {
  const x = clip.userData ?? {}, longest = clip.tracks.reduce((a, t) => Math.max(a, t.times.length), 0)
  return {
    label: clip.name, duration: clip.duration, loop: x.loop === true, speed: Number(x.speed) || 0,
    travels: Array.isArray(x.travel) && Math.hypot(...x.travel) > 0.01,
    events: Array.isArray(x.events) ? x.events.filter(e => e && typeof e.name === 'string' && Number.isFinite(e.time)) : [],
    note: typeof x.note === 'string' ? x.note : '', fps: clip.duration > 0 && longest > 1 ? Math.round((longest - 1) / clip.duration) : 30,
  }
}

/** Time inside the movement: a loop starts again, anything else holds its last pose. */
export function localTime(t, { loop, duration }) {
  if (!loop || !duration) return Math.min(Math.max(t, 0), duration)
  return ((t % duration) + duration) % duration
}

export const longest = infos => Math.max(0, ...infos.filter(Boolean).map(i => i.duration))

/** The objects by the name they have in the file: the loader changes names with signs in them. */
export function byName(root) {
  const m = new Map()
  root.traverse(o => { const n = o.userData.name ?? o.name; if (n && !m.has(n)) m.set(n, o) })
  return m
}

/** Ties every track to the object with that name. home: the scene the clip came with, which knows the names in the file.
 *  Returns a function that poses at a time, or null when nothing fits. */
export function bind(clip, objects, home) {
  const parts = []
  for (const track of clip.tracks) {
    const { nodeName, propertyName } = THREE.PropertyBinding.parseTrackName(track.name), o = objects.get(home?.getObjectByName(nodeName)?.userData.name ?? nodeName)
    if (o?.[propertyName]?.fromArray) parts.push([o[propertyName], track.createInterpolant()])
  }
  return parts.length ? t => { for (const [value, curve] of parts) value.fromArray(curve.evaluate(t)) } : null
}
