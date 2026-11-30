// Einheitlicher Helfer fuer schreibende/lesende API-Aufrufe (Umbau Projekte, 2026-10-04).
// Vorher baute jede Komponente fetch + CSRF-Header selbst und pruefte Fehler oft gar nicht
// ("Aenderungen speichern nicht richtig" -- Fehler wurden still verschluckt).
// Gibt IMMER { ok, status, data } zurueck und wirft nie, damit Aufrufer die
// Fehlermeldung des Servers (data.error) anzeigen koennen.

export const getCookie = (name) => {
  const value = `; ${document.cookie}`;
  const parts = value.split(`; ${name}=`);
  return parts.length === 2 ? parts.pop().split(';').shift() : null;
};

export async function apiRequest(apiUrl, path, method = 'GET', body) {
  const headers = { 'X-CSRF-TOKEN': getCookie('csrf_access_token') };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  try {
    const res = await fetch(`${apiUrl}${path}`, {
      method,
      credentials: 'include',
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    const text = await res.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch { data = {}; }
    // Sitzung serverseitig beendet (z. B. „Auf allen anderen Geräten abmelden“, Passwort geändert, Admin > 1 Tag):
    // SessionContext meldet ab und zeigt einen Hinweis, statt still leere Seiten (2026-10-21)
    if (res.status === 401 && data.relogin) window.dispatchEvent(new CustomEvent('crewkit:relogin', { detail: data.error }));
    return { ok: res.ok, status: res.status, data };
  } catch {
    return { ok: false, status: 0, data: { error: 'Keine Verbindung zum Server' } };
  }
}

export const errorText = (data, fallback = 'Das hat leider nicht geklappt') =>
  (data && (data.error || data.message)) || fallback;
