export default async ({ p, py, wait, shot }) => {
  await py('w.open_settings()'); await wait(1000)
  let i = 1; for (const y of [230, 390, 430, 470, 510, 550]) { await p.mouse.click(131, y); await wait(500); await shot('q' + i++) }
}
