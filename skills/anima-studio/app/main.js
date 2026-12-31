// Buttons, timeline, movements and requests.
import { markOf, sideOf, subject } from './request.js'
import { takePhotos } from './photo.js'
import { Stage, VIEWS } from './stage.js'

const $ = id => document.getElementById(id)
const make = (tag, text, props = {}) => Object.assign(document.createElement(tag), { textContent: text }, props)
const seconds = t => `${t.toFixed(2)} s`
const LATE = 8000

const stage = new Stage($('canvas'))
const now = { playing: false, rate: 1, last: 0, dirty: true, project: null, mark: null, isNew: false }

const notice = text => { $('notice').textContent = text; $('notice').hidden = !text }
const who = () => stage.person?.id ?? null

function go(t) {
  stage.go(t)
  $('time').value = t
  $('clock').textContent = seconds(t)
  about()
}

function play(yes) {
  now.playing = yes
  now.last = performance.now()
  $('play').textContent = yes ? 'Pause' : 'Play'
  about()
}

/** One frame to the side, always landing on a recorded frame. */
function step(n) {
  if (!stage.sides[0]) return
  play(false)
  const { fps } = stage.sides[0].info, end = Math.round(stage.duration * fps), k = Math.round(stage.t * fps) + n
  go(Math.min((k < 0 ? end : k > end ? 0 : k) / fps, stage.duration))
}

function tick(time) {
  requestAnimationFrame(tick)
  if (now.playing && stage.duration) {
    go((stage.t + Math.min(Math.max(time - now.last, 0), 250) / 1000 * now.rate) % stage.duration)
    now.last = time
  }
  if (!now.dirty) return
  now.dirty = false
  stage.draw()
  showMark()
}

// ---- Lists

const movementOf = id => now.project.movements.find(m => m.id === id)
const versionsOf = m => m.versions.filter(v => v.files[who()])

function showWho() {
  $('who').replaceChildren(...now.project.characters.map(c => {
    const b = make('button', c.name, { onclick: () => choose(c.id) })
    b.setAttribute('aria-pressed', c.id === who())
    return b
  }))
  const lines = [...now.project.waiting.map(n => `${n} is not ready yet. Ask your AI to prepare it.`), ...now.project.broken.map(n => `Could not read ${n}.`)]
  $('waiting').hidden = !lines.length
  $('waiting').replaceChildren(...lines.map(l => make('p', l)))
}

function showMovements() {
  const [a, b] = stage.sides
  $('time').max = stage.duration
  $('names').hidden = !b
  ;[...$('names').children].forEach((s, i) => { s.textContent = stage.sides[i] ? `${stage.sides[i].info.label}, ${stage.sides[i].version}` : '' })
  $('note').textContent = a?.info.note ?? ''
  $('events').replaceChildren(...(a?.info.events ?? []).map(e => {
    const s = make('span', e.name)
    s.style.left = `${e.time / stage.duration * 100}%`
    return s
  }))
  $('movements').replaceChildren(...now.project.movements.map(m => {
    const li = make('li', ''), versions = versionsOf(m), open = m.id === a?.movement
    li.append(make('span', m.label))
    if (!versions.length) {
      li.append(make('span', `not on ${stage.person?.name ?? 'this character'} yet`, { className: 'hint' }))
      return li
    }
    const pick = make('select', '', { ariaLabel: `Version of ${m.label}`, onchange: () => openVersion(m.id, pick.value) })
    pick.append(...versions.map(v => make('option', v.id, { value: v.id })))
    pick.value = open ? a.version : versions.at(-1).id
    const button = make('button', open ? 'Open now' : 'Open', { onclick: () => openVersion(m.id, pick.value) })
    button.setAttribute('aria-pressed', open)
    li.append(pick, button)
    return li
  }))
  const others = a ? versionsOf(movementOf(a.movement) ?? { versions: [] }).filter(v => v.id !== a.version || v.id === b?.version) : []
  $('compare').replaceChildren(make('option', 'nothing', { value: '' }), ...others.map(v => make('option', v.id, { value: v.id })))
  $('compare').value = b?.version ?? ''
  $('compare').disabled = !others.length
  for (const v of $('views').children) v.hidden = !stage.has(v.value)
  go(Math.min(stage.t, stage.duration))
}

/** Opens a version; true when it is the one that stayed on the stage. */
async function openVersion(movement, version) {
  setMark(null)
  let stayed = false
  try {
    const file = movementOf(movement)?.versions.find(v => v.id === version)?.files[who()]
    if (!file) throw new Error(`${version} of this movement is not on ${stage.person.name} yet. Ask your AI to put it there.`)
    stayed = await stage.load(movement, version, file)
    if (!stayed) return false
    notice('')
  } catch (e) { notice(e.message) }
  showMovements()
  return stayed
}

async function compare(version) {
  setMark(null)
  const { movement } = stage.sides[0]
  try {
    if (!version) stage.uncompare()
    else if (!await stage.load(movement, version, movementOf(movement).versions.find(v => v.id === version).files[who()], 1)) return
  } catch (e) { notice(e.message) }
  showMovements()
}

/** Changes the character and keeps the movement when it has it. */
async function choose(id, movement = stage.sides[0]?.movement, version = stage.sides[0]?.version) {
  setMark(null)
  const c = now.project.characters.find(c => c.id === id)
  if (!c) return
  const first = !stage.person
  try {
    if (!await stage.open(c)) return
    localStorage.setItem(`${now.project.project}/character`, id)
    notice('')
  } catch (e) { notice(`Could not open ${c.name}. ${e.message}`); return showWho() }
  showWho()
  const ready = now.project.movements.filter(m => versionsOf(m).length), m = ready.find(m => m.id === movement) ?? ready[0]
  if (!m) { showMovements(); return notice(`${c.name} has no movement yet. Ask your AI to put one on it.`) }
  const v = versionsOf(m)
  await openVersion(m.id, v.some(x => x.id === version) && m.id === movement ? version : v.at(-1).id)
  if (!first) stage.view('front')
}

// ---- Requests

const subjectNow = () => subject({ ...now, sides: stage.sides, t: stage.t, character: who(), camera: stage.eye() })

function about() {
  const s = subjectNow(), open = stage.sides[0]
  let text = 'Whole movement'
  if (now.isNew || !open) text = 'New movement'
  else if (s.part) text = `${s.part[0].toUpperCase()}${s.part.slice(1)}, at ${seconds(s.time)}${stage.sides[1] || s.version !== open.version ? `, in ${s.version}` : ''}`
  else text = `${open.info.label}, ${s.version}, ${s.time === null ? 'whole movement' : `at ${seconds(s.time)}`}`
  const span = $('about').firstElementChild
  if (span.textContent !== text) span.textContent = text
  $('clear').hidden = !now.isNew && !now.mark
  $('text').placeholder = now.isNew ? 'Say what the character should do.' : 'Click a body part and say what to change.'
}

function setMark(m) {
  now.mark = m
  now.dirty = true
  about()
}

function setNew(yes) {
  now.isNew = yes
  setMark(null)
}

function showMark() {
  const side = now.isNew ? -1 : sideOf(now.mark, stage.sides, stage.t, who()), p = side < 0 ? null : stage.project(now.mark.point, side)
  $('mark').hidden = !p
  if (p) Object.assign($('mark').style, { left: `${p.x}px`, top: `${p.y}px` })
}

/** Marks the part at (x, y) at the moment the button went down. */
function click(x, y, t = stage.t) {
  if (now.isNew) return
  const before = stage.t
  stage.go(t)
  const p = stage.touch(x, y)
  if (!p) { stage.go(before); return setMark(null) }
  play(false)
  go(t)
  setMark(markOf(p, stage.sides, t, who(), stage.eye()))
}

async function send() {
  const text = $('text').value, marked = now.mark, wasNew = now.isNew
  const say = (t, bad) => { $('reply').textContent = t; $('reply').className = bad ? 'bad' : '' }
  if (!text.trim()) { $('text').focus(); return say('Write the request first.', true) }
  if ($('send').disabled) return
  $('send').disabled = true
  say('Sending…')
  try {
    const r = await fetch('api/requests', { method: 'POST', body: JSON.stringify({ text, ...subjectNow() }), signal: AbortSignal.timeout(LATE) })
    if (!r.ok) throw new Error()
    const { id } = await r.json()
    if ($('text').value === text) $('text').value = ''
    if (now.isNew === wasNew && now.mark === marked) setNew(false)
    say(`Request ${id} sent.`)
  } catch { say('Could not send. Your text is still here.', true) }
  $('send').disabled = false
  await refresh()
}

const STATUS = { sent: () => 'sent', received: () => 'your AI is on it', done: r => r.done_in ? `done in ${r.done_in}` : 'done', question: () => 'your AI asks' }

function showRequests() {
  const list = now.project.requests
  $('none').hidden = list.length > 0
  $('requests').replaceChildren(...list.toReversed().map(r => {
    const li = make('li', ''), to = make('button', '', { className: 'to', disabled: !r.movement, onclick: () => goTo(r) })
    const where = [r.movement ? `${movementOf(r.movement)?.label ?? r.movement} ${r.version}` : 'new movement', r.part, r.time === null ? null : `at ${seconds(r.time)}`].filter(Boolean).join(', ')
    to.append(make('span', `${r.id}. ${r.text}`, { className: 'said' }), make('span', where, { className: 'where' }))
    li.append(to, make('p', STATUS[r.status]?.(r) ?? r.status, { className: `state ${r.status}` }))
    if (r.answer) li.append(make('p', r.answer, { className: r.status === 'question' ? 'ask' : 'state' }))
    if (r.done_in && r.movement) li.append(make('button', `See ${r.done_in}`, { className: 'link', onclick: () => openVersion(r.movement, r.done_in) }))
    return li
  }))
}

/** Back to the character, version, moment and camera of a request, with its point in sight. */
async function goTo(r) {
  play(false)
  if (r.character && r.character !== who()) await choose(r.character, r.movement, r.version)
  if (stage.sides[1]) await compare('')
  if (!await openVersion(r.movement, r.version)) return
  go(r.time ?? 0)
  if (r.camera) stage.look(r.camera)
  if (r.point) setMark({ ...r })
}

/** Looks for new versions, characters and answers; touches the screen only when something changed. */
async function refresh() {
  const link = $('link')
  try {
    const r = await fetch('api/state', { signal: AbortSignal.timeout(LATE) })
    if (!r.ok) throw new Error()
    const next = await r.json(), old = now.project, changed = k => JSON.stringify(old?.[k]) !== JSON.stringify(next[k])
    now.project = next
    if (['characters', 'waiting', 'broken'].some(changed)) showWho()
    if (['characters', 'movements'].some(changed) && stage.person) showMovements()
    if (['requests', 'movements'].some(changed)) showRequests()
    if (old && (old.program !== next.program || old.project !== next.project)) {
      if (!$('text').value.trim() && !now.isNew && !now.mark) return location.reload()
      link.hidden = false
      link.className = ''
      link.textContent = 'The studio was updated. This page reloads after you send or clear this request.'
      now.project = { ...next, program: old.program, project: old.project }
      return
    }
    link.hidden = true
    takePhotos(next)
    if (old && !stage.person && next.characters.length) await choose(next.characters[0].id)
  } catch {
    link.hidden = false
    link.className = 'bad'
    link.textContent = 'The studio is off. Ask your AI to start it again.'
  }
}

async function begin() {
  for (const [rate, label] of [[1, '1x'], [.5, '½'], [.25, '¼']]) {
    const b = make('button', label, { onclick: () => { now.rate = rate; for (const x of $('speeds').children) x.setAttribute('aria-pressed', x === b) } })
    b.setAttribute('aria-pressed', rate === 1)
    $('speeds').append(b)
  }
  for (const [name, v] of Object.entries(VIEWS)) $('views').append(make('button', v.label, { value: name, hidden: true, onclick: () => stage.view(name) }))
  $('play').onclick = () => play(!now.playing)
  $('before').onclick = () => step(-1)
  $('after').onclick = () => step(1)
  $('time').oninput = () => { play(false); go(+$('time').value) }
  $('notice').onclick = () => { if (stage.sides[0]) notice('') }
  $('compare').onchange = () => compare($('compare').value)
  $('new').onclick = () => { setNew(true); $('text').focus() }
  $('clear').onclick = () => setNew(false)
  $('send').onclick = send
  $('text').addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send() } })
  addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey || !stage.sides[0] || e.target.closest?.('textarea, select')) return
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); step(e.key === 'ArrowLeft' ? -1 : 1) }
    if (e.key === ' ' && !e.target.closest?.('button')) { e.preventDefault(); play(!now.playing) }
  })
  let down = null
  $('canvas').addEventListener('pointerdown', e => { down = e.isPrimary && e.button === 0 ? [e.offsetX, e.offsetY, stage.t] : null })
  $('canvas').addEventListener('pointerup', e => {
    if (down && stage.sides[0] && Math.hypot(e.offsetX - down[0], e.offsetY - down[1]) < 5) click(...down)
    down = null
  })
  stage.onChange = () => { now.dirty = true }
  new ResizeObserver(() => { now.dirty = true }).observe($('stage'))
  requestAnimationFrame(tick)
  await refresh()
  if (now.project) {
    document.title = `${now.project.name} · Anima Studio`
    const q = new URLSearchParams(location.search), has = id => now.project.characters.some(c => c.id === id)
    const id = [q.get('character'), localStorage.getItem(`${now.project.project}/character`)].find(has) ?? (now.project.characters.find(c => c.id !== 'dummy') ?? now.project.characters[0])?.id   // the person's own first
    if (id) await choose(id, q.get('movement') ?? undefined, q.get('version') ?? undefined)
    else notice('There is no character yet. Ask your AI to add one.')
    if (stage.sides[0]) play(true)
  } else notice('The studio is off. Ask your AI to start it again.')
  const again = async () => { await refresh(); setTimeout(again, 2000) }
  setTimeout(again, 2000)
}

// The AI can drive the page from here
window.studio = { stage, now, go, play, step, open: openVersion, choose, compare, click, goTo, ready: begin() }
