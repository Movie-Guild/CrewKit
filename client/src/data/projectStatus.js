// Stand eines Projekts (2026-10-28): EINE Liste fuer Karte, Detailseite, Bearbeiten und Filter -- vorher stand sie in 5 Dateien
// mit verschiedenen Texten ("Abgesagt"/"Abgebrochen"). Server: core/project_fields.PROJECT_STATUSES (gleiche Werte).
// 'post' neu (Wunsch Gruender: "am Drehen, in Postproduktion, fertig"); 'active' heisst jetzt "Am Drehen".
export const PROJECT_STATUSES = [
    { value: 'planning', label: 'In Planung', short: 'Planung', color: 'bg-fp-amber/20 text-fp-amber border-fp-amber/30' },
    { value: 'active', label: 'Am Drehen', short: 'Dreh', color: 'bg-green-500/20 text-green-400 border-green-500/30' },
    { value: 'post', label: 'In Postproduktion', short: 'Post', color: 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/30' },
    { value: 'completed', label: 'Fertig', short: 'Fertig', color: 'bg-fp-silver/20 text-fp-silver/70 border-fp-silver/30' },
    { value: 'cancelled', label: 'Abgesagt', short: 'Abgesagt', color: 'bg-red-500/20 text-red-400 border-red-500/30' },
];

// Die vier Schritte des Ablaufs (ohne "Abgesagt")
export const PROJECT_STAGES = PROJECT_STATUSES.filter(s => s.value !== 'cancelled');

const byValue = (status) => PROJECT_STATUSES.find(s => s.value === (status || 'planning')) || PROJECT_STATUSES[0];
export const statusLabel = (status) => byValue(status).label;
export const statusColor = (status) => byValue(status).color;

// Filter-Reiter in Projekt-Listen
export const STATUS_FILTERS = [{ key: 'all', label: 'Alle' }, ...PROJECT_STAGES.map(s => ({ key: s.value, label: s.label }))];
