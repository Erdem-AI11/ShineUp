export default async ({ p, py, wait }) => {
  const pre = `
from PySide6.QtWidgets import *
from PySide6.QtCore import *
import time,js,shineweb
log=[]
a=QDialog(w); a.finished.connect(lambda n: log.append(('A done',n,time.time()-t0)))
t0=time.time()
QTimer.singleShot(2500,a.accept)
`
  const t = { plain: '', wait: 'QTimer.singleShot(300,lambda:(shineweb._wait(js.shine.sleep(200)),log.append("waited")))', nested: 'b=QDialog(w)\nQTimer.singleShot(300,lambda:log.append(("b",b.exec())))\nQTimer.singleShot(900,b.accept)',
   both: 'b=QDialog(w)\nQTimer.singleShot(300,lambda:log.append(("b",b.exec())))\nQTimer.singleShot(900,lambda:(shineweb._wait(js.shine.sleep(200)),b.accept()))' }
  for (const k in t) console.log(k, await py(pre + t[k] + '\nr=a.exec(),round(time.time()-t0,1),log', 8000))
}
