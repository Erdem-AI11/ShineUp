// a bare page: PySide without the app, for trying one thing. usage: node bare.mjs file.py [shot.png]
import { createRequire } from 'node:module'
import fs from 'node:fs'
const { chromium } = createRequire('/opt/node22/lib/node_modules/')('playwright')
const b = await chromium.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const p = await b.newPage({ viewport: { width: 900, height: 600 } })
p.on('console', m => console.log('>', m.text().slice(0, 1800))); p.on('pageerror', e => console.log('ERR', e.message))
await p.route('**/boot.js', r => r.fulfill({ contentType: 'text/javascript', body: '' })); await p.goto('http://127.0.0.1:8123/')
await p.evaluate(async code => {
  document.getElementById('card').hidden = true
  const { loadPyodide } = await import('/py/pyodide.mjs'); const py = globalThis.py = await loadPyodide({ indexURL: location.href + 'py/' })
  py._module.qtContainerElements = [document.getElementById('qt')]
  py.unpackArchive(await (await fetch('app.zip')).arrayBuffer(), 'zip', { extractDir: '/' })
  await Promise.race([py.runPythonAsync(code).catch(e => console.log(e.message)), new Promise(r => setTimeout(r, 15000))])
}, fs.readFileSync(process.argv[2], 'utf8'))
if (process.argv[3]) { await p.waitForTimeout(500); await p.screenshot({ path: process.argv[3] }) }
await b.close()
