import { useCallback, useContext, useEffect, useRef, useState } from 'react';
import useVisibleInterval from '../utils/useVisibleInterval';
import { Link } from 'react-router';
import { MessageSquare, Hash, Lock, Plus, Settings, Send, Trash2, X, Check, Flag } from 'lucide-react';
import ReportContentModal, { MODERATION_TEXT } from '../ReportComponents/ReportContentModal';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import Avatar from '../components/Avatar';
import { apiRequest, errorText } from '../utils/apiRequest';
import { DEPARTMENTS, departmentLabel } from '../data/departments';

// Team-Chat (Umbau Projekte Schritt 5, 2026-10-05). Regeln stehen im Server
// (routes/project_chat.py): nur das zugesagte Team, Kanal "Alle" + Unterkanaele, die
// Leitung (Ersteller:in, Admins, "Bearbeiten") legt Kanaele an, schliesst sie und
// verwaltet Mitglieder. Neue Nachrichten holt diese Ansicht alle paar Sekunden ab --
// nur solange der Tab sichtbar ist (spart Akku und Server).

const MESSAGE_POLL_MS = 4000;
const CHANNEL_POLL_MS = 20000;
const MAX_LEN = 2000;
const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan';

const dayLabel = (iso) => {
  const d = new Date(iso);
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const day = new Date(d); day.setHours(0, 0, 0, 0);
  const diff = Math.round((today - day) / 86400000);
  if (diff === 0) return 'Heute';
  if (diff === 1) return 'Gestern';
  return d.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' });
};
const timeLabel = (iso) => new Date(iso).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });

function NewChannelForm({ projectId, onCreated, onCancel }) {
  const apiUrl = useContext(ApiUrlContext);
  const [name, setName] = useState('');
  const [department, setDepartment] = useState('');
  const [busy, setBusy] = useState(false);
  const create = async () => {
    if (!name.trim()) { toast.warn('Bitte gib dem Kanal einen Namen'); return; }
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${projectId}/channels`, 'POST', { name: name.trim(), department: department || null });
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Kanal konnte nicht angelegt werden')); return; }
    toast.success(`Kanal „${data.name}“ angelegt`);
    onCreated(data);
  };
  return (
    <div className="space-y-2 rounded-lg border border-fp-cyan/20 bg-fp-dark-100 p-3">
      <input value={name} maxLength={40} autoFocus onChange={e => setName(e.target.value)} onKeyDown={e => e.key === 'Enter' && create()}
        placeholder="Name, z. B. Kamera" className={`${field} w-full`} aria-label="Kanalname" />
      <select value={department} onChange={e => { setDepartment(e.target.value); if (!name.trim() && e.target.value) setName(departmentLabel(e.target.value)); }}
        className={`${field} w-full`} aria-label="Bereich">
        <option value="">Ohne Bereich (Mitglieder selbst wählen)</option>
        {DEPARTMENTS.map(d => <option key={d.value} value={d.value}>{d.emoji} {d.label} – alle aus dem Bereich automatisch</option>)}
      </select>
      <div className="flex gap-2">
        <button type="button" disabled={busy} onClick={create} className="inline-flex items-center gap-1 rounded-lg bg-fp-cyan px-3 py-1.5 text-xs font-medium text-fp-dark disabled:opacity-50"><Check className="h-3.5 w-3.5" /> Anlegen</button>
        <button type="button" onClick={onCancel} className="rounded-lg border border-fp-silver/20 px-3 py-1.5 text-xs text-fp-silver/70">Abbrechen</button>
      </div>
    </div>
  );
}

function ChannelSettings({ projectId, channel, team, onChanged, onClose }) {
  const apiUrl = useContext(ApiUrlContext);
  const [name, setName] = useState(channel.name);
  const [adding, setAdding] = useState('');
  const [busy, setBusy] = useState(false);
  const base = `project/${projectId}/channel/${channel.id}`;

  const run = async (path, method, body, success) => {
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, path, method, body);
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Änderung hat nicht geklappt')); return null; }
    if (success) toast.success(success);
    return data;
  };

  const memberKey = (m) => (m.user_id ? `user-${m.user_id}` : `owner-${m.owner_id}`);
  const inChannel = new Set((channel.members || []).map(memberKey));
  const candidates = team.filter(p => !inChannel.has(memberKey(p)));

  return (
    <div className="space-y-3 rounded-lg border border-fp-cyan/20 bg-fp-dark-100 p-3 text-sm">
      <div className="flex items-center justify-between">
        <p className="font-medium text-fp-silver">Kanal verwalten</p>
        <button type="button" onClick={onClose} title="Schließen" className="rounded p-1 text-fp-silver/60 hover:text-fp-silver"><X className="h-4 w-4" /></button>
      </div>
      <div className="flex gap-2">
        <input value={name} maxLength={40} onChange={e => setName(e.target.value)} className={`${field} min-w-0 flex-1`} aria-label="Kanalname" />
        <button type="button" disabled={busy || !name.trim() || name.trim() === channel.name}
          onClick={async () => { const d = await run(base, 'PATCH', { name: name.trim() }, 'Umbenannt'); if (d) onChanged(d); }}
          className="rounded-lg border border-fp-cyan/40 px-3 py-1.5 text-xs text-fp-cyan disabled:opacity-40">Umbenennen</button>
      </div>
      <button type="button" disabled={busy}
        onClick={async () => { const d = await run(base, 'PATCH', { is_closed: !channel.is_closed }, channel.is_closed ? 'Kanal wieder geöffnet' : 'Kanal geschlossen – nur noch lesen'); if (d) onChanged(d); }}
        className="rounded-lg border border-fp-silver/20 px-3 py-1.5 text-xs text-fp-silver/80 hover:border-fp-amber hover:text-fp-amber">
        {channel.is_closed ? 'Wieder öffnen' : 'Kanal schließen (nur noch lesen)'}
      </button>
      <div>
        <p className="mb-1 text-xs text-fp-silver/60">Mitglieder ({(channel.members || []).length}) – die Projektleitung sieht alle Kanäle ohnehin</p>
        <ul className="space-y-1">
          {(channel.members || []).map(m => (
            <li key={m.id} className="flex items-center justify-between rounded bg-fp-dark px-2 py-1 text-xs text-fp-silver/80">
              {m.name}
              <button type="button" disabled={busy} title="Aus dem Kanal nehmen"
                onClick={async () => { if (await run(`${base}/members/${m.id}`, 'DELETE', undefined, `${m.name} entfernt`) !== null) onChanged({ ...channel, members: channel.members.filter(x => x.id !== m.id), member_count: channel.member_count - 1 }); }}
                className="rounded p-0.5 text-fp-silver/55 hover:text-fp-magenta-50"><X className="h-3.5 w-3.5" /></button>
            </li>
          ))}
        </ul>
        {candidates.length > 0 && (
          <div className="mt-2 flex gap-2">
            <select value={adding} onChange={e => setAdding(e.target.value)} className={`${field} min-w-0 flex-1 py-1.5 text-xs`} aria-label="Person hinzufügen">
              <option value="">Person aus dem Team hinzufügen …</option>
              {candidates.map(p => <option key={memberKey(p)} value={memberKey(p)}>{p.name}{p.department ? ` (${departmentLabel(p.department)})` : ''}</option>)}
            </select>
            <button aria-label="Hinzufügen" type="button" disabled={busy || !adding}
              onClick={async () => {
                const [kind, pid] = adding.split('-');
                const d = await run(`${base}/members`, 'POST', kind === 'user' ? { user_id: Number(pid) } : { owner_id: Number(pid) }, 'Hinzugefügt');
                if (d) { onChanged(d); setAdding(''); }
              }}
              className="rounded-lg bg-fp-cyan/20 px-3 py-1.5 text-xs text-fp-cyan disabled:opacity-40"><Plus className="h-3.5 w-3.5" /></button>
          </div>
        )}
      </div>
    </div>
  );
}

export default function ProjectChat({ project }) {
  const apiUrl = useContext(ApiUrlContext);
  const [state, setState] = useState({ loaded: false, error: null, canManage: false, channels: [], team: [] });
  const [activeId, setActiveId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [hasMore, setHasMore] = useState(false);
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [panel, setPanel] = useState(null);   // null | 'new' | 'settings'
  const [reporting, setReporting] = useState(null);
  const listRef = useRef(null);
  const lastIdRef = useRef(0);
  const stickToBottom = useRef(true);

  const active = state.channels.find(c => c.id === activeId) || null;

  const loadChannels = useCallback(async () => {
    const { ok, status, data } = await apiRequest(apiUrl, `project/${project.id}/channels`);
    if (!ok) { setState(s => ({ ...s, loaded: true, error: status === 403 ? 'forbidden' : errorText(data) })); return; }
    setState({ loaded: true, error: null, canManage: data.can_manage, channels: data.channels, team: data.team || [] });
    setActiveId(prev => (prev && data.channels.some(c => c.id === prev) ? prev : data.channels[0]?.id ?? null));
  }, [apiUrl, project.id]);

  useEffect(() => { loadChannels(); }, [loadChannels]);

  // Sprungmarke /project/5#chat (z. B. aus "Meine Projekte"): der Chat laedt nach der
  // restlichen Seite, deshalb springt er selbst hin, sobald er da ist.
  const jumped = useRef(false);
  useEffect(() => {
    if (!state.loaded || state.error || jumped.current || window.location.hash !== '#chat') return;
    jumped.current = true;
    setTimeout(() => document.getElementById('chat')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
  }, [state.loaded, state.error]);
  useVisibleInterval(loadChannels, CHANNEL_POLL_MS, state.loaded && !state.error);

  const scrollToBottom = () => requestAnimationFrame(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
  });

  const appendMessages = useCallback((incoming) => {
    if (!incoming.length) return;
    setMessages(prev => {
      const known = new Set(prev.map(m => m.id));
      return [...prev, ...incoming.filter(m => !known.has(m.id))];
    });
    lastIdRef.current = Math.max(lastIdRef.current, ...incoming.map(m => m.id));
    if (stickToBottom.current) scrollToBottom();
  }, []);

  // Kanal gewechselt: neueste Nachrichten laden (der Server merkt sich "gelesen")
  useEffect(() => {
    if (!activeId) return undefined;
    let cancelled = false;
    setMessages([]); setHasMore(false); lastIdRef.current = 0; stickToBottom.current = true;
    apiRequest(apiUrl, `project/${project.id}/channel/${activeId}/messages`).then(({ ok, data }) => {
      if (cancelled || !ok) return;
      setMessages(data.messages);
      setHasMore(data.has_more);
      lastIdRef.current = data.messages.length ? data.messages[data.messages.length - 1].id : 0;
      setState(s => ({ ...s, channels: s.channels.map(c => (c.id === activeId ? { ...c, unread: 0 } : c)) }));
      scrollToBottom();
    });
    return () => { cancelled = true; };
  }, [apiUrl, project.id, activeId]);

  const pollMessages = useCallback(async () => {
    if (!activeId) return;
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/channel/${activeId}/messages?after=${lastIdRef.current}`);
    if (ok && data.messages.length) appendMessages(data.messages);
  }, [apiUrl, project.id, activeId, appendMessages]);
  useVisibleInterval(pollMessages, MESSAGE_POLL_MS, Boolean(activeId));

  const loadOlder = async () => {
    if (!messages.length) return;
    const el = listRef.current;
    const before = el ? el.scrollHeight : 0;
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/channel/${activeId}/messages?before=${messages[0].id}`);
    if (!ok) return;
    setMessages(prev => [...data.messages, ...prev]);
    setHasMore(data.messages.length >= 50);
    requestAnimationFrame(() => { if (el) el.scrollTop = el.scrollHeight - before; });
  };

  const send = async () => {
    const content = draft.trim();
    if (!content || sending || !active) return;
    setSending(true);
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/channel/${active.id}/messages`, 'POST', { content });
    setSending(false);
    if (!ok) { toast.error(errorText(data, 'Nachricht konnte nicht gesendet werden')); return; }
    setDraft('');
    stickToBottom.current = true;
    appendMessages([data]);
  };

  const removeMessage = async (msg) => {
    if (!window.confirm('Nachricht löschen?')) return;
    const { ok, data } = await apiRequest(apiUrl, `project/${project.id}/chat-message/${msg.id}`, 'DELETE');
    if (!ok) { toast.error(errorText(data, 'Nachricht konnte nicht gelöscht werden')); return; }
    setMessages(prev => prev.map(m => (m.id === msg.id ? { ...m, deleted: true, content: null } : m)));
  };

  const replaceChannel = (data) => setState(s => ({ ...s, channels: s.channels.map(c => (c.id === data.id ? { ...c, ...data } : c)) }));

  if (!state.loaded) return null;
  if (state.error === 'forbidden') return null;   // z. B. Plattform-Admins: lesen bewusst nicht mit

  const totalUnread = state.channels.reduce((n, c) => n + (c.id === activeId ? 0 : c.unread || 0), 0);
  let lastDay = null;

  return (
    <div id="chat" className="mb-6 scroll-mt-24 rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-6">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex flex-wrap items-center gap-2 text-lg font-semibold text-fp-cyan">
          <MessageSquare className="h-5 w-5" /> Team-Chat
          {totalUnread > 0 && <span className="rounded-full bg-fp-magenta-200 px-2 py-0.5 text-xs font-semibold text-white">{totalUnread} neu</span>}
          <span className="inline-flex items-center gap-1 rounded-full border border-fp-silver/20 px-2 py-0.5 text-xs font-normal text-fp-silver/60"><Lock className="h-3 w-3" /> Nur Team</span>
        </h2>
        {state.canManage && (
          <button type="button" onClick={() => setPanel(panel === 'new' ? null : 'new')}
            className="flex items-center gap-1 rounded-lg bg-fp-cyan/20 px-3 py-1.5 text-sm text-fp-cyan hover:bg-fp-cyan/30">
            <Plus className="h-4 w-4" /> Kanal
          </button>
        )}
      </div>
      <p className="mb-4 text-xs text-fp-silver/60">
        Interne Absprachen fürs Team, verschlüsselt gespeichert. „Alle“ erreicht das ganze Team; Unterkanäle nur ihre Mitglieder{state.canManage ? ' – als Leitung siehst du alle Kanäle.' : '.'}
      </p>

      {panel === 'new' && (
        <div className="mb-4">
          <NewChannelForm projectId={project.id} onCancel={() => setPanel(null)}
            onCreated={(c) => { setState(s => ({ ...s, channels: [...s.channels, c] })); setActiveId(c.id); setPanel(null); }} />
        </div>
      )}

      {reporting && (
        <ReportContentModal kind="team_chat" itemId={reporting.id} authorName={reporting.author_name}
          onClose={() => setReporting(null)}
          onReported={(res) => { if (res.hidden) setMessages(prev => prev.map(x => (x.id === reporting.id ? { ...x, moderation: 'hidden', content: null } : x))); }} />
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-[13rem_1fr]">
        {/* Kanaele: auf dem Handy als waagerechte Leiste */}
        <nav aria-label="Kanäle" className="flex gap-2 overflow-x-auto pb-1 md:flex-col md:overflow-visible md:pb-0">
          {state.channels.map(c => (
            <button key={c.id} type="button" onClick={() => { setActiveId(c.id); setPanel(p => (p === 'settings' ? null : p)); }}
              className={`flex flex-shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 text-left text-sm ${c.id === activeId ? 'bg-fp-cyan/20 text-fp-cyan' : 'text-fp-silver/70 hover:bg-fp-dark-100'}`}>
              {c.is_closed ? <Lock className="h-3.5 w-3.5 flex-shrink-0" /> : <Hash className="h-3.5 w-3.5 flex-shrink-0" />}
              <span className="truncate">{c.name}</span>
              {c.unread > 0 && c.id !== activeId && <span className="ml-auto rounded-full bg-fp-magenta-200 px-1.5 text-xs font-semibold text-white">{c.unread}</span>}
            </button>
          ))}
        </nav>

        <div className="min-w-0">
          {active && (
            <div className="mb-2 flex items-center justify-between gap-2 border-b border-fp-cyan/10 pb-2">
              <p className="min-w-0 truncate text-sm text-fp-silver">
                <span className="font-medium">#{active.name}</span>
                <span className="ml-2 text-xs text-fp-silver/60">
                  {active.is_general ? `ganzes Team (${active.member_count})` : `${active.member_count} ${active.member_count === 1 ? 'Mitglied' : 'Mitglieder'}`}
                  {active.department && ` · ${departmentLabel(active.department)}`}
                  {active.is_closed && ' · geschlossen'}
                </span>
              </p>
              {state.canManage && !active.is_general && (
                <button type="button" onClick={() => setPanel(panel === 'settings' ? null : 'settings')} title="Kanal verwalten"
                  className="rounded p-1 text-fp-silver/60 hover:text-fp-cyan"><Settings className="h-4 w-4" /></button>
              )}
            </div>
          )}
          {panel === 'settings' && active && !active.is_general && (
            <div className="mb-3">
              <ChannelSettings key={active.id} projectId={project.id} channel={active} team={state.team}
                onChanged={replaceChannel} onClose={() => setPanel(null)} />
            </div>
          )}

          <div ref={listRef} className="h-80 space-y-3 overflow-y-auto pr-1 md:h-96"
            onScroll={(e) => { const el = e.currentTarget; stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60; }}>
            {hasMore && (
              <button type="button" onClick={loadOlder} className="mx-auto block rounded-lg border border-fp-silver/20 px-3 py-1 text-xs text-fp-silver/60 hover:text-fp-cyan">Ältere Nachrichten laden</button>
            )}
            {messages.length === 0 && <p className="pt-10 text-center text-sm text-fp-silver/55">Noch keine Nachrichten.</p>}
            {messages.map(m => {
              const day = m.created_at ? dayLabel(m.created_at) : '';
              const separator = day !== lastDay ? (lastDay = day) : null;
              return (
                <div key={m.id}>
                  {separator && <p className="my-2 text-center text-xs text-fp-silver/55">{separator}</p>}
                  <div className={`group flex items-start gap-2 ${m.mine ? 'flex-row-reverse' : ''}`}>
                    {!m.mine && (m.author_path
                      ? <Link aria-label={`Profil von ${m.author_name}`} to={m.author_path} className="flex-shrink-0"><Avatar src={m.author_image} size="w-8 h-8" iconSize="w-4 h-4" /></Link>
                      : <Avatar src={m.author_image} size="w-8 h-8" iconSize="w-4 h-4" />)}
                    <div className={`max-w-[80%] rounded-xl px-3 py-2 ${m.mine ? 'bg-fp-cyan/15 text-right' : 'bg-fp-dark-100'}`}>
                      <p className="text-xs text-fp-silver/60">
                        {!m.mine && <span className="mr-1 font-medium text-fp-silver/80">{m.author_name}</span>}
                        {m.created_at && timeLabel(m.created_at)}
                      </p>
                      {m.deleted
                        ? <p className="text-sm italic text-fp-silver/55">Nachricht gelöscht</p>
                        : m.moderation
                          ? <p className="text-sm italic text-fp-silver/60">{MODERATION_TEXT[m.moderation]}</p>
                          : <p className="whitespace-pre-wrap break-words text-left text-sm text-fp-silver">{m.content}</p>}
                    </div>
                    {!m.mine && !m.deleted && !m.moderation && (
                      <button type="button" onClick={() => setReporting(m)} title="Nachricht melden"
                        className="self-center rounded p-1 text-fp-silver/55 opacity-100 hover:text-fp-magenta-50 md:opacity-0 md:group-hover:opacity-100">
                        <Flag className="h-3.5 w-3.5" />
                      </button>
                    )}
                    {!m.deleted && !m.moderation && (m.mine || state.canManage) && (
                      <button type="button" onClick={() => removeMessage(m)} title="Nachricht löschen"
                        className="self-center rounded p-1 text-fp-silver/55 opacity-100 hover:text-fp-magenta-50 md:opacity-0 md:group-hover:opacity-100">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {active && (active.is_closed ? (
            <p className="mt-3 flex items-center gap-1 rounded-lg bg-fp-dark-100 px-3 py-2 text-xs text-fp-silver/60"><Lock className="h-3.5 w-3.5" /> Dieser Kanal ist geschlossen – nur noch lesen.</p>
          ) : (
            <div className="mt-3 flex gap-2">
              <textarea value={draft} maxLength={MAX_LEN} rows={2} onChange={e => setDraft(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } }}
                placeholder={`Nachricht an #${active.name} … (Enter sendet, Umschalt+Enter = neue Zeile)`}
                className={`${field} min-w-0 flex-1 resize-none`} aria-label="Nachricht" />
              <button type="button" onClick={send} disabled={sending || !draft.trim()} title="Senden"
                className="self-stretch rounded-lg bg-fp-cyan px-4 text-fp-dark disabled:opacity-40"><Send className="h-4 w-4" /></button>
            </div>
          ))}
          {draft.length > MAX_LEN - 200 && <p className="mt-1 text-right text-xs text-fp-amber">{draft.length}/{MAX_LEN}</p>}
        </div>
      </div>
    </div>
  );
}
