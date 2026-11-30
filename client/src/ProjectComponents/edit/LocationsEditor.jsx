import { useContext, useState } from 'react';
import { useFormik } from 'formik';
import { MapPin, Pencil, Trash2, Plus, Check, X } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../../Api';
import AddressFields from '../../components/AddressFields';
import { apiRequest, errorText } from '../../utils/apiRequest';

// Drehorte anlegen/aendern/loeschen, mit denselben Adress-Vorschlaegen wie bei Anzeigen
// (PLZ -> Stadt/Bundesland, Strassensuche; components/AddressFields.jsx).
const input = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan';
const blank = { name: '', address: '', postal_code: '', city: '', state: '', notes: '' };

function LocationForm({ initial, idPrefix, busy, onSubmit, onCancel, submitLabel }) {
  const formik = useFormik({
    initialValues: { ...blank, ...Object.fromEntries(Object.entries(initial || {}).map(([k, v]) => [k, v ?? ''])) },
    onSubmit: (values) => onSubmit(values),
  });
  return (
    <div className="space-y-3">
      <div>
        <label htmlFor={`${idPrefix}name`} className="mb-1 inline-block text-sm text-fp-silver">Name des Drehorts *</label>
        <input id={`${idPrefix}name`} name="name" value={formik.values.name} onChange={formik.handleChange} placeholder="z. B. Rheinufer, Altbauwohnung, Café Lotte" className={input} />
      </div>
      <AddressFields formik={formik} idPrefix={idPrefix} required={false} streetPlaceholder="z. B. Mannesmannufer 1" />
      <div>
        <label htmlFor={`${idPrefix}notes`} className="mb-1 inline-block text-sm text-fp-silver">Notizen fürs Team</label>
        <textarea id={`${idPrefix}notes`} name="notes" rows={2} value={formik.values.notes} onChange={formik.handleChange} placeholder="Treffpunkt, Strom, Parken, Ansprechperson vor Ort …" className={input} />
      </div>
      <div className="flex gap-2">
        <button type="button" disabled={busy} onClick={formik.handleSubmit} className="inline-flex items-center gap-1 rounded-lg bg-fp-cyan px-3 py-1.5 text-sm font-medium text-fp-dark disabled:opacity-50">
          {submitLabel === 'add' ? <Plus className="h-4 w-4" /> : <Check className="h-4 w-4" />} {submitLabel === 'add' ? 'Drehort hinzufügen' : 'Speichern'}
        </button>
        {onCancel && <button type="button" onClick={onCancel} className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/20 px-3 py-1.5 text-sm text-fp-silver/70"><X className="h-4 w-4" /> Abbrechen</button>}
      </div>
    </div>
  );
}

const nullify = (v) => Object.fromEntries(Object.entries(v).map(([k, x]) => [k, typeof x === 'string' ? (x.trim() || null) : x]));

export default function LocationsEditor({ projectId, locations, setLocations }) {
  const apiUrl = useContext(ApiUrlContext);
  const [editingId, setEditingId] = useState(null);
  const [showAdd, setShowAdd] = useState(false);
  const [addKey, setAddKey] = useState(0);
  const [busy, setBusy] = useState(false);

  const add = async (values) => {
    if (!values.name.trim()) { toast.warn('Bitte einen Namen für den Drehort angeben'); return; }
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/locations`, 'POST', nullify(values));
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Drehort konnte nicht angelegt werden')); return; }
    setLocations([...locations, data]);
    setAddKey(k => k + 1);
    setShowAdd(false);
    toast.success('Drehort hinzugefügt');
  };

  const save = async (id, values) => {
    if (!values.name.trim()) { toast.warn('Bitte einen Namen für den Drehort angeben'); return; }
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/location/${id}`, 'PATCH', nullify(values));
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Drehort konnte nicht gespeichert werden')); return; }
    setLocations(locations.map(l => (l.id === id ? data : l)));
    setEditingId(null);
    toast.success('Drehort gespeichert');
  };

  const remove = async (loc) => {
    if (!window.confirm(`Drehort „${loc.name}“ löschen?`)) return;
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/location/${loc.id}`, 'DELETE');
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Drehort konnte nicht gelöscht werden')); return; }
    setLocations(locations.filter(l => l.id !== loc.id));
    toast.success('Drehort gelöscht');
  };

  return (
    <div className="space-y-2">
      {locations.length === 0 && <p className="text-sm text-fp-silver/60">Noch keine Drehorte.</p>}
      {locations.map(loc => (
        <div key={loc.id} className="rounded-lg border border-fp-cyan/10 bg-fp-dark-100 px-3 py-2">
          {editingId === loc.id ? (
            <LocationForm initial={loc} idPrefix={`loc-${loc.id}-`} busy={busy} submitLabel="save"
              onSubmit={(v) => save(loc.id, v)} onCancel={() => setEditingId(null)} />
          ) : (
            <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
              <MapPin className="mt-0.5 h-4 w-4 flex-shrink-0 text-fp-magenta-50" />
              <div className="min-w-0 flex-1">
                <p className="text-sm text-fp-silver">{loc.name}</p>
                <p className="text-xs text-fp-silver/60">{[loc.address, [loc.postal_code, loc.city].filter(Boolean).join(' ')].filter(Boolean).join(', ') || 'ohne Adresse'}</p>
                {loc.notes && <p className="mt-1 text-xs text-fp-silver/60">{loc.notes}</p>}
              </div>
              <span className="flex gap-1">
                <button type="button" title="Bearbeiten" onClick={() => setEditingId(loc.id)} className="rounded p-1.5 text-fp-silver/60 hover:text-fp-cyan"><Pencil className="h-4 w-4" /></button>
                <button type="button" title="Löschen" disabled={busy} onClick={() => remove(loc)} className="rounded p-1.5 text-fp-silver/60 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /></button>
              </span>
            </div>
          )}
        </div>
      ))}
      {showAdd ? (
        <div className="rounded-lg border border-dashed border-fp-cyan/20 p-3">
          <LocationForm key={addKey} idPrefix="loc-neu-" busy={busy} submitLabel="add" onSubmit={add} onCancel={() => setShowAdd(false)} />
        </div>
      ) : (
        <button type="button" onClick={() => setShowAdd(true)} className="inline-flex items-center gap-1 rounded-lg border border-fp-cyan/40 px-3 py-1.5 text-sm text-fp-cyan hover:bg-fp-cyan/10"><Plus className="h-4 w-4" /> Drehort hinzufügen</button>
      )}
    </div>
  );
}
