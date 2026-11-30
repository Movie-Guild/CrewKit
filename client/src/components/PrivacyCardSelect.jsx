import React from 'react';
import { PRIVACY_LEVELS } from '../data/privacyLevels';

// Volle Klassennamen statt Template-Strings, siehe PrivacyIconSelect.jsx.
const ACTIVE_CARD = {
  'fp-silver': 'border-fp-silver bg-fp-silver/10',
  'fp-amber': 'border-fp-amber bg-fp-amber/10',
  'fp-cyan': 'border-fp-cyan bg-fp-cyan/10',
  'fp-magenta': 'border-fp-magenta bg-fp-magenta/10',
};
const ICON_COLOR = {
  'fp-silver': 'text-fp-silver',
  'fp-amber': 'text-fp-amber',
  'fp-cyan': 'text-fp-cyan',
  'fp-magenta': 'text-fp-magenta-50',
};
const ACCENT = {
  'fp-silver': 'accent-fp-silver',
  'fp-amber': 'accent-fp-amber',
  'fp-cyan': 'accent-fp-cyan',
  'fp-magenta': 'accent-fp-magenta',
};

// Ganzflaechige Radio-Karten fuer Sichtbarkeit einer ganzen Anzeige (Projekt,
// Equipment) -- fuer einzelne Kontaktfelder siehe PrivacyIconSelect.
function PrivacyCardSelect({ name, value, onChange }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      {PRIVACY_LEVELS.map(opt => {
        const Icon = opt.icon;
        const isActive = value === opt.value;
        return (
          <label
            key={opt.value}
            className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors ${
              isActive ? ACTIVE_CARD[opt.color] : 'border-fp-cyan/20 hover:bg-fp-dark-100'
            }`}
          >
            <input
              type="radio"
              name={name}
              value={opt.value}
              checked={isActive}
              onChange={onChange}
              className={`mt-1 ${ACCENT[opt.color]}`}
            />
            <Icon className={`w-4 h-4 mt-0.5 flex-shrink-0 ${ICON_COLOR[opt.color]}`} />
            <div>
              <span className="text-fp-silver text-sm font-medium">{opt.projectLabel || opt.label}</span>
              <p className="text-xs text-fp-silver/60">{opt.projectDescription || opt.description}</p>
            </div>
          </label>
        );
      })}
    </div>
  );
}

export default PrivacyCardSelect;
