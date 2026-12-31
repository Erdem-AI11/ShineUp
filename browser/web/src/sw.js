// Keeps the program in the browser, so that it opens at once and without the internet too.
// Each file goes by its content: after an update only the changed ones are fetched again.
const files = {/*FILES*/}, late = /\.whl$|^pdf\/|^lib\/|^ort\/|^cut|^licences/
const at = path => new URL(path, registration.scope).href, name = path => at(path) + '?' + files[path]
const box = () => caches.open('shineup')
const bring = async (path, kept) => {
  const found = await kept.match(name(path)); if (found) return found
  const got = await fetch(at(path), { cache: 'no-cache' }); if (!got.ok) return got
  await kept.put(name(path), got.clone()).catch(() => {}); return got
}
addEventListener('install', e => e.waitUntil((async () => {
  // An update is ready only when all of it is here.
  const kept = await box(); for (const path of Object.keys(files)) if (!late.test(path) && !(await bring(path, kept)).ok) throw new Error(path)
})()))
addEventListener('activate', e => e.waitUntil((async () => {
  const kept = await box(), mine = new Set(Object.keys(files).map(name))
  for (const old of await kept.keys()) if (!mine.has(old.url)) await kept.delete(old)
  await clients.claim()
})()))
addEventListener('message', e => { if (e.data === 'now') skipWaiting() })
addEventListener('fetch', e => {
  const url = new URL(e.request.url); if (e.request.method !== 'GET' || !url.href.startsWith(registration.scope)) return
  const path = url.pathname.slice(new URL(registration.scope).pathname.length) || 'index.html'
  if (Object.hasOwn(files, path)) e.respondWith(box().then(kept => bring(path, kept)))
})
