import { useState } from 'react';
import { Pencil, Check, X } from 'lucide-react';

// Text mit Stift-Knopf, der sich direkt in der Zeile bearbeiten laesst (Bedarf, Rollen).
// onSave(neuerText) muss true zurueckgeben, wenn der Server gespeichert hat.
export default function InlineEditText({ value, canEdit, onSave, className = '', maxLength = 120 }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value || '');
  const [busy, setBusy] = useState(false);

  const save = async () => {
    const v = draft.trim();
    if (!v) return;
    if (v === (value || '')) { setEditing(false); return; }
    setBusy(true);
    const ok = await onSave(v);
    setBusy(false);
    if (ok) setEditing(false);
  };

  if (!editing) {
    return (
      <span className={`flex min-w-0 items-center gap-1 ${className}`}>
        <span className="truncate">{value}</span>
        {canEdit && (
          <button type="button" title="Umbenennen" onClick={() => { setDraft(value || ''); setEditing(true); }}
            className="flex-shrink-0 rounded p-0.5 text-fp-silver/55 hover:text-fp-cyan"><Pencil className="h-3.5 w-3.5" /></button>
        )}
      </span>
    );
  }
  return (
    <span className="flex min-w-0 flex-1 items-center gap-1">
      <input aria-label="Neuer Name" autoFocus value={draft} maxLength={maxLength} onChange={e => setDraft(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter') save(); if (e.key === 'Escape') setEditing(false); }}
        className="min-w-0 flex-1 rounded border border-fp-cyan/40 bg-fp-dark px-2 py-1 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
      <button type="button" disabled={busy} onClick={save} title="Speichern" className="rounded p-1 text-fp-cyan disabled:opacity-50"><Check className="h-4 w-4" /></button>
      <button type="button" onClick={() => setEditing(false)} title="Abbrechen" className="rounded p-1 text-fp-silver/60"><X className="h-4 w-4" /></button>
    </span>
  );
}
