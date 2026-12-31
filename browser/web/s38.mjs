export const size = [1920, 1080]
export default async ({ p, py, shot, put, wait, c }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(500)
  await p.keyboard.press('F5'); await wait(3500)
  await p.evaluate(() => { globalThis.puts = []; globalThis.rafs = []; const tick = () => { rafs.push(performance.now()); requestAnimationFrame(tick) }; tick(); const o = CanvasRenderingContext2D.prototype.putImageData; CanvasRenderingContext2D.prototype.putImageData = function (...a) { puts.push(performance.now()); return o.apply(this, a) } })
  const cdp = await c.newCDPSession(p); 
  await py(`
import builtins,time,js
import app.widgets.panels as P
builtins.TT=[]
for name in dir(P):
    k=getattr(P,name)
    if isinstance(k,type) and 'render_moving' in k.__dict__:
        def wrap(o):
            def f(s):
                a=js.performance.now(); o(s); TT.append((round(a),round(js.performance.now()-a,1),type(s).__name__))
            return f
        k.render_moving=wrap(k.render_moving)`)
  for (let i = 0; i < 3; i++) {
    await p.evaluate(() => { puts.length = 0; rafs.length = 0 }); await p.keyboard.press('ArrowRight'); await wait(2500)
    console.log(i, await p.evaluate(() => { const d = puts.slice(1).map((x, i) => x - puts[i]).filter(x => x > 1).sort((a, b) => a - b); return { frames: d.length, mid: Math.round(d[d.length >> 1]), p90: Math.round(d[Math.floor(d.length * .9)]), worst: Math.round(d.at(-1)) } })); console.log(await py("r=[(b[0]-a[0],b[1]) for a,b in zip(TT,TT[1:])][-40:]; TT.clear()"));
console.log(await p.evaluate(() => { const a = puts[0], z = puts.at(-1), r = rafs.filter(x => x >= a && x <= z), late = r.slice(1).map((x, i) => Math.round(x - r[i])); return [late.slice(-40).join(' '), puts.slice(-25).map(x => { const k = rafs.filter(y => y <= x).at(-1); return Math.round((x - k) * 10) / 10 }).join(' ')] }))
  }
}
