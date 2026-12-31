// live captions with a stand-in for the browser's recognition and translation
export default async ({ p, py, shot, put, wait, c }) => {
  await c.grantPermissions(['microphone'])
  await c.addInitScript(() => {
    let have = 'downloadable', tr = 'downloadable'; window.calls = []
    class R { static available(o) { return Promise.resolve(/en|de|es/.test(o.langs[0]) ? have : 'unavailable') } static install(o) { calls.push(['install', o.langs[0], navigator.userActivation.isActive]); return new Promise(d => setTimeout(() => { have = 'available'; d(true) }, 800)) }
      get processLocally() { return this.pl } set processLocally(v) { this.pl = v }
      start() { calls.push(['start', this.lang, this.pl]); this.on = true; setTimeout(() => this.onstart(), 50); window.rec = this } abort() { calls.push(['abort']); this.on = false; this.onend() }
      say(words, done) { const r = [{ transcript: words }]; r.isFinal = done; this.onresult({ resultIndex: 0, results: [r] }) } }
    Object.defineProperty(window, 'SpeechRecognition', { value: R, configurable: true }); Object.defineProperty(window, 'webkitSpeechRecognition', { value: R, configurable: true })
    window.Translator = { availability: async () => tr, create: async o => { calls.push(['create', o.sourceLanguage + o.targetLanguage, navigator.userActivation.isActive]); await new Promise(d => setTimeout(d, 400)); tr = 'available'; return { translate: async t => ({ 'Good morning everyone': 'Herkese günaydın', 'Today we look at the planets.': 'Bugün gezegenlere bakıyoruz.' })[t] ?? '[' + t + ']' } } }
    navigator.mediaDevices.getUserMedia = async () => { const a = new AudioContext(), o = a.createOscillator(), d = a.createMediaStreamDestination(); o.connect(d); o.start(); return d.stream }
  })
  await p.reload(); await p.waitForFunction(() => document.getElementById('card').hidden, null, { timeout: 40000 }); await wait(800)
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.settings['captions']={'speak':'en','into':'tr','both':True}; w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(500)
  await p.keyboard.press('F5'); await wait(2500); await p.keyboard.press('c'); await wait(1500); await shot('q1')
  const at = () => py(`
from PySide6.QtWidgets import QApplication as A, QWidget
from PySide6.QtCore import QPoint
c=[x for x in A.allWidgets() if type(x).__name__=='CaptionWindow'][-1]; m=c.main.mapToGlobal(QPoint(20,10))
r=[m.x(),m.y(),c.height()]`)
  const go = async () => { const a = JSON.parse(await at()); console.log(JSON.stringify(a)); await p.mouse.click(a[0], a[1]) }
  await go(); await wait(2500); await shot('q2'); await go(); await wait(1800); await shot('q3')
  const say = (t, d) => p.evaluate(([t, d]) => rec.say(t, d), [t, d])
  await say('Good morn', false); await wait(300); await say('Good morning everyone', true); await wait(500); await say('Today we look', false); await wait(300); await say('Today we look at the planets.', true); await wait(900); await shot('q4')
  await p.evaluate(() => rec.onend()); await wait(700); await p.keyboard.press('c'); await wait(600); await shot('q5'); console.log(JSON.stringify(await p.evaluate(() => calls)))
}
