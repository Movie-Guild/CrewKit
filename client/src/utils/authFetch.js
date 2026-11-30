import { toast } from 'react-toastify';
import { LOGIN_FROM_KEY } from './links';

// Zentrale Fetch-Hilfe fuer authentifizierte Bereiche (v.a. Admin-Panel): erkennt eine
// abgelaufene/ungueltige Sitzung (HTTP 401) und macht das sichtbar, statt eine still
// leere Ansicht zu zeigen. Vorher fingen alle Admin-Komponenten Fehler mit
// `.catch(() => {})` ab -- ein abgelaufener Login sah dann aus wie "keine Daten
// vorhanden" statt "bitte neu anmelden".
let sessionExpiredNotified = false;

export async function authFetch(url, options = {}) {
  const res = await fetch(url, { credentials: 'include', ...options });
  if (res.status === 401 && !sessionExpiredNotified) {
    sessionExpiredNotified = true;
    toast.error('Deine Sitzung ist abgelaufen -- bitte melde dich erneut an.', { autoClose: 5000 });
    // Rückweg merken (Seite lädt neu, ein Router-state ginge verloren) -- UserLogin.jsx liest und löscht ihn
    try { sessionStorage.setItem(LOGIN_FROM_KEY, window.location.pathname + window.location.search); } catch (e) { /* privat-Modus */ }
    setTimeout(() => { window.location.href = '/login'; }, 1500);
  }
  return res;
}
