/* CrewKit Service Worker (2026-10-20): macht CrewKit installierbar und zeigt ohne Netz eine Hinweis-Seite.
   Bewusst klein und ohne Fremd-Bibliothek. Datenschutz: NIE Antworten von /api/ oder /uploads/ speichern --
   dort stehen persönliche Daten (Nachrichten, Ausleihen, Profile). Gespeichert werden nur die gebauten
   App-Dateien (/static/, Dateinamen mit Prüfwert) und die Offline-Seite. Seiten selbst: immer zuerst das Netz,
   damit nach einem Deploy nie eine alte Version hängen bleibt. */
const CACHE = 'crewkit-shell-v2'   // v2 (28.11.2026): Pixel-Symbole und Offline-Seite neu
const SHELL = ['/offline.html', '/manifest.json', '/logo192.png', '/logo512.png', '/favicon.ico']
// Jeder Deploy bringt neue Dateinamen unter /static/ -- ohne Grenze wuchs der Speicher auf dem Handy mit jedem Deploy
// (sw.js selbst aendert sich nicht, „activate“ raeumt also nie auf). Ein Build hat ~66 Dateien; die aeltesten fliegen raus.
const MAX_STATIC = 150

function trimStatic(cache) {
  return cache.keys().then((keys) => {
    const statics = keys.filter((r) => new URL(r.url).pathname.startsWith('/static/'))   // Reihenfolge = Einfuege-Reihenfolge
    return Promise.all(statics.slice(0, Math.max(0, statics.length - MAX_STATIC)).map((r) => cache.delete(r)))
  })
}

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  )
})

// Web-Push (2026-11-21, Server: core/push.py): freiwillige Hinweise. Der Server schickt nur Überschrift und Ziel (einen Pfad dieser Seite) –
// nie Namen oder Texte. Jeder Push MUSS einen Hinweis zeigen (iOS/Safari verlangt es, sonst zieht der Browser das Abo ein).
self.addEventListener('push', (event) => {
  let data = {}
  try { data = event.data ? event.data.json() : {} } catch { data = {} }
  const title = String(data.title || 'CrewKit').slice(0, 80)
  const body = String(data.body || '').slice(0, 120)
  const path = typeof data.url === 'string' && data.url.startsWith('/') && !data.url.startsWith('//') ? data.url : '/'
  event.waitUntil(self.registration.showNotification(title, { body, icon: '/logo192.png', badge: '/logo192.png', data: { url: path } }))
})

// Klick: nur Adressen DIESER Seite öffnen; ein schon offenes Fenster wird genutzt.
self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const target = new URL((event.notification.data && event.notification.data.url) || '/', self.location.origin)
  if (target.origin !== self.location.origin) return
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
      const open = list.find((c) => new URL(c.url).origin === self.location.origin)
      if (open && 'focus' in open) return open.focus().then((c) => ((c || open) && 'navigate' in (c || open) ? (c || open).navigate(target.href) : null))
      return self.clients.openWindow(target.href)
    })
  )
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/uploads/') || url.pathname.startsWith('/tiles/')) return   // nie speichern (Kacheln: Browser-Zwischenspeicher, 7 Tage)

  if (req.mode === 'navigate') {
    event.respondWith(fetch(req).catch(() => caches.match('/offline.html')))
    return
  }
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        if (res.ok) {
          const copy = res.clone()
          caches.open(CACHE).then((cache) => cache.put(req, copy).then(() => trimStatic(cache)))
        }
        return res
      }))
    )
  }
})
