// 3.6: "Tüm metin" (Ctrl+F) opens, and the animation drawer is whole
export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(800)
  await p.keyboard.press('Control+f'); await wait(2500); await shot('q1'); await p.keyboard.press('Escape'); await wait(600)
  console.log(await py("r=[n for n in dir(w) if 'anim' in n and callable(getattr(w,n))][:40]"))
  await p.mouse.click(1122, 860); await wait(1500); await shot('q2')
}
