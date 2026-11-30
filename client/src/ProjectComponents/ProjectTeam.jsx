import { useContext, useEffect, useState } from 'react';
import { Link } from 'react-router';
import { Users, UserPlus, Pencil, Trash2, Check, X, LogOut, Mail } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import Avatar from '../components/Avatar';
import PersonSearch from './PersonSearch';
import { apiRequest, errorText } from '../utils/apiRequest';
import { DEPARTMENTS, departmentLabel, PERMISSION_LABELS } from '../data/departments';

// Team eines Projekts (Umbau Projekte Schritt 3, 2026-10-04). Vorher hiess das "Mitglieder"
// und Leute wurden ohne Zustimmung eingetragen. Jetzt:
//   - Einladen -> die Person sagt selbst zu oder ab (InvitationBanner)
//   - angenommene Bewerbungen auf eine Rolle machen die Person automatisch zum Teammitglied
//   - Team nach Bereich gruppiert (Cast, Regie, Kamera ...), Rechte getrennt davon
//   - "🤝 verbinden": aus der Zusammenarbeit eine dauerhafte Kollaborateur-Verbindung
//     vorschlagen -- die andere Person muss sie trotzdem annehmen (routes/collaborations.py)
// Was ICH im Projekt darf, rechnet der Server aus (project.viewer, beide Konten einer Person).

const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan';

// Alle Schluessel einer Mitglieds-Zeile inkl. verknuepftem Zweitkonto, z.B. ['user-2', 'owner-4']
const memberKeys = (m) => [
  m.user_id && `user-${m.user_id}`,
  m.owner_id && `owner-${m.owner_id}`,
  m.user?.linked_owner_id && `owner-${m.user.linked_owner_id}`,
  m.owner?.linked_user_id && `user-${m.owner.linked_user_id}`,
].filter(Boolean);

const nameOf = (m) => {
  const p = m.user || m.owner;
  return (p && `${p.firstName || ''} ${p.lastName || ''}`.trim()) || 'Unbekannt';
};

const profilePath = (m) => {
  if (m.user_id) return `/user/profile/${m.user_id}`;
  if (m.owner?.linked_user_id) return `/user/profile/${m.owner.linked_user_id}`;
  return `/equipment_owner/${m.owner_id}`;
};

const target = (m) => (m.user_id ? { user_id: m.user_id } : { owner_id: m.owner_id });

const LEVEL_ORDER = { admin: 0, editor: 1, collaborator: 2 };

// --- Einladung annehmen/ablehnen (steht oben auf der Projektseite) -------------------
export function InvitationBanner({ project, onChanged }) {
  const apiUrl = useContext(ApiUrlContext);
  const [busy, setBusy] = useState(false);
  const viewer = project.viewer || {};
  if (viewer.membership_status !== 'invited') return null;
  const me = (project.members || []).find(m => m.id === viewer.membership_id) || {};
  const perm = PERMISSION_LABELS[me.permission_level] || PERMISSION_LABELS.collaborator;

  const respond = async (action) => {
    if (action === 'decline' && !window.confirm('Einladung wirklich ablehnen?')) return;
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/invitation`, 'POST', { action });
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Antwort konnte nicht gespeichert werden')); return; }
    toast.success(action === 'accept' ? 'Willkommen im Team! 🎬' : 'Einladung abgelehnt');
    onChanged();
  };

  return (
    <div className="mb-6 rounded-xl border border-fp-amber/40 bg-fp-amber/10 p-5">
      <p className="flex items-center gap-2 font-semibold text-fp-amber"><Mail className="h-5 w-5" /> Du bist zu diesem Projekt eingeladen</p>
      <p className="mt-1 text-sm text-fp-silver/80">
        {me.role_display ? <>als <strong>{me.role_display}</strong></> : 'ins Team'}
        {me.department && <> · Bereich {departmentLabel(me.department)}</>}
        {' '}· Rechte: <strong>{perm.label}</strong> ({perm.hint})
      </p>
      {/* „Ich bringe es selbst mit“ (28.11.2026): Gerät und Verantwortung gehören in die Einladung, dort wird entschieden */}
      {viewer.brings?.length > 0 && (
        <p className="mt-1 text-sm text-fp-silver/80">
          Gebraucht wird dein Gerät: <strong>{viewer.brings.join(', ')}</strong>. Du bringst es mit und bleibst dafür verantwortlich.
        </p>
      )}
      <p className="mt-1 text-xs text-fp-silver/60">Erst wenn du annimmst, stehst du im Team und siehst die internen Bereiche.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={() => respond('accept')}
          className="inline-flex items-center gap-1 rounded-lg bg-fp-amber px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-magenta-200 hover:text-white disabled:opacity-50">
          <Check className="h-4 w-4" /> Annehmen
        </button>
        <button type="button" disabled={busy} onClick={() => respond('decline')}
          className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/30 px-4 py-2 text-sm text-fp-silver/80 hover:border-fp-magenta hover:text-fp-magenta-50 disabled:opacity-50">
          <X className="h-4 w-4" /> Ablehnen
        </button>
      </div>
    </div>
  );
}

// --- Verbindungs-Status zu anderen Personen (fuer "🤝 verbinden") ----------------------
function useCollaborations(enabled) {
  const apiUrl = useContext(ApiUrlContext);
  const [state, setState] = useState({ connected: new Set(), outgoing: new Set(), incoming: new Set() });

  useEffect(() => {
    if (!enabled) return undefined;
    let cancelled = false;
    (async () => {
      const [ids, rows] = await Promise.all([apiRequest(apiUrl, 'my/collaborators'), apiRequest(apiUrl, 'my/collaborations')]);
      if (cancelled || !ids.ok || !rows.ok) return;
      const keyOf = (r) => `${r.type}-${r.id}`;
      setState({
        connected: new Set([
          ...(ids.data.collaborator_user_ids || []).map(i => `user-${i}`),
          ...(ids.data.collaborator_owner_ids || []).map(i => `owner-${i}`),
        ]),
        outgoing: new Set((rows.data.outgoing || []).map(keyOf)),
        incoming: new Set((rows.data.incoming || []).map(keyOf)),
      });
    })();
    return () => { cancelled = true; };
  }, [apiUrl, enabled]);

  const statusOf = (m) => {
    const keys = memberKeys(m);
    if (keys.some(k => state.connected.has(k))) return 'connected';
    if (keys.some(k => state.outgoing.has(k))) return 'outgoing';
    if (keys.some(k => state.incoming.has(k))) return 'incoming';
    return 'none';
  };

  const connect = async (m) => {
    const t = m.user_id ? { target_type: 'user', target_id: m.user_id } : { target_type: 'owner', target_id: m.owner_id };
    const { ok, data } = await apiRequest(apiUrl, 'collaborations', 'POST', t);
    if (!ok) { toast.error(errorText(data, 'Anfrage konnte nicht gesendet werden')); return; }
    const key = memberKeys(m)[0];
    setState(prev => {
      const next = { connected: new Set(prev.connected), outgoing: new Set(prev.outgoing), incoming: new Set(prev.incoming) };
      if (data.status === 'accepted') next.connected.add(key); else next.outgoing.add(key);
      return next;
    });
    toast.success(data.status === 'accepted' ? `Ihr seid jetzt Kollaborateure 🤝` : `Anfrage an ${nameOf(m)} gesendet`);
  };

  return { statusOf, connect };
}

function ConnectButton({ status, onClick }) {
  if (status === 'connected') return <span className="text-xs text-green-400" title="Bestätigte Kollaborateure">🤝 verbunden</span>;
  if (status === 'outgoing') return <span className="text-xs text-fp-silver/55">Anfrage gesendet</span>;
  return (
    <button type="button" onClick={onClick}
      title="Als Kollaborateur:in verbinden – die andere Person muss zustimmen. Danach seht ihr gegenseitig die Kontaktdaten, die ihr auf „Kollaborateure“ gestellt habt."
      className="rounded-lg border border-fp-cyan/30 px-2 py-1 text-xs text-fp-cyan hover:bg-fp-cyan/10">
      🤝 {status === 'incoming' ? 'annehmen' : 'verbinden'}
    </button>
  );
}

// --- Eine Person im Team -----------------------------------------------------------
function MemberRow({ member, project, isAdmin, isMe, isCreatorRow, contactCount, collab, canConnect, onSaved, onRemoved }) {
  const apiUrl = useContext(ApiUrlContext);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const perm = PERMISSION_LABELS[member.permission_level] || PERMISSION_LABELS.collaborator;
  const status = member.status || 'active';

  const patch = async (body, success) => {
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/members/${member.id}`, 'PATCH', body);
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Änderung konnte nicht gespeichert werden')); return false; }
    onSaved({ ...member, ...data });
    if (success) toast.success(success);
    return true;
  };

  const save = async () => {
    const body = { role_display: draft.role_display.trim() || null, department: draft.department || null };
    if (!isCreatorRow) body.permission_level = draft.permission_level;
    if (await patch(body, 'Gespeichert')) setEditing(false);
  };

  const toggleContact = () => {
    if (!member.is_contact_person && contactCount >= 3) { toast.warn('Maximal 3 Ansprechpartner:innen möglich'); return; }
    patch({ is_contact_person: !member.is_contact_person },
      member.is_contact_person ? 'Nicht mehr Ansprechpartner:in' : 'Als Ansprechpartner:in markiert');
  };

  const remove = async () => {
    const question = isMe ? 'Projekt wirklich verlassen? Deine Rollen werden wieder als „Gesucht“ angezeigt.'
      : status === 'invited' ? `Einladung an ${nameOf(member)} zurückziehen?`
        : `${nameOf(member)} aus dem Team entfernen? Die Rollen der Person werden wieder als „Gesucht“ angezeigt.`;
    if (!window.confirm(question)) return;
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/members/${member.id}`, 'DELETE');
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Das hat nicht geklappt')); return; }
    onRemoved(member, isMe);
  };

  const reinvite = async () => {
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/members`, 'POST', {
      ...target(member), role_display: member.role_display, department: member.department,
      permission_level: member.permission_level,
    });
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Einladung konnte nicht gesendet werden')); return; }
    onSaved(data);
    toast.success(`${nameOf(member)} erneut eingeladen`);
  };

  if (editing) {
    return (
      <div className="space-y-2 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3">
        <p className="text-sm font-medium text-fp-silver">{nameOf(member)}</p>
        <div className="flex flex-wrap gap-2">
          <input value={draft.role_display} maxLength={80} onChange={e => setDraft({ ...draft, role_display: e.target.value })}
            placeholder="Funktion (z.B. 1st AC, Hauptrolle)" className={`${field} min-w-[10rem] flex-1`} aria-label="Funktion" />
          <select value={draft.department} onChange={e => setDraft({ ...draft, department: e.target.value })} className={field} aria-label="Bereich">
            <option value="">Ohne Bereich</option>
            {DEPARTMENTS.map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
          </select>
          {!isCreatorRow && (
            <select value={draft.permission_level} onChange={e => setDraft({ ...draft, permission_level: e.target.value })} className={field} aria-label="Rechte">
              {Object.entries(PERMISSION_LABELS).map(([value, p]) => <option key={value} value={value}>{p.label} – {p.hint}</option>)}
            </select>
          )}
        </div>
        <div className="flex gap-2">
          <button type="button" disabled={busy} onClick={save} className="inline-flex items-center gap-1 rounded-lg bg-fp-cyan px-3 py-1.5 text-sm font-medium text-fp-dark disabled:opacity-50"><Check className="h-4 w-4" /> Speichern</button>
          <button type="button" onClick={() => setEditing(false)} className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/20 px-3 py-1.5 text-sm text-fp-silver/70"><X className="h-4 w-4" /> Abbrechen</button>
        </div>
      </div>
    );
  }

  const person = member.user || member.owner;
  return (
    <div className={`flex flex-wrap items-center gap-3 rounded-lg border px-4 py-3 ${status === 'active' ? 'border-fp-cyan/10 bg-fp-dark-100' : 'border-dashed border-fp-silver/20 bg-fp-dark-100/50'}`}>
      <Link to={profilePath(member)} className="flex min-w-0 flex-1 items-center gap-3 hover:opacity-90">
        <Avatar src={person?.profileImage} size="w-9 h-9" iconSize="w-4 h-4" />
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium text-fp-silver">
            {nameOf(member)}{isMe && <span className="ml-1 text-xs text-fp-silver/55">(du)</span>}
          </span>
          <span className="block truncate text-xs text-fp-silver/60">
            {member.role_display || (isCreatorRow ? 'Projektleitung' : 'ohne Funktion')}
            {member.is_contact_person && <span className="ml-2 text-fp-cyan">📞 Ansprechpartner:in</span>}
          </span>
        </span>
      </Link>
      <span className="flex flex-shrink-0 flex-wrap items-center gap-2">
        {status === 'invited' && <span className="rounded-full border border-fp-amber/30 bg-fp-amber/10 px-2 py-0.5 text-xs text-fp-amber">Eingeladen – wartet</span>}
        {status === 'declined' && <span className="rounded-full border border-fp-silver/20 px-2 py-0.5 text-xs text-fp-silver/60">Abgelehnt</span>}
        {isCreatorRow
          ? <span className="rounded-full border border-fp-magenta/30 bg-fp-magenta/20 px-2 py-0.5 text-xs text-fp-magenta-50">Ersteller:in</span>
          : <span className={`rounded-full border px-2 py-0.5 text-xs ${perm.cls}`} title={perm.hint}>{perm.label}</span>}
        {canConnect && !isMe && status === 'active' && <ConnectButton status={collab.statusOf(member)} onClick={() => collab.connect(member)} />}
        {isAdmin && status === 'active' && (
          <button type="button" disabled={busy} onClick={toggleContact}
            title={member.is_contact_person ? 'Nicht mehr Ansprechpartner:in' : 'Als Ansprechpartner:in markieren (max. 3)'}
            className={`rounded-lg border px-2 py-1 text-xs ${member.is_contact_person ? 'border-fp-cyan/40 bg-fp-cyan/20 text-fp-cyan' : 'border-fp-silver/20 text-fp-silver/60 hover:text-fp-cyan'}`}>📞</button>
        )}
        {isAdmin && status !== 'declined' && (
          <button type="button" title="Funktion, Bereich, Rechte ändern"
            onClick={() => { setDraft({ role_display: member.role_display || '', department: member.department || '', permission_level: member.permission_level || 'collaborator' }); setEditing(true); }}
            className="rounded p-1 text-fp-silver/55 hover:text-fp-cyan"><Pencil className="h-4 w-4" /></button>
        )}
        {isAdmin && status === 'declined' && (
          <button type="button" disabled={busy} onClick={reinvite} className="rounded-lg border border-fp-amber/30 px-2 py-1 text-xs text-fp-amber hover:bg-fp-amber/10">Erneut einladen</button>
        )}
        {isMe && !isCreatorRow && status === 'active' && (
          <button type="button" disabled={busy} onClick={remove} className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/20 px-2 py-1 text-xs text-fp-silver/60 hover:border-fp-magenta hover:text-fp-magenta-50">
            <LogOut className="h-3.5 w-3.5" /> Verlassen
          </button>
        )}
        {isAdmin && !isMe && !isCreatorRow && (
          <button type="button" disabled={busy} onClick={remove}
            title={status === 'invited' ? 'Einladung zurückziehen' : 'Aus dem Team entfernen'}
            className="rounded p-1 text-fp-silver/55 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /></button>
        )}
      </span>
    </div>
  );
}

// --- Einladen ----------------------------------------------------------------------
function InviteForm({ project, onInvited, onClose }) {
  const apiUrl = useContext(ApiUrlContext);
  const [role, setRole] = useState('');
  const [department, setDepartment] = useState('');
  const [permission, setPermission] = useState('collaborator');
  const [busy, setBusy] = useState(false);

  const statusByKey = {};
  (project.members || []).forEach(m => memberKeys(m).forEach(k => { statusByKey[k] = m.status || 'active'; }));
  const isExcluded = (person) => {
    const s = statusByKey[`${person.type}-${person.id}`];
    if (s === 'active') return 'schon im Team';
    if (s === 'invited') return 'schon eingeladen';
    return false;
  };

  const invite = async (person) => {
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/members`, 'POST', {
      user_id: person.type === 'user' ? person.id : null,
      owner_id: person.type === 'owner' ? person.id : null,
      role_display: role.trim() || null,
      department: department || null,
      permission_level: permission,
    });
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Einladung konnte nicht gesendet werden')); return; }
    onInvited(data);
    toast.success(`${person.name} eingeladen – sobald die Person annimmt, steht sie im Team`);
  };

  return (
    <div className="mb-4 space-y-3 rounded-lg border border-fp-magenta/20 bg-fp-dark-100 p-4">
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm text-fp-silver/80">
          <strong className="text-fp-silver">1.</strong> Funktion, Bereich und Rechte festlegen · <strong className="text-fp-silver">2.</strong> Person suchen und einladen.
          <span className="block text-xs text-fp-silver/60">Die Person bekommt eine Benachrichtigung und ist erst nach ihrer Zusage im Team.</span>
        </p>
        <button type="button" onClick={onClose} title="Schließen" className="rounded p-1 text-fp-silver/55 hover:text-fp-silver"><X className="h-4 w-4" /></button>
      </div>
      <div className="flex flex-wrap gap-2">
        <input value={role} maxLength={80} onChange={e => setRole(e.target.value)} placeholder="Funktion (optional, z.B. 1st AC)"
          className={`${field} min-w-[10rem] flex-1`} aria-label="Funktion" />
        <select value={department} onChange={e => setDepartment(e.target.value)} className={field} aria-label="Bereich">
          <option value="">Bereich (optional)</option>
          {DEPARTMENTS.map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
        </select>
        <select value={permission} onChange={e => setPermission(e.target.value)} className={field} aria-label="Rechte">
          {Object.entries(PERMISSION_LABELS).map(([value, p]) => <option key={value} value={value}>{p.label} – {p.hint}</option>)}
        </select>
      </div>
      <PersonSearch onPick={invite} busy={busy} isExcluded={isExcluded} actionLabel="Einladen" />
    </div>
  );
}

// --- Der ganze Bereich -------------------------------------------------------------
export default function ProjectTeam({ project, setProject, myKey, onMembershipChanged }) {
  const viewer = project.viewer || {};
  const isAdmin = ['creator', 'admin'].includes(viewer.permission);
  const isLead = isAdmin || viewer.permission === 'editor';
  const isTeamMember = Boolean(viewer.permission);
  const canConnect = isTeamMember && Boolean(myKey) && !myKey.startsWith('admin');
  const collab = useCollaborations(canConnect);
  const [showInvite, setShowInvite] = useState(false);

  const members = project.members || [];
  const isCreatorRow = (m) => (m.user_id && m.user_id === project.user_id) || (m.owner_id && m.owner_id === project.owner_id);
  const isMe = (m) => m.id === viewer.membership_id || (myKey && memberKeys(m).includes(myKey));
  const active = members.filter(m => (m.status || 'active') === 'active');
  const waiting = members.filter(m => m.status === 'invited' || m.status === 'declined');
  const contactCount = active.filter(m => m.is_contact_person).length;

  const sortRows = (rows) => [...rows].sort((a, b) =>
    (isCreatorRow(b) - isCreatorRow(a)) ||
    ((LEVEL_ORDER[a.permission_level] ?? 3) - (LEVEL_ORDER[b.permission_level] ?? 3)) ||
    nameOf(a).localeCompare(nameOf(b)));
  const groups = [...DEPARTMENTS, { value: null, label: 'Ohne Bereich', emoji: '👥' }]
    .map(d => ({ ...d, rows: sortRows(active.filter(m => (m.department || null) === d.value)) }))
    .filter(g => g.rows.length > 0);

  const replaceMember = (updated) => setProject(prev => {
    const exists = (prev.members || []).some(m => m.id === updated.id);
    return { ...prev, members: exists ? prev.members.map(m => (m.id === updated.id ? { ...m, ...updated } : m)) : [...(prev.members || []), updated] };
  });
  // Neu laden statt lokal streichen: der Server gibt dabei auch die Rollen der Person wieder frei
  const removeMember = (member, wasMe) => {
    onMembershipChanged();
    toast.success(wasMe ? 'Du hast das Projekt verlassen'
      : member.status === 'invited' ? 'Einladung zurückgezogen' : `${nameOf(member)} entfernt`);
  };

  const rowProps = (m) => ({
    member: m, project, isAdmin, isMe: isMe(m), isCreatorRow: isCreatorRow(m), contactCount, collab, canConnect,
    onSaved: replaceMember, onRemoved: removeMember,
  });

  return (
    <div id="team" className="mb-6 scroll-mt-24 rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-6">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-fp-cyan">
          <Users className="h-5 w-5" /> Team ({active.length})
        </h2>
        {isAdmin && (
          <button type="button" onClick={() => setShowInvite(v => !v)}
            className="flex items-center gap-1 rounded-lg bg-fp-magenta/20 px-3 py-1.5 text-sm text-fp-magenta-50 hover:bg-fp-magenta/30">
            <UserPlus className="h-4 w-4" /> Ins Team einladen
          </button>
        )}
      </div>
      <p className="mb-4 text-xs text-fp-silver/60">
        Im Team steht, wer zugesagt hat – Crew hinter der Kamera und Cast davor. Gesuchte Stellen stehen unter „Rollen“.
        {isTeamMember && <> Solange das Projekt läuft, sehen Ersteller:in, Admins und „Bearbeiten“-Mitglieder die Kontaktdaten,
          die Teammitglieder auf „Kollaborateure“ gestellt haben. „Nur lesen“-Mitglieder sehen sie nicht. Nach Abschluss oder Austritt endet das automatisch.</>}
      </p>

      {showInvite && isAdmin && <InviteForm project={project} onInvited={replaceMember} onClose={() => setShowInvite(false)} />}

      {groups.length === 0 && <p className="text-sm text-fp-silver/60">Noch niemand im Team.</p>}
      <div className="space-y-4">
        {groups.map(g => (
          <div key={g.value || 'none'}>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-fp-silver/60">{g.emoji} {g.label}</h3>
            <div className="space-y-2">{g.rows.map(m => <MemberRow key={m.id} {...rowProps(m)} />)}</div>
          </div>
        ))}
      </div>

      {isLead && waiting.length > 0 && (
        <div className="mt-5 border-t border-fp-cyan/10 pt-4">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-fp-silver/60">Einladungen – nur für die Projektleitung sichtbar</h3>
          <div className="space-y-2">{waiting.map(m => <MemberRow key={m.id} {...rowProps(m)} />)}</div>
        </div>
      )}
    </div>
  );
}
