export default async ({ p, py, shot, put, wait, c }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  const st = "r=(w.icon_drawer.isVisible(), w.icon_picker.field.hasFocus(), str(app.focusWidget())[:60])"
  await p.mouse.click(359, 860); await wait(1200)
  await py(`
from PySide6.QtCore import QObject,QEvent
class F(QObject):
    def eventFilter(s,o,e):
        if e.type() in (QEvent.Type.KeyPress,QEvent.Type.ShortcutOverride,QEvent.Type.Shortcut): L.append((type(o).__name__,o.objectName(),e.type().name))
        return False
L=w._L=[]; w._f=F(); app.installEventFilter(w._f)`)
  await p.keyboard.press('Escape'); await wait(300); console.log('esc', await py(st), await py('r=w._L; w._L=[]'))
  await p.keyboard.press('Escape'); await wait(300); console.log('esc', await py(st))
}
