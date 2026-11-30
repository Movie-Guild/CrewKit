// Akzentfarbe eines Projekts (Rahmen/Schrift auf Karte und Projektseite, siehe ACCENTS in
// ProjectCard.jsx). Volle Klassennamen, damit Tailwind sie findet.
const OPTIONS = [
  { value: 'cyan', label: 'Cyan', swatch: 'bg-fp-cyan' },
  { value: 'amber', label: 'Bernstein', swatch: 'bg-fp-amber' },
  { value: 'magenta', label: 'Magenta', swatch: 'bg-fp-magenta' },
];

export default function AccentPicker({ value, onChange }) {
  return (
    <div className="flex flex-wrap gap-3" role="radiogroup" aria-label="Akzentfarbe">
      {OPTIONS.map(opt => {
        const active = (value || 'cyan') === opt.value;
        return (
          <button key={opt.value} type="button" role="radio" aria-checked={active} onClick={() => onChange(opt.value)}
            className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-sm transition-colors ${
              active ? 'border-fp-silver text-fp-silver' : 'border-fp-cyan/20 text-fp-silver/60 hover:border-fp-cyan/50'}`}>
            <span className={`h-4 w-4 rounded-full ${opt.swatch}`} /> {opt.label}
          </button>
        );
      })}
    </div>
  );
}
