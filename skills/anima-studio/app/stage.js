// The scene: character, floor, light and cameras. Draws only when asked.
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { clone } from 'three/addons/utils/SkeletonUtils.js'
import { bind, byName, describe, localTime, longest } from './clip.js'
import { partName } from './parts.js'

const LENS = 24, TILE = 1 / 3
// turn and rise in degrees; far and at in heights of the character
export const VIEWS = {
  front: { label: 'Front', turn: 20, rise: 6, far: 3.1, at: .52 }, side: { label: 'Side', turn: 90, rise: 4, far: 3.2, at: .52 },
  back: { label: 'Back', turn: 160, rise: 8, far: 3.2, at: .52 }, top: { label: 'Top', turn: 40, rise: 50, far: 3.2, at: .5 },
  left: { label: 'Left hand', turn: 60, rise: 6, far: .55, bones: ['LeftHand', 'LeftMiddleProximal'] },
  right: { label: 'Right hand', turn: -60, rise: 6, far: .55, bones: ['RightHand', 'RightMiddleProximal'] },
  feet: { label: 'Feet', turn: 65, rise: 5, far: 1.05, at: .1 },
}

/** Soft light from everywhere, so that metal has something to reflect. */
function surroundings(renderer) {
  const s = new THREE.Scene(), g = new THREE.SphereGeometry(10, 32, 16), c = [], top = new THREE.Color('#dfe6ff'), low = new THREE.Color('#2b3050'), k = new THREE.Color()
  for (let i = 0, p = g.attributes.position; i < p.count; i++) k.lerpColors(low, top, THREE.MathUtils.smoothstep(p.getY(i), -6, 9)).toArray(c, i * 3)
  g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3))
  s.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })))
  const maker = new THREE.PMREMGenerator(renderer), map = maker.fromScene(s, .04).texture
  maker.dispose()
  return map
}

export class Stage {
  constructor(canvas) {
    this.canvas = canvas
    this.t = 0
    this.sides = [null, null]                  // each: {movement, version, info, clip, pose}
    this.actors = [null, null]
    this.asked = [0, 0]
    this.askedWho = 0
    this.people = new Map()                    // models already opened
    this.clips = new Map()
    this.onChange = () => {}

    const r = this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' })
    r.shadowMap.enabled = true
    r.shadowMap.type = THREE.PCFShadowMap
    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color('#1b1f38')
    this.scene.fog = new THREE.Fog('#1b1f38', 12, 34)
    this.scene.environment = surroundings(r)
    this.scene.environmentIntensity = .45
    this.sun = new THREE.DirectionalLight('#fff', 2.4)
    this.sun.castShadow = true
    this.sun.shadow.mapSize.set(2048, 2048)
    this.sun.shadow.radius = 3
    this.scene.add(new THREE.HemisphereLight('#dfe6ff', '#3a3f5c', 1.1), this.sun, this.sun.target)
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(120, 120).rotateX(-Math.PI / 2), new THREE.MeshStandardMaterial({ color: '#20253f', roughness: 1 }))
    floor.receiveShadow = true
    this.grid = new THREE.GridHelper(80, 80 / TILE, '#454e86', '#454e86')
    this.grid.position.y = .001
    this.scene.add(floor, this.grid)
    this.floor = floor
    this.unit = 1                              // 100 for a model made in centimetres

    this.camera = new THREE.PerspectiveCamera(LENS, 1, .02, 200)
    this.controls = new OrbitControls(this.camera, canvas)
    this.controls.addEventListener('change', () => this.onChange())
    this.follow = null                         // {bones, at}: the camera walks along with them
  }

  /** Chooses who is on the stage. If another was asked meanwhile, the last one counts. */
  async open(character) {
    const turn = ++this.askedWho, key = character.model
    if (!this.people.has(key)) {
      this.people.set(key, this.readModel(character))
      this.people.get(key).catch(() => this.people.delete(key))
    }
    const model = await this.people.get(key)
    if (turn !== this.askedWho) return false
    const first = !this.person
    this.asked = this.asked.map(n => n + 1)    // a movement of the previous character that is still loading is late
    this.person = { ...character, ...model }
    this.sides = [null, null]
    this.actors.forEach(a => a && this.scene.remove(a.root))
    this.actors = [null, null]
    this.light()
    if (first) this.view('front')
    return true
  }

  async readModel(character) {
    const { scene } = await new GLTFLoader().loadAsync(`project/${character.model}`)
    scene.traverse(o => {
      if (!o.isMesh) return
      o.frustumCulled = false                  // the box of a skinned mesh is the one of the resting pose
      o.castShadow = o.receiveShadow = true
    })
    scene.updateMatrixWorld(true)
    const box = new THREE.Box3().setFromObject(scene, true)
    if (box.isEmpty()) throw new Error(`${character.name} has nothing to show.`)
    return { scene, height: Math.max(box.max.y - Math.min(box.min.y, 0), .01), middle: box.getCenter(new THREE.Vector3()) }
  }

  light() {
    const h = this.person.height, c = this.sun.shadow.camera, u = this.unit = 10 ** Math.round(Math.log10(h / 1.7))
    this.floor.scale.setScalar(u)
    this.grid.scale.setScalar(u)
    this.grid.position.y = .001 * u
    Object.assign(this.scene.fog, { near: 12 * u, far: 34 * u })
    Object.assign(this.camera, { near: .02 * u, far: 200 * u })
    this.controls.minDistance = h * .15
    this.controls.maxDistance = h * 14
    Object.assign(c, { left: -1.6 * h, right: 1.6 * h, top: 1.6 * h, bottom: -1.6 * h, near: .1 * h, far: 9 * h })
    c.updateProjectionMatrix()
    this.sun.shadow.normalBias = .004 * h
  }

  /** Who stands on a side. */
  actor(side) {
    if (this.actors[side]) return this.actors[side]
    const root = clone(this.person.scene), objects = byName(root), meshes = []
    root.traverse(o => { if (o.isMesh) meshes.push(o) })
    root.visible = false
    this.scene.add(root)
    return this.actors[side] = { root, objects, meshes }
  }

  /** The object of a standard bone name in this character, whatever its file calls it. */
  bone(name, side = 0) {
    return this.actors[side]?.objects.get(this.person.bones?.[name] ?? name) ?? null
  }

  /** Puts a version on a side. If another is asked before this one arrives, the last one counts. */
  async load(movement, version, file, side = 0) {
    const turn = ++this.asked[side]
    if (!this.clips.has(file)) {
      this.clips.set(file, new GLTFLoader().loadAsync(`project/${file}`).then(g => {
        if (!g.animations[0]) throw new Error(`${file} has no animation.`)
        return { clip: g.animations[0], home: g.scene }
      }))
      this.clips.get(file).catch(() => this.clips.delete(file))
    }
    const { clip, home } = await this.clips.get(file)
    if (turn !== this.asked[side]) return false
    const pose = bind(clip, this.actor(side).objects, home)
    if (!pose) throw new Error(`This movement does not fit ${this.person.name}: the bones have other names.`)
    if (side === 0 && this.sides[0]?.movement !== movement) this.uncompare()
    this.sides[side] = { movement, version, clip, pose, info: describe(clip) }
    this.go(this.t)
    return true
  }

  uncompare() {
    this.asked[1]++
    this.sides[1] = null
    this.go(this.t)
  }

  get duration() { return longest(this.sides.map(s => s?.info)) }

  go(t) {
    this.t = t
    this.sides.forEach((s, i) => {
      if (!s) return
      s.pose(localTime(t, s.info))
      this.actors[i].root.updateMatrixWorld(true)
    })
    if (this.follow && this.sides[0]) {
      const at = this.follow.where(), d = at.clone().sub(this.follow.at)
      this.camera.position.add(d)
      this.controls.target.add(d)
      this.follow.at = at
      this.camera.updateMatrixWorld()
    }
    this.onChange()
  }

  /** Where the character has got to on the floor. Running in place does not count. */
  place(side = 0) {
    const v = new THREE.Vector3(), o = this.sides[side]?.info.travels && (this.bone('Root', side) ?? this.bone('Hips', side))
    return o ? v.setFromMatrixPosition(o.matrixWorld).setY(0) : v
  }

  middleOf(bones) {
    const v = new THREE.Vector3(), w = new THREE.Vector3(), found = bones.map(n => this.bone(n)).filter(Boolean)
    if (!found.length) return null
    for (const o of found) v.add(w.setFromMatrixPosition(o.matrixWorld))
    return v.divideScalar(found.length)
  }

  has(name) { return !VIEWS[name].bones || !!this.bone(VIEWS[name].bones[0]) }

  view(name) {
    const v = VIEWS[name], h = this.person.height, a = v.turn * Math.PI / 180, b = v.rise * Math.PI / 180
    const where = v.bones ? () => this.middleOf(v.bones) : () => this.place()
    const at = where() ?? new THREE.Vector3(), target = v.bones ? at.clone() : at.clone().add(new THREE.Vector3(this.person.middle.x, h * v.at, this.person.middle.z))
    this.camera.position.set(Math.sin(a) * Math.cos(b), Math.sin(b), Math.cos(a) * Math.cos(b)).multiplyScalar(h * v.far).add(target)
    this.controls.target.copy(target)
    this.follow = { where, at }
    this.controls.update()
    this.onChange()
  }

  /** A narrow window opens the lens, so that the whole character fits. */
  lens(aspect) {
    this.camera.aspect = aspect
    this.camera.fov = Math.atan(Math.tan(LENS * Math.PI / 360) * Math.max(1, .75 / aspect)) * 360 / Math.PI
    this.camera.updateProjectionMatrix()
  }

  draw() {
    const r = this.renderer, L = this.canvas.clientWidth, H = this.canvas.clientHeight, ratio = Math.min(devicePixelRatio || 1, 2)
    if (!L || !H) return
    if (r.getPixelRatio() !== ratio) r.setPixelRatio(ratio)
    const size = r.getSize(new THREE.Vector2())
    if (size.x !== L || size.y !== H) r.setSize(L, H, false)
    const shown = this.sides[1] ? [0, 1] : [0], w = L / shown.length
    r.setScissorTest(true)
    shown.forEach((side, i) => {
      this.actors.forEach((a, k) => { if (a) a.root.visible = k === side && !!this.sides[k] })
      const s = this.sides[side], h = this.person?.height ?? 1, p = this.place(side)
      // Running in place: the floor is what moves
      const way = s?.info.loop ? s.info.speed * s.info.duration : 0, whole = TILE * this.unit
      const tile = way ? way / Math.max(1, Math.round(way / whole)) : whole       // fits whole times in a loop, so that the floor does not jump
      this.grid.scale.setScalar(tile / TILE)
      this.grid.position.z = -((s ? localTime(this.t, s.info) * s.info.speed : 0) % tile)
      this.sun.target.position.copy(p)
      this.sun.position.set(1.4 * h, 2.9 * h, 2 * h).add(p)
      this.lens(w / H)
      r.setViewport(i * w, 0, w, H)
      r.setScissor(i * w, 0, w, H)
      r.render(this.scene, this.camera)
    })
    r.setScissorTest(false)
  }

  /** The body part under a point of the canvas, in the current pose; null when there is nobody there. */
  touch(x, y) {
    const L = this.canvas.clientWidth, H = this.canvas.clientHeight, w = this.sides[1] ? L / 2 : L, side = this.sides[1] && x >= w ? 1 : 0
    if (!this.sides[side]) return null
    this.lens(w / H)
    const ray = new THREE.Raycaster(), meshes = this.actors[side].meshes
    ray.setFromCamera(new THREE.Vector2((x - side * w) / w * 2 - 1, 1 - y / H * 2), this.camera)
    // The box around a skinned mesh is kept from an earlier pose; without this, a click on a raised arm goes through
    for (const m of meshes) if (m.isSkinnedMesh) m.boundingSphere = m.boundingBox = null
    const [hit] = ray.intersectObjects(meshes, false)
    if (!hit) return null
    let bone = hit.object.userData.name ?? hit.object.name
    if (hit.object.isSkinnedMesh) {
      const { skinIndex: I, skinWeight: W } = hit.object.geometry.attributes, sum = new Map()
      for (const v of [hit.face.a, hit.face.b, hit.face.c]) for (let k = 0; k < 4; k++) {
        const o = hit.object.skeleton.bones[I.getComponent(v, k)]
        sum.set(o, (sum.get(o) ?? 0) + W.getComponent(v, k))
      }
      const o = [...sum].reduce((a, b) => b[1] > a[1] ? b : a)[0]
      bone = o.userData.name ?? o.name
    }
    return { side, bone, part: partName(bone, this.person.bones), point: hit.point.toArray() }
  }

  /** Where a point of the scene is on the canvas; null when it is out of sight. */
  project(point, side) {
    const w = this.canvas.clientWidth / (this.sides[1] ? 2 : 1), H = this.canvas.clientHeight
    this.lens(w / H)
    const v = new THREE.Vector3(...point).project(this.camera)
    return Math.abs(v.x) > 1 || Math.abs(v.y) > 1 || v.z > 1 ? null : { x: (v.x + 1) / 2 * w + side * w, y: (1 - v.y) / 2 * H }
  }

  eye() { return { position: this.camera.position.toArray(), target: this.controls.target.toArray() } }

  look({ position, target }) {
    this.camera.position.fromArray(position)
    this.controls.target.fromArray(target)
    this.follow = { where: () => this.place(), at: this.place() }
    this.controls.update()
    this.onChange()
  }
}
