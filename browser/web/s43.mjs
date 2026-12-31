import fs from 'node:fs'
const sym = new Map(fs.readFileSync('/tmp/w/sym.txt', 'utf8').split('\n').map(l => { const i = l.indexOf(':'); return [l.slice(0, i), l.slice(i + 1)] }))
export default async ({ p, py, wait, c }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  const d = await c.newCDPSession(p); await d.send('Debugger.enable'); await d.send('Debugger.setSkipAllPauses', { skip: false })
  d.on('Debugger.paused', async e => { console.log(e.callFrames.slice(0, 45).map(f => { const m = f.functionName.match(/(\d+)/); return (/wasm/.test(f.url) && m ? sym.get(m[1]) : f.functionName || '?')?.slice(0, 130) }).join('\n')); await d.send('Debugger.resume') })
  py('w.open_all_text(find=True)', 60000); await wait(9000); d.send('Debugger.pause'); await wait(25000); console.log('----'); d.send('Debugger.pause'); await wait(12000)
}
