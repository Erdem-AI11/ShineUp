export const opt = {}
export default async ({ p, py, shot, put, wait, c }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(500)
  await p.evaluate(() => { Object.defineProperty(screen, 'isExtended', { value: true, configurable: true }); screen.dispatchEvent(new Event('change')) }); await wait(800)
  console.log(await py("r=[(s.name(),s.geometry().getRect()) for s in app.screens()]"))
  let pop; c.on('page', x => { pop = x; x.on('console', m => console.log('POP', m.text())); console.log('POPUP') })
  await p.keyboard.press('F5'); await wait(2500); await shot('q1')
  await p.mouse.click(938, 627); await wait(5000); await shot('q2')
  console.log(await py("r=[(type(x).__name__,x.isVisible(),x.geometry().getRect(),x.screen().name()[-4:]) for x in app.topLevelWidgets() if x.isVisible()]"))
  if (pop) { await pop.screenshot({ path: '/tmp/w/full/q3.png' }); await p.keyboard.press('ArrowRight'); await wait(2500); await shot('q4'); await pop.screenshot({ path: '/tmp/w/full/q5.png' }); await pop.keyboard.press('ArrowRight'); await wait(1500); console.log('idx', await py("r=[x.selected_index for x in app.topLevelWidgets() if type(x).__name__=='StageOne']")); await pop.close(); await wait(1500); await shot('q6'); await p.mouse.click(1345,60); await wait(2500); await shot('q7') }
}
