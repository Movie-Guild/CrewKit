import React, { useState } from 'react';
import { PRIVACY_LEVELS } from '../data/privacyLevels';

// Volle Klassennamen statt Template-Strings (bg-${color}) -- Tailwind scannt den
// Quelltext woertlich, dynamisch zusammengesetzte Klassennamen wuerden im
// Production-Build rausgepurged und dann einfach nicht mehr wirken.
const ACTIVE_CLASSES = {
  'fp-silver': 'bg-fp-silver/20 text-fp-silver border border-fp-silver/40',
  'fp-amber': 'bg-fp-amber/20 text-fp-amber border border-fp-amber/40',
  'fp-cyan': 'bg-fp-cyan/20 text-fp-cyan border border-fp-cyan/40',
  'fp-magenta': 'bg-fp-magenta/20 text-fp-magenta-50 border border-fp-magenta/40',
};

// Kompakte Variante der 4 Sichtbarkeits-Stufen (Icon-Buttons + Tooltip) --
// fuer einzelne Kontaktfelder (Adresse/Telefon/E-Mail). Fuer ganze Anzeigen
// (Projekte, Equipment) siehe PrivacyCardSelect.
function PrivacyIconSelect({ value, onChange, fieldName }) {
  const [hoveredOption, setHoveredOption] = useState(null);

  return (
    <div className="flex items-center gap-2 mt-1 relative">
      <span className="text-fp-silver/60 text-xs">Sichtbarkeit:</span>
      <div className="flex gap-1 relative">
        {PRIVACY_LEVELS.map(opt => {
          const Icon = opt.icon;
          const isActive = value === opt.value;
          const isHovered = hoveredOption === opt.value;
          return (
            <div key={opt.value} className="relative">
              <button aria-label={opt.label} aria-pressed={isActive}
                type="button"
                onClick={() => onChange(fieldName, opt.value)}
                onMouseEnter={() => setHoveredOption(opt.value)}
                onMouseLeave={() => setHoveredOption(null)}
                className={`p-1.5 rounded transition-all ${
                  isActive ? ACTIVE_CLASSES[opt.color] : 'text-fp-silver/55 border border-transparent hover:text-fp-silver/70'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
              </button>
              {isHovered && (
                <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 w-44 p-2 bg-fp-dark-100 border border-fp-cyan/20 rounded-lg shadow-lg z-10 pointer-events-none">
                  <p className="text-xs font-medium text-fp-silver">{opt.shortLabel}</p>
                  <p className="text-[11px] text-fp-silver/60 mt-0.5">{opt.personDescription || opt.description}</p>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default PrivacyIconSelect;
