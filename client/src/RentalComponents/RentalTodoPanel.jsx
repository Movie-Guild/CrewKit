import React, { useContext } from 'react'
import { Link } from 'react-router'
import { Inbox, ArrowRight, PackageCheck, CheckCircle2 } from 'lucide-react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import useRentalSummary from './useRentalSummary'
import { agreementPath, equipmentPath, profilePath } from '../utils/links'

// Kasten "Anfragen & Ausleihen" in der Uebersicht (Mein Bereich -> Uebersicht), 2026-10-05:
// oben das, was JETZT auf dich wartet (neue Anfragen, Zusagen bestaetigen, Rueckgaben),
// darunter die laufenden Ausleihen. Jeder Eintrag fuehrt direkt zur Ausleihe.
const KIND_LABEL = {
  incoming: 'Neue Anfrage',
  confirm: 'Bitte bestätigen',
  checkout: 'Abschließen',
  return: 'Rückgabe',
  return_user: 'Rückgabe',
  change: 'Änderung',
  change_user: 'Änderung',
}

function fmt(day) {
  if (!day) return ''
  const d = new Date(String(day).slice(0, 10))
  return isNaN(d) ? '' : d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })
}

function range(item) {
  const s = fmt(item.start)
  const e = fmt(item.end)
  return s && e && s !== e ? `${s}–${e}` : s
}

function PersonLink({ item }) {
  const path = profilePath(item.other_type, item.other_id, item.other_linked_user_id)
  return path ? <Link to={path} className="hover:text-fp-cyan underline decoration-dotted">{item.other}</Link> : <>{item.other}</>
}

function RentalTodoPanel({ onShowAll }) {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const { todo, active, loaded } = useRentalSummary(apiUrl, currentUser?.id)

  return (
    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-3 md:p-5">
      <div className="flex items-center justify-between gap-3 mb-2 md:mb-3">
        <h2 className="flex items-center gap-2 text-base md:text-lg font-semibold text-fp-silver whitespace-nowrap">
          <Inbox className="w-5 h-5 text-fp-cyan" />
          Anfragen &amp; Ausleihen
          {todo.length > 0 && (
            <span className="ml-1 bg-fp-magenta-200 text-white text-xs font-bold rounded-full px-2 py-0.5">{todo.length}</span>
          )}
        </h2>
        {onShowAll && (
          <button onClick={onShowAll} className="shrink-0 text-sm text-fp-cyan hover:text-fp-amber flex items-center gap-1">
            Alle<span className="hidden md:inline"> ansehen</span> <ArrowRight className="w-4 h-4" />
          </button>
        )}
      </div>

      {!loaded ? (
        <p className="text-fp-silver/60 text-sm">Wird geladen …</p>
      ) : todo.length === 0 && active.length === 0 ? (
        <p className="flex items-center gap-2 text-fp-silver/60 text-sm">
          <CheckCircle2 className="w-4 h-4 text-fp-cyan" />
          Gerade wartet nichts auf dich. Neue Anfragen erscheinen hier und an der Glocke.
        </p>
      ) : (
        <div className="space-y-4">
          {todo.length > 0 && (
            <ul className="space-y-2">
              {todo.map(item => (
                <li key={`${item.kind}-${item.agreement_id}`}
                  className="flex items-center gap-3 rounded-lg border border-fp-amber/40 bg-fp-amber/10 px-3 py-2 hover:border-fp-amber transition">
                  {/* Keine verschachtelten Links: Art + Pfeil -> Ausleihe, Name -> Anzeige, Person -> Profil */}
                  <Link to={agreementPath(item.agreement_id)} className="shrink-0 text-[11px] font-semibold uppercase tracking-wide text-fp-amber w-24 hover:underline">
                    {KIND_LABEL[item.kind] || 'Offen'}
                  </Link>
                  <span className="min-w-0 flex-1">
                    <span className="block text-fp-silver text-sm truncate">
                      {item.equipment_id ? <Link to={equipmentPath(item.equipment_id)} className="hover:text-fp-cyan">{item.equipment}</Link> : (item.equipment || 'Ausleihe')}
                      {range(item) ? ` · ${range(item)}` : ''}
                    </span>
                    <span className="block text-fp-silver/60 text-xs truncate">
                      {/* Aufgabe selbst führt zur Ausleihe (2026-10-21: am Handy tippte man darauf, und nichts passierte) */}
                      <PersonLink item={item} /> · <Link to={agreementPath(item.agreement_id)} className="text-fp-amber hover:underline">{item.text}</Link>
                    </span>
                  </span>
                  <Link to={agreementPath(item.agreement_id)} aria-label="Zur Ausleihe" className="inline-flex shrink-0 min-h-[28px] min-w-[28px] items-center justify-center"><ArrowRight className="w-5 h-5 text-fp-amber" /></Link>
                </li>
              ))}
            </ul>
          )}
          {active.length > 0 && (
            <div>
              <p className="text-xs uppercase tracking-wide text-fp-silver/60 mb-2">Laufend &amp; bestätigt</p>
              <ul className="space-y-1.5">
                {active.map(item => (
                  <li key={`a-${item.agreement_id}`} className="flex items-center gap-3 rounded-lg px-3 py-1.5 hover:bg-fp-dark-100 transition">
                    <Link to={agreementPath(item.agreement_id)} tabIndex={-1} aria-hidden="true"><PackageCheck className="w-4 h-4 text-fp-cyan shrink-0" /></Link>
                    <span className="min-w-0 flex-1 text-sm text-fp-silver truncate">
                      <Link to={agreementPath(item.agreement_id)} className="hover:text-fp-cyan">{item.equipment}{range(item) ? ` · ${range(item)}` : ''}</Link>
                    </span>
                    <span className="text-xs text-fp-silver/60 shrink-0">
                      {item.kind === 'lent' ? 'an ' : 'von '}<PersonLink item={item} />
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default RentalTodoPanel
