import fs from 'node:fs'
export default async ({ p, py, shot, put, wait }) => {
  p.on('download', async d => { const f = '/tmp/w/full/out-' + d.suggestedFilename().replace(/[^\w.]/g, '_'); await d.saveAs(f); console.log('GOT', f, fs.statSync(f).size) })
  await put('/tmp/w/full/test/two.pdf', '/tmp/two.pdf')
  p.py(`import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, lambda: shineweb.window.import_presentation(['/tmp/two.pdf']))`); await wait(2000); await p.keyboard.press('Tab'); await p.mouse.click(590, 420); await wait(5000)
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, shineweb.window.export_video)"); await wait(2500); await shot('q1'); await p.mouse.click(890, 586); await wait(1500); await shot('q2'); await wait(15000); await shot('q3')
}
