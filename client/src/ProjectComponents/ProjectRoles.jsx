import { useContext, useState } from 'react';
import { Link } from 'react-router';
import { Plus, Pencil, Trash2, Check, X, UserPlus } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import PersonSearch from './PersonSearch';
import { apiRequest, errorText } from '../utils/apiRequest';
import { DEPARTMENTS, departmentLabel } from '../data/departments';

// Rollen eines Projekts: was wird gesucht, wer ist angefragt, wer hat zugesagt
// (Umbau Projekte Schritt 3, 2026-10-04). Vorher hiess das "Crew", kannte keinen Cast und
// "Person zuweisen" trug Leute ohne deren Zustimmung als bestaetigt ein.
//   Gesucht        -> offen; Aussenstehende koennen sich melden ("Ich mache mit")
//   Eingeladen     -> Person zugewiesen, hat aber noch nicht zugesagt
//   Zugesagt       -> Einladung angenommen oder Bewerbung angenommen; Person steht im Team
//   Extern besetzt -> jemand ohne CrewKit-Konto (nur von Hand)
// Unterschied zum Team (ProjectTeam.jsx): Rollen = STELLEN, Team = PERSONEN mit Rechten.

const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan';

const STATUS = {
  needed: { label: 'Gesucht', cls: 'bg-fp-dark text-fp-silver/60 border-fp-silver/20' },
  requested: { label: 'Eingeladen', cls: 'bg-fp-amber/15 text-fp-amber border-fp-amber/30' },
  confirmed: { label: 'Zugesagt', cls: 'bg-green-500/15 text-green-400 border-green-500/30' },
  secured: { label: 'Extern besetzt', cls: 'bg-green-500/10 text-green-400/80 border-green-500/20' },
};

const assignedName = (pc) => {
  const p = pc.user || pc.owner;
  return (p?.firstName && `${p.firstName} ${p.lastName || ''}`.trim()) || pc._assigned_name || 'Person';
};
const assignedPath = (pc) => (pc.user_id ? `/user/profile/${pc.user_id}` : `/equipment_owner/${pc.owner_id}`);
const hasPerson = (pc) => Boolean(pc.user_id || pc.owner_id);

function RoleForm({ initial, onSubmit, onCancel, submitLabel }) {
  const [draft, setDraft] = useState(initial);
  const [busy, setBusy] = useState(false);
  const set = (patch) => setDraft(d => ({ ...d, ...patch }));
  const submit = async () => {
    if (!draft.role_name.trim()) { toast.warn('Bitte gib die Rolle an'); return; }
    setBusy(true);
    await onSubmit({
      role_name: draft.role_name.trim(),
      kind: draft.kind,
      department: draft.kind === 'cast' ? 'cast' : (draft.department || null),
      description: draft.description.trim() || null,
    });
    setBusy(false);
  };
  return (
    <div className="space-y-2 rounded-lg border border-fp-amber/30 bg-fp-dark-100 p-4">
      <div className="flex flex-wrap gap-2">
        <div className="inline-flex overflow-hidden rounded-lg border border-fp-cyan/30" role="group" aria-label="Art der Rolle">
          {[['crew', '🎬 Crew'], ['cast', '🎭 Cast']].map(([value, label]) => (
            <button key={value} type="button" onClick={() => set({ kind: value })}
              className={`px-3 py-2 text-sm ${draft.kind === value ? 'bg-fp-cyan text-fp-dark font-medium' : 'text-fp-silver/70 hover:bg-fp-dark-50'}`}>{label}</button>
          ))}
        </div>
        <input value={draft.role_name} maxLength={80} onChange={e => set({ role_name: e.target.value })}
          onKeyDown={e => e.key === 'Enter' && submit()}
          placeholder={draft.kind === 'cast' ? 'Rolle (z.B. Hauptrolle „Mara“)' : 'Rolle (z.B. Tonangel, 1st AC)'}
          className={`${field} min-w-[10rem] flex-1`} aria-label="Rolle" autoFocus />
        {draft.kind === 'crew' && (
          <select value={draft.department} onChange={e => set({ department: e.target.value })} className={field} aria-label="Bereich">
            <option value="">Bereich (optional)</option>
            {DEPARTMENTS.filter(d => d.value !== 'cast').map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
          </select>
        )}
      </div>
      <input value={draft.description} maxLength={300} onChange={e => set({ description: e.target.value })}
        placeholder={draft.kind === 'cast' ? 'Beschreibung (optional, z.B. Mitte 20, spielt Gitarre)' : 'Beschreibung (optional, z.B. eigenes Equipment von Vorteil)'}
        className={`${field} w-full`} aria-label="Beschreibung" />
      <div className="flex gap-2">
        <button type="button" disabled={busy} onClick={submit} className="inline-flex items-center gap-1 rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark hover:bg-fp-magenta-200 hover:text-white disabled:opacity-50"><Check className="h-4 w-4" /> {submitLabel}</button>
        <button type="button" onClick={onCancel} className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/20 px-3 py-2 text-sm text-fp-silver/70"><X className="h-4 w-4" /> Abbrechen</button>
      </div>
    </div>
  );
}

function RoleRow({ pc, project, canEdit, isProjectMember, isLoggedIn, applied, onApply, onUpdated, onChanged }) {
  const apiUrl = useContext(ApiUrlContext);
  const [mode, setMode] = useState(null);   // null | 'edit' | 'assign'
  const [busy, setBusy] = useState(false);
  const status = STATUS[pc.status] || STATUS.needed;
  const isOpen = pc.status === 'needed' && !hasPerson(pc);

  const patch = async (body) => {
    setBusy(true);
    const res = await apiRequest(apiUrl, `project/${project.id}/crew/${pc.id}`, 'PATCH', body);
    setBusy(false);
    if (!res.ok) toast.error(errorText(res.data, 'Änderung konnte nicht gespeichert werden'));
    return res;
  };

  const save = async (body) => {
    const { ok, data } = await patch(body);
    if (ok) { onUpdated(data); setMode(null); toast.success('Rolle gespeichert'); }
  };

  const invite = async (person) => {
    const { ok, data } = await patch(person.type === 'user' ? { user_id: person.id, owner_id: null } : { owner_id: person.id, user_id: null });
    if (!ok) return;
    setMode(null);
    onChanged();   // Team + Einladungen haben sich mit geaendert
    toast.success(data.status === 'confirmed'
      ? `${person.name} ist schon im Team – Rolle „${pc.role_name}“ zugesagt`
      : `${person.name} für „${pc.role_name}“ eingeladen – wartet auf Zusage`);
  };

  const release = async () => {
    const question = pc.status === 'requested'
      ? `Anfrage an ${assignedName(pc)} zurückziehen? Die Rolle ist dann wieder offen.`
      : `Rolle „${pc.role_name}“ wieder freigeben? ${pc.status === 'secured' ? '' : `${assignedName(pc)} bleibt im Team.`}`;
    if (!window.confirm(question)) return;
    const body = pc.status === 'secured' ? { status: 'needed' } : { user_id: null, owner_id: null };
    const { ok } = await patch(body);
    if (ok) { onChanged(); toast.success('Rolle ist wieder offen'); }
  };

  const markExternal = async () => {
    if (!window.confirm(`„${pc.role_name}“ als extern besetzt markieren (jemand ohne CrewKit-Konto)?`)) return;
    const { ok, data } = await patch({ status: 'secured' });
    if (ok) { onUpdated(data); toast.success('Als extern besetzt markiert'); }
  };

  const remove = async () => {
    if (!window.confirm(`Rolle „${pc.role_name}“ löschen?`)) return;
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/crew/${pc.id}`, 'DELETE');
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Rolle konnte nicht gelöscht werden')); return; }
    onChanged();
  };

  if (mode === 'edit') {
    return (
      <RoleForm submitLabel="Speichern" onCancel={() => setMode(null)} onSubmit={save}
        initial={{ role_name: pc.role_name || '', kind: pc.kind || 'crew', department: pc.department || '', description: pc.description || '' }} />
    );
  }

  return (
    <div className="rounded-lg border border-fp-cyan/10 bg-fp-dark-100 px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        {/* basis-48: der Text behält mind. 12rem, sonst rutschen die Knöpfe in die nächste Zeile (vorher am Handy 9 px schmal) */}
        <div className="min-w-0 flex-1 basis-48">
          <p className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-medium text-fp-silver">{pc.role_name}</span>
            {pc.department && pc.department !== 'cast' && <span className="text-xs text-fp-silver/55">{departmentLabel(pc.department)}</span>}
            <span className={`rounded-full border px-2 py-0.5 text-xs ${status.cls}`}>{status.label}</span>
            {hasPerson(pc) && <Link to={assignedPath(pc)} className="inline-flex min-h-[24px] items-center text-xs text-fp-cyan underline underline-offset-2">{assignedName(pc)}</Link>}
          </p>
          {pc.description && <p className="mt-0.5 text-xs text-fp-silver/60">{pc.description}</p>}
        </div>
        {/* max-w-full statt flex-shrink-0 (28.11.2026): bei 320 px ragten die Knöpfe 34 px über den Rand */}
        <span className="flex max-w-full flex-wrap items-center gap-2">
          {/* "Ich mache mit" -- fuer Aussenstehende der wichtigste Knopf der Seite */}
          {!isProjectMember && isOpen && (applied ? (
            <span className="rounded-lg bg-fp-dark px-3 py-1 text-xs text-fp-silver/60">Gemeldet ✓</span>
          ) : (
            <button type="button" onClick={() => (isLoggedIn ? onApply(pc) : toast.info('Bitte melde dich an, um dich zu melden'))}
              className="flex items-center gap-1 rounded-lg bg-fp-amber px-3 py-1 text-xs font-semibold text-fp-dark hover:bg-fp-magenta-200 hover:text-white">
              <UserPlus className="h-3 w-3" /> {pc.kind === 'cast' ? 'Ich spiele mit' : 'Ich mache mit'}
            </button>
          ))}
          {canEdit && isOpen && (
            <>
              <button type="button" onClick={() => setMode(mode === 'assign' ? null : 'assign')}
                className="flex items-center gap-1 rounded-lg bg-fp-cyan/20 px-3 py-1 text-xs font-medium text-fp-cyan hover:bg-fp-cyan/30">
                <UserPlus className="h-3 w-3" /> Person einladen
              </button>
              <button type="button" disabled={busy} onClick={markExternal} title="Jemand ohne CrewKit-Konto hat die Rolle"
                className="rounded-lg border border-fp-silver/20 px-2 py-1 text-xs text-fp-silver/60 hover:text-fp-silver">extern besetzt</button>
            </>
          )}
          {/* Altbestand: Person eingetragen, aber nie eingeladen -> jetzt richtig einladen */}
          {canEdit && pc.status === 'needed' && hasPerson(pc) && (
            <button type="button" disabled={busy} onClick={() => invite({ type: pc.user_id ? 'user' : 'owner', id: pc.user_id || pc.owner_id, name: assignedName(pc) })}
              className="rounded-lg bg-fp-amber/20 px-3 py-1 text-xs font-medium text-fp-amber hover:bg-fp-amber/30">Einladen</button>
          )}
          {canEdit && !isOpen && !(pc.status === 'needed' && hasPerson(pc)) && (
            <button type="button" disabled={busy} onClick={release}
              className="rounded-lg border border-fp-silver/20 px-2 py-1 text-xs text-fp-silver/60 hover:text-fp-magenta-50">
              {pc.status === 'requested' ? 'Anfrage zurückziehen' : 'Freigeben'}
            </button>
          )}
          {canEdit && (
            <>
              <button type="button" onClick={() => setMode('edit')} title="Rolle bearbeiten" className="rounded p-1 text-fp-silver/55 hover:text-fp-cyan"><Pencil className="h-4 w-4" /></button>
              <button type="button" disabled={busy} onClick={remove} title="Rolle löschen" className="rounded p-1 text-fp-silver/55 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /></button>
            </>
          )}
        </span>
      </div>
      {mode === 'assign' && (
        <div className="mt-3 rounded-lg border border-fp-cyan/20 bg-fp-dark p-3">
          <p className="mb-2 text-xs text-fp-silver/60">Die Person bekommt eine Einladung und erscheint erst nach ihrer Zusage im Team.</p>
          <PersonSearch onPick={invite} busy={busy} actionLabel="Einladen" />
        </div>
      )}
    </div>
  );
}

export default function ProjectRoles({ project, setProject, canEdit, isProjectMember, isLoggedIn, applications, onApply, onChanged }) {
  const apiUrl = useContext(ApiUrlContext);
  const [adding, setAdding] = useState(false);
  const roles = project.crew_needs || [];
  const openCount = roles.filter(c => c.status === 'needed' && !hasPerson(c)).length;

  const create = async (body) => {
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/crew`, 'POST', { ...body, for_dates: 'all' });
    if (!ok) { toast.error(errorText(data, 'Rolle konnte nicht angelegt werden')); return; }
    setProject(prev => ({ ...prev, crew_needs: [...(prev.crew_needs || []), data] }));
    setAdding(false);
    toast.success(`Rolle „${data.role_name}“ angelegt`);
  };

  const updated = (data) => setProject(prev => ({
    ...prev, crew_needs: prev.crew_needs.map(c => (c.id === data.id ? { ...c, ...data } : c)),
  }));

  const groups = [
    { key: 'cast', title: '🎭 Cast – vor der Kamera', rows: roles.filter(c => c.kind === 'cast') },
    { key: 'crew', title: '🎬 Crew – hinter der Kamera', rows: roles.filter(c => c.kind !== 'cast') },
  ].filter(g => g.rows.length > 0);

  return (
    <div id="rollen" className="mb-6 scroll-mt-24 rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-6">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-fp-cyan">
          🎬 Rollen {roles.length > 0 && <span className="text-sm font-normal text-fp-silver/60">({openCount} offen)</span>}
        </h2>
        {canEdit && !adding && (
          <button type="button" onClick={() => setAdding(true)}
            className="flex items-center gap-1 rounded-lg bg-fp-amber/20 px-3 py-1.5 text-sm text-fp-amber hover:bg-fp-amber/30">
            <Plus className="h-4 w-4" /> Rolle hinzufügen
          </button>
        )}
      </div>
      <p className="mb-4 text-xs text-fp-silver/60">
        Stellen, die das Projekt braucht. Wer eine Einladung annimmt oder dessen Meldung angenommen wird, steht automatisch im Team.
      </p>
      {adding && (
        <div className="mb-4">
          <RoleForm submitLabel="Anlegen" onCancel={() => setAdding(false)} onSubmit={create}
            initial={{ role_name: '', kind: 'crew', department: '', description: '' }} />
        </div>
      )}
      {roles.length === 0 && !adding && <p className="text-sm text-fp-silver/60">Noch keine Rollen angelegt.</p>}
      <div className="space-y-4">
        {groups.map(g => (
          <div key={g.key}>
            {groups.length > 1 && <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-fp-silver/60">{g.title}</h3>}
            <div className="space-y-2">
              {g.rows.map(pc => (
                <RoleRow key={pc.id} pc={pc} project={project} canEdit={canEdit} isProjectMember={isProjectMember}
                  isLoggedIn={isLoggedIn} applied={applications.some(a => a.project_crew_id === pc.id)}
                  onApply={onApply} onUpdated={updated} onChanged={onChanged} />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
