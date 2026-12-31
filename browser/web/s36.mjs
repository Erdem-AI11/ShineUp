export const size = [1920, 1080]
export default async ({ p, py, shot, put, wait, c }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(500)
  await p.keyboard.press('F5'); await wait(3500)
  await p.evaluate(() => { globalThis.puts = []; const o = CanvasRenderingContext2D.prototype.putImageData; CanvasRenderingContext2D.prototype.putImageData = function (...a) { puts.push(performance.now()); return o.apply(this, a) } })
  await py(`
import cProfile,builtins
builtins.pr=cProfile.Profile(); pr.enable()`)
  for (let i = 0; i < 8; i++) {
    await p.evaluate(() => { puts.length = 0 }); await p.keyboard.press('ArrowRight'); await wait(2500)
    console.log(i, await p.evaluate(() => { const d = puts.slice(1).map((x, i) => x - puts[i]).filter(x => x > 1).sort((a, b) => a - b); return { frames: d.length, mid: Math.round(d[d.length >> 1]), p90: Math.round(d[Math.floor(d.length * .9)]), worst: Math.round(d.at(-1)) } })); if (i == 3) await shot('q1')
  }
  console.log(await py(`
import pstats,io
pr.disable(); s=io.StringIO(); pstats.Stats(pr,stream=s).sort_stats('tottime').print_stats(28); r=s.getvalue()[-3600:]`))
}
