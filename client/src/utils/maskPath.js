// Geheime Link-Teile (Passwort-, Eltern-, Beitritts-, Kalender-Token) nicht mitschreiben (2026-10-15):
// jedes Pfad-Stueck mit 16+ Zeichen aus Buchstaben/Ziffern/-/_ wird zu ":token".
// Gleiche Regel wie auf dem Server (server/routes/misc.py, _TOKEN_SEGMENT).
export default function maskPath(path) {
  return String(path || '').replace(/\/[A-Za-z0-9_-]{16,}/g, '/:token')
}
