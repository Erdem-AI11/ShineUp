// The page's half of Shine Up's own window system: windows as elements, what they show, and what the person does.
// Qt's half (C++) counts in the screen's real pixels; this one turns them into the page's units and back.
const STYLE = `
:host{position:absolute;inset:0;overflow:hidden;display:block;contain:strict}
.floor{position:absolute;inset:0;overflow:hidden;touch-action:none;user-select:none;-webkit-user-select:none;outline:0;isolation:isolate}
.win{position:absolute;box-sizing:border-box;display:none}
.win.shown{display:block}
.win.through{pointer-events:none}
.body{position:absolute;overflow:hidden}
canvas{position:absolute;left:0;top:0;display:block;pointer-events:none}
.guests{position:absolute;left:0;top:0;width:0;height:0;transform-origin:0 0}
.held iframe,.win.shut iframe{pointer-events:none!important}
.edge{position:absolute;inset:0;box-sizing:border-box;border-style:solid;border-color:var(--line,#c9ccd1);background:var(--bar,#fff);
  box-shadow:0 12px 32px rgb(0 0 0/.16),0 2px 6px rgb(0 0 0/.08)}
.full>.edge{box-shadow:none}
.bar{position:absolute;display:flex;align-items:center;box-sizing:border-box;padding-left:10px;color:var(--ink,#1c1d20);cursor:default;overflow:hidden}
.bar img{width:16px;height:16px;margin-right:8px;flex:none}
.bar img[src=""]{display:none}
.name{flex:1;font:400 12px "Segoe UI",Selawik,sans-serif;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.win:not(.active)>.bar .name,.win:not(.active)>.bar img,.win:not(.active)>.bar .shut-it svg{opacity:.6}
.shut-it{flex:none;width:44px;height:100%;display:grid;place-items:center}
.shut-it svg{width:10px;height:10px;stroke:currentColor;stroke-width:1.1;fill:none}
.shut-it:hover{background:#c42b1c;color:#fff}.shut-it:hover svg{opacity:1!important}
.grips i{position:absolute}
.words,.words div,.words p{position:absolute;margin:0;pointer-events:none;color:transparent;font:12px sans-serif;overflow:hidden;white-space:pre-wrap}
.words{inset:0}
.spoken,.offer{position:absolute;width:1px;height:1px;padding:0;margin:0;border:0;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.keys{position:absolute;left:0;top:0;width:1px;height:16px;padding:0;border:0;margin:0;outline:0;resize:none;opacity:0;caret-color:transparent;pointer-events:none;
  font:14px sans-serif;white-space:pre;overflow:hidden;z-index:-1}`
const REST = '\u200b'                                  // the field is never empty, or a phone's keyboard would not say "delete"
const GRIPS = [[1, 't', 'ns'], [2, 'l', 'ew'], [4, 'r', 'ew'], [8, 'b', 'ns'], [3, 'tl', 'nwse'], [5, 'tr', 'nesw'], [10, 'bl', 'nesw'], [12, 'br', 'nwse']]   // Qt's edges
const ENDINGS = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/gif': 'gif', 'image/webp': 'webp', 'image/svg+xml': 'svg', 'image/bmp': 'bmp', 'video/mp4': 'mp4', 'video/webm': 'webm',
  'video/quicktime': 'mov', 'audio/mpeg': 'mp3', 'audio/wav': 'wav', 'audio/x-wav': 'wav', 'audio/ogg': 'ogg', 'audio/mp4': 'm4a', 'audio/x-m4a': 'm4a', 'application/pdf': 'pdf',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'pptx', 'application/vnd.ms-powerpoint': 'ppt', 'model/gltf-binary': 'glb', 'text/plain': 'txt', 'text/csv': 'csv',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx', 'application/json': 'json', 'application/zip': 'zip', 'text/html': 'html' }
const make = (doc, tag, name, parent) => { const e = doc.createElement(tag); if (name) e.className = name; parent?.append(e); return e }

export class Desk {
  // files: Emscripten's FS, for what is dropped in; font: the interface's family
  constructor({ files, font, inbox = '/tmp/inbox' }) {
    Object.assign(this, { files, font, inbox, screens: [], windows: new Map(), queue: [], tell: null, down: new Map(), awake: true, over: false, active: 0, dropped: 0, seen: new WeakSet() })
    const scheme = matchMedia('(prefers-color-scheme: dark)')
    this.dark = scheme.matches; scheme.addEventListener('change', () => { this.dark = scheme.matches; this.post({ k: 'scheme', dark: this.dark }) })
  }

  // ---- What waits for Qt. A record that is still being read (a paste, a dropped file) holds back those after it.
  post(record) {
    if (!this.tell) return
    const last = this.queue.at(-1)
    if (record.k === 'pointer' && record.what === 'move' && !record.buttons && last?.k === 'pointer' && last.what === 'move' && !last.buttons && last.by === record.by && last.screen === record.screen)
      return void Object.assign(last, record)          // Qt is behind: only the newest place counts
    this.queue.push(record)
    if (record.wait) { const go = () => { record.wait = null; this.ring() }; record.wait.then(go, e => { console.warn('desk', e); go() }) }
    this.ring()
  }
  ring() { for (const r of this.queue) { if (r.wait) return; if (!r.rung) { r.rung = true; this.tell() } } }
  take() { return this.queue.length && !this.queue[0].wait ? this.queue.shift() : undefined }
  // Did the browser get to draw since Qt last came by? If not for too long, Qt waits until it has.
  starved() {
    const now = performance.now()
    if (!this.asked) {
      this.asked = now
      const seen = () => {
        if (!this.asked) return
        clearTimeout(late); this.asked = 0
        if (this.gasping) setTimeout(() => { this.gasping = false; this.tell?.() })      // after what this frame shows
      }
      const late = setTimeout(seen, 100)               // a page that is not in view draws nothing
      requestAnimationFrame(seen)
    }
    return this.gasping ||= now - this.asked > 100
  }
  start(tell) { this.tell = tell; this.awake = this.attentive(); if (this.speaking) setTimeout(() => this.post({ k: 'voice', what: 'on' })); return this.screens.map(s => this.about(s)) }
  stop() { this.tell = null; this.queue = [] }

  // ---- Screens
  add(box) {
    const doc = document, host = make(doc, 'div', '', box), root = host.attachShadow({ mode: 'open' })
    make(doc, 'style', '', root).textContent = STYLE
    const floor = make(doc, 'div', 'floor', root), s = { id: (this.lastScreen = (this.lastScreen ?? 0) + 1), box, host, root, floor, held: new Set() }
    s.keys = make(doc, 'textarea', 'keys', floor)
    Object.assign(s.keys, { value: REST, autocomplete: 'off', spellcheck: false, tabIndex: 0 })
    for (const [k, v] of Object.entries({ autocorrect: 'off', autocapitalize: 'off', inputmode: 'none', virtualkeyboardpolicy: 'manual', 'aria-label': 'Shine Up' })) s.keys.setAttribute(k, v)
    this.offer(s)
    this.screens.push(s); this.measure(s); this.listenOn(s); this.watch(s)
    if (this.tell) this.post({ k: 'screen', what: 'add', ...this.about(s) })
    return s
  }
  drop(box) {
    const s = this.screens.find(s => s.box === box); if (!s || this.screens.length < 2) return
    this.screens.splice(this.screens.indexOf(s), 1); s.watcher.disconnect(); this.post({ k: 'screen', what: 'remove', id: s.id })
  }
  // The element has another size, another place, or lies in another browser window now.
  fit(box) {
    const s = this.screens.find(s => s.box === box); if (!s) return
    const before = `${s.width} ${s.height} ${s.ratio}`; this.watch(s); this.measure(s)
    if (before === `${s.width} ${s.height} ${s.ratio}`) return
    this.post({ k: 'screen', what: 'size', ...this.about(s) })
  }
  measure(s) {
    s.ratio = s.box.ownerDocument.defaultView?.devicePixelRatio || 1; const r = s.box.getBoundingClientRect()
    s.width = Math.max(1, Math.round((r.width || 1) * s.ratio)); s.height = Math.max(1, Math.round((r.height || 1) * s.ratio)); s.left = s.box.shineLeft ?? 0
  }
  about(s) { return { id: s.id, left: s.left, width: s.width, height: s.height, ratio: s.ratio } }
  watch(s) {                                           // the browser window it is in: its focus and its sharpness
    const view = s.box.ownerDocument.defaultView, doc = s.box.ownerDocument; if (!view) return
    s.watcher?.disconnect(); s.watcher = new view.ResizeObserver(() => this.fit(s.box)); s.watcher.observe(s.box)
    s.sharp?.abort(); s.sharp = new AbortController()
    view.matchMedia(`(resolution: ${view.devicePixelRatio}dppx)`).addEventListener('change', () => this.fit(s.box), { signal: s.sharp.signal, once: true })
    if (this.seen.has(view)) return
    this.seen.add(view)
    const look = () => setTimeout(() => { const on = this.attentive(); if (on === this.awake) return; this.awake = on; if (!on) this.letGo(); this.post({ k: 'awake', on }); if (on) this.fresh() })
    view.addEventListener('focus', look); view.addEventListener('blur', look); doc.addEventListener('visibilitychange', look); view.addEventListener('pagehide', look)
    view.addEventListener('keydown', e => this.ours(e) && this.key(e)); view.addEventListener('keyup', e => this.ours(e) && this.key(e))
    doc.addEventListener('paste', e => this.ours(e) && this.pasted(e))
  }
  attentive() { return this.screens.some(s => s.box.ownerDocument.defaultView && s.box.ownerDocument.hasFocus()) }
  // Keys are the app's unless another field of the page has them.
  ours(e) { const at = e.composedPath()[0]; return !(at instanceof Element) || at.classList.contains('keys') || !at.closest('input,textarea,select,button,a,[contenteditable]') }
  screen(id) { return this.screens.find(s => s.id === id) }

  // ---- Windows
  open(id) {
    const doc = document, el = make(doc, 'div', 'win'), body = make(doc, 'div', 'body', el), canvas = make(doc, 'canvas', '', body)
    canvas.width = canvas.height = 1; el.dataset.id = id
    this.windows.set(id, { id, el, body, canvas, x: 0, y: 0, w: 1, h: 1, side: 0, top: 0, title: '', icon: '' })
  }
  close(id) { const w = this.windows.get(id); if (!w) return; w.el.remove(); this.windows.delete(id); if (this.active === id) this.active = 0 }
  nest(id, parent, screen) {
    const w = this.windows.get(id), up = this.windows.get(parent), to = up ? up.body : this.screen(screen)?.floor
    w.screen = screen; w.parent = parent
    if (!to || w.el.parentNode === to) return
    if (to.moveBefore && w.el.isConnected && w.el.ownerDocument === to.ownerDocument) to.moveBefore(w.el, null); else to.append(w.el)      // an iframe inside starts again when its element is taken out
  }
  ratio(w) { while (w.parent && this.windows.has(w.parent)) w = this.windows.get(w.parent); return this.screen(w.screen)?.ratio ?? 1 }
  place(id, x, y, wide, tall, side, top) {
    const w = this.windows.get(id), u = 1 / this.ratio(w), px = v => v * u + 'px'
    Object.assign(w, { x, y, w: wide, h: tall, side, top })
    Object.assign(w.el.style, { left: px(x - side), top: px(y - top), width: px(wide + 2 * side), height: px(tall + top + side) })
    Object.assign(w.body.style, { left: px(side), top: px(top), width: px(wide), height: px(tall) })
    if (w.edge) w.edge.style.borderWidth = px(side)
    if (w.bar) Object.assign(w.bar.style, { left: px(side), top: px(side), width: px(wide), height: px(top - side) })
    if (w.guests) this.sizeGuests(w)
  }
  dress(id, framed, titled, closes, grips, through, full) {
    const w = this.windows.get(id), doc = w.el.ownerDocument
    w.edge?.remove(); w.bar?.remove(); w.grips?.remove(); w.edge = w.bar = w.grips = null
    w.el.classList.toggle('through', through); w.el.classList.toggle('full', full)
    if (framed) { w.edge = make(doc, 'div', 'edge'); w.el.prepend(w.edge) }
    if (titled) {
      w.bar = make(doc, 'div', 'bar'); w.body.before(w.bar)
      make(doc, 'img', '', w.bar).src = w.icon; w.bar.firstChild.alt = ''; make(doc, 'span', 'name', w.bar).textContent = w.title
      if (closes) make(doc, 'div', 'shut-it', w.bar).innerHTML = '<svg viewBox="0 0 10 10"><path d="M0 0L10 10M10 0L0 10"/></svg>'
    }
    if (grips) {
      w.grips = make(doc, 'div', 'grips', w.el)
      for (const [, where, way] of GRIPS) {
        const i = make(doc, 'i', '', w.grips), s = i.style; s.cursor = way + '-resize'
        const h = where.includes('l') ? 'l' : where.includes('r') ? 'r' : '', v = where.includes('t') ? 't' : where.includes('b') ? 'b' : '', both = h && v
        if (h) { s[h === 'l' ? 'left' : 'right'] = '-5px'; s.width = both ? '12px' : '6px' } else { s.left = s.right = '7px' }
        if (v) { s[v === 't' ? 'top' : 'bottom'] = '-5px'; s.height = both ? '12px' : '6px' } else { s.top = s.bottom = '7px' }
        if (both) s.clipPath = `path(evenodd,"M0 0H12V12H0Z M${h === 'l' ? 6 : 0} ${v === 't' ? 6 : 0}h6v6h-6z")`
      }
    }
    this.place(id, w.x, w.y, w.w, w.h, w.side, w.top)
  }
  show(id, on) { this.windows.get(id).el.classList.toggle('shown', on) }
  order(ids) { ids.forEach((id, i) => { const w = this.windows.get(id); if (w) w.el.style.zIndex = i + 1 }) }
  title(id, text) { const w = this.windows.get(id); w.title = text; const n = w.bar?.querySelector('.name'); if (n) n.textContent = text }
  icon(id, url) { const w = this.windows.get(id); w.icon = url; const i = w.bar?.querySelector('img'); if (i) i.src = url }
  fade(id, level) { this.windows.get(id).el.style.opacity = level < 1 ? level : '' }
  mask(id, path) { this.windows.get(id).el.style.clipPath = path ? `path("${path}")` : '' }
  light(id) { this.windows.get(this.active)?.el.classList.remove('active'); this.active = id; this.windows.get(id)?.el.classList.add('active') }
  cursor(id, css) { const w = this.windows.get(id); w.css = css; w.body.style.cursor = css; for (const s of this.screens) if (s.held.size && s.under === id) s.floor.style.cursor = css }
  popped(on) { for (const s of this.screens) s.floor.classList.toggle('held', on || s.held.size > 0 || !!s.dragging); this.popup = on }
  grip(edges, on) { const way = on ? GRIPS.find(g => g[0] === edges)?.[2] : ''; for (const s of this.screens) s.floor.style.cursor = way ? way + '-resize' : '' }

  // ---- Pictures
  put(id, image, x, y, wide, tall) {
    const w = this.windows.get(id); if (!w) return
    w.pen ??= w.canvas.getContext('2d')
    if (w.canvas.width !== wide || w.canvas.height !== tall) this.sizeCanvas(w, wide, tall)
    w.pen.putImageData(image, x, y)
  }
  sizeCanvas(w, wide, tall) { const u = 1 / this.ratio(w); w.canvas.width = wide; w.canvas.height = tall; w.canvas.style.width = wide * u + 'px'; w.canvas.style.height = tall * u + 'px' }
  glass(id, wide, tall) { const w = this.windows.get(id); if (w && wide && (w.canvas.width !== wide || w.canvas.height !== tall)) this.sizeCanvas(w, wide, tall); return w?.canvas }

  // ---- Frames of HTML and videos that lie in a window; their units are the app's
  layer(id) { const w = this.windows.get(+id); if (!w) return null; if (!w.guests) { w.guests = make(w.el.ownerDocument, 'div', 'guests', w.body); this.sizeGuests(w) } return w.guests }
  sizeGuests(w) { const r = this.ratio(w), scale = Math.max(1, r) / r; w.guests.style.transform = scale === 1 ? '' : `scale(${scale})` }

  // ---- Pointer
  mods(e) { return (e.shiftKey ? 1 : 0) | (e.ctrlKey ? 2 : 0) | (e.altKey ? 4 : 0) | (e.metaKey ? 8 : 0) }
  spot(s, e) { const r = s.host.getBoundingClientRect(); return { screen: s.id, x: (e.clientX - r.left) * s.ratio, y: (e.clientY - r.top) * s.ratio } }
  listenOn(s) {
    const { floor, keys } = s, on = (kind, f, how) => floor.addEventListener(kind, f, how)
    const send = (e, what) => {
      this.over = true
      this.post({ k: 'pointer', what, by: e.pointerType || 'mouse', id: e.pointerId, ...this.spot(s, e), buttons: e.buttons, mods: this.mods(e), time: e.timeStamp, pressure: e.pressure,
        tiltX: e.tiltX, tiltY: e.tiltY, twist: e.twist, tangent: e.tangentialPressure, w: e.width * s.ratio, h: e.height * s.ratio })
    }
    on('pointerdown', e => {
      e.preventDefault(); try { floor.setPointerCapture(e.pointerId) } catch { }
      s.held.add(e.pointerId); s.under = +(e.target.closest?.('.win')?.dataset.id ?? 0); floor.style.cursor = this.windows.get(s.under)?.css ?? ''
      floor.classList.add('held'); this.listen(s); send(e, 'down')
    })
    on('pointermove', e => {
      // While Qt still draws the last one the browser gathers several places; a stroke needs them all.
      const all = e.buttons && e.getCoalescedEvents?.() || []
      if (all.length > 1) for (const one of all) send(one, 'move'); else send(e, 'move')
    })
    const end = what => e => {
      if (!e.buttons || what === 'cancel') { s.held.delete(e.pointerId); if (!s.held.size) { floor.style.cursor = ''; floor.classList.toggle('held', !!this.popup) } }
      send(e, what)
      if (e.pointerType === 'touch') this.over = false
    }
    on('pointerup', end('up')); on('pointercancel', end('cancel'))
    on('pointerleave', e => { if (!e.buttons && !s.held.size) { this.over = false; this.post({ k: 'leave' }) } })
    on('mousedown', e => e.preventDefault()); on('contextmenu', e => e.preventDefault()); on('dragstart', e => e.preventDefault())
    on('wheel', e => this.wheel(s, e), { passive: false })
    keys.addEventListener('beforeinput', e => this.typed(e)); keys.addEventListener('input', e => { if (!e.isComposing && keys.value !== REST) this.rest(keys) })
    keys.addEventListener('compositionstart', () => { this.composing = true })
    keys.addEventListener('compositionupdate', e => this.post({ k: 'compose', what: 'draft', text: e.data ?? '', cursor: (e.data ?? '').length }))
    keys.addEventListener('compositionend', e => { this.composing = false; if (!this.forgetting) this.post({ k: 'compose', what: 'done', text: e.data ?? '' }); this.rest(keys) })
    let depth = 0
    on('dragenter', e => { e.preventDefault(); depth++; s.dragging = true; floor.classList.add('held'); this.hovering(s, e, true) })
    on('dragover', e => { e.preventDefault(); e.dataTransfer.dropEffect = this.welcomed ? 'copy' : 'none'; this.hovering(s, e) })
    on('dragleave', () => { if (--depth > 0) return; depth = 0; s.dragging = false; this.popped(this.popup); this.post({ k: 'drag', what: 'leave' }) })
    on('drop', e => { e.preventDefault(); depth = 0; s.dragging = false; this.popped(this.popup); this.landed(s, e) })
  }
  wheel(s, e) {
    e.preventDefault()
    let { deltaX: x, deltaY: y } = e, ax, ay, px = 0, py = 0
    if (e.shiftKey && !y && x) [x, y] = [0, x]         // the browser turns the wheel sideways with Shift; the app does that itself
    const steps = e.shiftKey && !e.wheelDeltaY ? e.wheelDeltaX : e.wheelDeltaY
    if (e.deltaMode) { ax = -x * 40; ay = -y * 40 }     // lines
    else if (!e.ctrlKey && steps && steps % 120 === 0 && Math.abs(y) >= 50) { ax = e.shiftKey ? 0 : e.wheelDeltaX; ay = steps }
    else if (e.ctrlKey && Math.abs(y) >= 50) { ax = 0; ay = -Math.sign(y) * 120 * Math.max(1, Math.round(Math.abs(y) / 120)) }
    else { const pinch = e.ctrlKey ? 6 : 2; ax = -x * pinch; ay = -y * pinch; px = -x * s.ratio; py = -y * s.ratio }
    this.post({ k: 'wheel', ...this.spot(s, e), ax, ay, px, py, mods: this.mods(e), time: e.timeStamp })
  }

  // ---- Keys
  key(e) {
    const down = e.type === 'keydown', name = e.key
    if (e.isComposing || e.keyCode === 229 || ['Dead', 'Process', 'Unidentified'].includes(name) || !name) return
    const one = [...name].length === 1, mac = /Mac|iP/.test(navigator.platform), third = e.getModifierState?.('AltGraph')
    let mods = this.mods(e)
    if (mac) mods = mods & ~10 | (e.metaKey ? 2 : 0) | (e.ctrlKey ? 8 : 0)
    if (one && down && (third || e.ctrlKey && e.altKey && !/^[a-z0-9]$/i.test(name))) mods &= ~6      // the letter that AltGr writes is no shortcut
    if (e.location === 3) mods |= 16
    const code = e.code || name
    if (down) this.down.set(code, { name, mods }); else { const was = this.down.get(code); this.down.delete(code); if (!was && !one) return; if (was && one) return this.post({ k: 'key', down, key: was.name, code, mods, again: false, time: e.timeStamp }) }
    const record = { k: 'key', down, key: name, code, mods, again: e.repeat, time: e.timeStamp }
    const command = mods & 2 && !(mods & 4)
    if (down && (command && (e.code === 'KeyV' && name.length === 1 && !/^[a-uw-z]$/i.test(name) || name.toLowerCase() === 'v') || name === 'Insert' && mods & 1)) {
      // The browser hands over the clipboard right after this, without asking; the key waits for it.
      record.wait = new Promise(done => { this.pasting = done; setTimeout(() => { if (this.pasting === done) { this.pasting = null; done() } }, 60) })
      return this.post(record)
    }
    if (!(mods & 10) && !/^F(\d+)$/.test(name) || name === 'F10' || third || 'cxayz'.includes(name.toLowerCase()) && command || ['Tab', 'Enter', 'Backspace', 'Delete', 'Home', 'End', 'PageUp', 'PageDown'].includes(name) || name.startsWith('Arrow')) e.preventDefault?.()
    this.post(record)
  }
  letGo() { for (const [code, { name, mods }] of this.down) this.post({ k: 'key', down: false, key: name, code, mods: mods & 16, again: false, time: performance.now() }); this.down.clear() }
  // What comes without a key: a phone's keyboard, the emoji window, dictation.
  typed(e) {
    if (e.inputType === 'insertCompositionText' || this.composing) return
    e.preventDefault()
    const press = (key, code = key) => { for (const down of [true, false]) this.post({ k: 'key', down, key, code, mods: 0, again: false, time: performance.now() }) }
    if (e.inputType.startsWith('deleteContentBackward') || e.inputType === 'deleteWordBackward') press('Backspace')
    else if (e.inputType.startsWith('deleteContentForward')) press('Delete')
    else if (e.inputType === 'insertLineBreak' || e.inputType === 'insertParagraph') press('Enter')
    else if (e.inputType !== 'insertFromPaste' && e.data) this.post({ k: 'compose', what: 'done', text: e.data })
  }
  rest(keys) { keys.value = REST; keys.setSelectionRange(1, 1) }
  forget() { if (!this.composing) return; this.forgetting = true; const s = this.lastKeys ?? this.screens[0]; s.keys.blur(); this.forgetting = this.composing = false; this.rest(s.keys); this.listen(s) }
  // The keyboard comes back to Qt: the field of the screen that was touched last.
  listen(s = this.windows.get(this.active)?.screen && this.screen(this.windows.get(this.active).screen) || this.screens[0]) {
    if (!s) return
    const doc = s.box.ownerDocument, at = s.root.activeElement
    this.lastKeys = s
    if (at === s.keys && doc.activeElement === s.host) return
    if (!at && doc.activeElement?.tagName === 'IFRAME' && !s.held.size && this.windows.get(this.active)?.guests?.contains(doc.activeElement)) return
    s.keys.focus({ preventScroll: true })
  }
  typing(kind, secret) { for (const s of this.screens) { s.keys.setAttribute('inputmode', kind); s.keys.autocomplete = secret ? 'new-password' : 'off' } }
  caret(screen, x, y, tall) { const s = this.screen(screen); if (s) Object.assign(s.keys.style, { left: x / s.ratio + 'px', top: y / s.ratio + 'px', height: Math.max(1, tall / s.ratio) + 'px' }) }
  panel(on) { const pad = navigator.virtualKeyboard; if (!pad) return; if (on) { this.listen(); if (navigator.userActivation?.isActive && matchMedia('(any-pointer: coarse)').matches) pad.show() } else pad.hide() }

  // ---- Clipboard
  copied(items) {
    this.left = false
    const plain = items.find(i => i.type === 'text/plain')?.text, parts = {}
    for (const i of items) if (['text/plain', 'text/html', 'image/png'].includes(i.type)) parts[i.type] = new Blob([i.text ?? i.bytes], { type: i.type }); else if (i.bytes) parts['web ' + i.type.split(';')[0]] = new Blob([i.bytes], { type: i.type.split(';')[0] })
    if (!Object.keys(parts).length || !navigator.clipboard?.write) return
    const few = Object.fromEntries(Object.entries(parts).filter(([t]) => !t.startsWith('web ')))
    const put = some => Object.keys(some).length ? navigator.clipboard.write([new ClipboardItem(some)]) : Promise.reject(new Error('nothing plain'))
    put(parts).catch(() => put(few)).catch(() => plain != null ? navigator.clipboard.writeText(plain) : null).catch(() => {})      // without a click just now it stays within the app
  }
  async read(clip) {                                   // DataTransfer: what is text has to be read at once
    const items = [], files = [...clip.files]
    for (const type of clip.types) if (type !== 'Files') items.push({ type, text: clip.getData(type) })
    for (const f of files) if (f.type.startsWith('image/')) items.push({ type: f.type, bytes: new Uint8Array(await f.arrayBuffer()) })
    return items
  }
  pasted(e) {
    e.preventDefault(); const done = this.pasting; this.pasting = null
    const reading = this.read(e.clipboardData), at = this.queue.findIndex(r => r.wait && r.k === 'key'), record = { k: 'clip', items: [] }
    if (!done || at < 0) { record.wait = reading.then(items => { record.items = items }); return this.post(record) }
    this.queue.splice(at, 0, record)                   // before the key that asked for it, and held as well until it is read
    record.wait = reading.then(items => { record.items = items }, () => {}).then(() => { record.wait = null; done() })
  }
  // Back from another program: with the browser's permission given before, what was copied there is there for menus too.
  async fresh() {
    try {
      if ((await navigator.permissions.query({ name: 'clipboard-read' })).state !== 'granted') return
      const items = []
      for (const one of await navigator.clipboard.read()) for (const type of one.types) { const blob = await one.getType(type); if (type.startsWith('text/')) items.push({ type, text: await blob.text() }); else items.push({ type: type.replace(/^web /, ''), bytes: new Uint8Array(await blob.arrayBuffer()) }) }
      if (items.length) this.post({ k: 'clip', items })
    } catch { }
  }

  // ---- From the computer into the app
  hovering(s, e, first) {
    const record = { k: 'drag', what: 'over', ...this.spot(s, e), mods: this.mods(e) }, last = this.queue.at(-1)
    if (first) {
      const items = [...e.dataTransfer.items]
      record.items = items.map(i => i.kind === 'file' ? { type: 'url', text: `file://${this.inbox}/coming.${ENDINGS[i.type] ?? 'shineup'}` } : { type: i.type, text: '' })
    } else if (last?.k === 'drag' && last.what === 'over') return void Object.assign(last, { x: record.x, y: record.y, mods: record.mods })
    this.post(record)
  }
  landed(s, e) {
    const clip = e.dataTransfer, files = [...clip.files], record = { k: 'drag', what: 'drop', ...this.spot(s, e), mods: this.mods(e), items: [] }
    if (!files.length) { for (const type of clip.types) record.items.push({ type, text: clip.getData(type) }); return this.post(record) }
    const folder = `${this.inbox}/dropped-${++this.dropped}`
    record.wait = (async () => {
      this.files.mkdirTree(folder)
      for (const f of files) {
        const path = `${folder}/${f.name.replaceAll('/', '_')}`
        try { this.files.writeFile(path, new Uint8Array(await f.arrayBuffer())) } catch (error) { console.warn('desk', f.name, error); continue }      // a folder, say
        record.items.push({ type: 'url', text: 'file://' + path.split('/').map(encodeURIComponent).join('/') })
      }
    })()
    this.post(record)
  }
  welcome(on) { this.welcomed = on }

  // ---- For screen readers
  // Making the copy costs time, so it is made only for who asks: a button that only a screen reader finds, and it is remembered.
  offer(s) {
    const doc = document, tr = /^(tr|az)/i.test(navigator.language)
    s.offer = make(doc, 'button', 'offer', s.root); s.floor.before(s.offer); s.offer.tabIndex = -1
    s.offer.textContent = tr ? 'Ekran okuyucu desteğini aç' : 'Turn on screen reader support'
    s.offer.addEventListener('click', () => { try { localStorage.setItem('shine.voice', '1') } catch { } this.speak(); this.listen(s) })
    let kept = null; try { kept = localStorage.getItem('shine.voice') } catch { }
    if (kept || this.speaking) this.speak(s)
  }
  speak(only) {
    for (const s of only ? [only] : this.screens) {
      if (s.words) continue
      const doc = s.root.ownerDocument; s.offer.remove(); s.words = make(doc, 'div', 'words', s.root); s.spoken = make(doc, 'div', 'spoken', s.root); s.spoken.ariaLive = 'assertive'
      s.words.addEventListener('click', e => { const id = e.target.closest?.('[data-part]')?.dataset.part; if (id) { e.stopPropagation(); this.post({ k: 'voice', what: 'press', id: +id }); this.listen(s) } })
    }
    this.speaking = true; if (this.tell) this.post({ k: 'voice', what: 'on' })
  }
  describe(text) {
    const kept = this.parts ?? new Map(); this.parts = new Map()
    for (const s of this.screens) s.order = []
    for (const w of JSON.parse(text)) {
      const s = this.screen(w.screen); if (!s?.words) continue
      const at = new Map([[0, { el: s.words, x: s.left, y: 0 }]]), inside = new Map(), box = this.part(kept, 'w' + w.window, s)
      this.tag(box, { role: w.dialog ? 'dialog' : 'group', 'aria-label': w.title }); s.order.push(box); at.set(0, { el: box, x: s.left, y: 0 }); box.style.cssText = 'inset:0'
      for (const p of w.parts) {
        const el = this.part(kept, p.id, s), up = at.get(p.up) ?? at.get(0), [x, y, W, H] = p.at, r = s.ratio, field = p.role === 'textbox'
        at.set(p.id, { el, x, y }); el.dataset.part = p.id
        el.style.cssText = `left:${(x - up.x) / r}px;top:${(y - up.y) / r}px;width:${W / r}px;height:${H / r}px`
        this.tag(el, { role: p.role, 'aria-label': p.role ? p.name : null, 'aria-checked': p.checked, 'aria-selected': p.selected, 'aria-expanded': p.open, 'aria-disabled': p.off, 'aria-readonly': p.fixed, 'aria-modal': p.modal,
          'aria-current': p.focus, 'aria-valuemin': p.least, 'aria-valuemax': p.most, 'aria-valuenow': p.least != null ? p.value ?? 0 : null, 'aria-valuetext': p.least == null && !field ? p.value : null })
        inside.get(up.el)?.push(el) ?? inside.set(up.el, [el])
        el.said = p.role ? field ? p.value ?? '' : null : p.name
      }
      for (const { el } of at.values()) this.fill(el, inside.get(el) ?? [], el.said)
    }
    for (const s of this.screens) if (s.words) this.fill(s.words, s.order)
  }
  part(kept, id, s) { const old = kept.get(id), el = old?.ownerDocument === s.root.ownerDocument ? old : make(s.root.ownerDocument, 'div', ''); this.parts.set(id, el); return el }
  tag(el, wanted) { for (const [k, v] of Object.entries(wanted)) if (v == null) el.removeAttribute(k); else if (el.getAttribute(k) !== String(v)) el.setAttribute(k, v) }
  fill(el, children, words) {                          // only what changed is touched, or a reader would lose its place
    if (!children.length) { if (el.textContent !== (words ?? '') || el.firstElementChild) el.textContent = words ?? ''; return }
    if (el.childNodes.length !== children.length || children.some((c, i) => el.childNodes[i] !== c)) el.replaceChildren(...children)
  }
  focused(text) {
    const p = JSON.parse(text), tr = /^(tr|az)/i.test(navigator.language), say = (a, b) => tr ? a : b
    const kinds = { button: say('düğme', 'button'), checkbox: say('onay kutusu', 'checkbox'), switch: say('anahtar', 'switch'), radio: say('seçenek', 'radio button'), textbox: say('yazı alanı', 'text field'), combobox: say('açılır liste', 'combo box'),
      slider: say('kaydırıcı', 'slider'), spinbutton: say('sayı alanı', 'number field'), tab: say('sekme', 'tab'), menuitem: say('menü öğesi', 'menu item'), link: say('bağlantı', 'link'), listbox: say('liste', 'list') }
    this.said([p.name, kinds[p.role], p.value, p.checked == null ? '' : p.checked ? say('işaretli', 'checked') : say('işaretsiz', 'not checked'), p.off ? say('kullanılamıyor', 'unavailable') : ''].filter(Boolean).join(', '))
  }
  said(words) { const s = this.lastKeys ?? this.screens[0]; if (s?.spoken && words) s.spoken.textContent = words }

  visit(url) { if (/^(https?|mailto|tel|blob|ms-settings)/i.test(url)) window.open(url, '_blank', 'noopener') }
}
