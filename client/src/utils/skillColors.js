// Farbcodierung pro Skill-Hauptkategorie -- Nutzerfeedback 2026-09-29: Skills sollen
// auf einen Blick nach Vor der Kamera / Hinter der Kamera / Postproduktion
// unterscheidbar sein, nicht nur am (oft weggescrollten) Gruppen-Header. Die Namen
// müssen exakt mit SkillCategory.name in server/seeds.py übereinstimmen.
const CATEGORY_COLORS = {
  'Vor der Kamera/Mikro': {
    chip: 'bg-fp-magenta/15 text-fp-magenta-50 border-fp-magenta/30',
    chipStrong: 'bg-fp-magenta/20 text-fp-magenta-50 border-fp-magenta/30',
    label: 'text-fp-magenta-50',
  },
  'Hinter der Kamera/Mikro': {
    chip: 'bg-fp-cyan/15 text-fp-cyan border-fp-cyan/30',
    chipStrong: 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/30',
    label: 'text-fp-cyan',
  },
  'Postproduktion': {
    chip: 'bg-fp-amber/15 text-fp-amber border-fp-amber/30',
    chipStrong: 'bg-fp-amber/20 text-fp-amber border-fp-amber/30',
    label: 'text-fp-amber',
  },
};

// Fallback für Skills ohne (noch) bekannte Kategorie, z.B. kurz nach dem optimistischen
// Hinzufügen eines brandneuen Custom-Skills, bevor die Kategorien neu geladen wurden.
const FALLBACK_COLORS = {
  chip: 'bg-fp-silver/10 text-fp-silver/70 border-fp-silver/20',
  chipStrong: 'bg-fp-silver/15 text-fp-silver/70 border-fp-silver/20',
  label: 'text-fp-silver/60',
};

export function getSkillCategoryColors(categoryName) {
  return CATEGORY_COLORS[categoryName] || FALLBACK_COLORS;
}
