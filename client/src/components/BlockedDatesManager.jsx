import React, { useState, useEffect, useContext, useCallback } from 'react';
import { CalendarOff, X, Plane } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import { getCookie } from '../utils/apiRequest';

// Zusammenhaengende Tage zu Zeitraeumen gruppieren, fuer eine lesbare Anzeige
// ("01.10.–14.10.2026") statt 14 Einzeltagen.
function groupIntoRanges(dates) {
  const sorted = [...dates].sort((a, b) => a.date.localeCompare(b.date));
  const ranges = [];
  for (const row of sorted) {
    const last = ranges[ranges.length - 1];
    const prevDay = last ? new Date(new Date(last.end).getTime() + 86400000).toISOString().slice(0, 10) : null;
    if (last && row.date === prevDay && row.reason === last.reason) {
      last.end = row.date;
    } else {
      ranges.push({ start: row.date, end: row.date, reason: row.reason });
    }
  }
  return ranges;
}

const fmt = (iso) => new Date(iso + 'T00:00:00').toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });

// Equipment fuer einen Zeitraum sperren -- eigener Bedarf, Wartung, oder Urlaub im
// Voraus fuer die Zukunft planen (Nutzerfeedback 2026-09-29: beides fehlte komplett,
// obwohl das Datenmodell dafuer schon existierte). "Auch fuer andere eigene Anzeigen"
// nutzt dasselbe Muster wie die Adress-Uebernahme (AddressSyncPrompt).
function BlockedDatesManager({ equipmentId }) {
  const apiUrl = useContext(ApiUrlContext);
  const [ranges, setRanges] = useState([]);
  const [otherEquipment, setOtherEquipment] = useState([]);
  const [showForm, setShowForm] = useState(false);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [reason, setReason] = useState('');
  const [applyToIds, setApplyToIds] = useState(new Set());
  const [saving, setSaving] = useState(false);

  const loadBlockedDates = useCallback(() => {
    fetch(`${apiUrl}equipment/${equipmentId}/blocked-dates`, { credentials: 'include' })   // Grund sieht nur, wer verwaltet
      .then(r => (r.ok ? r.json() : []))
      .then(data => setRanges(groupIntoRanges(Array.isArray(data) ? data : [])))
      .catch(() => setRanges([]));
  }, [apiUrl, equipmentId]);

  useEffect(() => { loadBlockedDates(); }, [loadBlockedDates]);

  useEffect(() => {
    fetch(`${apiUrl}my/equipment`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : []))
      .then(data => setOtherEquipment((Array.isArray(data) ? data : []).filter(e => e.id !== equipmentId)))
      .catch(() => setOtherEquipment([]));
  }, [apiUrl, equipmentId]);

  const toggleApply = (id) => {
    setApplyToIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };

  const handleAdd = async () => {
    if (!startDate || !endDate) {
      toast.warn('Bitte Start- und Enddatum angeben.');
      return;
    }
    if (endDate < startDate) {
      toast.warn('Das Enddatum liegt vor dem Startdatum.');
      return;
    }
    setSaving(true);
    try {
      const res = await fetch(`${apiUrl}equipment/${equipmentId}/blocked-dates`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({
          start_date: startDate,
          end_date: endDate,
          reason: reason.trim() || undefined,
          also_apply_to: [...applyToIds],
        }),
      });
      if (res.ok) {
        const data = await res.json();
        toast.success(
          data.equipment_count > 1
            ? `Gesperrt für ${data.equipment_count} Anzeigen`
            : 'Zeitraum gesperrt'
        );
        setStartDate(''); setEndDate(''); setReason(''); setApplyToIds(new Set()); setShowForm(false);
        loadBlockedDates();
      } else {
        const err = await res.json().catch(() => ({}));
        toast.error(err.error || 'Sperren fehlgeschlagen');
      }
    } catch {
      toast.error('Netzwerkfehler — bitte erneut versuchen.');
    }
    setSaving(false);
  };

  const handleRemove = async (range) => {
    try {
      const res = await fetch(`${apiUrl}equipment/${equipmentId}/blocked-dates`, {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ start_date: range.start, end_date: range.end }),
      });
      if (res.ok) {
        toast.success('Sperre entfernt');
        loadBlockedDates();
      } else {
        toast.error('Entfernen fehlgeschlagen');
      }
    } catch {
      toast.error('Netzwerkfehler — bitte erneut versuchen.');
    }
  };

  return (
    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-6 space-y-4">
      <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2">
        <CalendarOff className="w-5 h-5" />
        Verfügbarkeit sperren
      </h2>
      <p className="text-xs text-fp-silver/60">
        Für Eigenbedarf, Wartung, oder um Urlaub schon jetzt für einen späteren Zeitraum einzuplanen — betroffene Tage gelten dann als nicht verfügbar.
      </p>

      {ranges.length > 0 && (
        <div className="space-y-2">
          {ranges.map((r, i) => (
            <div key={i} className="flex items-center justify-between gap-3 bg-fp-dark-100 border border-fp-cyan/10 rounded-lg px-3 py-2">
              <div className="text-sm text-fp-silver">
                <span className="font-medium">{r.start === r.end ? fmt(r.start) : `${fmt(r.start)} – ${fmt(r.end)}`}</span>
                {r.reason && <span className="text-fp-silver/60"> · {r.reason}</span>}
              </div>
              <button onClick={() => handleRemove(r)} className="text-fp-silver/55 hover:text-fp-magenta-50 transition-colors flex-shrink-0" title="Sperre entfernen">
                <X className="w-4 h-4" />
              </button>
            </div>
          ))}
        </div>
      )}

      {!showForm ? (
        <button
          type="button"
          onClick={() => setShowForm(true)}
          className="flex items-center gap-2 text-sm text-fp-cyan hover:text-fp-amber transition-colors"
        >
          <Plane className="w-4 h-4" /> Zeitraum sperren / Urlaub einplanen
        </button>
      ) : (
        <div className="space-y-3 border-t border-fp-cyan/10 pt-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs text-fp-silver/70">Von</label>
              <input aria-label="Von" type="date" value={startDate} onChange={e => setStartDate(e.target.value)}
                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm outline-none focus:border-fp-cyan" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-fp-silver/70">Bis</label>
              <input aria-label="Bis" type="date" value={endDate} onChange={e => setEndDate(e.target.value)}
                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm outline-none focus:border-fp-cyan" />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs text-fp-silver/70">Grund (optional)</label>
            <input aria-label="Grund (optional)" type="text" value={reason} onChange={e => setReason(e.target.value)} placeholder="z.B. Urlaub, Eigener Dreh, Wartung"
              className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm placeholder-fp-silver/55 outline-none focus:border-fp-cyan" />
          </div>

          {otherEquipment.length > 0 && (
            <div>
              <p className="text-xs text-fp-silver/70 mb-1.5">Auch für andere eigene Anzeigen sperren:</p>
              <div className="max-h-32 overflow-y-auto space-y-1">
                {otherEquipment.map(item => (
                  <label key={item.id} className="flex items-center gap-2 text-sm text-fp-silver cursor-pointer">
                    <input type="checkbox" checked={applyToIds.has(item.id)} onChange={() => toggleApply(item.id)} className="h-3.5 w-3.5 accent-fp-cyan" />
                    {item.name}
                  </label>
                ))}
              </div>
            </div>
          )}

          <div className="flex gap-3">
            <button type="button" onClick={() => setShowForm(false)} className="flex-1 px-4 py-2 text-sm bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors">
              Abbrechen
            </button>
            <button type="button" onClick={handleAdd} disabled={saving} className="flex-1 px-4 py-2 text-sm bg-fp-cyan text-fp-dark font-semibold rounded-lg hover:bg-fp-cyan/80 transition-colors disabled:opacity-50">
              {saving ? 'Speichert…' : 'Sperren'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default BlockedDatesManager;
