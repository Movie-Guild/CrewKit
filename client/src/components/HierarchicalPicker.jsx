import React, { useState, useRef, useEffect } from 'react';
import { ChevronRight, ArrowLeft, Search, Plus, X } from 'lucide-react';
import { fold, foldHas } from '../utils/search'
import { KategorieSymbol } from '../design/PixelIcon';

/**
 * HierarchicalPicker — 3-Ebenen Auswahlkomponente mit Autocomplete
 *
 * Props:
 *   taxonomy       Array von { category/name, icon, sub_categories: [{ name, skills|items }] }
 *   mode           'skill' | 'equipment' — bestimmt ob sub_categories[x].skills oder .items genutzt wird
 *   onSelect       (selectedItem: { name, category, sub_category, icon }) => void
 *   placeholder    Placeholder für Suchfeld in Phase 3
 *   disabled       boolean
 *   resetAfterSelect  Nach Auswahl komplett auf Phase 1 zuruecksetzen? Default true
 *                      (richtig fuer Einzelauswahl, z.B. Equipment-Kategorie -- der Picker
 *                      wird danach durch einen Breadcrumb-Chip ersetzt). Bei Mehrfachauswahl
 *                      (z.B. Skills) auf false setzen: springt nach einer Auswahl nur eine
 *                      Ebene zurueck auf Phase 2 (Bereichs-Liste, z.B. "Instrumente — Tasten"),
 *                      NICHT bis auf Phase 1 -- Nutzerfeedback 2026-09-28: man verliert sonst
 *                      beim Bleiben in Phase 3 den Ueberblick, was schon ausgewaehlt ist, und
 *                      es fuehlt sich "behaebig" an. So sieht man nach jeder Auswahl sofort
 *                      wieder die Bereichs-Liste (kompakt) UND die Ausgewaehlt-Tags darunter,
 *                      kann bei Bedarf per Klick denselben Bereich fuer den naechsten Skill
 *                      erneut oeffnen.
 *   selectedNames  Array bereits ausgewaehlter Namen -- werden in Phase 3 mit Haekchen markiert.
 */
function HierarchicalPicker({ taxonomy = [], mode = 'skill', onSelect, placeholder = 'Suche oder eigene Eingabe...', disabled = false, resetAfterSelect = true, selectedNames = [] }) {
    const [phase, setPhase] = useState(1);
    const [selectedCategory, setSelectedCategory] = useState(null);
    const [selectedSubCategory, setSelectedSubCategory] = useState(null);
    const [searchQuery, setSearchQuery] = useState('');
    const searchRef = useRef(null);

    // Beim Öffnen von Phase 3 Fokus auf Suchfeld
    useEffect(() => {
        if (phase === 3 && searchRef.current) {
            searchRef.current.focus();
        }
    }, [phase]);

    // Navigations-State zuruecksetzen, wenn sich die Taxonomie selbst aendert (z.B.
    // ProductForm.jsx wechselt "Art der Anzeige" equipment/studio/location -- ohne das
    // blieb der Picker in Phase 2/3 haengen und zeigte Kategorien/Items der ALTEN
    // Taxonomie an, obwohl der taxonomy-Prop schon eine andere war.
    useEffect(() => {
        setPhase(1);
        setSelectedCategory(null);
        setSelectedSubCategory(null);
        setSearchQuery('');
    }, [taxonomy]);

    const getItems = (sub) => mode === 'skill' ? (sub.skills || []) : (sub.items || []);

    const filteredItems = selectedSubCategory
        ? getItems(selectedSubCategory).filter(item =>
            foldHas(item, fold(searchQuery))
        )
        : [];

    const hasExactMatch = filteredItems.some(i => i.toLowerCase() === searchQuery.toLowerCase().trim());
    const showSonstiges = searchQuery.trim().length >= 2 && !hasExactMatch;

    const handleCategoryClick = (cat) => {
        setSelectedCategory(cat);
        setPhase(2);
    };

    const handleSubCategoryClick = (sub) => {
        setSelectedSubCategory(sub);
        setSearchQuery('');
        setPhase(3);
    };

    const handleItemSelect = (itemName) => {
        if (disabled) return;
        onSelect({
            name: itemName,
            category: selectedCategory?.category || selectedCategory?.name,
            sub_category: selectedSubCategory?.name,
            icon: selectedCategory?.icon,
        });
        if (resetAfterSelect) {
            setPhase(1);
            setSelectedCategory(null);
            setSelectedSubCategory(null);
        } else {
            // Nur eine Ebene zurueck (Phase 2), nicht in Phase 3 stehen bleiben -- siehe
            // Doku zu resetAfterSelect oben.
            setPhase(2);
            setSelectedSubCategory(null);
        }
        // Suchfeld IMMER leeren -- auch bei resetAfterSelect=false, sonst bliebe der
        // gerade gewaehlte Name stehen und wuerde die naechste Suche vorausfuellen.
        setSearchQuery('');
    };

    const handleSonstigesSelect = () => {
        if (!searchQuery.trim() || disabled) return;
        onSelect({
            name: searchQuery.trim(),
            category: selectedCategory?.category || selectedCategory?.name,
            sub_category: selectedSubCategory?.name,
            icon: selectedCategory?.icon,
            isCustom: true,
        });
        if (resetAfterSelect) {
            setPhase(1);
            setSelectedCategory(null);
            setSelectedSubCategory(null);
        } else {
            setPhase(2);
            setSelectedSubCategory(null);
        }
        setSearchQuery('');
    };

    const goBack = () => {
        if (phase === 3) {
            setPhase(2);
            setSelectedSubCategory(null);
            setSearchQuery('');
        } else if (phase === 2) {
            setPhase(1);
            setSelectedCategory(null);
        }
    };

    const getCategoryName = (cat) => cat.category || cat.name;

    return (
        <div className={`rounded-lg border border-fp-cyan/20 bg-fp-dark-50 overflow-hidden ${disabled ? 'opacity-50 pointer-events-none' : ''}`}>
            {/* Breadcrumb */}
            {phase > 1 && (
                <div className="flex items-center gap-2 px-3 py-2 border-b border-fp-cyan/10 bg-fp-dark-100">
                    <button
                        type="button"
                        onClick={goBack}
                        className="flex items-center gap-1 text-fp-cyan text-xs hover:text-fp-amber transition-colors"
                    >
                        <ArrowLeft className="w-3.5 h-3.5" />
                        Zurück
                    </button>
                    <span className="text-fp-silver/30 text-xs">›</span>
                    <span className="text-fp-silver/60 text-xs">
                        {selectedCategory && <><KategorieSymbol emoji={selectedCategory.icon} className="inline-block align-[-3px]" /> {getCategoryName(selectedCategory)}</>}
                    </span>
                    {phase === 3 && selectedSubCategory && (
                        <>
                            <span className="text-fp-silver/30 text-xs">›</span>
                            <span className="text-fp-silver/60 text-xs">{selectedSubCategory.name}</span>
                        </>
                    )}
                </div>
            )}

            {/* Phase 1: Haupt-Kategorien */}
            {phase === 1 && (
                <div className="p-3">
                    <p className="text-fp-silver/55 text-xs mb-2">Kategorie wählen:</p>
                    <div className="flex flex-wrap gap-2">
                        {taxonomy.map((cat, i) => (
                            <button
                                key={i}
                                type="button"
                                onClick={() => handleCategoryClick(cat)}
                                className="flex items-center gap-1.5 px-3 py-1.5 bg-fp-dark-100 border border-fp-cyan/20 hover:border-fp-cyan/50 hover:bg-fp-cyan/5 rounded-lg text-fp-silver text-sm transition-all"
                            >
                                {cat.icon && <KategorieSymbol emoji={cat.icon} />}
                                <span>{getCategoryName(cat)}</span>
                                <ChevronRight className="w-3 h-3 text-fp-silver/55" />
                            </button>
                        ))}
                    </div>
                </div>
            )}

            {/* Phase 2: Sub-Kategorien */}
            {phase === 2 && selectedCategory && (
                <div className="p-3">
                    <p className="text-fp-silver/55 text-xs mb-2">Bereich wählen:</p>
                    <div className="flex flex-wrap gap-2">
                        {selectedCategory.sub_categories.map((sub, i) => (
                            <button
                                key={i}
                                type="button"
                                onClick={() => handleSubCategoryClick(sub)}
                                className="flex items-center gap-1 px-3 py-1.5 bg-fp-dark-100 border border-fp-cyan/20 hover:border-fp-amber/50 hover:bg-fp-amber/5 rounded-lg text-fp-silver text-sm transition-all"
                            >
                                <span>{sub.name}</span>
                                <ChevronRight className="w-3 h-3 text-fp-silver/55" />
                            </button>
                        ))}
                    </div>
                </div>
            )}

            {/* Phase 3: Autocomplete Suche */}
            {phase === 3 && selectedSubCategory && (
                <div className="p-3">
                    {/* Suchfeld */}
                    <div className="relative mb-2">
                        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-fp-silver/55" />
                        <input aria-label="Suchen"
                            ref={searchRef}
                            type="text"
                            value={searchQuery}
                            onChange={e => setSearchQuery(e.target.value)}
                            placeholder={placeholder}
                            className="w-full pl-8 pr-8 py-2 bg-fp-dark border border-fp-cyan/30 focus:border-fp-cyan rounded-lg text-fp-silver text-sm placeholder-fp-silver/55 outline-none"
                        />
                        {searchQuery && (
                            <button aria-label="Suche leeren" type="button" onClick={() => setSearchQuery('')} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-fp-silver/55 hover:text-fp-silver">
                                <X className="w-3.5 h-3.5" />
                            </button>
                        )}
                    </div>

                    {/* Equipment (B6 2026-10-21): auch ohne konkretes Modell wählbar -- vorher galt "DSLR / Mirrorless"
                        allein als "keine Kategorie", wer ein Gerät außerhalb der Liste hatte, hing fest */}
                    {mode === 'equipment' && !searchQuery && (
                        <button type="button" onClick={() => handleItemSelect(selectedSubCategory.name)}
                            className="mb-2 w-full rounded-md border border-fp-cyan/30 px-3 py-2 text-left text-sm text-fp-cyan hover:bg-fp-cyan/10">
                            Nur „{selectedSubCategory.name}“ (ohne Modell)
                        </button>
                    )}
                    {/* Ergebnisliste */}
                    <div className="max-h-48 overflow-y-auto space-y-0.5">
                        {filteredItems.map((item, i) => {
                            const isSelected = selectedNames.some(n => n.toLowerCase() === item.toLowerCase());
                            return (
                                <button
                                    key={i}
                                    type="button"
                                    onClick={() => handleItemSelect(item)}
                                    className={`w-full flex items-center justify-between text-left px-3 py-2 text-sm rounded-md transition-colors ${
                                        isSelected
                                            ? 'text-fp-cyan bg-fp-cyan/10'
                                            : 'text-fp-silver hover:bg-fp-cyan/10 hover:text-fp-cyan'
                                    }`}
                                >
                                    <span>{item}</span>
                                    {isSelected && <span className="text-fp-cyan text-xs">✓ ausgewählt</span>}
                                </button>
                            );
                        })}

                        {/* Sonstiges / Eigene Eingabe */}
                        {showSonstiges && (
                            <button
                                type="button"
                                onClick={handleSonstigesSelect}
                                className="w-full text-left px-3 py-2 text-sm text-fp-amber hover:bg-fp-amber/10 rounded-md transition-colors flex items-center gap-1.5 border-t border-fp-cyan/10 mt-1 pt-2"
                            >
                                <Plus className="w-3.5 h-3.5" />
                                Sonstiges: &ldquo;{searchQuery.trim()}&rdquo; anlegen
                            </button>
                        )}

                        {filteredItems.length === 0 && !showSonstiges && (
                            <p className="text-fp-silver/55 text-xs px-3 py-2">
                                {searchQuery ? 'Keine Treffer — gib etwas ein um eigene Option anzulegen' : 'Tippe um zu suchen'}
                            </p>
                        )}
                    </div>
                </div>
            )}
        </div>
    );
}

export default HierarchicalPicker;
