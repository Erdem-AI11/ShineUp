export default async ({ p, py, shot, put, wait }) => {
  await p.evaluate(() => { shine.pick = async (...a) => { console.log('PICK'); return [] } })
  p.quiet = 0
  for (let i = 0; i < 4; i++) { await p.mouse.click(530, 440); await wait(1500); console.log(i) }
  await p.mouse.move(100, 700); await wait(500); await p.mouse.click(530, 440); await wait(1000); console.log('after move away')
  await p.mouse.click(530, 440, { delay: 60 }); await wait(1000)
}
