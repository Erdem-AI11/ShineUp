export default async ({ p, py, shot, put, wait }) => {
  p.on('filechooser', async c => { console.log('CHOOSER', await c.element().getAttribute('accept')); await c.setFiles([]) })
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(1000)
  const calls = process.env.CALLS.split(',')
  let i = 0
  for (const c of calls) {
    i++; p.log.length = 0; const t = Date.now()
    if (/^\d+:\d+$/.test(c)) { const [x, y] = c.split(':').map(Number); await p.mouse.click(x, y) }
    else await p.evaluate(m => shine.py.runPython(`
import shineweb, traceback, js
from PySide6.QtCore import QTimer
def _go():
    try: shineweb.window.${m}()
    except BaseException: js.console.log('RAISED ${m} ' + traceback.format_exc()[-900:])
QTimer.singleShot(0, _go)`), c)
    await wait(+process.env.WAIT || 1500); await shot('q' + i)
    console.log(i, c, Date.now() - t)
    for (let k = 0; k < 2; k++) { await p.keyboard.press('Escape'); await wait(150) }
    const left = await p.evaluate(() => shine.py.runPython(`
import shineweb
from PySide6.QtWidgets import QApplication
def _close():
    o = []
    for x in (QApplication.activePopupWidget(), QApplication.activeModalWidget()):
        if x is not None: o.append(str(x)[:80]); x.close()
    return ' '.join(o)
_close()`)); if (left) console.log('   still open:', left); await wait(250)
  }
}
