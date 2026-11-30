import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Handshake, ArrowLeft, MessageSquare, Search } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { profilePath } from '../utils/links'
import AdminMessageModal from './AdminMessageModal'
import { imgProps, SIZES } from '../utils/images'

// Ausleihen für die Moderation (2026-10-20, Vorbild Airbnb-Buchungsansicht). Liste mit Suche + Detail mit Zeitstrahl,
// Zustandsberichten, Schadensfällen, Meldungen und Zuverlässigkeit. Keine privaten Kommentare/Chats, keine Liefer-Adresse.
// Jeder Detail-Abruf steht im Protokoll (server core/admin_agreements.py).

const fmt = (iso) => (iso ? new Date(iso).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '')
const day = (iso) => (iso ? new Date(`${iso}T00:00:00`).toLocaleDateString('de-DE') : '?')

function PersonLink({ p }) {
  if (!p) return null
  const to = profilePath(p.type, p.id)
  return to ? <Link to={to} className="text-fp-cyan">{p.name}</Link> : <span>{p.name}</span>
}

function Detail({ id, onBack }) {
  const apiUrl = useContext(ApiUrlContext)
  const [d, setD] = useState(null)
  const [msg, setMsg] = useState(null)
  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, `admin/agreements/${id}`)
    if (ok) setD(data); else toast.error(errorText(data))
  }, [apiUrl, id])
  useEffect(() => { load() }, [load])
  const waive = async (side, action) => {
    const text = action === 'waive' ? window.prompt('Kurze Begründung (wird gespeichert):') : ''
    if (action === 'waive' && text === null) return
    const { ok, data } = await apiRequest(apiUrl, `rental/agreements/${id}/reliability`, 'POST', { action, side, text: text || '' })
    if (!ok) return toast.error(errorText(data))
    toast.success(action === 'waive' ? 'Zählt nicht mehr für die Zuverlässigkeit' : 'Zählt wieder')
    load()
  }
  if (!d) return <p className="text-sm text-fp-silver/60">Lädt…</p>
  return (
    <div className="space-y-4">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-sm text-fp-silver/70 hover:text-fp-cyan"><ArrowLeft className="h-4 w-4" /> Alle Ausleihen</button>
      <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4">
        <p className="text-xs text-fp-silver/60">Ausleihe #{d.id} · {d.status_text}</p>
        <h2 className="text-lg font-semibold text-fp-silver">{d.equipment ? <Link to={`/equipment/${d.equipment.id}`} className="hover:text-fp-cyan">{d.equipment.name}</Link> : d.label}</h2>
        <p className="text-sm text-fp-silver/70">{day(d.start)} – {day(d.end)}{d.delivery ? ' · Lieferung' : ' · Abholung'}</p>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-fp-silver/80">
          <span>Mieter:in: <PersonLink p={d.renter} /></span>
          <span>Anbieter:in: <PersonLink p={d.owner} /></span>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          {[['user', d.renter], ['owner', d.owner]].map(([side, p]) => p && (
            <button key={side} type="button" onClick={() => setMsg({ id: p.id, type: side === 'owner' ? 'owner' : 'user', name: p.name })}
              className="inline-flex items-center gap-1.5 rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-xs text-fp-cyan"><MessageSquare className="h-3.5 w-3.5" /> {p.name} anschreiben</button>
          ))}
        </div>
      </div>

      <section className="rounded-lg border border-fp-cyan/10 bg-fp-dark-50 p-4">
        <h3 className="mb-2 text-sm font-semibold text-fp-silver">Zeitstrahl</h3>
        <ol className="space-y-1 text-sm">
          {d.timeline.map((t, i) => <li key={i} className="flex gap-3"><span className="w-36 shrink-0 text-xs text-fp-silver/60">{fmt(t.at)}</span><span className="text-fp-silver/90">{t.text}</span></li>)}
        </ol>
        <p className="mt-2 text-xs text-fp-silver/60">Rückgabe bestätigt: Mieter:in {d.returned.user ? '✓' : '–'} · Anbieter:in {d.returned.owner ? '✓' : '–'}
          {d.on_time === false && ' · laut Anbieter:in verspätet'}{d.handover_ok === false && ' · laut Mieter:in Probleme bei der Übergabe'}</p>
      </section>

      {d.reliability.length > 0 && (
        <section className="rounded-lg border border-fp-amber/30 bg-fp-dark-50 p-4">
          <h3 className="mb-2 text-sm font-semibold text-fp-silver">Zuverlässigkeit (negative Einträge)</h3>
          {d.reliability.map(r => (
            <div key={r.side} className="mb-2 text-sm">
              <p className="text-fp-silver">{r.side_text}: {r.events.join(', ')} {r.waived ? <span className="text-green-400">· zählt nicht (von {r.waived_by === 'admin' ? 'Moderation' : 'Gegenseite'})</span> : ''}{r.objected && <span className="text-fp-amber"> · Widerspruch eingelegt</span>}</p>
              {r.statement && <p className="text-xs text-fp-silver/70">Stellungnahme: „{r.statement}“</p>}
              <button type="button" onClick={() => waive(r.side, r.waived ? 'unwaive' : 'waive')} className="mt-1 rounded border border-fp-cyan/30 px-2 py-0.5 text-xs text-fp-cyan">{r.waived ? 'Wieder werten' : 'Nicht werten'}</button>
            </div>
          ))}
        </section>
      )}

      <section className="rounded-lg border border-fp-cyan/10 bg-fp-dark-50 p-4">
        <h3 className="mb-2 text-sm font-semibold text-fp-silver">Zustandsberichte</h3>
        {d.condition_reports.length === 0 ? <p className="text-xs text-fp-silver/60">Keine.</p> : d.condition_reports.map((r, i) => (
          <div key={i} className="mb-2 rounded bg-fp-dark-100 p-2 text-xs text-fp-silver/80">
            <strong>{r.phase === 'pickup' ? 'Übergabe' : 'Rückgabe'}</strong> von {r.by} · {fmt(r.at)} · {r.status}
            {r.notes && <p className="mt-1">{r.notes}</p>}{r.dispute_notes && <p className="mt-1 text-fp-magenta-50">Einwand: {r.dispute_notes}</p>}
            {r.photos.length > 0 && <div className="mt-1 flex flex-wrap gap-1">{r.photos.map(u => <a key={u} href={u} target="_blank" rel="noreferrer"><img {...imgProps(u, SIZES.thumb)} alt="" className="h-16 w-16 rounded object-cover" /></a>)}</div>}
          </div>
        ))}
      </section>

      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-fp-cyan/10 bg-fp-dark-50 p-4">
          <h3 className="mb-2 text-sm font-semibold text-fp-silver">Schadensfälle</h3>
          {d.claims.length === 0 ? <p className="text-xs text-fp-silver/60">Keine.</p> : d.claims.map(c => (
            <Link key={c.id} to={`/admin/damage_claims/${c.id}`} className="block text-sm text-fp-cyan">{c.status_text} · {c.by} · {fmt(c.at)}</Link>))}
        </div>
        <div className="rounded-lg border border-fp-cyan/10 bg-fp-dark-50 p-4">
          <h3 className="mb-2 text-sm font-semibold text-fp-silver">Meldungen</h3>
          {d.reports.length === 0 ? <p className="text-xs text-fp-silver/60">Keine.</p> : d.reports.map(r => (
            <Link key={r.id} to={`/admin/reports/${r.id}`} className="block text-sm text-fp-cyan">#{r.id} · {r.category} · {r.status}</Link>))}
        </div>
      </section>
      <p className="text-xs text-fp-silver/60">Private Kommentare und Chats der Beteiligten sieht die Moderation nicht. Braucht ihr mehr, fragt im Schadensfall nach.</p>
      <AdminMessageModal show={!!msg} onClose={() => setMsg(null)} recipientId={msg?.id} recipientType={msg?.type} recipientName={msg?.name} />
    </div>
  )
}

export default function AdminAgreements({ focusId, onOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  const [rows, setRows] = useState([])
  const [q, setQ] = useState('')
  const [onlyCases, setOnlyCases] = useState(false)
  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, `admin/agreements?${new URLSearchParams({ q, nur_faelle: onlyCases ? '1' : '' })}`)
    setRows(ok && Array.isArray(data) ? data : [])
  }, [apiUrl, q, onlyCases])
  useEffect(() => { if (!focusId) { const t = setTimeout(load, 250); return () => clearTimeout(t) } return undefined }, [load, focusId])

  if (focusId) return <Detail id={focusId} onBack={() => onOpen(null)} />
  return (
    <div>
      <h2 className="mb-3 flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><Handshake className="h-6 w-6 text-fp-cyan" /> Ausleihen</h2>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <label className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-fp-silver/55" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, Anzeige oder Nummer" className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 py-2 pl-8 pr-3 text-base text-fp-silver" />
        </label>
        <label className="flex items-center gap-2 text-sm text-fp-silver/70"><input type="checkbox" checked={onlyCases} onChange={(e) => setOnlyCases(e.target.checked)} /> nur mit offenem Schadensfall</label>
      </div>
      <ul className="divide-y divide-fp-cyan/10 rounded-lg border border-fp-cyan/20">
        {rows.length === 0 && <li className="p-4 text-sm text-fp-silver/60">Keine Ausleihen.</li>}
        {rows.map(r => (
          <li key={r.id}>
            <button type="button" onClick={() => onOpen(r.id)} className="w-full bg-fp-dark-50 px-3 py-2.5 text-left hover:bg-fp-dark-100">
              <span className="flex flex-wrap items-center gap-x-2 text-sm"><span className="text-fp-silver">{r.equipment?.name || r.label}</span>
                <span className="text-xs text-fp-silver/60">#{r.id} · {r.status_text}</span>{r.open_claims > 0 && <span className="text-xs text-fp-magenta-50">Schadensfall offen</span>}</span>
              <span className="block text-xs text-fp-silver/60">{day(r.start)} – {day(r.end)} · {r.renter.name} ↔ {r.owner.name}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
