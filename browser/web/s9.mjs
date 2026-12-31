export default async ({ p, py, shot, put, wait }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  const st = `from app.widgets.insert_strip import InsertTool; r=[(t.text()[:8],t.underMouse(),t.isDown()) for t in w.findChildren(InsertTool) if t.underMouse() or t.isDown()]`
  await p.mouse.move(300, 830); await p.mouse.move(307, 860, { steps: 5 }); await p.mouse.down(); await p.mouse.up(); await wait(900); console.log('open', await py(st))
  await p.mouse.move(400, 600, { steps: 8 }); await wait(200); console.log('in popup', await py(st))
  await p.keyboard.press('Escape'); await wait(400); console.log('closed', await py(st))
  await p.mouse.move(700, 500, { steps: 8 }); await wait(300); console.log('moved', await py(st)); await shot('q1')
  await p.mouse.move(511, 860, { steps: 8 }); await wait(300); await p.mouse.move(700, 500, { steps: 8 }); await wait(300); console.log('over another', await py(st))
}
