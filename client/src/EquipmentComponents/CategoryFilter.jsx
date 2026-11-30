import React from 'react';
import { EQUIPMENT_TAXONOMY } from '../data/equipmentTaxonomy';
import { KategorieSymbol } from '../design/PixelIcon';

// Einzige Quelle für Kategorien: dieselbe Taxonomie, die auch beim Anlegen
// einer Anzeige (HierarchicalPicker) verwendet wird. So matchen Filter-Werte
// immer exakt die gespeicherten `type`-Werte -- keine zweite, abweichende Liste mehr.

const THEME = {
  equipment: { active: 'bg-fp-amber text-fp-dark shadow-[0_0_12px_rgba(244,164,96,0.4)]', border: 'border-fp-cyan/20 hover:border-fp-cyan/50 hover:text-fp-cyan' },
  studio: { active: 'bg-blue-600 text-white shadow-[0_0_12px_rgba(59,130,246,0.4)]', border: 'border-blue-500/20 hover:border-blue-500/50 hover:text-blue-400' },
  location: { active: 'bg-fp-magenta-200 text-white shadow-[0_0_12px_rgba(255,0,110,0.4)]', border: 'border-fp-magenta/20 hover:border-fp-magenta/50 hover:text-fp-magenta-50' },
};

const TITLES = {
  equipment: 'Kategorie',
  studio: 'Studio-Art',
  location: 'Drehort-Art',
};

function CategoryFilter({ listingType = 'equipment', selectedCategory, onCategoryChange }) {
  const categories = EQUIPMENT_TAXONOMY[listingType] || [];
  const theme = THEME[listingType] || THEME.equipment;

  if (categories.length === 0) return null;

  return (
    <div className="mb-3 md:mb-6">
      {/* Handy: Ueberschrift nur fuer Screenreader -- die Knoepfe sprechen fuer sich */}
      <h2 className="sr-only md:not-sr-only text-lg font-semibold md:mb-3 text-fp-silver">{TITLES[listingType] || 'Kategorie'}</h2>
      {/* Handy (2026-10-17): eine wischbare Zeile statt ~7 Zeilen Knoepfe; ab md wie vorher umbrechend */}
      <div className="flex gap-2 overflow-x-auto pb-1 md:flex-wrap md:overflow-visible md:pb-0">
        <button
          onClick={() => onCategoryChange(null)}
          className={`shrink-0 whitespace-nowrap px-2.5 py-1 text-xs md:text-base md:px-4 md:py-2 rounded-full md:rounded-lg font-medium transition-all duration-200 ${
            selectedCategory === null
              ? theme.active
              : `bg-fp-dark-50 text-fp-silver/70 border ${theme.border}`
          }`}
        >
          <span className="mr-1 md:mr-2">🎬</span>Alle
        </button>
        {categories.map(cat => (
          <button
            key={cat.name}
            onClick={() => onCategoryChange(cat.name)}
            className={`shrink-0 whitespace-nowrap px-2.5 py-1 text-xs md:text-base md:px-4 md:py-2 rounded-full md:rounded-lg font-medium transition-all duration-200 ${
              selectedCategory === cat.name
                ? theme.active
                : `bg-fp-dark-50 text-fp-silver/70 border ${theme.border}`
            }`}
          >
            {cat.icon && <KategorieSymbol emoji={cat.icon} className="mr-1 md:mr-2 inline-block align-[-3px]" />}
            {cat.name}
          </button>
        ))}
      </div>
    </div>
  );
}

export default CategoryFilter;
