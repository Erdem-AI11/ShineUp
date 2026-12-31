export default async ({ p, py, shot, put, wait }) => {
  await p.mouse.click(230, 465); await wait(1500); await p.mouse.click(368, 205); await wait(2500); await shot('q1')
  await p.mouse.click(211, 860); await wait(1200); await shot('q2')
  await p.keyboard.type('Merhaba ğüşıöç ĞÜŞİÖÇ', { delay: 40 }); await wait(500); await shot('q3')
  await p.keyboard.press('Escape'); await wait(300); await p.mouse.click(307, 860); await wait(1200); await shot('q4')
  await p.keyboard.press('Escape'); await wait(300); await p.mouse.click(1121, 63); await wait(1200); await shot('q5')
  await p.keyboard.press('Escape'); await wait(300); await p.mouse.click(1003, 63); await wait(2500); await shot('q6')
  await p.mouse.click(1408, 64); await wait(2000); await shot('q7')
  console.log(await py(`import os; r=[(d,f) for d,_,f in os.walk(w.projects_dir)]`))
}
