// Render a centered 3D sample and its orthogonal projection onto a given axis.
import { chromium } from 'playwright-core'
import { parseArgs } from 'node:util'
import { mkdir, readFile, unlink, copyFile } from 'node:fs/promises'
import { existsSync, constants } from 'node:fs'
import { spawn } from 'node:child_process'
import { resolve, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { once } from 'node:events'

const { values: args } = parseArgs({
  options: {
    input: { type: 'string' }, out: { type: 'string' },
    fps: { type: 'string', default: '30' }, seconds: { type: 'string', default: '6' },
    height: { type: 'string', default: '720' }, help: { type: 'boolean' }
  }
})
if (args.help || !args.input || !args.out) {
  console.log('node render.mjs --input cloud.json --out OUTPUT [--seconds 6 --height 720 --fps 30]')
  process.exit(args.help ? 0 : 2)
}

const fps = Number(args.fps), height = Number(args.height), seconds = Number(args.seconds)
if (!(Number.isInteger(fps) && fps >= 1 && fps <= 120 && seconds >= 2 && seconds <= 600 &&
      Number.isInteger(height) && height >= 180 && height <= 2160 && height % 18 === 0)) {
  throw new Error('Use 1–120 whole fps, 2–600 seconds and height 180–2160 divisible by 18.')
}
const width = height / 9 * 16, frameCount = Math.ceil(fps * seconds)
const triple = v => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite)
const { points, axis } = JSON.parse((await readFile(args.input, 'utf8')).replace(/^\uFEFF/, ''))
if (!triple(axis) || Math.abs(Math.hypot(...axis) - 1) > 1e-5 ||
    !Array.isArray(points) || points.length < 2 || points.length > 50000 || !points.every(triple)) {
  throw new Error('Expected 2–50000 centered finite XYZ vectors and a unit axis in R³.')
}
const r = points.reduce((max, p) => Math.max(max, Math.hypot(...p)), 0)
if (!(r > 0 && Number.isFinite(r))) throw new Error('Degenerate sample. Check scale and variance.')
const normalized = points.map(p => p.map(x => x / r))
if ([0, 1, 2].some(i => Math.abs(normalized.reduce((sum, p) => sum + p[i], 0)) > 1e-5 * points.length)) {
  throw new Error('Center each column before rendering. Use the same data for PCA and projection.')
}

const chrome = [
  process.env.CHROME_PATH, ...[process.env.ProgramFiles, process.env['ProgramFiles(x86)'], process.env.LOCALAPPDATA]
    .filter(Boolean).flatMap(dir => [join(dir, 'Google/Chrome/Application/chrome.exe'), join(dir, 'Microsoft/Edge/Application/msedge.exe')]),
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium',
  '/usr/bin/chromium-browser', chromium.executablePath()
].find(file => file && existsSync(file))
if (!chrome) throw new Error('Set CHROME_PATH to a local WebGL2-capable Chrome/Chromium executable.')

const dest = resolve(args.out, 'cloud.mp4')
if (existsSync(dest)) throw new Error('Choose a fresh directory. File exists: ' + dest)
await mkdir(resolve(args.out), { recursive: true })
const staging = dest + '.' + process.pid + '.mp4'
const browser = await chromium.launch({ executablePath: chrome, headless: true, chromiumSandbox: true })
let encoder, closed
try {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 })
  const root = fileURLToPath(new URL('.', import.meta.url))
  const urls = new Map([
    ['http://localhost/scene.mjs', join(root, 'scene.mjs')],
    ...['three.module.js', 'three.core.js'].map(name => ['http://localhost/' + name, join(root, 'node_modules/three/build', name)])
  ])
  // Deliver only the three local modules. No web server, CDN or external assets.
  await page.route('**/*', route => {
    const url = route.request().url()
    if (url === 'http://localhost/') return route.fulfill({ contentType: 'text/html', body: '<!doctype html><canvas></canvas>' })
    if (urls.has(url)) return route.fulfill({ contentType: 'text/javascript', path: urls.get(url) })
    return route.abort()
  })
  await page.goto('http://localhost/')
  await page.evaluate(async cfg => {
    window.drawFrame = (await import('./scene.mjs')).makeScene(cfg)
  }, { points: normalized, axis, width, height, frameCount })
  encoder = spawn(process.env.FFMPEG || 'ffmpeg', [
    '-v', 'error', '-n', '-f', 'image2pipe', '-framerate', String(fps), '-i', 'pipe:0',
    '-an', '-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', staging
  ], { stdio: ['pipe', 'ignore', 'inherit'], windowsHide: true })
  closed = once(encoder, 'close')
  closed.catch(() => {}) // A failed spawn also rejects the awaited spawn event.
  await once(encoder, 'spawn')
  let streamError
  encoder.stdin.on('error', err => { streamError = err })
  for (let frame = 0; frame < frameCount; frame++) {
    const png = await page.evaluate(i => window.drawFrame(i), frame)
    if (streamError) throw streamError
    if (encoder.stdin.destroyed) throw new Error('FFmpeg exited before all frames were written.')
    if (!encoder.stdin.write(Buffer.from(png, 'base64'))) await once(encoder.stdin, 'drain')
  }
  encoder.stdin.end()
  const [exit] = await closed
  if (exit !== 0 || streamError) throw streamError || new Error('FFmpeg exit ' + exit)
  await copyFile(staging, dest, constants.COPYFILE_EXCL)
  console.log(JSON.stringify({ file: dest, width, height, fps, frameCount, samples: points.length }))
} finally {
  if (encoder && encoder.exitCode === null) encoder.kill()
  if (closed) await closed.catch(() => {})
  await browser.close()
  await unlink(staging).catch(e => { if (e.code !== 'ENOENT') throw e })
}
