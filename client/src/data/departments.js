// Bereiche (Departments) eines Film-Teams -- gleiche Schluessel wie DEPARTMENTS in
// server/core/project_fields.py (der Server lehnt alles andere ab). Reihenfolge = Anzeige
// im Team: Cast zuerst, dann die Gewerke grob in Drehbuch-Reihenfolge.
export const DEPARTMENTS = [
  { value: 'cast', label: 'Cast', emoji: '🎭' },
  { value: 'regie', label: 'Regie', emoji: '🎬' },
  { value: 'produktion', label: 'Produktion', emoji: '📋' },
  { value: 'kamera', label: 'Kamera', emoji: '🎥' },
  { value: 'licht', label: 'Licht', emoji: '💡' },
  { value: 'ton', label: 'Ton', emoji: '🎙️' },
  { value: 'ausstattung', label: 'Ausstattung', emoji: '🪑' },
  { value: 'kostuem_maske', label: 'Kostüm & Maske', emoji: '👗' },
  { value: 'post', label: 'Postproduktion', emoji: '🎞️' },
  { value: 'sonstiges', label: 'Sonstiges', emoji: '✨' },
];

export const departmentLabel = (value) => DEPARTMENTS.find(d => d.value === value)?.label || 'Ohne Bereich';

// Projekt-Rechte. 'collaborator' heisst in der Oberflaeche "Nur lesen" -- "Kollaborateur"
// meint die bestaetigte Verbindung zwischen zwei Personen (Profilseite), nicht diese Stufe.
export const PERMISSION_LABELS = {
  admin: { label: 'Admin', hint: 'bearbeiten + Team verwalten', cls: 'bg-fp-magenta/20 text-fp-magenta-50 border-fp-magenta/30' },
  editor: { label: 'Bearbeiten', hint: 'Inhalte bearbeiten', cls: 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/30' },
  collaborator: { label: 'Nur lesen', hint: 'mitlesen + kommentieren', cls: 'bg-fp-silver/10 text-fp-silver/60 border-fp-silver/20' },
};
