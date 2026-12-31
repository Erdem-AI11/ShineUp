export default async ({ p, py, shot, put, wait, c }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(1000)
  await p.keyboard.press('F5'); await wait(3000); await shot('q1'); await p.keyboard.press('ArrowRight'); await wait(1500); await shot('q2')
}
