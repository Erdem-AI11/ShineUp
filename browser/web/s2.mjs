export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); console.log(await py(`w.open_shineup('/tmp/gs.shineup')`, 60000)); await wait(1500)
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, shineweb.window.start_show)"); await wait(2500)
  for (let i = 1; i < 10; i++) { await p.keyboard.press('ArrowRight'); await wait(900) }
  for (let i = 1; i < 21; i++) { await wait(1500); await shot('p' + i); await p.keyboard.press('ArrowRight'); await wait(300);  if (i < 17) { await p.keyboard.press('ArrowRight') } }
}
