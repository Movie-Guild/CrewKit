import React, { useState } from 'react';
import { lookupPlz, searchStreets } from '../utils/addressLookup';

// PLZ/Stadt/Bundesland/Straße mit einfacher Vervollständigung (Nutzerfeedback
// 2026-09-29): sobald die PLZ vollständig (5 Stellen) eingegeben ist, werden Stadt +
// Bundesland automatisch vorgeschlagen (weiterhin überschreibbar). Bei der Straße
// holt der Knopf „Suchen“ (oder Enter) ab 4 Zeichen eine Vorschlagsliste (Straße + Ort + PLZ) -- bei Auswahl
// werden alle vier Felder auf einmal übernommen. NICHT beim Tippen: Nominatim verbietet Vorschläge beim Tippen
// (Audit F148, 2026-10-29); gefragt wird unser Server, nicht der Browser. Gemeinsame Komponente für
// ProductForm.jsx (neue Anzeige) und ProductEditForm.jsx (bearbeiten), damit die Logik
// nicht doppelt gepflegt werden muss.
// Optionale Props (2026-10-04, fuer Drehorte in Projekten): idPrefix (mehrere Formulare auf
// einer Seite ohne doppelte HTML-IDs), required (Sternchen an PLZ/Stadt), streetPlaceholder.
// Ohne Props verhaelt sich die Komponente exakt wie bisher (Anzeigen).
function AddressFields({ formik, idPrefix = '', required = true, streetPlaceholder = 'Für Abholung' }) {
  const fid = (name) => `${idPrefix}${name}`;
  const star = required ? ' *' : '';
  const [streetSuggestions, setStreetSuggestions] = useState([]);
  const [streetLoading, setStreetLoading] = useState(false);
  const [streetMessage, setStreetMessage] = useState('');

  const handlePostalCodeChange = async (e) => {
    formik.handleChange(e);
    const plz = e.target.value;
    if (/^\d{5}$/.test(plz)) {
      const result = await lookupPlz(plz);
      if (result) {
        if (!formik.values.city) formik.setFieldValue('city', result.city);
        if (!formik.values.state) formik.setFieldValue('state', result.state);
      }
    }
  };

  const handleStreetChange = (e) => {
    formik.handleChange(e);
    setStreetSuggestions([]);
    setStreetMessage('');
  };

  // Vorschlaege holen -- nur auf Knopfdruck. Schon eingetragene PLZ/Stadt machen die Suche genauer.
  const runStreetSearch = async () => {
    const street = (formik.values.address || '').trim();
    if (street.length < 4) {
      setStreetMessage('Bitte mindestens 4 Zeichen der Straße eingeben.');
      return;
    }
    setStreetLoading(true);
    setStreetMessage('');
    const query = [street, formik.values.postal_code, formik.values.city].filter(Boolean).join(' ');
    const { items, error } = await searchStreets(query);
    setStreetSuggestions(items);
    setStreetMessage(error || (items.length === 0 ? 'Nichts gefunden. Du kannst die Straße auch von Hand eintragen.' : ''));
    setStreetLoading(false);
  };

  const applyStreetSuggestion = (s) => {
    formik.setFieldValue('address', s.street);
    if (s.postal_code) formik.setFieldValue('postal_code', s.postal_code);
    if (s.city) formik.setFieldValue('city', s.city);
    if (s.state) formik.setFieldValue('state', s.state);
    setStreetSuggestions([]);
  };

  const inputClass = "w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan transition duration-100";

  return (
    <>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <label htmlFor={fid('postal_code')} className="mb-2 inline-block text-sm text-fp-silver sm:text-base">PLZ{star}</label>
          <input id={fid('postal_code')} name="postal_code" type="text" autoComplete="postal-code" inputMode="numeric" placeholder="10115" value={formik.values.postal_code || ''} onChange={handlePostalCodeChange} className={inputClass} />
        </div>
        <div>
          <label htmlFor={fid('city')} className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Stadt{star}</label>
          <input id={fid('city')} name="city" type="text" autoComplete="address-level2" placeholder="Berlin" value={formik.values.city || ''} onChange={formik.handleChange} className={inputClass} />
        </div>
      </div>

      <div>
        <label htmlFor={fid('state')} className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Bundesland</label>
        <input id={fid('state')} name="state" type="text" placeholder="Berlin" value={formik.values.state || ''} onChange={formik.handleChange} className={inputClass} />
        <p className="text-xs text-fp-silver/55 mt-1">Wird bei vollständiger PLZ automatisch vorgeschlagen.</p>
      </div>

      <div className="relative">
        <label htmlFor={fid('address')} className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Straße (optional)</label>
        <div className="flex gap-2">
        <input id={fid('address')} name="address" type="text" autoComplete="street-address" placeholder={streetPlaceholder} value={formik.values.address || ''} onChange={handleStreetChange} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); runStreetSearch(); } }} autoComplete="off" aria-describedby={fid('address_hint')} className={`min-w-0 flex-1 ${inputClass}`} />
        <button type="button" onClick={runStreetSearch} disabled={streetLoading} className="shrink-0 rounded-lg border border-fp-cyan/40 px-4 py-2 text-fp-cyan hover:bg-fp-cyan/10 disabled:opacity-50 transition-colors">
          {streetLoading ? 'Suche…' : 'Suchen'}
        </button>
        </div>
        <p id={fid('address_hint')} className="text-xs text-fp-silver/55 mt-1" role="status">
          {streetMessage || 'Mit „Suchen“ (oder Enter) bekommst du Vorschläge für Straße, PLZ und Ort.'}
        </p>
        {streetSuggestions.length > 0 && (
          <div className="absolute z-20 mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 shadow-lg overflow-hidden">
            {streetSuggestions.map((s, i) => (
              <button
                type="button"
                key={s.street + s.postal_code + i}
                onClick={() => applyStreetSuggestion(s)}
                className="block w-full text-left px-3 py-2 text-sm text-fp-silver hover:bg-fp-cyan/10 transition-colors border-b border-fp-cyan/10 last:border-b-0"
              >
                {s.street}
                <span className="text-fp-silver/60"> — {s.postal_code} {s.city}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </>
  );
}

export default AddressFields;
