import { useContext, useState } from 'react';
import { Circle, CheckCircle2, Pencil, Trash2, Check, X } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import Avatar from '../components/Avatar';
import { apiRequest, errorText } from '../utils/apiRequest';

// Eine Aufgabe in der "Werkstatt" (ProjectDisplay.jsx). Seit 2026-10-04 nachtraeglich
// bearbeitbar (Titel, Faelligkeit, zustaendige Person) und mit IMMER sichtbaren Knoepfen --
// vorher erschien "Loeschen" nur beim Drueberfahren mit der Maus, auf dem Handy also nie.
const input = 'rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-1.5 text-sm text-fp-silver outline-none focus:border-fp-cyan';

const personKey = (t) => (t.assigned_user_id ? `user-${t.assigned_user_id}` : t.assigned_owner_id ? `owner-${t.assigned_owner_id}` : '');

export default function TaskRow({ projectId, task, canEdit, members, dueLabel, onToggle, onDelete, onSaved }) {
  const apiUrl = useContext(ApiUrlContext);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const due = !task.is_done && dueLabel(task.due_date);

  const startEdit = () => {
    setDraft({ title: task.title, due_date: task.due_date || '', person: personKey(task) });
    setEditing(true);
  };

  const save = async () => {
    if (!draft.title.trim()) { toast.warn('Bitte einen Titel angeben'); return; }
    const [kind, pid] = draft.person ? draft.person.split('-') : [null, null];
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/task/${task.id}`, 'PATCH', {
      title: draft.title.trim(),
      due_date: draft.due_date || null,
      assigned_user_id: kind === 'user' ? Number(pid) : null,
      assigned_owner_id: kind === 'owner' ? Number(pid) : null,
    });
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Aufgabe konnte nicht gespeichert werden')); return; }
    onSaved(data);
    setEditing(false);
    toast.success('Aufgabe gespeichert');
  };

  if (editing) {
    return (
      <div className="space-y-2 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2.5">
        <input value={draft.title} onChange={e => setDraft({ ...draft, title: e.target.value })} className={`${input} w-full`} aria-label="Titel" />
        <div className="flex flex-wrap gap-2">
          <input type="date" value={draft.due_date} onChange={e => setDraft({ ...draft, due_date: e.target.value })} className={input} aria-label="Fällig bis" />
          <select value={draft.person} onChange={e => setDraft({ ...draft, person: e.target.value })} className={input} aria-label="Zuständig">
            <option value="">– niemand zuständig –</option>
            {members.map(m => {
              const p = m.user || m.owner;
              const key = m.user_id ? `user-${m.user_id}` : `owner-${m.owner_id}`;
              return <option key={key} value={key}>{p ? `${p.firstName || ''} ${p.lastName || ''}`.trim() : 'Mitglied'}</option>;
            })}
          </select>
          <button type="button" disabled={busy} onClick={save} className="inline-flex items-center gap-1 rounded-lg bg-fp-cyan px-3 py-1.5 text-sm font-medium text-fp-dark disabled:opacity-50"><Check className="h-4 w-4" /> Speichern</button>
          <button type="button" onClick={() => setEditing(false)} className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/20 px-3 py-1.5 text-sm text-fp-silver/70"><X className="h-4 w-4" /> Abbrechen</button>
        </div>
      </div>
    );
  }

  return (
    <div className={`flex items-center gap-3 rounded-lg border px-4 py-2.5 ${task.is_done ? 'border-fp-cyan/5 bg-fp-dark-100/50' : 'border-fp-cyan/10 bg-fp-dark-100'}`}>
      <button onClick={() => onToggle(task)} disabled={!canEdit}
        title={canEdit ? (task.is_done ? 'Wieder öffnen' : 'Als erledigt markieren') : 'Nur Bearbeiter:innen können abhaken'}
        className={`flex-shrink-0 transition-colors disabled:cursor-not-allowed ${task.is_done ? 'text-green-400 hover:text-fp-silver/55' : 'text-fp-silver/55 hover:text-green-400 disabled:hover:text-fp-silver/55'}`}>
        {task.is_done ? <CheckCircle2 className="h-5 w-5" /> : <Circle className="h-5 w-5" />}
      </button>
      <span className={`min-w-0 flex-1 text-sm ${task.is_done ? 'text-fp-silver/55 line-through' : 'text-fp-silver'}`}>{task.title}</span>
      {task.assigned_name && !task.is_done && (
        <span className="hidden items-center gap-1.5 text-xs text-fp-silver/60 sm:flex">
          <Avatar src={task.assigned_image} size="w-5 h-5" iconSize="w-2.5 h-2.5" />
          {task.assigned_name}
        </span>
      )}
      {due && <span className={`flex-shrink-0 text-xs ${due.cls}`}>{due.text}</span>}
      {canEdit && (
        <span className="flex flex-shrink-0 gap-0.5">
          <button onClick={startEdit} title="Aufgabe bearbeiten" className="rounded p-1 text-fp-silver/55 hover:text-fp-cyan"><Pencil className="h-4 w-4" /></button>
          <button onClick={() => window.confirm(`Aufgabe „${task.title}“ löschen?`) && onDelete(task.id)} title="Aufgabe löschen" className="rounded p-1 text-fp-silver/55 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /></button>
        </span>
      )}
    </div>
  );
}
