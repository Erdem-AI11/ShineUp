// usage: node drive.mjs script.mjs — script default-exports async ({p, py, shot, put, wait})
import { open } from './t.mjs'; import fs from 'node:fs'; import path from 'node:path'
const s = await import(path.resolve(process.argv[2])), { b, c, p } = await open(s.size, { wait: 60000, ...s.opt }); await p.ready; await p.waitForTimeout(700)
const wait = ms => p.waitForTimeout(ms), shot = n => p.screenshot({ path: `/tmp/w/full/${n}.png` })
// runs inside Qt's loop, on a stack that may wait; the answer is what `r` holds
const py = (code, limit = 20000) => p.evaluate(([c, l]) => new Promise((done, fail) => {
  shine.told = done; const late = setTimeout(() => done('(no answer in ' + l + ' ms)'), l)
  shine.py.globals.get('__builtins__'); const run = shine.py.runPython(`
def _job(code):
    import js, traceback
    from PySide6.QtCore import QTimer
    import shineweb
    space = {'w': shineweb.window, 'app': shineweb.app_, 'r': None, 'wait': shineweb.settle}
    def go():
        try: exec(code, space)
        except BaseException: space['r'] = traceback.format_exc()[-1800:]
        js.shine.told(str(space['r']))
    QTimer.singleShot(0, go)
_job`); run(c)
}), [code, limit]).catch(e => 'JS ' + e.message.slice(0, 500))
const put = (from, to) => p.evaluate(([t, d]) => { const s = atob(d); shine.py.FS.writeFile(t, Uint8Array.from(s, x => x.charCodeAt(0))) }, [to, fs.readFileSync(from).toString('base64')])
try { await s.default({ b, c, p, py, shot, put, wait }) } catch (e) { console.log('SCRIPT', e.message.slice(0, 600)) } await b.close()
