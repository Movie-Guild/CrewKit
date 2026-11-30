import React from 'react'
import { Link } from 'react-router'
import { CalendarClock } from 'lucide-react'
import { formatCents, formatDeadline, TIER_TEXT } from '../utils/rentalPolicy'

// Absage-Regeln einer (geplanten) Ausleihe -- Daten von GET /rental/policy
// (server/core/rental_policy.py). Gleicher Text beim Anfragen, vor dem verbindlichen
// Bestätigen und in der Ausleihe selbst.
function PolicyBox({ policy, title = 'Absage-Regeln', confirmed = false, compact = false, graceUntil = null }) {
  if (!policy) return null
  const deadline = formatDeadline(policy.deadline)
  const late = policy.late_fee || {}
  return (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark p-4 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-silver">
        <CalendarClock className="w-4 h-4 text-fp-cyan" /> {title}
      </p>
      <ul className="mt-2 space-y-1.5 text-fp-silver/75 list-disc pl-5">
        <li>
          {confirmed && graceUntil
            ? <>Gerade bestätigt: Bis <strong className="text-fp-silver">{graceUntil.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })} Uhr</strong> kannst du noch kostenlos absagen.</>
            : policy.deadline_passed && confirmed
            ? <>Die kostenlose Absage-Frist ist vorbei ({deadline}). Eine Absage zählt jetzt als <strong className="text-fp-amber">kurzfristig</strong>.</>
            : policy.deadline_passed
              ? <>Die Frist für eine kostenlose Absage ({TIER_TEXT[policy.tier] || ''} vor dem ersten Tag, {policy.tier_label}{policy.reasons?.length ? `: ${policy.reasons.join(', ')}` : ''}) ist <strong className="text-fp-amber">schon vorbei</strong>. Nach dem Bestätigen kannst du nur noch in den ersten {policy.grace_minutes} Minuten kostenlos absagen.</>
              : <>Kostenlos absagen bis <strong className="text-fp-silver">{deadline || '–'}</strong> ({TIER_TEXT[policy.tier] || ''} vor dem ersten Tag, {policy.tier_label}{policy.reasons?.length ? `: ${policy.reasons.join(', ')}` : ''}).</>}
        </li>
        {/* Frist vorbei + noch nicht bestätigt: die 30 Minuten stehen schon im ersten Punkt (28.11.2026, stand doppelt) */}
        {!compact && !(policy.deadline_passed && !confirmed) && <li>Bis {policy.grace_minutes} Minuten nach dem Bestätigen ist Absagen immer kostenlos.</li>}
        <li>
          Danach gilt die Absage als <strong className="text-fp-amber">kurzfristig</strong>: Sie kommt als <strong>negativer Eintrag</strong> in dein Zuverlässigkeits-Profil.
          Mehrere kurzfristige Absagen können dich als <strong>unzuverlässig</strong> markieren. Das sehen Personen, bei denen du künftig anfragst oder die bei dir anfragen.
          {!compact
            ? <> Bei Anzeigen mit Mietpreis kann später (mit Online-Zahlung) trotzdem ein Teil der Miete fällig werden: {late.percent} % (mind. {formatCents(late.min_cents)}, höchstens {formatCents(late.max_cents)}).</>
            : <> Bei Anzeigen mit Mietpreis kann später ein Teil der Miete fällig werden.</>}
        </li>
        <li>
          Nicht erscheinen oder Absage nach Beginn: wiegt <strong className="text-fp-magenta-50">doppelt so schwer</strong> (zwei negative Einträge).
          {!compact && <> Bei Anzeigen mit Mietpreis kann später {policy.no_show_fee_percent} % der Miete fällig werden.</>}
        </li>
        {!compact && (
          <li>Höhere Gewalt (z. B. Krankheit, Unfall): Die andere Seite kann die Absage „nicht werten“. Du kannst zu jedem Eintrag eine Stellungnahme schreiben oder widersprechen.</li>
        )}
        {!policy.fees_active && !compact && <li>In der Beta berechnen wir keine Gebühren.</li>}
        {!compact && policy.deposit_suggestion_cents > 0 && policy.agreed_deposit_cents == null && (   // ist die Kaution schon vereinbart, steht sie in der Zeile „Vereinbart“
          <li>Kaution: Vorschlag von CrewKit: {formatCents(policy.deposit_suggestion_cents)} (10 % des Zeitwerts). Ihr klärt sie direkt miteinander und könnt sie gemeinsam ändern oder weglassen; CrewKit zieht nichts ein.</li>
        )}
        {!compact && (
          <li>
            Schäden: Eine Versicherung mit fester Selbstbeteiligung gibt es noch nicht. Ihr haftet nach den{' '}
            <Link to="/terms/and/conditions" className="text-fp-cyan hover:text-fp-amber">AGB (Abschnitt 4)</Link>. Macht bei der Übergabe Fotos.
          </li>
        )}
      </ul>
    </div>
  )
}

export default PolicyBox

// Vorschau der Regeln für eine GEPLANTE Anfrage (noch keine Ausleihe in der Datenbank).
export function usePolicyPreview(apiUrl, equipmentId, start, end, quantity) {
  const [policy, setPolicy] = React.useState(null)
  React.useEffect(() => {
    if (!equipmentId || !start || !end) { setPolicy(null); return undefined }
    const s = new Date(start)
    const e = new Date(end)
    if (isNaN(s) || isNaN(e)) { setPolicy(null); return undefined }
    let cancelled = false
    const params = new URLSearchParams({ equipment_id: equipmentId, start: s.toISOString(), end: e.toISOString(), quantity: quantity || 1 })
    fetch(`${apiUrl}rental/policy?${params}`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(data => { if (!cancelled) setPolicy(data) })
      .catch(() => { if (!cancelled) setPolicy(null) })
    return () => { cancelled = true }
  }, [apiUrl, equipmentId, start, end, quantity])
  return policy
}
