export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/two.pdf', '/tmp/two.pdf')
  console.log(await py(`
from PySide6.QtPdf import QPdfDocument
from PySide6.QtCore import QSize
d=QPdfDocument(); a=d.load('/tmp/two.pdf'); im=d.render(1,QSize(960,540)); im.save('/tmp/r.png'); r=(a,d.pageCount(),d.pagePointSize(0),im.pixelColor(5,5).name())`))
  console.log(await py(`import time; t=time.time(); w.import_presentation(['/tmp/two.pdf']); r=(time.time()-t,len(w.design_pages))`, 60000)); await wait(1500); await shot('q1')
  await p.evaluate(() => { const o = shine.print; shine.print = b => { console.log('PRINT', b.length, String.fromCharCode(...b.slice(0, 8))) } })
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, shineweb.window.open_print)"); await wait(2500); await shot('q2')
  await p.keyboard.press('Enter'); await wait(4000); await shot('q3')
}
