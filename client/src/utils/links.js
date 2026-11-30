// Einheitliche Link-Ziele (2026-10-06, Regel: Namen, Anzeigen und Projekte sind IMMER klickbar).
// Profil: Ein Anbieter-Konto mit verknüpftem Nutzerkonto zeigt auf das EINE Nutzerprofil.
export const profilePath = (type, id, linkedUserId) => {
  if (linkedUserId) return `/user/profile/${linkedUserId}`
  if (!id) return null
  return type === 'owner' ? `/equipment_owner/${id}` : `/user/profile/${id}`
}
export const equipmentPath = (id) => (id ? `/equipment/${id}` : null)
export const projectPath = (id) => (id ? `/project/${id}` : null)
export const agreementPath = (id) => (id ? `/handle/agreements/${id}` : null)

// Nur sichere Link-Ziele rendern (2026-10-19): http(s) oder eigener Pfad. Schutz gegen "javascript:"-Links aus
// Nutzereingaben (z. B. Feedback-Seite im Admin-Panel), solange die CSP nur meldet und nicht blockiert.
// Auch kein "/\\…": Browser lesen den Rückstrich wie "/" -> "//fremde-seite.de" (2026-10-27).
export const safeHref = (url) => (typeof url === 'string' && /^(https?:\/\/|\/(?![/\\]))/i.test(url.trim()) ? url.trim() : undefined)

// Login mit Rückweg (2026-10-21): UserLogin.jsx führt nach dem Anmelden zur aktuellen Seite zurück (vorher immer
// zum Dashboard). Für Konto-Seiten selbst (Login, Registrieren, Passwort) kein Rückweg.
const NO_RETURN = /^\/(login|signup|forgot-password|reset-password|verify|email-bestaetigen)/
export const loginState = (target) => {
  const from = target || (window.location.pathname + window.location.search)
  return NO_RETURN.test(from) ? undefined : { from }
}
// Rückweg prüfen: nur eigener Pfad, kein "//" oder "/\\" (fremde Seite), keine Konto-Seite.
export const safeReturnPath = (p) => (typeof p === 'string' && /^\/(?![/\\])/.test(p) && !NO_RETURN.test(p) ? p : null)
// Abgelaufene Sitzung (utils/authFetch.js): Seite merken, Login führt danach dorthin zurück (2026-10-27).
export const LOGIN_FROM_KEY = 'crewkit:loginFrom'

// Anzeigen-Titel ohne doppelte Marke (2026-10-21): „Canon“ + „Canon C70“ ergab „Canon Canon C70“
export const listingTitle = (make, name) =>
  (make && name && !name.toLowerCase().includes(make.toLowerCase()) ? `${make} ${name}` : (name || make || ''))
