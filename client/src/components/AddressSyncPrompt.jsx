import React, { useState, useEffect, useContext } from 'react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import { getCookie } from '../utils/apiRequest';

// Nutzerfeedback 2026-09-29: nach einer Adressänderung (Account ODER einzelnes
// Equipment) fragen, ob die neue Adresse auch für die anderen eigenen Anzeigen
// übernommen werden soll -- mit der Möglichkeit, einzelne Anzeigen davon
// auszunehmen ("mit Ausnahme von"). Zeigt sich selbst gar nicht an, wenn es keine
// weiteren eigenen Anzeigen gibt (kein leeres/nutzloses Modal).
function AddressSyncPrompt({ sourceEquipmentId = null, addressFields, onDone }) {
  const apiUrl = useContext(ApiUrlContext);
  const [items, setItems] = useState(null); // null = lädt noch
  const [excluded, setExcluded] = useState(new Set());
  const [syncing, setSyncing] = useState(false);

  useEffect(() => {
    fetch(`${apiUrl}my/equipment`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : []))
      .then(data => setItems((Array.isArray(data) ? data : []).filter(e => e.id !== sourceEquipmentId)))
      .catch(() => setItems([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (items === null || items.length === 0) return null;

  const toggle = (id) => {
    setExcluded(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };

  const ownerId = items[0].owner_id;
  const includedCount = items.length - excluded.size;

  const handleConfirm = async () => {
    setSyncing(true);
    try {
      const res = await fetch(`${apiUrl}equipment_owner/${ownerId}/sync-address`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        // sourceEquipmentId immer mit ausschliessen -- die wurde schon direkt beim
        // Speichern der Anzeige selbst aktualisiert, sonst zaehlt/aktualisiert der
        // Bulk-Endpunkt sie ein zweites Mal mit (verwirrende Anzahl im Toast).
        body: JSON.stringify({
          ...addressFields,
          exclude_equipment_ids: sourceEquipmentId != null ? [...excluded, sourceEquipmentId] : [...excluded],
        }),
      });
      if (res.ok) {
        const data = await res.json();
        toast.success(`Adresse für ${data.updated} weitere Anzeige${data.updated === 1 ? '' : 'n'} übernommen`);
      } else {
        toast.error('Übernehmen fehlgeschlagen — bitte erneut versuchen.');
      }
    } catch {
      toast.error('Netzwerkfehler — bitte erneut versuchen.');
    }
    setSyncing(false);
    onDone();
  };

  return (
    <div className="fixed inset-0 bg-fp-dark/80 z-50 flex items-center justify-center p-4">
      <div className="bg-fp-dark-50 border border-fp-cyan/30 rounded-lg p-6 max-w-md w-full">
        <h3 className="text-lg font-semibold text-fp-silver mb-2">Adresse auch für deine anderen Anzeigen übernehmen?</h3>
        <p className="text-fp-silver/70 text-sm mb-4">
          Betrifft {items.length} weitere Anzeige{items.length === 1 ? '' : 'n'}. Einzelne mit Klick ausnehmen:
        </p>
        <div className="max-h-60 overflow-y-auto space-y-1.5 mb-5 pr-1">
          {items.map(item => (
            <label key={item.id} className="flex items-center gap-2.5 px-2 py-1.5 rounded-md hover:bg-fp-dark-100 cursor-pointer">
              <input
                type="checkbox"
                checked={!excluded.has(item.id)}
                onChange={() => toggle(item.id)}
                className="h-4 w-4 accent-fp-cyan"
              />
              <span className="text-sm text-fp-silver">{item.name}</span>
            </label>
          ))}
        </div>
        <div className="flex gap-3">
          <button onClick={onDone} className="flex-1 px-4 py-2 bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors">
            Überspringen
          </button>
          <button
            onClick={handleConfirm}
            disabled={syncing || includedCount === 0}
            className="flex-1 px-4 py-2 bg-fp-cyan text-fp-dark font-semibold rounded-lg hover:bg-fp-cyan/80 transition-colors disabled:opacity-50"
          >
            {syncing ? 'Wird übernommen…' : `Übernehmen (${includedCount})`}
          </button>
        </div>
      </div>
    </div>
  );
}

export default AddressSyncPrompt;
