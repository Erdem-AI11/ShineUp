// node tests.mjs test_a.py test_b.py … — each in a page of its own
import { createRequire } from 'node:module'; import fs from 'node:fs'
const { chromium } = createRequire('/opt/node22/lib/node_modules/')('playwright')
const names = process.argv.slice(2), limit = +process.env.LIMIT || 200, zip = fs.readFileSync('/tmp/w/th/tests.zip').toString('base64'), run = fs.readFileSync('/tmp/w/full/tests.py', 'utf8')
const one = async () => { for (let n; n = names.shift();) {
  const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', env: { ...process.env, LANG: 'C.UTF-8', LC_ALL: 'C.UTF-8' }, args: [...(process.env.JSF ? ['--js-flags=' + process.env.JSF] : []), '--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required'] })
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage(), log = []; let done; const over = new Promise(r => done = r)
  p.on('console', m => { log.push(m.text()); if (m.text().startsWith('RESULT')) done(m.text()) }); p.on('pageerror', e => { log.push('PAGEERR ' + e.message + e.stack) }); p.on('crash', () => done('CRASH'))
  await p.addInitScript(([n, z, r]) => { globalThis.testName = n; Object.defineProperty(screen, 'isExtended', { value: true, configurable: true }); globalThis.testZip = z; globalThis.shineRun = `
import js, base64, io, zipfile
zipfile.ZipFile(io.BytesIO(base64.b64decode(js.testZip))).extractall('/app')
` + r }, [n, zip, run])
  const clock = setTimeout(() => done('LATE'), limit * 1000)
  p.goto('http://127.0.0.1:8123/').catch(() => 0)
  const r = await over; clearTimeout(clock); fs.writeFileSync(`/tmp/w/th/${n}.web`, log.join('\n') + '\n' + r)
  console.log(n, r.startsWith('RESULT PASS') ? r : r.trim().split('\n').slice(-2).join(' | ').slice(0, 700)); await b.close().catch(() => 0)
} }
await Promise.all(Array.from({ length: +process.env.J || 3 }, one))
