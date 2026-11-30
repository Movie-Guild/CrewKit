import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Scale, Lock } from 'lucide-react'
import ApiUrlContext from '../Api'
import { profilePath } from '../utils/links'
import { getCookie } from '../utils/apiRequest'

// Verantwortung in Projekt-Ausleihen (2026-10-06, server/core/responsibility.py).
// Nach außen haftet die buchende Person. Innen: Prozent-Anteile je Gerät oder für alle Geräte.
// Jede Änderung braucht die Zustimmung der anderen Seite; ab der Übergabe eingefroren.
async function post(apiUrl, url, body) {
  const r = await fetch(`${apiUrl}${url}`, {
    method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
    body: JSON.stringify(body),
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || 'Hat nicht geklappt')
  return data
}
const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-2 py-1.5 text-sm text-fp-silver outline-none focus:border-fp-cyan'

function Shares({ effective }) {
  if (!effective?.shares?.length) return <span className="text-xs text-fp-silver/60">Noch nicht gebucht – 100 % trägt später die buchende Person.</span>
  return (
    <span className="flex flex-wrap gap-1.5">
      {effective.shares.map((s, i) => {
        const path = s.person ? profilePath(s.person.type, s.person.id) : null
        return (
          <span key={i} className="rounded-full border border-fp-cyan/20 px-2 py-0.5 text-xs text-fp-silver">
            {s.person ? (path ? <Link to={path} className="hover:text-fp-cyan">{s.person.name}</Link> : s.person.name) : 'buchende Person'} {s.percent} %
            {s.booker && <span className="text-fp-silver/60"> (bucht)</span>}
          </span>
        )
      })}
    </span>
  )
}

export default function ProjectResponsibility({ projectId, members }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  const [form, setForm] = useState({ pe_id: '', person: '', percent: 30, note: '' })
  // Ohne "Alle Geräte"-Recht: erstes gebuchtes Gerät vorauswählen
  useEffect(() => {
    if (data && !data.can_propose_project_wide && !form.pe_id) {
      const first = data.needs.find(n => n.agreement_id && !n.frozen)
      if (first) setForm(f => ({ ...f, pe_id: String(first.pe_id) }))
    }
  }, [data, form.pe_id])
  const load = useCallback(() => {
    fetch(`${apiUrl}project/${projectId}/responsibility`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null)).then(setData).catch(() => {})
  }, [apiUrl, projectId])
  useEffect(() => { load() }, [load])
  if (!data) return null
  const booked = data.needs.filter(n => n.agreement_id)
  const canProposeAny = data.can_propose_project_wide || data.needs.some(n => n.can_propose)
  const open = data.rows.filter(r => r.status === 'proposed')

  const act = async (r, action) => {
    try { await post(apiUrl, `project/responsibility/${r.id}/answer`, { action }); toast.success(action === 'accept' ? 'Angenommen' : action === 'decline' ? 'Abgelehnt' : 'Zurückgezogen'); load() } catch (err) { toast.error(err.message, { autoClose: 5000 }) }
  }
  const propose = async () => {
    if (!form.person) return toast.warn('Bitte wähle eine Person')
    const [type, id] = form.person.split('-')
    try {
      await post(apiUrl, `project/${projectId}/responsibility`, { pe_id: form.pe_id ? Number(form.pe_id) : null, person: { type, id: Number(id) }, percent: Number(form.percent), note: form.note })
      toast.success('Vorgeschlagen – die Person muss zustimmen')
      setForm(f => ({ ...f, note: '' }))
      load()
    } catch (err) { toast.error(err.message, { autoClose: 5000 }) }
  }

  return (
    <div className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20 mb-6">
      <h2 className="text-xl font-semibold text-fp-silver flex items-center gap-2"><Scale className="w-5 h-5 text-fp-amber" /> Verantwortung für das Equipment</h2>
      <p className="mt-1 text-xs text-fp-silver/60">
        Gegenüber der Verleiher:in haftet die Person, die bucht. Hier legt ihr fest, wer intern welchen Anteil trägt, wenn etwas kaputtgeht
        (z. B. wer die Kamera bedient). Jede Änderung braucht die Zustimmung der anderen Seite. Ab der Übergabe ist die Verteilung eingefroren.
        Bei Streit entscheidet die Moderation.
      </p>
      {data.project_wide.filter(r => r.status === 'active').length > 0 && (
        <p className="mt-3 text-sm text-fp-silver/80">Für alle Geräte: {data.project_wide.filter(r => r.status === 'active').map(r => `${r.person.name} ${r.percent} %`).join(' · ')}</p>
      )}
      {booked.length > 0 && (
        <ul className="mt-3 space-y-2">
          {booked.map(n => (
            <li key={n.pe_id} className="rounded-lg border border-fp-silver/10 bg-fp-dark-100 px-3 py-2 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-fp-silver">{n.name}</span>
                {n.frozen && <span className="inline-flex items-center gap-1 text-xs text-fp-amber"><Lock className="w-3 h-3" /> eingefroren (übergeben)</span>}
              </div>
              <div className="mt-1"><Shares effective={n.effective} /></div>
            </li>
          ))}
        </ul>
      )}
      {open.length > 0 && (
        <div className="mt-4">
          <p className="text-xs uppercase tracking-wide text-fp-silver/60">Offene Vorschläge</p>
          <ul className="mt-2 space-y-2">
            {open.map(r => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-fp-amber/30 px-3 py-2 text-sm">
                <span className="text-fp-silver">
                  {r.person.name}: <strong>{r.percent} %</strong> {r.pe_id ? `für ${data.needs.find(n => n.pe_id === r.pe_id)?.name || 'ein Gerät'}` : 'für alle Geräte'}
                  <span className="text-xs text-fp-silver/60"> · vorgeschlagen von {r.proposed_by.name}{r.note ? ` – „${r.note}“` : ''}</span>
                </span>
                <span className="flex gap-2">
                  {r.can_answer && <button type="button" onClick={() => act(r, 'accept')} className="rounded-lg border border-green-500/40 px-2.5 py-1 text-xs text-green-400">Zustimmen</button>}
                  {r.can_answer && <button type="button" onClick={() => act(r, 'decline')} className="rounded-lg border border-fp-magenta/40 px-2.5 py-1 text-xs text-fp-magenta-50">Ablehnen</button>}
                  {r.can_withdraw && <button type="button" onClick={() => act(r, 'withdraw')} className="rounded-lg border border-fp-silver/30 px-2.5 py-1 text-xs text-fp-silver/60">Zurückziehen</button>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {(canProposeAny || members?.length > 0) && (
        <div className="mt-4 flex flex-wrap items-end gap-2">
          <label className="text-xs text-fp-silver/60">Gerät
            <select value={form.pe_id} onChange={(e) => setForm(f => ({ ...f, pe_id: e.target.value }))} className={`mt-1 block ${field}`}>
              {data.can_propose_project_wide && <option value="">Alle Geräte</option>}
              {data.needs.filter(n => n.agreement_id && !n.frozen).map(n => <option key={n.pe_id} value={n.pe_id}>{n.name}</option>)}
            </select>
          </label>
          <label className="text-xs text-fp-silver/60">Person
            <select value={form.person} onChange={(e) => setForm(f => ({ ...f, person: e.target.value }))} className={`mt-1 block ${field}`}>
              <option value="">– wählen –</option>
              {(members || []).map(m => {
                const p = m.user || m.owner
                const key = m.user_id ? `user-${m.user_id}` : `owner-${m.owner_id}`
                return <option key={key} value={key}>{p ? `${p.firstName || ''} ${p.lastName || ''}`.trim() : 'Mitglied'}{m.role_display ? ` (${m.role_display})` : ''}</option>
              })}
            </select>
          </label>
          <label className="text-xs text-fp-silver/60">Anteil
            <input type="number" min="0" max="100" value={form.percent} onChange={(e) => setForm(f => ({ ...f, percent: e.target.value }))} className={`mt-1 block w-20 ${field}`} />
          </label>
          <label className="text-xs text-fp-silver/60 flex-1 min-w-[10rem]">Warum? (freiwillig)
            <input value={form.note} maxLength={300} onChange={(e) => setForm(f => ({ ...f, note: e.target.value }))} placeholder="z. B. bedient die Kamera" className={`mt-1 block w-full ${field}`} />
          </label>
          <button type="button" onClick={propose} className="rounded-lg bg-fp-amber px-3 py-2 text-sm font-medium text-fp-dark hover:bg-fp-cyan">Vorschlagen</button>
        </div>
      )}
      <p className="mt-2 text-[11px] text-fp-silver/55">Für dich selbst kannst du jederzeit eine Änderung vorschlagen (auch 0 %). Die Projekt-Leitung oder die buchende Person stimmt dann zu.</p>
    </div>
  )
}

// In der Ausleihe: eingefrorene bzw. aktuelle Verteilung + Aufteilung bestätigter Schäden
export function AgreementResponsibilityBox({ agreementId }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  useEffect(() => {
    fetch(`${apiUrl}rental/agreements/${agreementId}/responsibility`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null)).then(setData).catch(() => {})
  }, [apiUrl, agreementId])
  if (!data?.shares?.length || data.scope === 'none') return null
  const euro = (c) => (c / 100).toLocaleString('de-DE', { style: 'currency', currency: 'EUR' })
  return (
    <div className="mt-4 rounded-lg border border-fp-cyan/20 bg-fp-dark p-3 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><Scale className="w-4 h-4 text-fp-amber" /> Verantwortung in der Crew
        {data.project_id && <Link to={`/project/${data.project_id}`} className="text-xs font-normal text-fp-cyan hover:text-fp-amber underline underline-offset-2">({data.project_title})</Link>}
      </p>
      <p className="mt-1 text-xs text-fp-silver/60">{data.frozen ? 'Seit der Übergabe eingefroren.' : 'Kann sich bis zur Übergabe noch ändern (nur mit Zustimmung).'} Nach außen haftet die buchende Person.</p>
      <ul className="mt-2 space-y-1">
        {data.shares.map((s, i) => (
          <li key={i} className="text-fp-silver/80">{s.person?.name || 'buchende Person'}: {s.percent} %{s.booker ? ' (bucht)' : ''}
            {s.damage_cents ? <span className="text-fp-amber"> · Anteil am Schaden: {euro(s.damage_cents)}</span> : null}</li>
        ))}
      </ul>
    </div>
  )
}
