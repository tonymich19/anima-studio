// Pictures for the AI: one sheet with every view at every time, taken on a stage of its own, behind what the person is seeing.
import { Stage, VIEWS } from './stage.js'

const W = 420, H = 460
let stage = null, busy = 0

async function sheet({ character, movement, version, views, times }, project) {
  const c = project.characters.find(c => c.id === character), v = project.movements.find(m => m.id === movement)?.versions.find(v => v.id === version)
  if (!c) throw new Error(`There is no character ${character}.`)
  if (!v?.files[character]) throw new Error(`${movement} ${version} is not on ${c.name}.`)
  if (!stage) {
    const canvas = Object.assign(document.createElement('canvas'), { ariaHidden: true })
    canvas.style.cssText = `position:fixed;left:-9999px;top:0;width:${W}px;height:${H}px`
    document.body.append(canvas)
    stage = new Stage(canvas)
  }
  await stage.open(c)
  await stage.load(movement, version, v.files[character])
  const page = Object.assign(document.createElement('canvas'), { width: W * times.length, height: H * views.length }), pen = page.getContext('2d')
  pen.font = '600 17px system-ui, sans-serif'
  views.forEach((view, row) => times.forEach((t, column) => {
    stage.go(t)
    stage.view(view)
    stage.draw()
    pen.drawImage(stage.canvas, column * W, row * H, W, H)
    pen.fillStyle = '#fff'
    pen.fillText(`${VIEWS[view].label}, ${t.toFixed(2)} s`, column * W + 12, row * H + 26)
  }))
  return new Promise(done => page.toBlob(done, 'image/jpeg', .9))
}

export async function takePhotos(project) {
  const job = project.photo
  if (!job || busy === job.id) return
  busy = job.id
  let body, type = 'image/jpeg'
  try { body = await sheet(job, project) } catch (e) { body = String(e.message); type = 'text/plain' }
  try { await fetch(`api/photo/${job.id}`, { method: 'POST', body, headers: { 'Content-Type': type } }) } catch { /* the order stays in line */ }
  busy = 0               // the numbers start again with the studio
}
