// Suche ohne Umlaut-Sorgen (4.11.2026, Randfall-Runde): "Koeln", "Koln" und "Köln" finden dasselbe, "Strasse" findet "Straße", Groß/Klein egal.
// Beide Seiten (Suchbegriff UND Text) laufen durch dieselbe Funktion, darum stimmt es auch für Wörter mit "ue", "ae", "oe" (Queue → qu → gleich).
// Gleiche Regel wie auf dem Server (server/core/textfold.py) -- Änderungen immer an beiden Stellen.
export const fold = (text) => String(text ?? '')
  .normalize('NFKD')
  .replace(/[̀-ͯ]/g, '')
  .toLowerCase()
  .replace(/ß/g, 'ss')
  .replace(/ae/g, 'a')
  .replace(/oe/g, 'o')
  .replace(/ue/g, 'u')
  .trim()

// Enthält der Text den (schon gefalteten) Suchbegriff?
export const foldHas = (text, foldedNeedle) => fold(text).includes(foldedNeedle)
