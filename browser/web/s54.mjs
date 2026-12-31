export default async ({ p, py, shot, wait }) => {
  await py("w.start_blank_slide()"); await wait(1000)
  await py(`
from PySide6.QtCore import QObject,QEvent
from PySide6.QtWidgets import QApplication as A
import traceback
class F(QObject):
    def eventFilter(s,o,e):
        t=e.type()
        if t in (QEvent.FocusIn,QEvent.FocusOut): L.append((t.name,type(o).__name__,e.reason().name))
        elif t in (QEvent.WindowActivate,QEvent.Show,QEvent.Polish,QEvent.WinIdChange,QEvent.PlatformSurface,QEvent.WindowBlocked) and (type(o).__name__=='WheelWindow' or 'Plain' in type(o).__name__): L.append((t.name,''.join(traceback.format_stack()[:-1])[-900:]))
        elif t==QEvent.KeyPress: L.append(('key',e.key()))
        return False
L=[]; w._L=L; w._F=F(); A.instance().installEventFilter(w._F)`)
  await p.mouse.click(950, 853); await wait(1200)
  console.log((await py("r=chr(10).join(map(str,w._L))")).replaceAll("\\n","\n"))
}
