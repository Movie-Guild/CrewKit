import { getCookie } from '../utils/apiRequest'
// Kleine Helfer fuer die Kollaborateur-Endpoints (server/routes/collaborations.py),
// gemeinsam genutzt von CollaborationPanel.jsx und MyCollaborations.jsx.

// Schreibende Anfrage mit CSRF-Token; liefert { ok, data } statt zu werfen, damit die
// Oberflaeche die Fehlermeldung des Servers (z.B. Wartezeit nach Ablehnung) zeigen kann.
export async function collabRequest(apiUrl, path, method, body) {
  try {
    const res = await fetch(`${apiUrl}${path}`, {
      method,
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: body ? JSON.stringify(body) : undefined,
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, data };
  } catch {
    return { ok: false, data: { error: 'Keine Verbindung zum Server' } };
  }
}
