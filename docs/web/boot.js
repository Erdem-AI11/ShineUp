// Opens the real Shine Up in the page: Python and Qt as WebAssembly, the app's own code unchanged.
import { loadPyodide } from './py/pyodide.mjs'
import { Desk } from './desk.js'
const $ = id => document.getElementById(id)
const turkish = /^(tr|az)/i.test(navigator.language), words = (tr, en) => turkish ? tr : en
const say = (tr, en) => { $('say').textContent = words(tr, en) }
const button = (tr, en, press) => { const b = Object.assign(document.createElement('button'), { textContent: words(tr, en), onclick: press }); $('card').querySelector('button')?.remove(); $('card').append(b); return b }
let py, part = 0
const fill = to => { part = Math.max(part, to); $('fill').style.width = `${part * 100}%` }
const pause = ms => new Promise(done => setTimeout(done, ms))

const shine = globalThis.shine = {
  sleep: pause,
  spawn(job) { const run = job.callPromising ?? job; setTimeout(() => (job.callPromising ? job.callPromising() : run()).catch?.(e => console.error(e)), 0) },
  async fetch(url, method, headers, body, limit) {
    const stop = new AbortController(), clock = setTimeout(() => stop.abort(), limit)
    try {
      const got = await fetch(url, { method, headers, body: body ?? undefined, signal: stop.signal })
      return { status: got.status, reason: got.statusText, url: got.url, headers: [...got.headers], body: await got.arrayBuffer() }
    } catch (e) { return { error: String(e.message || e), late: stop.signal.aborted } } finally { clearTimeout(clock) }
  },
  pick(accept, several) {
    return new Promise(done => {
      const field = Object.assign(document.createElement('input'), { type: 'file', accept, multiple: several })
      field.style.display = 'none'; document.body.append(field)
      const end = files => { field.remove(); done(files) }
      field.addEventListener('change', () => end([...field.files])); field.addEventListener('cancel', () => end([]))
      field.click()
    })
  },
  show(name, bytes) {
    const type = { mp4: 'video/mp4', pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', gif: 'image/gif', mp3: 'audio/mpeg', wav: 'audio/wav' }[name.split('.').pop().toLowerCase()]
    if (type) open(URL.createObjectURL(new Blob([bytes], { type })), '_blank')
  },
  download(name, bytes) {
    const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([bytes])), download: name })
    link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 60000)
  },
  // The browser's own print window, with the sheets the app made.
  print(bytes) {
    const url = URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }))
    document.getElementById('paper')?.remove()
    const frame = Object.assign(document.createElement('iframe'), { id: 'paper', src: url })
    frame.style.cssText = 'position:fixed;right:0;bottom:0;width:1px;height:1px;border:0;opacity:0'
    frame.onload = () => { try { frame.contentWindow.focus(); frame.contentWindow.print() } catch { window.open(url, '_blank') } }
    document.body.append(frame)
  },
  film: () => import('./film.js'),
  // PDF pages as pictures, for the pages the app's own reader can't take apart.
  pdf: {
    kept: new Map(), next: 1,
    async open(data) {
      const lib = this.lib ??= await import('./pdf/pdf.min.mjs')
      lib.GlobalWorkerOptions.workerSrc = new URL('./pdf/pdf.worker.min.mjs', location.href).href
      const at = new URL('./pdf/', location.href).href
      const got = await lib.getDocument({ data, cMapUrl: at + 'cmaps/', standardFontDataUrl: at + 'standard_fonts/', wasmUrl: at + 'wasm/', isEvalSupported: false }).promise
      this.kept.set(this.next, got)
      return [this.next++, got.numPages]
    },
    async size(id, n) { const v = (await this.kept.get(id).getPage(n + 1)).getViewport({ scale: 1 }); return [v.width, v.height] },
    async draw(id, n, w, h) {
      const page = await this.kept.get(id).getPage(n + 1), one = page.getViewport({ scale: 1 }), view = page.getViewport({ scale: w / one.width })
      const canvas = Object.assign(document.createElement('canvas'), { width: w, height: h }), pen = canvas.getContext('2d', { willReadFrequently: true })
      pen.fillStyle = '#fff'; pen.fillRect(0, 0, w, h)
      await page.render({ canvas, canvasContext: pen, viewport: view }).promise
      return new Uint8Array(pen.getImageData(0, 0, w, h).data.buffer)
    },
    close(id) { this.kept.get(id)?.loadingTask?.destroy(); this.kept.delete(id) },
  },
  keeping: null, full: false, unsaved: false,
  // One tab at a time: two would write over each other's presentations.
  async alone() {
    if (!navigator.locks) return
    const talk = new BroadcastChannel('shineup-tab')
    const take = wait => new Promise(done => {
      navigator.locks.request('shineup-tab', wait ? {} : { ifAvailable: true }, lock => {
        done(!!lock); if (lock) return new Promise(free => { this.free = free })
      })
    })
    talk.onmessage = async ({ data }) => {
      if (data !== 'mine' || !this.free) return
      this.draft?.(); while (this.keeping) await this.keeping
      if (py) await this.keep()
      this.unsaved = false; this.free(); this.free = null; location.replace('?away')
    }
    if (location.search === '?away') {
      history.replaceState(null, '', location.pathname); $('bar').hidden = true
      say('Shine Up başka bir sekmede açıldı.', 'Shine Up was opened in another tab.')
      await new Promise(done => button('Burada aç', 'Open here', done))
    }
    if (!await take(false)) {
      $('bar').hidden = true; say('Shine Up başka bir sekmede açık. Burada açarsan oradaki kapanır, yaptıkların kaybolmaz.', 'Shine Up is open in another tab. Opening it here closes it there, and nothing is lost.')
      await new Promise(done => button('Burada aç', 'Open here', done))
      const mine = take(true); talk.postMessage('mine'); await mine
    }
    $('card').querySelector('button')?.remove(); $('bar').hidden = false
  },
  // Live captions: the browser's own speech recognition and translation, only as they run on this computer.
  hear: {
    tags: { en: 'en-US', de: 'de-DE', es: 'es-ES' }, state: {}, pairs: {}, made: {},
    get kind() { const K = globalThis.SpeechRecognition ?? globalThis.webkitSpeechRecognition; return K && 'available' in K && 'install' in K && 'processLocally' in K.prototype ? K : null },
    async look() {
      for (const [code, tag] of Object.entries(this.tags)) this.state[code] = await Promise.resolve(this.kind?.available({ langs: [tag], processLocally: true })).catch(() => null) ?? 'unavailable'
    },
    translates: () => 'Translator' in globalThis,
    async pair(from, to) {
      const name = from + '-' + to
      if (this.pairs[name] !== 'available') this.pairs[name] = await Translator.availability({ sourceLanguage: from, targetLanguage: to }).catch(() => 'unavailable')
      return this.pairs[name]
    },
    // Both begin at once, while the click still counts: the browser downloads nothing without one.
    async fetch(speech, pairs, progress) {
      const jobs = []
      if (speech) jobs.push(this.kind.install({ langs: [this.tags[speech]], processLocally: true }).then(ok => { if (!ok) throw new Error('refused') }))
      for (const pair of pairs) jobs.push(this.translator(pair, progress))
      try { await Promise.all(jobs); await this.look(); return '' } catch (e) { console.warn('captions', String(e)); return 'network' }
    },
    translator(pair, progress) {
      const [sourceLanguage, targetLanguage] = pair.split('-')
      const made = this.made[pair] ??= Translator.create({ sourceLanguage, targetLanguage, monitor: m => m.addEventListener('downloadprogress', e => progress?.(e.loaded)) })
      return made.then(one => { this.pairs[pair] = 'available'; return one }, e => { delete this.made[pair]; throw e })
    },
    translate: async (pair, words) => (await shine.hear.translator(pair)).translate(words),
    listen(code, tell) {
      const one = new shine.hear.kind(); let over = false, short = 0, began = 0
      Object.assign(one, { lang: shine.hear.tags[code], continuous: true, interimResults: true, processLocally: true })     // never by a server
      const begin = () => { if (over) return; began = performance.now(); try { one.start() } catch (e) { fail(e.message) } }
      const fail = why => { if (over) return; over = true; tell('failed', why) }
      one.onstart = () => { if (!over && !one.told) { one.told = true; tell('ready', '') } }
      one.onresult = e => {
        if (over) return
        let open = ''
        for (let i = e.resultIndex; i < e.results.length; i++) { const words = e.results[i][0].transcript; if (e.results[i].isFinal) { tell('ended', words); open = '' } else open += words }
        if (open) tell('open', open)
      }
      one.onerror = e => { if (!['no-speech', 'aborted', 'network'].includes(e.error)) fail(e.error) }
      one.onend = () => { if (over) return; short = performance.now() - began < 1500 ? short + 1 : 0; if (short > 6) fail('ended'); else setTimeout(begin, 200) }     // it stops by itself after a silence
      begin()
      return { close() { over = true; try { one.abort() } catch { } } }
    },
    // How loud the microphone hears; the sound itself goes nowhere.
    level(tell) {
      let over = false, stream, sound, timer
      navigator.mediaDevices.getUserMedia({ audio: true }).then(got => {
        stream = got; if (over) return got.getTracks().forEach(t => t.stop())
        sound = new AudioContext(); const ear = sound.createAnalyser(), some = new Float32Array(ear.fftSize = 2048); sound.createMediaStreamSource(got).connect(ear)
        timer = setInterval(() => { ear.getFloatTimeDomainData(some); let most = 0; for (const v of some) most = Math.max(most, Math.abs(v)); tell('level', Math.min(1, most)) }, 60)
        got.getTracks()[0].onended = () => { if (!over) tell('lost', 0) }
      }, () => { if (!over) tell('lost', 0) })
      return { close() { over = true; clearInterval(timer); stream?.getTracks().forEach(t => t.stop()); sound?.close() } }
    },
  },
  // Taking the background out of a picture. The model is kept by the browser, apart from the presentations.
  cut: {
    here: false, box: () => caches.open('shineup-cut'),
    async look() { this.here = !!(await (await this.box()).keys()).length },
    async fetch(address, sum, progress) {
      try {
        const came = await bring(address); if (!came.ok) return 'network'
        const parts = []; let have = 0
        for (const reader = came.body.getReader(); ;) { const { done, value } = await reader.read(); if (done) break; parts.push(value); have += value.length; progress(have) }
        const all = new Blob(parts), mark = new Uint8Array(await crypto.subtle.digest('SHA-256', await all.arrayBuffer()))
        if ([...mark].map(b => b.toString(16).padStart(2, '0')).join('') !== sum) return 'network'
        try { await (await this.box()).put('model', new Response(all)) } catch { return 'disk' }
        this.here = true; return ''
      } catch (e) { console.warn('cut', String(e)); return 'network' }
    },
    async run(picture, side) {
      const model = new Uint8Array(await (await (await this.box()).match('model')).arrayBuffer()), work = new Worker(new URL('./cut.js', import.meta.url), { type: 'module' })
      try {
        return await new Promise((done, fail) => {
          work.onmessage = ({ data }) => data.found ? done(data.found) : fail(new Error(data.wrong)); work.onerror = e => fail(new Error(e.message))
          work.postMessage({ model, picture, side }, [model.buffer, picture.buffer])
        })
      } finally { work.terminate() }                 // what it needed is given back at once
    },
  },
  // The phone remote's direct line: the phone offers, this page answers. No server takes part.
  phone(offer, tell) {
    const pc = new RTCPeerConnection({ iceServers: [] }); let over = false; const say = (kind, value) => { if (!over) tell(kind, value) }
    pc.ondatachannel = ({ channel }) => {
      channel.onopen = () => say('open', true); channel.onclose = () => say('open', false)
      channel.onmessage = e => { if (typeof e.data === 'string' && e.data.length < 65536) say('heard', e.data) }
    }
    ;(async () => {
      await pc.setRemoteDescription({ type: 'offer', sdp: offer }); await pc.setLocalDescription(await pc.createAnswer())
      if (pc.iceGatheringState !== 'complete') await new Promise(done => { pc.onicegatheringstatechange = () => { if (pc.iceGatheringState === 'complete') done() }; setTimeout(done, 1000) })
      say('answer', pc.localDescription.sdp)
    })().catch(() => say('open', false))
    return { close() { over = true; pc.close(); setTimeout(() => tell.destroy?.(), 2000) } }
  },
  settings(address) { if (!/Win/.test(navigator.platform)) return false; const a = Object.assign(document.createElement('a'), { href: address }); a.click(); return true },
  keep() {
    if (this.keeping) return this.keeping
    return this.keeping = new Promise(done => {
      try { py.FS.syncfs(false, done) } catch (error) { done(error) }
    }).then(error => {
      this.keeping = null
      // A file that went away while it was being read is simply kept two seconds later.
      this.full = /quota/i.test(`${error?.name} ${error?.message}`)
      if (error && !this.full && !error.errno) console.error('keep', error)
      return !error
    })
  },
  // Escape stays the app's own key while the page has the whole screen (holding it still leaves).
  whole(on) {
    if (on === !!document.fullscreenElement) return
    if (on) document.documentElement.requestFullscreen({ navigationUI: 'hide' }).then(() => navigator.keyboard?.lock?.(['Escape']), () => {})
    else document.exitFullscreen().catch(() => {})
  },
  dress() {},
  light(on) {
    const s = document.documentElement.style
    for (const [k, day, night] of [['bar', '#ffffff', '#1d1e21'], ['line', '#c9ccd1', '#45484e'], ['ink', '#1c1d20', '#e7e8ea'], ['sign', 'none', 'invert(1)']]) s.setProperty('--' + k, on ? day : night)
    s.colorScheme = on ? 'light' : 'dark'; s.background = on ? '#ffffff' : '#141517'
  },
  step() { fill(Math.min(.98, part + .03)) },
  ready() { shine.second.start(); fill(1); $('card').hidden = true; navigator.serviceWorker?.register('sw.js', { updateViaCache: 'none' }).catch(() => {}); performance.mark('ready'); console.info('ready', Math.round(performance.now())) },
  twins: [],
  async over() {
    this.unsaved = false; $('qt').remove(); $('bar').hidden = true; $('card').hidden = false; say('Kaydediliyor…', 'Saving…')
    while (this.keeping) await this.keeping
    await this.keep(); this.free?.(); this.free = null; say('Shine Up kapandı. Sunumların bu tarayıcıda duruyor.', 'Shine Up is closed. Your presentations stay in this browser.')
    button('Yeniden aç', 'Open again', () => location.reload()).focus()
  },
  browser() {
    const brand = navigator.userAgentData?.brands.find(b => !/Not.?A.?Brand|^Chromium$/i.test(b.brand)) ?? navigator.userAgentData?.brands.find(b => b.brand === 'Chromium')
    return brand ? `${brand.brand} ${brand.version}` : navigator.userAgent.match(/(Firefox|Version|Chrome)\/[\d.]+/)?.[0].replace('Version', 'Safari').replace('/', ' ') ?? 'Web'
  },
  // The heavy middle of scrypt, which the browser has no function for.
  mix(given, N, r) {
    const all = given.slice(), words = 32 * r, V = new Uint32Array(N * words), T = new Uint32Array(words), X = new Uint32Array(16), Z = new Uint32Array(16)
    const blocks = B => {
      for (let i = 0; i < 16; i++) X[i] = B[words - 16 + i]
      for (let b = 0; b < 2 * r; b++) {
        for (let i = 0; i < 16; i++) X[i] ^= B[b * 16 + i]
        let [a, c, d, e, f, g, h, j, k, l, m, n, o, p, q, t] = X
        for (let i = 0, u; i < 4; i++) {
          u = a + o | 0; f ^= u << 7 | u >>> 25; u = f + a | 0; k ^= u << 9 | u >>> 23; u = k + f | 0; o ^= u << 13 | u >>> 19; u = o + k | 0; a ^= u << 18 | u >>> 14
          u = g + c | 0; l ^= u << 7 | u >>> 25; u = l + g | 0; p ^= u << 9 | u >>> 23; u = p + l | 0; c ^= u << 13 | u >>> 19; u = c + p | 0; g ^= u << 18 | u >>> 14
          u = m + h | 0; q ^= u << 7 | u >>> 25; u = q + m | 0; d ^= u << 9 | u >>> 23; u = d + q | 0; h ^= u << 13 | u >>> 19; u = h + d | 0; m ^= u << 18 | u >>> 14
          u = t + n | 0; e ^= u << 7 | u >>> 25; u = e + t | 0; j ^= u << 9 | u >>> 23; u = j + e | 0; n ^= u << 13 | u >>> 19; u = n + j | 0; t ^= u << 18 | u >>> 14
          u = a + e | 0; c ^= u << 7 | u >>> 25; u = c + a | 0; d ^= u << 9 | u >>> 23; u = d + c | 0; e ^= u << 13 | u >>> 19; u = e + d | 0; a ^= u << 18 | u >>> 14
          u = g + f | 0; h ^= u << 7 | u >>> 25; u = h + g | 0; j ^= u << 9 | u >>> 23; u = j + h | 0; f ^= u << 13 | u >>> 19; u = f + j | 0; g ^= u << 18 | u >>> 14
          u = m + l | 0; n ^= u << 7 | u >>> 25; u = n + m | 0; k ^= u << 9 | u >>> 23; u = k + n | 0; l ^= u << 13 | u >>> 19; u = l + k | 0; m ^= u << 18 | u >>> 14
          u = t + q | 0; o ^= u << 7 | u >>> 25; u = o + t | 0; p ^= u << 9 | u >>> 23; u = p + o | 0; q ^= u << 13 | u >>> 19; u = q + p | 0; t ^= u << 18 | u >>> 14
        }
        Z.set([a, c, d, e, f, g, h, j, k, l, m, n, o, p, q, t]); const at = (b >> 1) * 16 + (b & 1 ? 16 * r : 0)
        for (let i = 0; i < 16; i++) T[at + i] = X[i] = X[i] + Z[i] | 0
      }
      B.set(T)
    }
    for (let from = 0; from < all.length; from += words * 4) {
      const B = new Uint32Array(all.buffer, from, words)
      for (let i = 0; i < N; i++) { V.set(B, i * words); blocks(B) }
      for (let i = 0; i < N; i++) { const at = (B[words - 16] & N - 1) * words; for (let k = 0; k < words; k++) B[k] ^= V[at + k]; blocks(B) }
    }
    return all
  },
  aes: {
    key: raw => crypto.subtle.importKey('raw', raw, 'AES-GCM', false, ['encrypt', 'decrypt']),
    seal: (key, data, iv, additionalData) => crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData }, key, data),
    open: (key, data, iv, additionalData) => crypto.subtle.decrypt({ name: 'AES-GCM', iv, additionalData }, key, data).catch(() => undefined),
  },
  web: pages(),
  media: players(),
  second: beside(),
}

// The second display: Qt has a screen for it as soon as the computer has one. While the app shows a window there, that
// screen lies in a browser window of its own; the rest of the time it waits, unseen, in this page.
function beside() {
  const box = Object.assign(document.createElement('div'), { shineLeft: 100000 }), later = window.requestAnimationFrame.bind(window)
  let there = false, shown = false, popup = null, details = null, ask = null
  box.style.cssText = 'position:fixed;left:-100000px;top:0;width:1920px;height:1080px'
  // With this page covered, its own clock of pictures stands still; the shown window's goes on.
  window.requestAnimationFrame = f => document.hidden && popup && !popup.closed ? popup.requestAnimationFrame(f) : later(f)
  const other = () => details?.screens.find(s => s !== details.currentScreen)
  const fit = () => shine.desk.fit(box)
  const measure = () => { const s = other(); if (s && !shown) { box.style.width = s.width + 'px'; box.style.height = s.height + 'px'; if (there) fit() } }
  const know = async () => { details ??= await window.getScreenDetails?.().catch(() => null); if (details) { details.onscreenschange = look; measure() } return details }
  function look() {
    const now = !!window.screen.isExtended
    if (now === there) return measure()
    there = now
    if (now) { document.body.append(box); shine.desk.add(box) } else { home(); shine.desk.drop(box); box.remove() }
  }
  function home() {
    ask?.remove(); ask = null
    const old = popup; popup = null
    if (box.ownerDocument !== document) { box.style.cssText = `position:fixed;left:-100000px;top:0;width:${box.clientWidth || 1920}px;height:${box.clientHeight || 1080}px`; document.body.append(box) }
    if (old && !old.closed) old.close()
  }
  function offer() {                           // browsers open a window only from a click
    if (ask) return
    ask = Object.assign(document.createElement('button'), { id: 'beside', textContent: 'Slaytları ikinci ekranda aç', onclick: async () => { ask?.remove(); ask = null; if (!details) await know(); go() } })
    document.body.append(ask)
  }
  function go() {
    if (!shown || popup) return
    const s = other(), where = s ? `left=${s.availLeft},top=${s.availTop},width=${s.availWidth},height=${s.availHeight},fullscreen` : `left=${screen.availLeft + screen.availWidth},top=0,width=1280,height=720`
    popup = window.open('', '', 'popup,' + where)
    if (!popup) return offer()
    const d = popup.document, mine = popup
    d.title = 'Shine Up'; d.documentElement.style.background = d.body.style.background = '#000'; d.body.style.margin = 0; d.documentElement.style.overflow = 'hidden'
    box.style.cssText = 'position:fixed;inset:0'; d.body.append(box); fit()
    const whole = () => { if (!d.fullscreenElement) d.documentElement.requestFullscreen().catch(() => {}) }
    if (s) d.documentElement.requestFullscreen({ screen: s }).catch(() => {}); else {
      const hint = Object.assign(d.createElement('button'), { textContent: 'Bu pencereyi ikinci ekrana taşı, sonra tam ekran için buraya tıkla' })
      hint.style.cssText = 'position:fixed;left:50%;bottom:32px;transform:translateX(-50%);z-index:9;font:16px "Segoe UI",sans-serif;padding:12px 20px;border:1px solid #ff5a2e;border-radius:3px;background:#ff5a2e;color:#fff;cursor:pointer'
      hint.onclick = () => { hint.remove(); whole() }; d.body.append(hint)
    }
    d.addEventListener('dblclick', whole); mine.addEventListener('resize', () => { if (popup === mine) fit() })
    for (const kind of ['keydown', 'keyup']) d.addEventListener(kind, e => {       // the keys belong to the app, wherever the click was
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'v') return
      e.preventDefault()
    }, true)
    mine.addEventListener('pagehide', () => { if (popup === mine) { home(); if (shown) offer() } })
    window.focus()
  }
  addEventListener('pagehide', () => popup?.close())
  return {
    start() { window.screen.addEventListener?.('change', look); look(); navigator.permissions?.query({ name: 'window-management' }).then(p => p.state === 'granted' && know()).catch(() => {}) },
    name: () => other()?.label || '',
    // Is there a window on the second screen now?
    async show(on) { if (on === shown) return; shown = on; if (!on) return home(); if (!details && navigator.userActivation?.isActive) await know(); go() },
  }
}

// Sound and video for webmedia.py: one element each, never shown; the pictures go to the app, which draws them on the slide.
function players() {
  const all = new Map(), files = new Map(); let last = 0, paper
  const ends = p => {                          // the next picture that the browser puts out
    if (!p.watched || p.asked) return
    p.asked = true
    p.el.requestVideoFrameCallback(async (_, about) => {
      p.asked = false
      if (!p.watched || !all.has(p.number)) return
      if (!p.busy) {
        const start = Math.round(about.mediaTime * 1e6), wide = p.el.videoWidth, tall = p.el.videoHeight, load = p.load
        p.busy = true; p.data = null
        const small = Math.min(1, 1920 / wide, 1920 / tall)
        if (small === 1 && globalThis.VideoFrame && p.direct !== false) try {
          const frame = new VideoFrame(p.el), size = frame.allocationSize({ format: 'RGBA' }), data = p.spare?.length === size ? p.spare : new Uint8Array(size)
          try { const [plane] = await frame.copyTo(data, { format: 'RGBA' }); if (plane.stride === frame.visibleRect.width * 4) p.data = { data, width: frame.visibleRect.width, height: frame.visibleRect.height }; p.spare = data } finally { frame.close() }
        } catch { p.direct = false }
        if (!p.data) {
          const w = Math.max(1, Math.round(wide * small)), h = Math.max(1, Math.round(tall * small))
          paper ??= document.createElement('canvas').getContext('2d', { willReadFrequently: true })
          if (paper.canvas.width !== w || paper.canvas.height !== h) Object.assign(paper.canvas, { width: w, height: h })
          paper.drawImage(p.el, 0, 0, w, h); p.data = { data: paper.getImageData(0, 0, w, h).data, width: w, height: h }
        }
        if (load === p.load) p.tell('frame', [start, Math.max(start + 42000, p.el.paused ? Math.round(p.el.currentTime * 1e6) + 1000 : 0), wide, tall]); else p.busy = false
      }
      ends(p)
    })
  }
  return {
    known: key => files.get(key) ?? '',
    keep(key, bytes, type) {
      if (files.size > 60) { const [old, url] = files.entries().next().value; files.delete(old); URL.revokeObjectURL(url) }
      const url = URL.createObjectURL(new Blob([bytes], { type })); files.set(key, url); return url
    },
    make(tell) {
      const el = document.createElement('video'), p = { el, tell: tell ?? (() => {}), number: ++last, load: 0, seen: true }
      el.preload = 'auto'; el.playsInline = true; el.muted = !!tell; el.disableRemotePlayback = true
      const mine = f => () => { if (all.has(p.number) && el.src) f() }
      el.addEventListener('loadeddata', mine(() => { if (p.told === p.load) return; p.told = p.load; p.tell('loaded', [Number.isFinite(el.duration) ? Math.round(el.duration * 1000) : 0, el.videoWidth, el.videoHeight]) }))
      el.addEventListener('ended', mine(() => p.tell('ended')))
      el.addEventListener('error', mine(() => p.tell('failed', el.error?.message ?? '')))
      all.set(p.number, p); return p.number
    },
    load(n, url) { const p = all.get(n); p.load++; p.busy = false; if (url) { p.el.src = url; ends(p) } else { p.el.removeAttribute('src'); p.el.load() } },
    play(n) { const p = all.get(n), load = p.load; p.el.play()?.catch(e => { if (e.name === 'NotAllowedError' && load === p.load) p.tell('refused') }) },
    pause(n) { all.get(n).el.pause() },
    seek(n, ms) { const { el } = all.get(n); if (Math.abs(el.currentTime * 1000 - ms) > .5 || el.ended) el.currentTime = ms / 1000 },
    at: n => Math.round(all.get(n).el.currentTime * 1000),
    rate(n, rate) { all.get(n).el.playbackRate = rate; all.get(n).el.defaultPlaybackRate = rate },
    loop(n, on) { all.get(n).el.loop = on },
    loud(n, volume, muted) { const { el } = all.get(n); el.volume = volume; el.muted = muted },
    watch(n, on) { const p = all.get(n); p.watched = on; p.busy = false; if (on) ends(p) },
    picture: n => all.get(n)?.data,
    seen(n) { const p = all.get(n); if (p) p.busy = false },
    close(n) { const p = all.get(n); if (!p) return; all.delete(n); p.watched = false; p.el.pause(); p.el.removeAttribute('src'); p.el.load() },
  }
}

// Frames for pages of HTML and videos. Each lies in the element of the Qt window it belongs to, so other windows cover it.
function pages() {
  const all = new Map(); let last = 0
  const home = id => shine.desk.layer(id)
  const bridge = `<script>addEventListener('message',e=>{if(e.source!==parent||!e.data)return;if('run'in e.data){let a;try{a=(0,eval)(e.data.run)}catch(x){}
parent.postMessage({ran:e.data.id,answer:typeof a==='string'?a:null},'*')}else if(e.data.shoot&&typeof frame==='object'&&frame)frame.contentWindow.postMessage({suShoot:1},'*')});
addEventListener('message',e=>{if(typeof frame==='object'&&frame&&e.source===frame.contentWindow&&e.data&&typeof e.data.suShot==='string')parent.postMessage({shot:e.data.suShot},'*')})<\/script>`
  addEventListener('message', e => {
    const page = [...all.values()].find(p => p.frame.contentWindow === e.source), d = e.data
    if (!page || !d) return
    if ('ran' in d) { page.asked.get(d.ran)?.(d.answer ?? undefined); page.asked.delete(d.ran) }
    else if (typeof d.shot === 'string') { page.shot?.(d.shot); page.shot = null }
  })
  return {
    open(id, html, closed, came) {
      const frame = document.createElement('iframe'), number = ++last
      if (closed) frame.setAttribute('sandbox', 'allow-scripts allow-pointer-lock')
      frame.allow = 'autoplay; encrypted-media; fullscreen'; frame.referrerPolicy = 'strict-origin-when-cross-origin'
      frame.style.cssText = 'position:absolute;border:0;margin:0;background:#000;visibility:hidden;left:0;top:0;width:64px;height:64px'
      frame.srcdoc = html.replace('</body>', bridge + '</body>'); frame.addEventListener('load', () => came(), { once: true })
      all.set(number, { frame, id, asked: new Map() }); (home(id) ?? document.body).append(frame); if (!id) frame.style.cssText += ';position:fixed;opacity:0;pointer-events:none;z-index:-1'
      return number
    },
    run(number, run, answer) {
      const page = all.get(number); if (!page) return
      const id = ++last; page.asked.set(id, answer); page.frame.contentWindow.postMessage({ run, id }, '*')
    },
    place(number, id, x, y, w, h, seen) {
      const page = all.get(number); if (!page) return
      page.id = id; if (id && page.frame.parentNode !== home(id) && home(id)) home(id).append(page.frame)
      Object.assign(page.frame.style, { left: x + 'px', top: y + 'px', width: w + 'px', height: h + 'px', visibility: seen ? 'visible' : 'hidden' })
    },
    focus(number) { all.get(number)?.frame.focus() },
    picture(number) {
      const page = all.get(number); if (!page) return Promise.resolve('')
      return new Promise(done => { page.shot = done; setTimeout(() => done(''), 4000); page.frame.contentWindow.postMessage({ shoot: 1 }, '*') })
    },
    close(number) {
      const page = all.get(number); if (!page) return
      const had = page.frame.matches(':focus'); all.delete(number); page.frame.remove()
      if (had) shine.desk.listen()
    },
  }
}

// The bar follows what has come of the big files.
const sizes = {"app.zip": 10980702, "pyodide.asm.wasm": 40024135, "python_stdlib.zip": 4516539}, whole = Object.values(sizes).reduce((a, b) => a + b, 0), bring = fetch.bind(globalThis)
let have = 0
async function counted(what, ...how) {
  const got = await bring(what, ...how), name = new URL(what.url ?? what, location.href).pathname.split('/').pop()
  if (!got.ok || !sizes[name]) return got
  const count = new TransformStream({ transform(part, out) { have += part.length; fill(.03 + .57 * Math.min(1, have / whole)); out.enqueue(part) } })
  return new Response(got.body.pipeThrough(count), { status: got.status, headers: { 'content-type': got.headers.get('content-type') ?? '' } })
}
async function bytes(url) { const got = await fetch(url); if (!got.ok) throw new Error(`${url} ${got.status}`); return new Uint8Array(await got.arrayBuffer()) }

// The kept copy of the program; an update that came last time takes its place before anything starts.
async function kept() {
  const mind = navigator.serviceWorker; if (!mind) return
  const known = await mind.getRegistration().catch(() => null)
  if (known?.waiting && mind.controller) {
    const turn = new Promise(done => mind.addEventListener('controllerchange', done, { once: true }))
    known.waiting.postMessage('now'); await Promise.race([turn, pause(4000)]); location.reload(); await new Promise(() => {})
  }
}

async function start() {
  if (!('Suspending' in WebAssembly)) { say('Bu tarayıcı Shine Up için eski. Chrome ya da Edge\'in güncel sürümüyle aç.', 'This browser is too old for Shine Up. Open it in an up-to-date Chrome or Edge.'); $('bar').hidden = true; return }
  await shine.alone()
  await kept()
  navigator.storage?.persist?.().catch(() => {})
  say('Shine Up açılıyor. İlk açılış biraz sürer, sonra hızlanır.', 'Shine Up is opening. The first time takes a little longer.')
  fill(.03)
  globalThis.fetch = counted
  const app = bytes('app.zip')
  shine.hear.look(); shine.cut.look().catch(() => {})
  py = await loadPyodide({ indexURL: new URL('./py/', location.href).href })
  shine.py = py; await app; globalThis.fetch = bring
  fill(.6)
  shine.desk = py._module.shineDesk = new Desk({ files: py.FS, font: 'Shine Up Sans' }); shine.desk.add($('qt'))
  py.unpackArchive(await app, 'zip', { extractDir: '/' })
  shine.twins = JSON.parse(py.FS.readFile('/fonts/twins.json', { encoding: 'utf8' }))
  py.FS.mkdirTree('/home/web'); py.FS.mount(py.FS.filesystems.IDBFS, {}, '/home/web')
  await new Promise((done, fail) => py.FS.syncfs(true, e => e ? fail(e) : done()))
  fill(.7)
  py.runPython('import sys; sys.path.insert(0, "/web")')
  await py.runPythonAsync(globalThis.shineRun ?? 'import shineweb; shineweb.main()')
}
// The browser's own answers to keys the app uses (save the page, bookmark, zoom, reload) stay out of the way.
addEventListener('keydown', e => {
  const key = e.key.toLowerCase(), shift = e.shiftKey
  // Qt gets every letter from here; the field under the page must not send it a second time when Qt takes a while to answer.
  if ($('qt') && $('card').hidden && !e.isComposing && e.keyCode !== 229 && (['Enter', 'Tab', 'Backspace', 'Delete'].includes(e.key)
      || [...e.key].length === 1 && (!e.ctrlKey && !e.metaKey || e.ctrlKey && e.altKey))) return e.preventDefault()
  if (e.altKey || $('qt') === null || !$('card').hidden) return
  if ((e.ctrlKey || e.metaKey) ? 'sopdguhjfbikme0+-=,1234'.includes(key) && key.length === 1 && !(shift && 'ij'.includes(key)) : ['f1', 'f3', 'f5', 'f11'].includes(key)) e.preventDefault()
}, true)
addEventListener('wheel', e => { if (e.ctrlKey) e.preventDefault() }, { capture: true, passive: false })
addEventListener('beforeunload', e => { if (shine.unsaved) { shine.draft?.(); shine.keep(); e.preventDefault() } })
document.addEventListener('visibilitychange', () => { if (document.hidden && shine.draft) { shine.draft(); shine.keep() } })
start().catch(error => { console.error(error); say('Shine Up açılamadı. Sayfayı yenile.', 'Shine Up could not open. Reload the page.'); $('card').hidden = false })
