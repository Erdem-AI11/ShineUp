export default async ({ p, py, shot, wait }) => {
  const it = () => py("r=[(i['type'],i.get('text')) for i in w.slide_canvas.items]")
  await py("w.start_blank_slide()"); await wait(1200)
  await p.mouse.click(210, 853); await wait(700); await shot('q1'); await p.mouse.click(420, 300); await wait(600); await shot('q2'); console.log(await it())
  await p.keyboard.type('Işık ğüşiöç', { delay: 30 }); await wait(500); await shot('q3'); await p.keyboard.press('Escape'); console.log(await it())
  py("w.settings['wheel_names']=['Ece','Mert','Zeynep']; w.add_canvas_wheel()").then(r => console.log('W', r), e => console.log('E', e.message)); await wait(2000); await shot('q4')
  await p.mouse.click(911, 669); await wait(1200); await shot('q5'); console.log(await it())
}
