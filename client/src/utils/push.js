import { apiRequest } from './apiRequest'

// Web-Push im Browser (2026-11-21, Server: core/push.py, routes/push.py). FREIWILLIG: ohne Tipp auf „Einschalten“ passiert nichts,
// auch keine Frage nach der Erlaubnis. Der Service Worker (public/sw.js) zeigt die Hinweise; hier liegt nur die Anmeldung.

export const pushSupported = () => typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
export const isStandalone = () => !!(window.matchMedia?.('(display-mode: standalone)').matches || window.navigator.standalone === true)
export const isIosDevice = () => /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)

const wait = (ms) => new Promise((resolve) => setTimeout(() => resolve(null), ms))

// Der Service Worker wird nur im Produktions-Build angemeldet (index.jsx). Im Entwicklungsmodus gibt es ihn nicht: dann null statt endlosem Warten.
export async function pushRegistration() {
  if (!pushSupported()) return null
  return Promise.race([navigator.serviceWorker.ready, wait(3000)])
}

export async function currentSubscription() {
  const reg = await pushRegistration()
  return reg ? reg.pushManager.getSubscription() : null
}

function keyBytes(base64url) {
  const padded = base64url + '='.repeat((4 - (base64url.length % 4)) % 4)
  const raw = atob(padded.replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(raw, (c) => c.charCodeAt(0))
}

const sameKey = (buffer, base64url) => {
  if (!buffer) return false
  const a = new Uint8Array(buffer)
  const b = keyBytes(base64url)
  return a.length === b.length && a.every((v, i) => v === b[i])
}

// { enabled, public_key } vom Server – oder null, wenn der Server Web-Push nicht eingeschaltet hat
export async function pushConfig(apiUrl) {
  const { ok, data } = await apiRequest(apiUrl, 'push/config')
  return ok && data.enabled && data.public_key ? data : null
}

// Einschalten: Erlaubnis fragen, Abo beim Browser holen, dem Server geben. Rückgabe { ok, reason, error }.
export async function enablePush(apiUrl) {
  const config = await pushConfig(apiUrl)
  if (!config) return { ok: false, reason: 'server' }
  if (await Notification.requestPermission() !== 'granted') return { ok: false, reason: 'denied' }
  const reg = await pushRegistration()
  if (!reg) return { ok: false, reason: 'worker' }
  let sub = await reg.pushManager.getSubscription()
  try {
    // Ein Abo mit anderem Server-Schlüssel (Schlüssel gewechselt) taugt nicht mehr: neu holen
    if (sub && !sameKey(sub.options?.applicationServerKey, config.public_key)) { await sub.unsubscribe(); sub = null }
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(config.public_key) })
  } catch {
    return { ok: false, reason: 'subscribe' }
  }
  const { ok, data } = await apiRequest(apiUrl, 'push/subscriptions', 'POST', sub.toJSON())
  return ok ? { ok: true } : { ok: false, reason: 'save', error: data?.error }
}

// Dieses Gerät abschalten: erst beim Server (braucht die Anmeldung), dann im Browser
export async function disablePush(apiUrl) {
  const sub = await currentSubscription()
  if (!sub) return
  await apiRequest(apiUrl, 'push/subscriptions', 'DELETE', { endpoint: sub.endpoint })
  await sub.unsubscribe().catch(() => false)
}

// Beim Abmelden: höchstens 1,5 Sekunden warten – das Abmelden selbst darf nie hängen. Ohne Abo oder ohne Erlaubnis kostet es nichts.
export function leavePush(apiUrl) {
  if (!pushSupported() || Notification.permission !== 'granted') return Promise.resolve()
  return Promise.race([disablePush(apiUrl).catch(() => {}), wait(1500)]).then(() => undefined)
}

// Bei jedem Start der angemeldeten Person: gibt es auf diesem Gerät ein Abo, dem Server melden (frischt das Lebenszeichen auf und ordnet das Gerät
// der AKTUELLEN Anmeldung zu – wer sich am selben Browser neu anmeldet, übernimmt es). Fragt nie nach der Erlaubnis.
export async function syncPush(apiUrl) {
  if (!pushSupported() || Notification.permission !== 'granted') return
  const sub = await currentSubscription()
  if (sub) await apiRequest(apiUrl, 'push/subscriptions', 'POST', sub.toJSON())
}
