import { createRequire } from 'node:module'
const { chromium } = createRequire('/opt/node22/lib/node_modules/')('playwright')
export async function open(size = [1440, 900], opt = {}) {
  const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', env: { ...process.env, LANG: 'C.UTF-8', LC_ALL: 'C.UTF-8' }, args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required'] })
  const c = await b.newContext({ viewport: { width: size[0], height: size[1] }, acceptDownloads: true, ...opt }), p = await c.newPage()
  p.log = []
  p.on('console', m => { const t = m.text(); p.log.push(t); const s_ = (p.seen ??= {}); s_[t] = (s_[t] || 0) + 1; if (!/GPU stall|isplays.py|QScreen Windows calls/.test(t) && !p.quiet && s_[t] < 3) console.log('>', t.slice(0, +process.env.LONG || 1500)) }); p.on('pageerror', e => console.log('ERR', e.message, (e.stack || '').slice(0, 1200)))
  if (opt.run) await p.addInitScript(c => { globalThis.shineRun = c }, opt.run); const t0 = Date.now(); await p.goto('http://127.0.0.1:8123/')
  p.ready = p.waitForFunction(() => document.getElementById('card').hidden || /açılamadı|eski/.test(document.getElementById('say').textContent), null, { timeout: opt.wait || 90000 }).then(() => console.log('ready in', Date.now() - t0), e => console.log('NOT READY', e.message.slice(0, 80)))
  p.py = code => p.evaluate(c => { const r = shine.py.runPython(c); return r?.toJs ? r.toJs() : r }, code)
  return { b, c, p }
}
