export default async ({ p, py, shot, put, wait }) => {
  let next = '/tmp/w/full/test/Roket.glb'
  p.on('filechooser', async c => { console.log('CHOOSER', await c.element().getAttribute('accept')); await c.setFiles(next) })
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`from app import models; models.SLOWEST=9999; w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(1000)
  await p.mouse.click(110, 450); await wait(1500)
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, lambda: shineweb.window.start_show(True))"); await wait(4000); await shot('q1')
  await p.mouse.move(800, 450); await p.mouse.down(); await p.mouse.move(950, 420, { steps: 12 }); await p.mouse.up(); await wait(800); await shot('q2')
  await p.keyboard.press('Escape'); await wait(1500); await shot('q3')
  await p.mouse.click(110, 190); await wait(800); await p.mouse.click(611, 860); await wait(5000); await shot('q4')
  console.log(await py(`r=w.slide_canvas.selected, len(w.design_pages)`))
}
