import fs from 'node:fs'
export default async ({ p, py, shot, put, wait }) => {
  p.on('download', async d => { const f = '/tmp/w/full/out-' + d.suggestedFilename(); await d.saveAs(f); console.log('GOT', f, fs.statSync(f).size) })
  p.context().on('page', n => console.log('TAB', n.url()))
  await put('/tmp/w/full/test/ses.mp3', '/tmp/ses.mp3')
  p.py(`
import shine_video, shineweb
from PySide6.QtGui import QImage
from pathlib import Path
from PySide6.QtCore import QTimer
def go():
  global w
  s = shine_video.decode('/tmp/ses.mp3'); print('heard', len(s), max(s))
  i = QImage(1280,720,QImage.Format.Format_RGB32); i.fill(0x336699)
  Path('/İndirilenler').mkdir(exist_ok=True)
  w = shine_video.VideoWriter('/İndirilenler/s.mp4', (i for _ in range(90)), 90, (1280,720), s, parent=shineweb.window); w.finished.connect(lambda e: print('END', repr(e)))
  w.start()
QTimer.singleShot(0, go)
`); await wait(5000)
  p.py("from PySide6.QtGui import QDesktopServices as D; from PySide6.QtCore import QUrl; D.openUrl(QUrl.fromLocalFile('/İndirilenler/s.mp4'))"); await wait(1500)
}
