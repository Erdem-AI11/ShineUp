export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(800)
  console.log(await py(`
from app import vault
f=w.active_project_path; vault.protect(f,'pass'); vault.lock(f); r=str(f), vault.needs_password(f)
`, 90000)); await wait(500); await shot('q0')
  console.log(await py(`w.start_blank_slide()`)); await wait(1000)
  await p.evaluate(() => shine.py.runPython(`
import js,traceback,shineweb
from PySide6.QtCore import QObject,QEvent
from PySide6.QtWidgets import QApplication, QDialog
class C(QObject):
    def eventFilter(s,o,e):
        if e.type() in (QEvent.Type.Show,QEvent.Type.Hide,QEvent.Type.WindowActivate,QEvent.Type.Close,QEvent.Type.KeyPress) and getattr(o,'isWindow',lambda:0)():
            js.console.log(e.type().name+' '+type(o).__name__+' '+(str(e.key())+repr(e.text())+str(e.timestamp())+' spont '+str(e.spontaneous())+' '+str(e.modifiers()) if e.type()==QEvent.Type.KeyPress else '')+' '+''.join(traceback.format_stack(limit=5)[:-1])[-700:])
        return False
import builtins; builtins.cc=C(); QApplication.instance().installEventFilter(cc)
_o=shineweb.window.tool_dialog
def td(*a):
    r=_o(*a); r[0].finished.connect(lambda n: js.console.log('FINISHED '+str(n)+''.join(traceback.format_stack(limit=6)))); return r
shineweb.window.tool_dialog=td`))
  await p.evaluate(() => { for (const k of ['keydown','input','beforeinput']) window.addEventListener(k, e => console.log('DOM KeyPress', k, e.key, e.inputType, e.isTrusted, performance.now() | 0, e.composedPath().slice(0, 3).map(x => x.className).join('/')), true) })
  py('w.take_slides()', 60000).then(x => console.log('taken', x)); await wait(1500); await shot('q1'); await p.mouse.click(700, 405); await wait(700); await shot('q2'); await p.keyboard.press('ArrowDown'); await p.keyboard.press('Enter'); await wait(1500); await p.keyboard.type('pass', { delay: 50 }); await p.keyboard.press('Enter'); await wait(5000); await shot('q3'); await p.mouse.click(620, 455); await wait(300); await p.mouse.click(452, 580); await wait(400); await shot('q4'); await p.mouse.click(1012, 828); await wait(1500); await shot('q5')
}
