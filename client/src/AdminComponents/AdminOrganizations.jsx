import React, { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Building, Search, Ban, CheckCircle2, Crown, MessageSquare, ChevronDown } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { profilePath } from '../utils/links'
import { CaseTimeline } from '../components/CaseTimeline'
import AdminMessageModal from './AdminMessageModal'

// Bestehende Institutionen (2026-10-20, Vorbild Slack/GitHub-Workspace-Admin): Liste mit Mitgliedern, Domains, Stufe;
// Sperren (Bereich unsichtbar, Anzeigen aus, Begründung an die Verantwortlichen) und wieder freigeben; Gründer:in übertragen,
// wenn die Person die Einrichtung verlässt; Verantwortliche anschreiben; interne Notizen. Server: routes/orgs.py AdminOrgs.
const ROLE = { owner: 'Gründer:in', admin: 'Admin', manager: 'Verwaltung', member: 'Mitglied' }
const STATUS = { active: ['aktiv', 'text-green-400'], suspended: ['gesperrt', 'text-fp-magenta-50'] }
const FILTERS = [['active', 'Aktiv'], ['suspended', 'Gesperrt'], ['all', 'Alle']]

function OrgDetail({ org, onChanged, onMessage }) {
  const apiUrl = useContext(ApiUrlContext)
  const [d, setD] = useState(null)
  const [note, setNote] = useState('')
  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, `admin/orgs/${org.id}`)
    if (ok) setD(data)
  }, [apiUrl, org.id])
  useEffect(() => { load() }, [load])
  const act = async (action, extra = {}) => {
    if (action === 'suspend' && note.trim().length < 10) return toast.error('Bitte begründen (mind. 10 Zeichen)')
    if (action === 'suspend' && !window.confirm(`${org.name} sperren? Bereich und Anzeigen sind dann unsichtbar.`)) return
    const { ok, data } = await apiRequest(apiUrl, `admin/orgs/${org.id}`, 'PATCH', { action, note, ...extra })
    if (!ok) return toast.error(errorText(data))
    toast.success({ suspend: 'Gesperrt', reactivate: 'Wieder freigeschaltet', transfer_owner: 'Gründer:in übertragen' }[action])
    setNote(''); setD(data); onChanged()
  }
  if (!d) return <p className="p-3 text-xs text-fp-silver/60">Lädt…</p>
  return (
    <div className="space-y-4 border-t border-fp-cyan/10 p-4">
      <div className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-3">
        <p className="text-fp-silver/70">Regeln: <span className="text-fp-silver">{d.rules_summary?.length ? d.rules_summary.join(' · ') : 'keine'}</span></p>
        <p className="text-fp-silver/70">Domains: <span className="text-fp-silver">{d.domains.length ? d.domains.join(', ') : 'keine'}</span></p>
        <p className="text-fp-silver/70">Ausleihen über das Konto: <span className="text-fp-silver">{d.bookings}</span></p>
      </div>
      <div>
        <h4 className="mb-2 text-xs font-semibold text-fp-silver/70">Mitglieder ({d.member_list.length})</h4>
        <ul className="divide-y divide-fp-cyan/10 rounded-lg border border-fp-cyan/10 text-sm">
          {d.member_list.map(m => (
            <li key={m.id} className="flex flex-wrap items-center gap-2 px-3 py-1.5">
              <Link to={profilePath(m.type, m.person_id)} className="text-fp-cyan">{m.name}</Link>
              <span className="text-xs text-fp-silver/60">{ROLE[m.role] || m.role}{m.status !== 'active' ? ` · ${m.status}` : ''}{m.domain_confirmed ? ' · Domain bestätigt' : ''}</span>
              <span className="ml-auto flex gap-2">
                {m.status === 'active' && m.role !== 'owner' && (
                  <button type="button" onClick={() => window.confirm(`${m.name} zur Gründer:in machen?`) && act('transfer_owner', { member_id: m.id })}
                    className="inline-flex items-center gap-1 rounded border border-fp-amber/40 px-2 py-0.5 text-xs text-fp-amber"><Crown className="h-3 w-3" /> Gründer:in</button>
                )}
                <button type="button" onClick={() => onMessage({ id: m.person_id, type: m.type, name: m.name })} aria-label={`${m.name} anschreiben`}
                  className="rounded border border-fp-cyan/30 px-2 py-0.5 text-xs text-fp-cyan"><MessageSquare className="h-3 w-3" /></button>
              </span>
            </li>
          ))}
        </ul>
      </div>
      <CaseTimeline caseType="org" caseId={org.id} compact />
      <div className="space-y-2 rounded-lg border border-fp-cyan/10 p-3">
        <textarea aria-label="Begründung" value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={1000}
          placeholder={d.status === 'active' ? 'Begründung fürs Sperren (Pflicht, geht an die Verantwortlichen)' : 'Nachricht zur Freigabe (optional)'}
          className="w-full rounded-lg border border-fp-cyan/20 bg-fp-dark px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
        {d.status === 'active'
          ? <button type="button" onClick={() => act('suspend')} className="inline-flex items-center gap-1 rounded-lg border border-fp-magenta/50 px-3 py-1.5 text-sm text-fp-magenta-50"><Ban className="h-4 w-4" /> Institution sperren</button>
          : <button type="button" onClick={() => act('reactivate')} className="inline-flex items-center gap-1 rounded-lg bg-green-700 px-3 py-1.5 text-sm font-semibold text-white"><CheckCircle2 className="h-4 w-4" /> Wieder freischalten</button>}
      </div>
    </div>
  )
}

export default function AdminOrganizations({ focusId, onOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  const [filter, setFilter] = useState(focusId ? 'all' : 'active')
  const [q, setQ] = useState('')
  const [rows, setRows] = useState([])
  const [msg, setMsg] = useState(null)
  const focusRef = useRef(null)
  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, `admin/orgs?${new URLSearchParams({ status: filter, q })}`)
    setRows(ok && Array.isArray(data) ? data : [])
  }, [apiUrl, filter, q])
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t) }, [load])
  useEffect(() => { if (focusRef.current) focusRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [rows, focusId])

  return (
    <div>
      <h2 className="mb-1 flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><Building className="h-6 w-6 text-fp-cyan" /> Institutionen</h2>
      <p className="mb-3 text-sm text-fp-silver/60">Freigeschaltete Hochschulen, Schulen, Vereine. Bewerbungen und Lizenzen haben eigene Reiter.</p>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {FILTERS.map(([k, l]) => (
          <button key={k} type="button" onClick={() => setFilter(k)} className={`rounded-lg border px-3 py-1.5 text-sm ${filter === k ? 'border-fp-cyan/50 bg-fp-cyan/20 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>{l}</button>
        ))}
        <label className="relative min-w-[180px] flex-1">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-fp-silver/55" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name oder Ort" className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 py-2 pl-8 pr-3 text-base text-fp-silver" />
        </label>
      </div>
      <div className="space-y-3">
        {rows.length === 0 && <p className="text-sm text-fp-silver/60">Keine Institutionen.</p>}
        {(focusId ? [...rows].sort((a, b) => (b.id === focusId) - (a.id === focusId)) : rows).map(o => {
          const open = o.id === focusId
          const st = STATUS[o.status] || ['', '']
          return (
            <div key={o.id} ref={open ? focusRef : null} className={`scroll-mt-32 overflow-hidden rounded-lg border bg-fp-dark-50 md:scroll-mt-6 ${open ? 'border-fp-cyan' : 'border-fp-cyan/20'}`}>
              <button type="button" onClick={() => onOpen(open ? null : o.id)} className="flex w-full items-start gap-3 p-4 text-left hover:bg-fp-dark-100">
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2"><span className="font-semibold text-fp-silver">{o.name}</span>
                    <span className={`text-xs ${st[1]}`}>{st[0]}</span><span className="text-xs text-fp-silver/60">{o.plan === 'pro' ? 'Lizenz' : 'kostenlos'}</span></span>
                  <span className="block text-xs text-fp-silver/60">{o.kind_text}{o.city ? ` · ${o.city}` : ''} · {o.members} {o.members === 1 ? 'Mitglied' : 'Mitglieder'} · {o.items} {o.items === 1 ? 'Anzeige' : 'Anzeigen'} · seit {new Date(o.created_at).toLocaleDateString('de-DE')}</span>
                  <span className="block truncate text-xs text-fp-silver/60">Verantwortlich: {o.managers.map(m => `${m.name} (${ROLE[m.role] || m.role})`).join(', ') || '–'}</span>
                  {o.status === 'suspended' && o.suspend_note && <span className="block text-xs text-fp-magenta-50">Gesperrt: {o.suspend_note}</span>}
                </span>
                <ChevronDown className={`mt-1 h-4 w-4 shrink-0 text-fp-silver/60 transition-transform ${open ? 'rotate-180' : ''}`} />
              </button>
              <div className="flex flex-wrap gap-3 px-4 pb-3 text-xs">
                {o.status === 'active' && <Link to={`/org/${o.slug}`} className="inline-flex min-h-[24px] items-center text-fp-cyan">Zum Bereich ›</Link>}
                <Link to={`/admin/licenses/${o.id}`} className="text-fp-cyan">Lizenz ›</Link>
                {o.has_application && <Link to={`/admin/institutions/${o.id}`} className="text-fp-cyan">Bewerbung ›</Link>}
              </div>
              {open && <OrgDetail org={o} onChanged={load} onMessage={setMsg} />}
            </div>
          )
        })}
      </div>
      <AdminMessageModal show={!!msg} onClose={() => setMsg(null)} recipientId={msg?.id} recipientType={msg?.type} recipientName={msg?.name} />
    </div>
  )
}
