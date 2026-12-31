export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(1000)
  await p.mouse.click(1123, 860); await wait(1500)
  console.log(await py(`
from PySide6.QtWidgets import *
s=[x for x in w.findChildren(QStackedWidget) if x.isVisible() and x.width()==312]
r=[]
for st in s:
  for i in range(st.count()):
    g=st.widget(i)
    r.append(('page',i,g.minimumSizeHint().width(), sorted([(b.minimumSizeHint().width(),b.text()) for b in g.findChildren(QToolButton)])[-4:]))
r='\\n'.join(map(str,r))`))
}
