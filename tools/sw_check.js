// Prueft die Push-Teile von client/public/sw.js ohne Browser: das Skript laeuft in einer vm mit Attrappen (self, clients, registration).
// Aufruf: node tools/sw_check.js (push_check.py ruft es auf, wenn node da ist). Ausgabe wie die anderen Reihen: letzte Zeile "N/N OK".
const fs = require('fs')
const vm = require('vm')
const path = require('path')
const src = fs.readFileSync(path.join(__dirname, '..', 'client', 'public', 'sw.js'), 'utf8')

const handlers = {}
const shown = []
const opened = []
const focusLog = []
let windowClients = []
const self = {
  location: { origin: 'https://example.org' },
  addEventListener: (name, fn) => { handlers[name] = fn },
  registration: { showNotification: (title, opts) => { shown.push({ title, opts }); return Promise.resolve() } },
  clients: {
    claim: () => Promise.resolve(),
    matchAll: () => Promise.resolve(windowClients),
    openWindow: (url) => { opened.push(url); return Promise.resolve({}) },
  },
  skipWaiting: () => Promise.resolve(),
}
const ctx = { self, caches: { open: () => Promise.resolve({ addAll: () => Promise.resolve() }), keys: () => Promise.resolve([]), match: () => Promise.resolve(null) }, URL, console }
vm.createContext(ctx)
vm.runInContext(src, ctx)

const results = []
const check = (label, cond, detail = '') => { results.push(!!cond); console.log((cond ? '  OK   ' : '  FAIL ') + label + (cond ? '' : '   -> ' + detail)) }
const waitFor = async (event) => { const p = []; event.waitUntil = (x) => p.push(x); return p }

async function push(data, raw = false) {
  shown.length = 0
  const event = { data: raw === 'kaputt' ? { json: () => { throw new Error('kein JSON') } } : data === null ? null : { json: () => data }, waitUntil(p) { this.p = p } }
  handlers.push(event)
  await event.p
  return shown[0]
}

async function main() {
  check('Skript laedt, push und notificationclick sind angemeldet', typeof handlers.push === 'function' && typeof handlers.notificationclick === 'function')
  check('install/activate/fetch bleiben erhalten', ['install', 'activate', 'fetch'].every((n) => typeof handlers[n] === 'function'))
  let n = await push({ title: 'Anfrage angenommen', body: 'Tippe zum Öffnen.', url: '/handle/agreements/5' })
  check('push: zeigt Titel, Text, Symbol und Ziel', n && n.title === 'Anfrage angenommen' && n.opts.body === 'Tippe zum Öffnen.' && n.opts.icon === '/logo192.png' && n.opts.data.url === '/handle/agreements/5', JSON.stringify(n))
  n = await push({ title: 'x'.repeat(200), body: 'y'.repeat(500), url: '/a' })
  check('push: kuerzt Titel (80) und Text (120)', n.title.length === 80 && n.opts.body.length === 120)
  for (const bad of ['https://evil.example/x', '//evil.example/x', 'javascript:alert(1)', 5, null, undefined, {}]) {
    n = await push({ title: 'T', url: bad })
    check(`push: Ziel ${JSON.stringify(bad)} -> "/"`, n.opts.data.url === '/', n.opts.data.url)
  }
  n = await push({})
  check('push ohne Inhalt: trotzdem ein Hinweis "CrewKit" (iOS verlangt es)', n && n.title === 'CrewKit')
  n = await push(null)
  check('push ohne Daten: trotzdem ein Hinweis', n && n.title === 'CrewKit')
  n = await push(null, 'kaputt')
  check('push mit kaputtem JSON: trotzdem ein Hinweis, kein Absturz', n && n.title === 'CrewKit')

  // Klick
  const click = async (url, clients) => {
    opened.length = 0; focusLog.length = 0; windowClients = clients
    let closed = false
    const event = { notification: { close: () => { closed = true }, data: url === undefined ? undefined : { url } }, waitUntil(p) { this.p = p } }
    handlers.notificationclick(event)
    await event.p
    return { closed, opened: [...opened], focusLog: [...focusLog] }
  }
  let r = await click('/handle/agreements/5', [])
  check('Klick ohne offenes Fenster: oeffnet die Seite (gleicher Ursprung)', r.closed && r.opened[0] === 'https://example.org/handle/agreements/5', JSON.stringify(r))
  const fake = { url: 'https://example.org/', focus() { focusLog.push('focus'); return Promise.resolve(this) }, navigate(u) { focusLog.push('navigate ' + u); return Promise.resolve(this) } }
  r = await click('/handle/agreements/7', [fake])
  check('Klick mit offenem Fenster: Fenster nach vorn und dorthin navigieren, kein neues Fenster', r.focusLog.join('|') === 'focus|navigate https://example.org/handle/agreements/7' && r.opened.length === 0, JSON.stringify(r))
  r = await click('https://evil.example/x', [])
  check('Klick mit fremder Adresse: nichts wird geoeffnet', r.closed && r.opened.length === 0, JSON.stringify(r))
  r = await click('//evil.example/x', [])
  check('Klick mit "//host": als Ziel der eigenen Seite gedeutet? -> wird NICHT zu fremder Seite', r.opened.every((u) => u.startsWith('https://example.org/')) , JSON.stringify(r))
  r = await click(undefined, [])
  check('Klick ohne Ziel: oeffnet die Startseite', r.opened[0] === 'https://example.org/', JSON.stringify(r))
  const foreign = { url: 'https://other.example/', focus() { focusLog.push('foreign') ; return Promise.resolve(this) }, navigate() { focusLog.push('foreign-nav'); return Promise.resolve(this) } }
  r = await click('/x', [foreign])
  check('Fenster einer fremden Seite wird nie benutzt', !r.focusLog.length && r.opened[0] === 'https://example.org/x', JSON.stringify(r))

  // fetch-Regeln bleiben: nie /api/ zwischenspeichern
  check('Service Worker speichert weiterhin nie /api/ oder /uploads/', src.includes("url.pathname.startsWith('/api/')") && src.includes("'/uploads/'"))
  const ok = results.every(Boolean)
  console.log(`\n${results.filter(Boolean).length}/${results.length} ${ok ? 'OK' : '-- FEHLER'}`)
  process.exit(ok ? 0 : 1)
}
main().catch((e) => { console.error(e); process.exit(2) })
