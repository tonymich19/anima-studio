// Lets Node find the bundled three.js the way the page does.
import { registerHooks } from 'node:module'
const app = new URL('../skills/animation-studio/app/', import.meta.url)
registerHooks({ resolve: (name, context, next) => next(name === 'three' ? new URL('vendor/build/three.module.js', app).href
  : name.startsWith('three/addons/') ? new URL(`vendor/examples/jsm/${name.slice(13)}`, app).href : name, context) })
