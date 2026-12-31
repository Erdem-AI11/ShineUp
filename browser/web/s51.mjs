// from a clean start to a saved, reopened and shown presentation, by hand
export default async ({ p, py, shot, wait }) => {
  p.on('download', d => console.log('DOWNLOAD', d.suggestedFilename())); p.on('pageerror', e => console.log('ERR', e.message.slice(0, 200)))
  await shot('q1'); await p.mouse.click(225, 430); await wait(1500); await shot('q2')
  await p.mouse.click(370, 205); await wait(1800)
  await p.mouse.click(210, 853); await wait(600); await p.mouse.click(420, 300); await wait(500)
  await p.keyboard.type('Işık ve gölge üzerine ğüşiöç', { delay: 30 }); await wait(500); await shot('q3'); await p.keyboard.press('Escape')
  console.log(await py("r=[(i['type'],i.get('text')) for i in w.slide_canvas.items]"))
  await py("w.add_question_slide()"); await wait(500); await p.mouse.click(950, 853); await wait(1500); await p.keyboard.type('Ada\nCan\nEce', { delay: 40 }); await wait(500); await shot('q4')
  await p.mouse.click(911, 669); await wait(1000); await shot('q5')
  await p.keyboard.press('Control+s'); await wait(2500); await shot('q6'); await p.keyboard.press('Enter'); await wait(2500); await shot('q7')
  await p.reload(); await p.waitForFunction(() => window.shine?.ready || document.querySelector('#qt')?.firstElementChild?.shadowRoot?.querySelector('.shown'), null, { timeout: 30000 }); await wait(6000); await shot('q8')
  await p.mouse.click(555, 215); await wait(3500); await shot('q9'); await p.keyboard.press('Escape'); await wait(1500); await shot('q10')
}
