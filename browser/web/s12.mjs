export const size = [900, 560]
export default async ({ p, py, shot, put, wait }) => {
  p.on('filechooser', async c => { await c.setFiles('/tmp/w/full/test/Roket.glb') })
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`from app import models; models.SLOWEST=9999; w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(1000)
  await p.mouse.click(110, 440); await wait(700); await p.keyboard.press('Shift+F5'); await wait(4500); await Promise.race([shot('q1'), wait(9000)])
  await p.mouse.move(450, 330); await p.mouse.down(); await p.mouse.move(560, 280, { steps: 12 }); await wait(300); await Promise.race([shot('q2'), wait(9000)]); await p.mouse.up()
  await p.keyboard.press('Escape'); await wait(1500)
  console.log(await py(`w.open_create_hub()`,1500)); await p.keyboard.press('Enter'); await wait(1500)
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, shineweb.window.choose_model)"); await wait(5000); await Promise.race([shot('q3'), wait(9000)])
}
