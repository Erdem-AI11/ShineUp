// the buttons for the computer's own screen settings
export default async ({ p, py, shot, wait }) => {
  await p.evaluate(() => { window._go = []; HTMLAnchorElement.prototype.click = function () { _go.push(this.href) } })
  await put0(); async function put0() { console.log(await py("from app import displays as d; r=(d.open_cast_panel.__module__,)")) }
  py("from app import displays as d; d.open_display_settings()").catch(() => {}); await wait(1200); await shot('q1'); await p.keyboard.press('Enter'); await wait(500); await shot('q2')
  await p.evaluate(() => Object.defineProperty(navigator, 'platform', { get: () => 'Win32' })); await py("from app import displays as d; d.open_cast_panel(); d.open_display_settings()"); console.log(await p.evaluate(() => _go.join(' ')))
}
