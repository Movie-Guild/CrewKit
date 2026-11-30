// Zustand eines Geräts (condition_grade): kurze Namen für Karte und Anzeige, lange Erklärung fürs Formular (28.11.2026).
// Alte englische Werte aus EquipMe-Zeiten (new, like_new …) werden beim Speichern umgeschrieben, hier nur zur Anzeige.
export const GRADE_LABELS = { 'A+': 'Neuwertig', A: 'Sehr gut', B: 'Gut', C: 'Akzeptabel', D: 'Defekt', new: 'Neuwertig', like_new: 'Sehr gut', good: 'Gut', fair: 'Akzeptabel', poor: 'Defekt' }
export const GRADE_HINTS = {
  'A+': 'unbenutzt, Originalverpackung',
  A: '1–3× benutzt, kein Verschleiß',
  B: 'regelmäßig benutzt, minimale Kratzer',
  C: 'sichtbarer Verschleiß, funktionsfähig',
  D: 'nicht voll funktionsfähig, für Teile',
}
