export default async ({ p, py, shot, put, wait }) => {
  await p.mouse.click(230, 465); await wait(1500); await p.mouse.click(368, 205); await wait(2500)
  await p.mouse.click(211, 860); await wait(800); await p.mouse.click(600, 400); await wait(1000); await shot('q1')
  await p.keyboard.type('Merhaba ğüşıöç ĞÜŞİÖÇ', { delay: 40 }); await wait(500); await shot('q2')
  await p.keyboard.press('Escape'); await wait(500); await shot('q3')
  await p.mouse.click(1003, 63); await wait(1500); await shot('q4'); await p.keyboard.press('Enter'); await wait(2500); await shot('q5')
  console.log(await py(`import os; r=[(d,f) for d,_,f in os.walk(w.projects_dir)]`)); await wait(2500)
  await p.reload(); await p.waitForFunction(() => document.getElementById('card').hidden, null, { timeout: 40000 }); await wait(1500); await shot('q6')
}
