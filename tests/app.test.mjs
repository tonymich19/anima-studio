// node --import ./tests/loader.mjs --test tests/app.test.mjs
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { bind, describe, localTime, longest } from '../skills/animation-studio/app/clip.js'
import { partName } from '../skills/animation-studio/app/parts.js'
import { markOf, sideOf, subject } from '../skills/animation-studio/app/request.js'

const close = (a, b, d = 1e-6) => assert.ok(Math.abs(a - b) < d, `${a} is not ${b}`)
const file = readFileSync(new URL('../skills/animation-studio/starter/run.glb', import.meta.url))
const run = await new GLTFLoader().parseAsync(file.buffer.slice(file.byteOffset, file.byteOffset + file.length), '')

test('the run says how it is used', () => {
  const i = describe(run.animations[0])
  assert.deepEqual({ ...i, duration: 0 }, { label: 'Run', duration: 0, loop: true, speed: 4, travels: false, events: [], note: '', fps: 60 })
  close(i.duration, 2 / 3)
})
test('a clip without extras plays once and stays in place', () => {
  const i = describe(new THREE.AnimationClip('x', 1, [new THREE.VectorKeyframeTrack('a.position', [0, 1], [0, 0, 0, 1, 0, 0])]))
  assert.deepEqual([i.loop, i.speed, i.travels, i.events, i.fps], [false, 0, false, [], 1])
})
test('a loop starts again and the rest holds the end', () => {
  close(localTime(.8, { loop: true, duration: .6 }), .2)
  close(localTime(-.1, { loop: true, duration: .6 }), .5)
  assert.equal(localTime(5, { loop: false, duration: .6 }), .6)
  assert.equal(localTime(5, { loop: true, duration: 0 }), 0)
  assert.equal(longest([{ duration: 1 }, null, { duration: 2 }]), 2)
})
test('poses on recorded frames, between them and at the end', () => {
  const o = new THREE.Object3D(), clip = new THREE.AnimationClip('x', 1, [new THREE.VectorKeyframeTrack('a.position', [0, 1], [0, 0, 0, 2, 4, 6]),
    new THREE.QuaternionKeyframeTrack('a.quaternion', [0, 1], [0, 0, 0, 1, 0, Math.SQRT1_2, 0, Math.SQRT1_2])])
  const pose = bind(clip, new Map([['a', o]]))
  pose(.5)
  assert.deepEqual(o.position.toArray(), [1, 2, 3])
  close(o.quaternion.y, Math.sin(Math.PI / 8))
  pose(1)
  assert.deepEqual(o.position.toArray(), [2, 4, 6])
  pose(0)
  assert.deepEqual(o.position.toArray(), [0, 0, 0])
  assert.equal(bind(clip, new Map([['b', o]])), null)
})
test('plain part names, whatever the file calls the bone', () => {
  assert.equal(partName('LeftUpperLeg'), 'left thigh')
  assert.equal(partName('RightIndexDistal'), 'right index finger')
  assert.equal(partName('UpperChest'), 'torso')
  assert.equal(partName('mixamorig:LeftForeArm', { LeftLowerArm: 'mixamorig:LeftForeArm' }), 'left forearm')
  assert.equal(partName('rig:Tail_02'), 'tail 02')
})

const side = (movement, version, duration, loop = true) => ({ movement, version, info: { duration, loop } })
const short = side('run', 'v001', 2 / 3), long = side('run', 'v002', 2), camera = { position: [0, 1, 5], target: [0, 1, 0] }
const touch = { part: 'left hand', bone: 'LeftHand', point: [1, 2, 3], side: 1 }
const screen = o => ({ sides: [short, null], mark: null, isNew: false, playing: false, t: .25, character: 'dummy', camera, ...o })

test('a mark keeps the version it was made in', () => {
  const m = markOf(touch, [short, long], 1.5, 'dummy', camera)
  for (const sides of [[short, null], [long, short], [null, null]]) {
    assert.deepEqual(subject(screen({ sides, mark: m, t: .1, character: 'hero' })),
      { character: 'dummy', movement: 'run', version: 'v002', time: 1.5, part: 'left hand', bone: 'LeftHand', point: [1, 2, 3], camera })
  }
  assert.equal(sideOf(m, [short, long], 1.5, 'dummy'), 1)
  assert.equal(sideOf(m, [short, long], 1.4, 'dummy'), -1)
  assert.equal(sideOf(m, [short, long], 1.5, 'hero'), -1)
  assert.equal(sideOf(null, [short, null], 0, 'dummy'), -1)
})
test('paused is a moment, playing is the whole movement, new is nothing on screen', () => {
  assert.equal(subject(screen()).time, .25)
  assert.equal(subject(screen({ playing: true })).time, null)
  const n = subject(screen({ isNew: true, mark: markOf(touch, [short, long], 0, 'dummy', camera) }))
  assert.deepEqual([n.character, n.movement, n.version, n.part, n.camera], ['dummy', null, null, null, null])
})
