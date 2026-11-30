import React, { useContext, useEffect, useMemo, useState } from 'react'
import { toast } from 'react-toastify'
import { Link } from 'react-router'
import ApiUrlContext from '../Api'
import PolicyBox from './PolicyBox'
import { formatCents } from '../utils/rentalPolicy'
import TermsLine from './TermsLine'
import { getCookie } from '../utils/apiRequest'

// Übersicht VOR dem verbindlichen Bestätigen (2026-10-05) -- der "Checkout" der Beta.
// Alle von derselben Person angenommenen Anfragen lassen sich gemeinsam bestätigen
// (Sammelausleihe). Zeigt Frist, Folgen bei Absage/Nichterscheinen, Kaution, Haftung.
// candidates: [{ id, name, start, end, quantity }] -- die aktuelle Ausleihe zuerst.

const day = (v) => {
  const d = new Date(v)
  return isNaN(d) ? '' : d.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit' })
}

function ConfirmOverviewModal({ candidates, ownerName, onClose, onDone }) {
  const apiUrl = useContext(ApiUrlContext)
  const [selected, setSelected] = useState(() => new Set(candidates.map(c => c.id)))
  const [policy, setPolicy] = useState(null)
  const [read, setRead] = useState(false)
  const [busy, setBusy] = useState(false)
  const ids = useMemo(() => candidates.filter(c => selected.has(c.id)).map(c => c.id), [candidates, selected])
  // Bekannte Schäden je Gerät (2026-10-06): vor dem verbindlichen Bestätigen zeigen
  const [damages, setDamages] = useState({})
  useEffect(() => {
    let cancelled = false
    const eqIds = [...new Set(candidates.map(c => c.equipmentId).filter(Boolean))]
    Promise.all(eqIds.map(eid => fetch(`${apiUrl}equipment/${eid}/damages`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null)).then(d => [eid, d ? d.open_count || 0 : 0]).catch(() => [eid, 0])))
      .then(pairs => { if (!cancelled) setDamages(Object.fromEntries(pairs)) })
    return () => { cancelled = true }
  }, [apiUrl, candidates])
  const anyDamages = Object.values(damages).some(n => n > 0)

  useEffect(() => {
    if (!ids.length) { setPolicy(null); return undefined }
    let cancelled = false
    fetch(`${apiUrl}rental/policy?ids=${ids.join(',')}`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (!cancelled) setPolicy(d) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [apiUrl, ids])

  const hasTerms = Boolean(policy) && (policy.agreed_value_cents != null || policy.agreed_deposit_cents != null)   // Paket 3, B4: die Quittung

  const toggle = (id) => setSelected(prev => {
    const next = new Set(prev)
    if (next.has(id)) next.delete(id); else next.add(id)
    return next
  })

  const confirm = async () => {
    if (!ids.length || !read || busy) return
    setBusy(true)
    try {
      const r = await fetch(`${apiUrl}rental/agreements/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ ids, terms_accepted: true }),
      })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) {
        toast.error(data.error || 'Bestätigen hat nicht geklappt', { autoClose: 6000 })
        return
      }
      toast.success(ids.length === 1
        ? '🎬 Ausleihe verbindlich bestätigt!'
        : `🎬 ${ids.length} Ausleihen verbindlich bestätigt!`, { autoClose: 5000 })
      onDone && onDone()
      onClose()
    } catch {
      toast.error('Keine Verbindung zum Server – bitte noch einmal versuchen.')   // vorher: stiller Fehler (2026-10-21)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-fp-dark/80 overflow-y-auto px-4 py-8" onClick={onClose}>
      <div role="dialog" aria-modal="true" className="mx-auto w-full max-w-lg bg-fp-dark-50 border border-fp-cyan/30 rounded-lg p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}>
        {/* Name der Sammelbestellung ganz oben (2026-10-06) */}
        {policy?.collections?.length > 0 && (
          <p className="text-xs uppercase tracking-wide text-fp-amber mb-1">
            📁 {policy.collections.length === 1 ? policy.collections[0] : policy.collections.join(' · ')}
          </p>
        )}
        <h3 className="text-xl font-semibold text-fp-silver">Übersicht vor dem Bestätigen</h3>
        <p className="mt-1 text-sm text-fp-silver/70">
          Mit dem Bestätigen ist die Ausleihe bei {ownerName || 'der verleihenden Person'} verbindlich.
          {candidates.length > 1 && ' Du kannst alle angenommenen Teile auf einmal bestätigen.'}
        </p>

        <ul className="mt-4 divide-y divide-fp-cyan/10 rounded-lg border border-fp-cyan/20">
          {candidates.map(c => (
            <li key={c.id} className="flex items-center gap-3 px-3 py-2">
              {candidates.length > 1 && (
                <input type="checkbox" checked={selected.has(c.id)} onChange={() => toggle(c.id)}
                  className="w-4 h-4 accent-fp-cyan" aria-label={`${c.name} auswählen`} />
              )}
              <span className="min-w-0 flex-1">
                <span className="block text-sm text-fp-silver truncate">
                  {c.equipmentId ? <Link to={`/equipment/${c.equipmentId}`} className="hover:text-fp-cyan" target="_blank" rel="noopener noreferrer">{c.name}</Link> : c.name}
                </span>
                <span className="block text-xs text-fp-silver/60">{day(c.start)} – {day(c.end)} · {c.quantity} Stück</span>
                {damages[c.equipmentId] > 0 && (
                  <Link to={`/equipment/${c.equipmentId}`} target="_blank" rel="noopener noreferrer" className="block text-xs text-fp-amber hover:text-fp-cyan">
                    ⚠ {damages[c.equipmentId]} {damages[c.equipmentId] === 1 ? 'bekannter Schaden' : 'bekannte Schäden'} – ansehen
                  </Link>
                )}
              </span>
            </li>
          ))}
        </ul>

        {policy && (
          <>
            {policy.base_price_cents > 0 && (
              <p className="mt-3 text-sm text-fp-silver/80">
                Miete: {policy.discount_cents > 0 && <s className="text-fp-silver/55 mr-1">{formatCents(policy.base_price_cents)}</s>}
                <strong>{formatCents(policy.total_price_cents)}</strong>
                {policy.discount_cents > 0 && <span className="ml-2 text-fp-amber">🎁 −{formatCents(policy.discount_cents)} Rabatt</span>}
                <span className="text-fp-silver/60"> (in der Beta direkt untereinander)</span>
              </p>
            )}
            <TermsLine policy={policy} className="mt-3" />
            {hasTerms && <p className="mt-2 text-xs text-fp-silver/60">Du möchtest eine andere Kaution? Schlag sie in der Ausleihe vor, bevor du bestätigst. Die Verleih-Seite muss zustimmen.</p>}
            <div className="mt-3">
              <PolicyBox policy={policy} title={ids.length > 1 ? `Absage-Regeln für diese ${ids.length} Teile` : 'Absage-Regeln'} />
            </div>
          </>
        )}

        <label className="mt-4 flex items-start gap-2 text-sm text-fp-silver cursor-pointer">
          <input type="checkbox" checked={read} onChange={(e) => setRead(e.target.checked)} className="mt-0.5 w-4 h-4 accent-fp-cyan" />
          <span>Ich habe die Absage-Regeln und Folgen{hasTerms ? ' sowie Wert und Kaution' : ''} gelesen{anyDamages ? ' und die bekannten Schäden angesehen' : ''}.</span>
        </label>

        <div className="mt-5 flex flex-wrap justify-end gap-3">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-fp-cyan/30 text-fp-silver text-sm">Abbrechen</button>
          <button type="button" onClick={confirm} disabled={!read || !ids.length || busy}
            className="px-4 py-2 rounded-lg bg-fp-amber text-fp-dark text-sm font-medium hover:bg-fp-cyan disabled:opacity-50">
            {ids.length > 1 ? `${ids.length} verbindlich bestätigen` : 'Verbindlich bestätigen'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default ConfirmOverviewModal
