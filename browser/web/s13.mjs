import fs from 'node:fs'
export default async ({ p, py, shot, put, wait }) => {
  p.on('download', async d => { const f = '/tmp/w/full/out-' + d.suggestedFilename().replace(/[^\w.]/g, '_'); await d.saveAs(f); console.log('GOT', f, fs.statSync(f).size) })
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(1000)
  const run = c => p.py(`
import shineweb, traceback, js
from PySide6.QtCore import QTimer
w=shineweb.window
def _go():
    try: ${c}
    except BaseException: js.console.log('RAISED ' + traceback.format_exc()[-1200:])
QTimer.singleShot(0, _go)`)
  let i = 0
  for (const [c, ms] of [['w.export_slide()', 3000], ['w.export_pdf()', 14000], ['w.export_shineup()', 5000], ['w.open_print()', 4000], ['w.export_presentation(False)', 22000]]) {
    const t = Date.now(); await run(c); await wait(ms); await shot('q' + ++i); console.log(c, Date.now() - t); await p.keyboard.press('Escape'); await wait(300); await p.keyboard.press('Escape'); await wait(300)
  }
}
