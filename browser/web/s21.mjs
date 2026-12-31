export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(1000)
  await p.mouse.click(1123, 860); await wait(1500)
  console.log(await py(`
from PySide6.QtWidgets import *
r=[]
for s in w.findChildren(QScrollArea):
    if s.isVisible() and s.widget() and s.widget().width()>s.viewport().width():
        r.append((s.objectName(),s.width(),s.viewport().width(),s.widget().width(),s.widget().minimumSizeHint().width(),s.widget().styleSheet()[:50]))
        for b in s.widget().findChildren(QWidget):
            if b.minimumSizeHint().width()>120 or isinstance(b,QPushButton): r.append((type(b).__name__,getattr(b,'text',str)()[:20],b.minimumSizeHint().width(),b.minimumWidth(),b.width(),b.font().family(),b.font().pixelSize(),b.fontMetrics().horizontalAdvance(getattr(b,'text',str)())))
r='\\n'.join(map(str,r))`))
}
