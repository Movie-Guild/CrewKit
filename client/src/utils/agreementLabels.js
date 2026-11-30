// Deutsche Texte fuer Ausleih-Status und Entscheidungen (2026-10-19). Vorher stand z. B. im
// Verleiher-Dashboard "Status: active, User: accept" -- die Rohwerte aus der Datenbank.
export const STATUS_LABELS = {
  'in-progress': 'Angefragt – noch offen',
  'both-accepted': 'Beide haben zugesagt',
  'active': 'Bestätigt / läuft',
  'completed': 'Abgeschlossen',
  'Owner has DECLINED this agreement': 'Abgelehnt',
  'User has DECLINED this agreement': 'Zurückgezogen',
  'Both Parties Declined': 'Abgesagt',
  'cancelled': 'Abgesagt (nach Bestätigung)',
  'expired': 'Abgelaufen – keine Antwort',   // Anfrage ohne Antwort nach der Frist (core/request_expiry.py, F238)
}

export const DECISION_LABELS = {
  accept: 'zugesagt',
  accepted: 'zugesagt',
  created: 'angefragt',
  pending: 'offen',
  decline: 'abgelehnt',
  declined: 'abgelehnt',
}

export const statusLabel = (s, ownerDecision) =>
  // 'in-progress' umfasst zwei Schritte: Anfrage offen bzw. angenommen, Bestätigung der mietenden Person offen (2026-10-21)
  (s === 'in-progress' && ownerDecision === 'accept' ? 'Angenommen – Bestätigung offen' : STATUS_LABELS[s] || s)
export const decisionLabel = (d) => DECISION_LABELS[d] || d || 'offen'
