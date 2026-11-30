import React, { useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { Link } from 'react-router'
import { CheckCircle2, Clock, XCircle, PackageCheck, Handshake, Info, Ban, Flag } from 'lucide-react'
import ApiUrlContext from '../Api'
import PolicyBox from './PolicyBox'
import ChangePanel from './ChangePanel'
import CancelDialog, { cancelClass } from './CancelDialog'
import ConfirmOverviewModal from './ConfirmOverviewModal'
import ReliabilityChips from './ReliabilityChips'
import TrustChips from './TrustChips'
import ReliabilityNotePanel from './ReliabilityNotePanel'
import { AgreementDamages } from '../components/DamageDocs'
import { AgreementResponsibilityBox } from '../ProjectComponents/ProjectResponsibility'
import DiscountDialog from './DiscountDialog'
import ReportModal from '../ReportComponents/ReportModal'
import { formatCents, formatDeadline } from '../utils/rentalPolicy'
import TermsLine from './TermsLine'
import AcceptTermsDialog from './AcceptTermsDialog'
import OverdueBox from './OverdueBox'
import { HandoverCodeCard, HandoverCodeInput } from './HandoverCode'
import MobileSection from '../components/MobileSection'

// "Stand der Ausleihe" (2026-10-05): sagt in einem Satz, was passiert ist und was DU jetzt
// tun musst -- mit den passenden Knöpfen. Ablauf (server/core/rental_flow.py):
// Anfrage -> Anbieter:in nimmt an -> Mieter:in bestätigt verbindlich (Übersicht mit
// Absage-Regeln, auch für mehrere Teile auf einmal) -> Ausleihe steht -> beide bestätigen
// die Rückgabe -> abgeschlossen. Dazu: ändern (mit Zustimmung + Verlauf), absagen
// (rechtzeitig/kurzfristig/nach Beginn), Zuverlässigkeit der anderen Person.
// 2026-10-06: Schritt "Übergeben" ergänzt (abgeholt/geliefert -- später auch "versendet",
// dann setzt die Sendungsverfolgung diesen Schritt, siehe Doku Abschnitt 12).
const STEPS = ['Angefragt', 'Angenommen', 'Bestätigt', 'Übergabe', 'Rückgabe']   // Nomen statt „Übergeben“ (klingt nach Erbrechen, Gründer 28.10.)

function stepOf(a) {
  if (!a) return 0
  if (a.agreement_status === 'completed') return 5
  if (a.agreement_status === 'active' && a.handed_over_at) return 4
  if (a.agreement_status === 'active' || a.agreement_status === 'both-accepted') return 3
  if (a.owner_decision === 'accept') return 2
  return 1
}

const readCookie = (name) => {
  const value = `; ${document.cookie}`
  const parts = value.split(`; ${name}=`)
  if (parts.length === 2) return parts.pop().split(';').shift()
  return null
}

const Button = ({ onClick, disabled, tone = 'primary', children }) => (
  <button
    onClick={onClick}
    disabled={disabled}
    className={`px-5 py-2.5 rounded-lg text-sm font-medium transition disabled:opacity-50 ${
      tone === 'primary'
        ? 'bg-fp-amber text-fp-dark hover:bg-fp-cyan'
        : tone === 'danger'
          ? 'bg-fp-dark-100 border border-fp-magenta/50 text-fp-magenta-50 hover:bg-fp-magenta-200 hover:text-white'
          : 'bg-fp-dark-100 border border-fp-cyan/30 text-fp-silver hover:border-fp-cyan'
    }`}
  >
    {children}
  </button>
)

const CANCEL_CLASS_TEXT = { free: 'rechtzeitig', late: 'kurzfristig', after_start: 'nach Beginn' }
const deTime = (v) => {
  const d = new Date(v)
  return isNaN(d) ? '' : d.toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) + ' Uhr'
}

function AgreementStatusPanel({ agreement, side, otherName, busy, onDecision, onDelete, confirmCandidates = [], isPlace = false, onChanged, otherProfilePath }) {
  const apiUrl = useContext(ApiUrlContext)
  const [policy, setPolicy] = useState(null)
  const [showConfirm, setShowConfirm] = useState(false)
  const [showCancel, setShowCancel] = useState(false)
  const [showDiscount, setShowDiscount] = useState(false)
  const [showReport, setShowReport] = useState(false)
  const [showTerms, setShowTerms] = useState(false)   // Annehmen: Wert + Kaution festhalten (Paket 3, B4)
  const [handoverBusy, setHandoverBusy] = useState(false)
  const a = agreement
  const confirmedState = a && ['both-accepted', 'active'].includes(a.agreement_status)
  const preConfirm = a && a.agreement_status === 'in-progress'

  // Regeln laden: für bestätigte die festgeschriebene Frist, vorher die Vorschau
  useEffect(() => {
    if (!a?.id || !(confirmedState || preConfirm)) { setPolicy(null); return undefined }
    let cancelled = false
    fetch(`${apiUrl}rental/policy?ids=${a.id}`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (!cancelled) setPolicy(d) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [apiUrl, a?.id, a?.agreement_status, a?.rental_start_date, a?.rental_end_date, a?.cancel_deadline_at, a?.discount_percent, a?.discount_cents, a?.owner_decision, a?.terms_set_at, confirmedState, preConfirm])

  if (!a) return null
  const graceEnd = a.confirmed_at && policy ? new Date(new Date(a.confirmed_at).getTime() + (policy.grace_minutes || 30) * 60000) : null
  const graceUntil = graceEnd && cancelClass({ confirmed_at: a.confirmed_at }, policy) === 'free' && policy.deadline_passed ? graceEnd : null

  // code: Übergabe-Code der Mieter:in (Paket 3, B6) -- freiwillig; nur Text zählt (ein Klick reicht sonst das Ereignis durch)
  const confirmHandover = async (code) => {
    const given = typeof code === 'string' ? code : ''
    setHandoverBusy(true)
    try {
      const r = await fetch(`${apiUrl}rental/agreements/${a.id}/handover`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': readCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify(given ? { code: given } : {}),
      })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) {
        const left = typeof data.tries_left === 'number' && data.tries_left > 0 ? ` Noch ${data.tries_left} ${data.tries_left === 1 ? 'Versuch' : 'Versuche'}.` : ''
        toast.error((data.error || 'Das hat nicht geklappt') + left, { autoClose: 5000 })
        return
      }
      toast.success(data.handover_verified ? '📦 Übergabe mit Code bestätigt' : '📦 Übergabe bestätigt', { autoClose: 4000 })
      onChanged && onChanged()
    } finally {
      setHandoverBusy(false)
    }
  }

  const other = otherName || (side === 'owner' ? 'Die anfragende Person' : 'Die verleihende Person')
  const declined = /DECLINED|Declined/.test(a.agreement_status || '')
  const cancelled = a.agreement_status === 'cancelled'
  const expired = a.agreement_status === 'expired'   // Anfrage ohne Antwort abgelaufen (F238, core/request_expiry.py)
  const returnStarted = a.user_return_confirmed || a.owner_return_confirmed
  let icon = Clock
  let title = ''
  let text = ''
  let actions = null
  let extra = null   // Karte unter den Knöpfen: Übergabe-Code (Mieter:in), überfällige Rückgabe

  if (cancelled) {
    icon = Ban
    const byMe = a.cancelled_by === side
    title = 'Abgesagt'
    text = (byMe ? 'Du hast' : `${other} hat`) + ` die Ausleihe am ${deTime(a.cancelled_at)} ${CANCEL_CLASS_TEXT[a.cancel_class] || ''} abgesagt.`
    if (a.no_show_of) {
      text += a.no_show_of === side ? ` Grund laut ${other}: Du bist nicht erschienen. Stimmt das nicht? Nutze unten „Widersprechen“.` : ` Grund: ${other} ist nicht erschienen.`
    } else if (a.cancel_reason) {
      text += ` Grund: „${a.cancel_reason}“`
    }
  } else if (declined) {
    icon = XCircle
    title = a.agreement_status.startsWith('Owner') ? 'Abgelehnt' : 'Abgesagt'
    text = side === 'owner'
      ? (a.agreement_status.startsWith('Owner') ? 'Du hast diese Anfrage abgelehnt.' : `${other} hat die Anfrage zurückgezogen.`)
      : (a.agreement_status.startsWith('Owner') ? `${other} kann nicht verleihen. Schau nach einer Alternative.` : 'Du hast die Anfrage zurückgezogen.')
    actions = <Button tone="danger" onClick={onDelete} disabled={busy}>Aus der Liste löschen</Button>
  } else if (expired) {
    icon = Clock
    title = 'Anfrage abgelaufen'
    text = a.owner_decision === 'accept'
      ? (side === 'user' ? 'Du hast die Zusage nicht rechtzeitig bestätigt. Du kannst neu anfragen.' : `${other} hat deine Zusage nicht rechtzeitig bestätigt.`)
      : (side === 'owner' ? 'Diese Anfrage wurde nicht rechtzeitig beantwortet und ist abgelaufen.' : `${other} hat nicht rechtzeitig geantwortet. Schau nach einer Alternative oder frag später noch einmal an.`)
    actions = <Button tone="danger" onClick={onDelete} disabled={busy}>Aus der Liste löschen</Button>
  } else if (a.agreement_status === 'completed') {
    icon = CheckCircle2
    title = 'Abgeschlossen'
    text = 'Die Ausleihe ist zurückgegeben. Bewertet euch jetzt gegenseitig.'
  } else if (a.agreement_status === 'active' && !a.handed_over_at && !returnStarted) {
    icon = PackageCheck
    title = 'Ausleihe bestätigt – Übergabe steht an'
    text = isPlace
      ? (side === 'owner'
        ? `Wenn ${other} vor Ort ist und Zugang hat (z. B. Schlüssel), bestätige die Übergabe.`
        : 'Wenn du vor Ort bist und Zugang hast, bestätige die Übergabe. Prüfe dabei den Zustand und mach Fotos.')
      : side === 'owner'
        ? `Wenn ${other} das Equipment abgeholt hat (oder du es gebracht hast), bestätige die Übergabe.`
        : 'Wenn du das Equipment abgeholt oder bekommen hast, bestätige die Übergabe. Prüfe dabei den Zustand und mach Fotos.'
    actions = (
      <>
        {side === 'owner'
          ? <HandoverCodeInput onSubmit={confirmHandover} busy={busy || handoverBusy} other={other} />
          : <Button onClick={() => confirmHandover()} disabled={busy || handoverBusy}>Erhalten</Button>}
        <Button tone="danger" onClick={() => setShowCancel(true)} disabled={busy}>Ausleihe absagen</Button>
      </>
    )
    if (side === 'user') extra = <HandoverCodeCard agreement={a} />
  } else if (a.agreement_status === 'active') {
    icon = PackageCheck
    title = a.handed_over_at ? (a.handover_verified ? 'Übergabe mit Code bestätigt – Ausleihe läuft' : 'Übergabe erledigt – Ausleihe läuft') : 'Ausleihe bestätigt'
    const mine = side === 'owner' ? a.owner_return_confirmed : a.user_return_confirmed
    const theirs = side === 'owner' ? a.user_return_confirmed : a.owner_return_confirmed
    const end = new Date(String(a.rental_end_date || '').slice(0, 10))
    const overdue = !isNaN(end) && end <= new Date()
    text = mine
      ? `Du hast die Rückgabe bestätigt – jetzt fehlt noch ${other}.`
      : theirs
        ? `${other} hat die Rückgabe bestätigt. Bitte bestätige sie unten auch.`
        : overdue
          ? 'Der letzte Ausleihtag ist erreicht. Ist alles zurück? Dann bestätige die Rückgabe unten – ihr beide müsst bestätigen.'
          : 'Nach der Rückgabe bestätigt ihr sie beide unten. Früher oder später zurückgeben? Schlag unten eine Änderung vor.'
    actions = null
    extra = <OverdueBox agreement={a} side={side} other={other} onChanged={onChanged} />
  } else if (a.agreement_status === 'both-accepted') {
    icon = Handshake
    title = 'Beide haben zugesagt'
    text = side === 'owner'
      ? `${other} schließt die Ausleihe gerade im Anfrage-Korb ab.`
      : 'Schließe die Ausleihe jetzt im Anfrage-Korb ab.'
    actions = (
      <>
        {side === 'user' && <Link to="/cart" className="px-5 py-2.5 rounded-lg text-sm font-medium bg-fp-amber text-fp-dark hover:bg-fp-cyan">Zum Anfrage-Korb</Link>}
        <Button tone="danger" onClick={() => setShowCancel(true)} disabled={busy}>Ausleihe absagen</Button>
      </>
    )
  } else if (a.owner_decision !== 'accept') {
    title = side === 'owner' ? 'Neue Anfrage' : 'Wartet auf Antwort'
    text = side === 'owner'
      ? `${other} möchte das ausleihen. Passt der Zeitraum?`
      : `${other} hat deine Anfrage noch nicht beantwortet. Du bekommst Bescheid (Glocke und – falls eingestellt – E-Mail).`
    actions = side === 'owner'
      ? <>
          <Button onClick={() => setShowTerms(true)} disabled={busy}>Annehmen</Button>
          <Button tone="danger" onClick={() => onDecision('decline')} disabled={busy}>Ablehnen</Button>
        </>
      : <Button tone="danger" onClick={onDelete} disabled={busy}>Anfrage zurückziehen</Button>
  } else {
    icon = Handshake
    title = side === 'owner' ? 'Angenommen – wartet auf Bestätigung' : `${other} hat angenommen!`
    text = side === 'owner'
      ? `${other} muss die Ausleihe noch verbindlich bestätigen. Du bekommst Bescheid.`
      : 'Prüfe die Übersicht mit den Absage-Regeln und bestätige dann verbindlich. Oder sag ab, falls es doch nicht mehr passt.'
    actions = side === 'owner'
      ? <Button tone="danger" onClick={() => onDecision('decline')} disabled={busy}>Doch ablehnen</Button>
      : <>
          <Button onClick={() => setShowConfirm(true)} disabled={busy}>
            {confirmCandidates.length > 1 ? `Übersicht & bestätigen (${confirmCandidates.length} Teile)` : 'Übersicht & bestätigen'}
          </Button>
          <Button tone="danger" onClick={() => onDecision('decline')} disabled={busy}>Absagen</Button>
        </>
  }

  const Icon = icon
  const step = stepOf(a)
  const stopped = declined || cancelled || expired
  return (
    <div className="mt-6 bg-fp-dark-50 rounded-lg border border-fp-cyan/30 p-5">
      <p className="text-xs uppercase tracking-wide text-fp-silver/60 mb-3">Stand der Ausleihe</p>
      {!stopped && (
        <>
          <ol className="flex items-center gap-1 mb-4" aria-label="Fortschritt">
            {STEPS.map((label, i) => (
              <li key={label} className="flex-1">
                <div className={`ck-schritt ${i < step - 1 ? 'ck-fertig' : i === step - 1 ? 'ck-jetzt' : ''} h-1.5 rounded-full ${i < step ? 'bg-fp-cyan' : 'bg-fp-dark-100'}`} />
                {/* Handy: fuenf Beschriftungen passen nicht nebeneinander (wurden abgeschnitten) -> Zeile darunter */}
                <span className={`hidden sm:block mt-1 text-[11px] ${i < step ? 'text-fp-cyan' : 'text-fp-silver/55'}`}>{label}</span>
              </li>
            ))}
          </ol>
          <p className="sm:hidden -mt-2 mb-4 text-xs text-fp-cyan">Schritt {Math.max(step, 1)} von {STEPS.length}: {STEPS[Math.max(step, 1) - 1]}</p>
        </>
      )}
      <div className="flex items-start gap-3">
        <Icon className={`w-6 h-6 shrink-0 ${stopped ? 'text-fp-magenta-50' : 'text-fp-cyan'}`} />
        <div>
          <h2 className="text-fp-silver font-semibold">{title}</h2>
          <p className="text-fp-silver/70 text-sm mt-1">{text}</p>
        </div>
      </div>
      {/* Vertrauens-Zeile fuer Verleihende, bevor sie entscheiden (2026-11-07) */}
      {side === 'owner' && a.agreement_status === 'in-progress' && a.owner_decision !== 'accept' && (
        <TrustChips kind="user" id={a.user_id} name={other} />
      )}
      {actions && <div className="flex flex-wrap gap-3 mt-4">{actions}</div>}
      {extra}

      {policy && (policy.base_price_cents > 0 || policy.discount_cents > 0) && !stopped && (
        <div className="mt-4 rounded-lg border border-fp-cyan/20 bg-fp-dark p-3 text-sm text-fp-silver/80 flex flex-wrap items-center justify-between gap-2">
          <span>
            Miete: {policy.discount_cents > 0 ? <>
              <s className="text-fp-silver/55">{formatCents(policy.base_price_cents)}</s>{' '}
              <strong className="text-fp-silver">{formatCents(policy.total_price_cents)}</strong>
              <span className="ml-2 text-fp-amber">🎁 {policy.discounts?.[0]?.label || 'Rabatt'} (−{formatCents(policy.discount_cents)})</span>
            </> : <strong className="text-fp-silver">{formatCents(policy.total_price_cents)}</strong>}
          </span>
          {side === 'owner' && ['in-progress', 'both-accepted', 'active'].includes(a.agreement_status) && !returnStarted && policy.base_price_cents > 0 && (
            <button type="button" onClick={() => setShowDiscount(true)} className="text-fp-amber hover:text-fp-cyan text-sm">🎁 Rabatt geben</button>
          )}
        </div>
      )}
      {!stopped && <TermsLine policy={policy} agreement={a} side={side} otherName={otherName} isPlace={isPlace} onChanged={onChanged} className="mt-3" />}

      {/* In den ersten Minuten nach dem Bestätigen ist Absagen immer kostenlos (wie CancelDialog.cancelClass) -- vorher stand dort
          schon „zählt als kurzfristig“ (28.11.2026). Beim nächsten Neuzeichnen nach Ablauf verschwindet der Hinweis. */}
      {/* Handy (2026-10-17, CREWKIT_PROJEKTAUFBAU.md 21): Nebeninfos eingeklappt mit Zusammenfassung, am Laptop
          unveraendert. Vor dem verbindlichen Bestaetigen bleiben die Regeln offen -- dort muss man sie lesen. */}
      {policy && confirmedState && !returnStarted && !a.handed_over_at && (
        <MobileSection title="Absage-Regeln"
          summary={graceUntil ? `Kostenlos absagen noch bis ${graceUntil.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })} Uhr`
            : policy.deadline_passed ? 'Kostenlose Frist vorbei – Absage zählt als kurzfristig' : `Kostenlos absagen bis ${formatDeadline(policy.deadline) || '–'}`}>
          <div className="mt-4"><PolicyBox policy={policy} confirmed compact graceUntil={graceUntil} title="Absage-Regeln dieser Ausleihe" /></div>
        </MobileSection>
      )}
      {policy && preConfirm && (
        <MobileSection title="Absage-Regeln nach dem Bestätigen" summary="Bitte vor dem Bestätigen lesen" defaultOpen={side === 'user' && a.owner_decision === 'accept'}>
          <div className="mt-4"><PolicyBox policy={policy} compact title="Wenn die Ausleihe bestätigt ist" /></div>
        </MobileSection>
      )}

      {/* Verantwortung in der Crew bei Projekt-Ausleihen (2026-10-06) */}
      {!declined && <AgreementResponsibilityBox agreementId={a.id} />}

      {/* Bekannte Schäden + „Vorschaden melden“ (2026-10-06, Vorbild MILES) */}
      {!declined && !isPlace && (a.cart_item?.equipment?.id || a.cart_item?.equipment_id) && (
        <MobileSection title="Bekannte Schäden" summary="Ansehen · Vorschaden melden">
          <AgreementDamages agreementId={a.id} side={side} equipmentId={a.cart_item?.equipment?.id || a.cart_item?.equipment_id}
            quantity={a.cart_item?.quantity || 1} onChanged={onChanged} />
        </MobileSection>
      )}

      {!stopped && <ChangePanel agreement={a} side={side} otherName={otherName} isPlace={isPlace} onChanged={onChanged} />}

      <ReliabilityNotePanel agreement={a} side={side} otherName={otherName} onChanged={onChanged} />

      <MobileSection title={`Über ${otherName || (side === 'owner' ? 'die Mieter:in' : 'die Verleiher:in')}`} summary="Profil · Zuverlässigkeit">
      <div className="mt-4">
        {otherProfilePath && (
          <Link to={otherProfilePath} className="mb-2 inline-block text-xs text-fp-cyan hover:text-fp-amber">Profil von {otherName || (side === 'owner' ? 'der Mieter:in' : 'der Verleiher:in')} ansehen →</Link>
        )}
        <ReliabilityChips kind={side === 'owner' ? 'user' : 'owner'} id={side === 'owner' ? a.user_id : a.owner_id}
          as={side === 'owner' ? 'renter' : 'owner'} title={`Zuverlässigkeit von ${otherName || (side === 'owner' ? 'der Mieter:in' : 'der Verleiher:in')}`} />
      </div>
      </MobileSection>

      <MobileSection title="Hilfe & Hinweise" summary={!stopped && a.agreement_status !== 'completed' ? 'Problem melden · Zahlung in der Beta' : 'Problem melden'}>
      <div className="mt-4">
        <button type="button" onClick={() => setShowReport(true)}
          className="inline-flex items-center gap-1 text-xs text-fp-silver/60 hover:text-fp-magenta-50">
          <Flag className="w-3.5 h-3.5" /> Problem mit dieser Ausleihe melden (Support)
        </button>
      </div>

      {!stopped && a.agreement_status !== 'completed' && (
        <p className="flex items-start gap-2 text-xs text-fp-silver/60 mt-4">
          <Info className="w-4 h-4 shrink-0" />
          <span>Keine Online-Zahlung: Miete und Kaution klärt ihr direkt – am besten schriftlich hier in den Kommentaren.</span>
        </p>
      )}
      </MobileSection>
      {showReport && <ReportModal reportType="rental" targetId={a.id} targetName="Ausleihe" onClose={() => setShowReport(false)} />}

      {showConfirm && (
        <ConfirmOverviewModal candidates={confirmCandidates.length ? confirmCandidates : [{ id: a.id, name: 'Ausleihe', start: a.rental_start_date, end: a.rental_end_date, quantity: a.cart_item?.quantity || 1 }]}
          ownerName={otherName} onClose={() => setShowConfirm(false)} onDone={onChanged} />
      )}
      {showTerms && (
        <AcceptTermsDialog policy={policy} isPlace={isPlace} busy={busy}
          onClose={() => setShowTerms(false)} onConfirm={(terms) => { setShowTerms(false); onDecision('accept', terms) }} />
      )}
      {showDiscount && (
        <DiscountDialog agreementId={a.id} basePriceCents={policy?.base_price_cents || 0} otherName={otherName}
          onClose={() => setShowDiscount(false)} onDone={onChanged} />
      )}
      {showCancel && (
        <CancelDialog agreement={a} policy={policy} otherName={otherName} onClose={() => setShowCancel(false)} onDone={onChanged} />
      )}
    </div>
  )
}

export default AgreementStatusPanel
