import { useContext, useState } from 'react';
import { Link2, Pencil, Trash2, Plus, Check, X, Globe, Lock } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../../Api';
import { apiRequest, errorText } from '../../utils/apiRequest';

// Links (Teaser, Moodboard, Drehbuch-Ordner …) anlegen/aendern/loeschen. Nur http(s) --
// das Backend lehnt alles andere ab (core/project_fields.py). Jeder Link ist entweder
// oeffentlich (Teaser/Trailer) oder nur fuers Team (Drehbuch, Dispo) -- ohne Angabe
// entscheidet der Server nach Art: YouTube/Vimeo oeffentlich, alles andere intern.
const input = 'rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan';
export const LINK_TYPES = [
  { value: 'other', label: 'Link' },
  { value: 'youtube', label: 'YouTube' },
  { value: 'vimeo', label: 'Vimeo' },
  { value: 'drive', label: 'Cloud-Ordner' },
  { value: 'script', label: 'Drehbuch' },
];
const empty = { label: '', url: '', link_type: 'other', is_public: false };
const PUBLIC_BY_DEFAULT = ['youtube', 'vimeo'];

function LinkFields({ values, setValues }) {
  const set = (k) => (e) => setValues({ ...values, [k]: e.target.value });
  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_2fr_auto]">
      <input value={values.label} onChange={set('label')} placeholder="Bezeichnung" className={input} aria-label="Bezeichnung" />
      <input value={values.url} onChange={set('url')} placeholder="https://…" className={input} aria-label="Adresse" />
      <select value={values.link_type} onChange={e => setValues({ ...values, link_type: e.target.value, is_public: PUBLIC_BY_DEFAULT.includes(e.target.value) })} className={input} aria-label="Art">
        {LINK_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
      </select>
      <label className="flex items-center gap-2 text-xs text-fp-silver/70 sm:col-span-3">
        <input type="checkbox" checked={Boolean(values.is_public)} onChange={e => setValues({ ...values, is_public: e.target.checked })} className="accent-fp-cyan" />
        Öffentlich zeigen (sonst nur fürs Team – richtig für Drehbuch, Dispo, interne Ordner)
      </label>
    </div>
  );
}

export default function LinksEditor({ projectId, links, setLinks }) {
  const apiUrl = useContext(ApiUrlContext);
  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState(empty);
  const [adding, setAdding] = useState(empty);
  const [busy, setBusy] = useState(false);

  const send = async (path, method, body, okMsg, failMsg) => {
    setBusy(true);
    const res = await apiRequest(apiUrl, path, method, body);
    setBusy(false);
    if (!res.ok) toast.error(errorText(res.data, failMsg)); else if (okMsg) toast.success(okMsg);
    return res;
  };

  const add = async () => {
    if (!adding.url.trim()) { toast.warn('Bitte eine Adresse eingeben'); return; }
    const { ok, data } = await send(`project/${projectId}/links`, 'POST', adding, 'Link hinzugefügt', 'Link konnte nicht angelegt werden');
    if (ok) { setLinks([...links, data]); setAdding(empty); }
  };
  const save = async (id) => {
    const { ok, data } = await send(`project/${projectId}/link/${id}`, 'PATCH', draft, 'Link gespeichert', 'Link konnte nicht gespeichert werden');
    if (ok) { setLinks(links.map(l => (l.id === id ? data : l))); setEditingId(null); }
  };
  const remove = async (l) => {
    if (!window.confirm(`Link „${l.label || l.url}“ löschen?`)) return;
    const { ok } = await send(`project/${projectId}/link/${l.id}`, 'DELETE', undefined, 'Link gelöscht', 'Link konnte nicht gelöscht werden');
    if (ok) setLinks(links.filter(x => x.id !== l.id));
  };

  return (
    <div className="space-y-2">
      {links.length === 0 && <p className="text-sm text-fp-silver/60">Noch keine Links.</p>}
      {links.map(l => (
        <div key={l.id} className="rounded-lg border border-fp-cyan/10 bg-fp-dark-100 px-3 py-2">
          {editingId === l.id ? (
            <div className="space-y-2">
              <LinkFields values={draft} setValues={setDraft} />
              <div className="flex gap-2">
                <button type="button" disabled={busy} onClick={() => save(l.id)} className="inline-flex items-center gap-1 rounded-lg bg-fp-cyan px-3 py-1.5 text-sm font-medium text-fp-dark disabled:opacity-50"><Check className="h-4 w-4" /> Speichern</button>
                <button type="button" onClick={() => setEditingId(null)} className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/20 px-3 py-1.5 text-sm text-fp-silver/70"><X className="h-4 w-4" /> Abbrechen</button>
              </div>
            </div>
          ) : (
            <div className="flex items-center gap-3">
              <Link2 className="h-4 w-4 flex-shrink-0 text-fp-cyan" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm text-fp-silver">{l.label || l.url}</p>
                <p className="truncate text-xs text-fp-silver/55">{l.url}</p>
              </div>
              <span className="flex flex-shrink-0 items-center gap-1 text-xs text-fp-silver/60">
                {l.is_public ? <><Globe className="h-3 w-3" /> Öffentlich</> : <><Lock className="h-3 w-3" /> Nur Team</>}
              </span>
              <button type="button" title="Bearbeiten" onClick={() => { setEditingId(l.id); setDraft({ label: l.label || '', url: l.url, link_type: l.link_type || 'other', is_public: Boolean(l.is_public) }); }} className="rounded p-1.5 text-fp-silver/60 hover:text-fp-cyan"><Pencil className="h-4 w-4" /></button>
              <button type="button" title="Löschen" disabled={busy} onClick={() => remove(l)} className="rounded p-1.5 text-fp-silver/60 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /></button>
            </div>
          )}
        </div>
      ))}
      <div className="rounded-lg border border-dashed border-fp-cyan/20 p-3 space-y-2">
        <LinkFields values={adding} setValues={setAdding} />
        <button type="button" disabled={busy} onClick={add} className="inline-flex items-center gap-1 rounded-lg border border-fp-cyan/40 px-3 py-1.5 text-sm text-fp-cyan hover:bg-fp-cyan/10 disabled:opacity-50"><Plus className="h-4 w-4" /> Link hinzufügen</button>
      </div>
    </div>
  );
}
