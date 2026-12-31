// the bells of the wheel and the countdown really sound
export default async ({ p, py, wait }) => {
  await p.evaluate(() => { const old = HTMLMediaElement.prototype.play; window._pl = []; HTMLMediaElement.prototype.play = function () { this.addEventListener('ended', () => _pl.push('ended ' + this.duration), { once: true }); _pl.push('play'); window._e=this;  return old.call(this) } })
  console.log(await py("w.start_blank_slide(); from app.wheel import *; import app.wheel as W, app.countdown as C, inspect; w._c=[]\nfor M in (W,C):\n    for n,k in vars(M).items():\n        if isinstance(k,type) and k.__module__==M.__name__ and any('chime' in a for a in vars(k)): w._c.append((n,[a for a in vars(k) if 'chime' in a or 'ring' in a], str(inspect.signature(k.__init__))))\nr=w._c"))
  await p.mouse.click(911, 853); await wait(1500)
  console.log(await py("import app.wheel as W, app.countdown as C\nh=w._h=W.__dict__.get('WheelHub')(None,lambda:None); h.play_chime(); r='ok'").catch(e => e.message)); await wait(2500); console.log(await p.evaluate(() => _pl.join(' | ') + JSON.stringify([_e.currentTime,_e.duration,_e.paused,_e.error?.message,_e.volume,_e.muted,_e.src])))
}
