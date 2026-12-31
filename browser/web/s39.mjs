export default async ({ p, py, shot, put, wait }) => {
  p.on('crash', () => console.log('CRASH')); p.on('close', () => console.log('CLOSED'))
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(800)
  const go = async (n, f, ms = 1500) => { await f(); await wait(ms); await shot(n) }
  await go('q1', () => p.keyboard.press('Control+f')); await p.keyboard.type('gezegen', { delay: 40 }); await wait(700); await shot('q2')
  await p.keyboard.press('Escape'); await wait(300); await p.keyboard.press('Escape'); await wait(500)
  await go('q3', () => py("w.open_slide_master()")); await py("w.close_slide_master()"); await wait(500)
  await p.mouse.click(1187, 1062 * .8); await wait(1500); await shot('q4')
  await p.keyboard.press('Escape'); await go('q5', () => p.keyboard.press('Control+s'), 2500)
  console.log(await py("r=[(i['type'],) for i in w.slide_canvas.items]"))
  await go('q6', () => p.keyboard.press('Control+p'), 2500)
}
