export const size = [1920, 1080]
export default async ({ p, py, shot, put, wait, c }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(500)
  await p.keyboard.press('F5'); await wait(3500)
  await p.evaluate(() => { globalThis.puts = []; const o = CanvasRenderingContext2D.prototype.putImageData; CanvasRenderingContext2D.prototype.putImageData = function (...a) { puts.push(performance.now()); return o.apply(this, a) } })
  const cdp = await c.newCDPSession(p); await cdp.send('Profiler.enable'); await cdp.send('Profiler.start')
  for (let i = 0; i < 3; i++) {
    await p.evaluate(() => { puts.length = 0 }); await p.keyboard.press('ArrowRight'); await wait(2500)
    console.log(i, await p.evaluate(() => { const d = puts.slice(1).map((x, i) => x - puts[i]).filter(x => x > 1).sort((a, b) => a - b); return { frames: d.length, mid: Math.round(d[d.length >> 1]), p90: Math.round(d[Math.floor(d.length * .9)]), worst: Math.round(d.at(-1)) } })); if (i == 3) await shot('q1')
  }
  const { profile: f } = await cdp.send('Profiler.stop'), own = {}, id = new Map(f.nodes.map(n => [n.id, n])); let all = 0
  f.samples.forEach((s, i) => { const n = id.get(s).callFrame, k = n.functionName.slice(0, 90) + ' ' + n.url.split('/').pop(); own[k] = (own[k] || 0) + f.timeDeltas[i]; all += f.timeDeltas[i] })
  console.log(Math.round(all / 1000), Object.entries(own).sort((a, b) => b[1] - a[1]).slice(0, 32).map(([k, v]) => (v / 1000).toFixed(0) + ' ' + k).join('\n'))
}
