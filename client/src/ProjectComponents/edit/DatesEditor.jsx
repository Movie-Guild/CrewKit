import { useContext, useState } from 'react';
import { Calendar, Pencil, Trash2, Plus, Check, X } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../../Api';
import { apiRequest, errorText } from '../../utils/apiRequest';

// Drehtage anlegen, nachtraeglich aendern und loeschen -- jede Aenderung wird SOFORT
// gespeichert (mit Rueckmeldung), statt erst beim "Speichern" am Seitenende.
const input = 'rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan';
const empty = { date: '', label: '', start_time: '', end_time: '' };

const formatDate = (iso) => {
  if (!iso) return '';
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' });
};

function DateFields({ values, setValues }) {
  const set = (k) => (e) => setValues({ ...values, [k]: e.target.value });
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      <input type="date" value={values.date} onChange={set('date')} className={input} aria-label="Datum" />
      <input type="text" value={values.label} onChange={set('label')} placeholder="z. B. Drehtag 1" className={input} aria-label="Bezeichnung" />
      <input type="time" value={values.start_time || ''} onChange={set('start_time')} className={input} aria-label="Beginn" />
      <input type="time" value={values.end_time || ''} onChange={set('end_time')} className={input} aria-label="Ende" />
    </div>
  );
}

export default function DatesEditor({ projectId, dates, setDates, onDateAdded }) {
  const apiUrl = useContext(ApiUrlContext);
  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState(empty);
  const [adding, setAdding] = useState(empty);
  const [busy, setBusy] = useState(false);
  const sorted = [...dates].sort((a, b) => (a.date || '').localeCompare(b.date || ''));

  const clean = (v) => ({ ...v, start_time: v.start_time || null, end_time: v.end_time || null });

  const add = async () => {
    if (!adding.date) { toast.warn('Bitte ein Datum wählen'); return; }
    setBusy(true);
    const label = adding.label || `Drehtag ${dates.length + 1}`;
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/dates`, 'POST', clean({ ...adding, label }));
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Drehtag konnte nicht angelegt werden')); return; }
    setDates([...dates, data]);
    setAdding(empty);
    toast.success('Drehtag hinzugefügt');
    onDateAdded?.(data);
  };

  const save = async (id) => {
    if (!draft.date) { toast.warn('Bitte ein Datum wählen'); return; }
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/date/${id}`, 'PATCH', clean(draft));
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Drehtag konnte nicht gespeichert werden')); return; }
    setDates(dates.map(d => (d.id === id ? data : d)));
    setEditingId(null);
    toast.success('Drehtag gespeichert');
  };

  const remove = async (d) => {
    if (!window.confirm(`Drehtag „${d.label || formatDate(d.date)}“ löschen?`)) return;
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/date/${d.id}`, 'DELETE');
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Drehtag konnte nicht gelöscht werden')); return; }
    setDates(dates.filter(x => x.id !== d.id));
    toast.success('Drehtag gelöscht');
  };

  return (
    <div className="space-y-2">
      {sorted.length === 0 && <p className="text-sm text-fp-silver/60">Noch keine Drehtage.</p>}
      {sorted.map(d => (
        <div key={d.id} className="rounded-lg border border-fp-cyan/10 bg-fp-dark-100 px-3 py-2">
          {editingId === d.id ? (
            <div className="space-y-2">
              <DateFields values={draft} setValues={setDraft} />
              <div className="flex gap-2">
                <button type="button" disabled={busy} onClick={() => save(d.id)} className="inline-flex items-center gap-1 rounded-lg bg-fp-cyan px-3 py-1.5 text-sm font-medium text-fp-dark disabled:opacity-50"><Check className="h-4 w-4" /> Speichern</button>
                <button type="button" onClick={() => setEditingId(null)} className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/20 px-3 py-1.5 text-sm text-fp-silver/70"><X className="h-4 w-4" /> Abbrechen</button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <Calendar className="h-4 w-4 flex-shrink-0 text-fp-cyan" />
              <span className="font-mono text-sm text-fp-cyan">{formatDate(d.date)}</span>
              <span className="text-sm text-fp-silver">{d.label}</span>
              {(d.start_time || d.end_time) && <span className="text-xs text-fp-silver/60">{d.start_time || '…'}–{d.end_time || '…'} Uhr</span>}
              <span className="ml-auto flex gap-1">
                <button type="button" title="Bearbeiten" onClick={() => { setEditingId(d.id); setDraft({ date: d.date, label: d.label || '', start_time: d.start_time || '', end_time: d.end_time || '' }); }}
                  className="rounded p-1.5 text-fp-silver/60 hover:text-fp-cyan"><Pencil className="h-4 w-4" /></button>
                <button type="button" title="Löschen" disabled={busy} onClick={() => remove(d)} className="rounded p-1.5 text-fp-silver/60 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /></button>
              </span>
            </div>
          )}
        </div>
      ))}
      <div className="rounded-lg border border-dashed border-fp-cyan/20 p-3 space-y-2">
        <p className="text-xs text-fp-silver/60">Neuer Drehtag (Uhrzeiten optional)</p>
        <DateFields values={adding} setValues={setAdding} />
        <button type="button" disabled={busy} onClick={add} className="inline-flex items-center gap-1 rounded-lg border border-fp-cyan/40 px-3 py-1.5 text-sm text-fp-cyan hover:bg-fp-cyan/10 disabled:opacity-50"><Plus className="h-4 w-4" /> Drehtag hinzufügen</button>
      </div>
    </div>
  );
}
