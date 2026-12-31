import fs from 'node:fs'
export default async ({ p, py, shot, put, wait }) => {
  p.on('download', async d => { const f = '/tmp/w/full/out-' + d.suggestedFilename().replace(/[^\w.]/g, '_'); await d.saveAs(f); console.log('GOT', f, fs.statSync(f).size) })
  await put('/tmp/w/full/test/two.pdf', '/tmp/two.pdf')
  await p.evaluate(() => { shine.print = b => { console.log('PRINT', b.length, String.fromCharCode(...b.slice(0, 8))) } })
  p.py(`import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, lambda: shineweb.window.import_presentation(['/tmp/two.pdf']))`); await wait(2000); await p.keyboard.press('Tab'); await shot('q1'); await p.mouse.click(590, 420); await wait(5000); await shot('q2')
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, shineweb.window.open_print)"); await wait(2500); await shot('q3')
  await p.mouse.click(1104, 752); await wait(3000); await shot('q4')
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, shineweb.window.export_video)"); await wait(2500); await p.mouse.click(890, 586); await wait(4000); await shot('q5'); await wait(30000); await shot('q6')
}
