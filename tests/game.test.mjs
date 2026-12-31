// The final file, opened as a game would open it, gives the same pose as the studio.
// node --import ./tests/loader.mjs --test tests/game.test.mjs
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test, { after } from 'node:test'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { bind, byName } from '../skills/anima-studio/app/clip.js'

const root = mkdtempSync(join(tmpdir(), 'studio-')), dir = join(root, 'p')
after(() => rmSync(root, { recursive: true, force: true }))
const python = process.platform === 'win32' ? 'python' : 'python3'
const made = JSON.parse(execFileSync(python, ['-B', fileURLToPath(new URL('game_make.py', import.meta.url)), dir], { encoding: 'utf8' }))
const open = async path => { const b = readFileSync(path); return new GLTFLoader().parseAsync(b.buffer.slice(b.byteOffset, b.byteOffset + b.length), '') }
const places = scene => { scene.updateMatrixWorld(true); return new Map([...byName(scene)].map(([n, o]) => [n, new THREE.Vector3().setFromMatrixPosition(o.matrixWorld)])) }

for (const [id, movement] of [['hero', 'characters/hero/moves/run-v001.glb'], ['dummy', 'movements/run/v001.glb']]) {
  test(`${id}: game and studio agree in every bone`, async () => {
    const game = await open(made[id].file), model = await open(join(dir, `characters/${id}/model.glb`)), move = await open(join(dir, movement))
    const clip = game.animations.find(a => a.name === 'Run'), mixer = new THREE.AnimationMixer(game.scene)
    mixer.clipAction(clip).play()
    const pose = bind(move.animations[0], byName(model.scene), move.scene)
    assert.equal(clip.userData.loop, true)
    assert.ok(Math.abs(clip.userData.speed - (id === 'hero' ? 4.8 : 4)) < .1)
    for (const t of [0, .1, .25, .43, .6]) {
      mixer.setTime(t)
      pose(t)
      const a = places(game.scene), b = places(model.scene)
      for (const [name, p] of a) if (b.has(name)) assert.ok(p.distanceTo(b.get(name)) < 4e-4, `${name} at ${t}: ${p.distanceTo(b.get(name))}`)
    }
    const hand = new THREE.Vector3()
    mixer.setTime(0); hand.copy(places(game.scene).get(id === 'hero' ? made.bones.LeftHand : 'LeftHand'))
    mixer.setTime(.3)
    assert.ok(places(game.scene).get(id === 'hero' ? made.bones.LeftHand : 'LeftHand').distanceTo(hand) > .1)
  })
}
