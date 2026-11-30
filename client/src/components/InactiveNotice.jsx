import { Clock } from 'lucide-react'

// Hinweis "laenger nicht angemeldet" (2026-11-06). Der Server schickt nur Eingeloggten eine grobe Stufe in Monaten
// (`inactive_months`: 4, 6, 12 oder 24, sonst nichts -- server/core/activity.py); Gaeste bekommen gar nichts, dann rendert
// diese Komponente nichts. Hilft bei der Entscheidung: Kommt das Geraet noch? Antwortet die Person auf eine Einladung?
const SINCE = { 4: 'über 4 Monaten', 6: 'über 6 Monaten', 12: 'über einem Jahr', 24: 'über 2 Jahren' }

export const inactiveSince = (months) => SINCE[months] || null

// variant "chip": kleine Marke in Karten und Listen. variant "banner": Kasten mit Hinweis auf Detail- und Profilseiten.
// subject: 'person' (Profil, Einladung ins Team) | 'owner' (Anbieter:in einer Anzeige) -- nur der Hinweistext unterscheidet sich.
export default function InactiveNotice({ months, variant = 'chip', subject = 'person', className = '' }) {
  const since = inactiveSince(months)
  if (!since) return null

  if (variant === 'chip') {
    return (
      <span
        className={`inline-flex items-center gap-1 rounded-md border border-fp-amber/30 bg-fp-amber/10 px-1.5 py-0.5 text-[11px] leading-tight text-fp-amber ${className}`}
        title="Antworten und Einladungen können lange unbeantwortet bleiben"
        data-testid="inactive-notice"
      >
        <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
        <span>Seit {since} nicht angemeldet</span>
      </span>
    )
  }

  const hint = subject === 'owner'
    ? 'Anfragen können lange unbeantwortet bleiben. Schreib am besten vorher kurz, ob das Angebot noch verfügbar ist.'
    : 'Nachrichten und Einladungen können lange unbeantwortet bleiben.'
  return (
    <div
      role="note"
      data-testid="inactive-notice"
      className={`flex items-start gap-2 rounded-lg border border-fp-amber/30 bg-fp-amber/10 p-3 text-sm text-fp-amber ${className}`}
    >
      <Clock className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <p>
        <strong className="font-semibold">
          {subject === 'owner' ? 'Der/die Anbieter:in' : 'Diese Person'} war seit {since} nicht angemeldet.
        </strong>{' '}
        <span className="text-fp-silver/80">{hint}</span>
      </p>
    </div>
  )
}
