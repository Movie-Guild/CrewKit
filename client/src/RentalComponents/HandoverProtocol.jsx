import React, { useContext, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import { ArrowLeft, Printer } from 'lucide-react'
import ApiUrlContext from '../Api'
import LoadingPage from '../ExtraPageComponents/LoadingPage'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { DEFAULT_CHECKLIST_ITEMS, PLACE_CHECKLIST_ITEMS } from './ConditionReportSection'
import { imgProps, SIZES } from '../utils/images'
import { statusLabel } from '../utils/agreementLabels'
import { shortPersonName } from '../utils/names'

// Übergabeprotokoll als Druckseite (2026-11-04, Fahrplan I24). Kein neuer Server-Weg: die Ausleihe kommt aus der
// Sitzung (wie auf der Ausleih-Seite), die Zustandsberichte aus GET /rental/agreements/<id>/condition-reports
// (nur die beiden Seiten). Gedruckt wird über den Druck-Dialog des Browsers ("Als PDF speichern" geht dort auch).
// Gibt es für Abholung/Rückgabe noch keinen Bericht, steht eine leere Checkliste zum Ausfüllen von Hand da.
// Datenschutz: die eigene Person mit vollem Namen, die Gegenseite nur "Vorname N." -- keine Adresse, Telefonnummer, E-Mail.

const PRINT_CSS = `
@media print {
  @page { margin: 14mm; }
  body * { visibility: hidden !important; }
  .protokoll, .protokoll * { visibility: visible !important; }
  .protokoll { position: absolute; left: 0; top: 0; width: 100%; box-shadow: none !important; border: 0 !important; padding: 0 !important; }
  .protokoll .no-print { display: none !important; }
  .protokoll .keep { break-inside: avoid; }
  body { background: #fff !important; }
}`

const STATUS_TEXT = { pending: 'noch nicht bestätigt', confirmed: 'von der Gegenseite bestätigt', disputed: 'angefochten' }

const dayText = (value) => {
    const iso = String(value || '').slice(0, 10)
    const date = new Date(`${iso}T00:00:00`)
    return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' })
}

// Gelöschte Konten heißen auf dem Server "Gelöschter …" (core/account_deletion.py, anonymize_account; print_page_check hält beides gleich)
const DELETED_FIRST_NAME = 'Gelöschter'
const gone = (person) => !person || person.firstName === DELETED_FIRST_NAME
const fullName = (person) => (gone(person) ? 'gelöschtes Konto' : `${person.firstName || ''} ${person.lastName || ''}`.trim())
const shortName = (person) => (gone(person) ? 'gelöschtes Konto' : shortPersonName(person.firstName, person.lastName))

// Ausleihe aus der Sitzung suchen: zuerst als Mietende:r (Warenkorb), dann bei den Anfragen für die eigenen Anzeigen.
function findEntry(currentUser, role, id) {
    for (const cart of currentUser?.cart || []) {
        for (const item of cart.cart_item || []) {
            const agreement = (item.agreements || []).find(a => String(a.id) === id)
            if (agreement) {
                return {
                    agreement, side: 'user', me: currentUser, other: item.equipment?.owner, equipment: item.equipment, quantity: item.quantity,
                }
            }
        }
    }
    const incoming = role === 'owner' ? currentUser?.agreements : currentUser?.incoming_agreements
    const agreement = (incoming || []).find(a => String(a.id) === id && a.cart_item?.equipment)
    if (agreement) {
        return {
            agreement, side: 'owner', me: currentUser, other: agreement.cart_item.cart?.user, equipment: agreement.cart_item.equipment, quantity: agreement.cart_item.quantity,
        }
    }
    return null
}

function Line({ label, children }) {
    return (
        <div className="flex gap-2 border-b border-gray-300 py-1 text-sm">
            <span className="w-40 shrink-0 text-gray-600">{label}</span>
            <span className="font-medium">{children}</span>
        </div>
    )
}

function PhaseBlock({ title, report, items, mine, purged }) {
    return (
        <section className="keep mt-6">
            <h2 className="border-b-2 border-black pb-1 text-base font-bold">{title}</h2>
            {report ? (
                <p className="mt-1 text-xs text-gray-600">
                    Digital festgehalten von {report.created_by === mine ? 'mir' : 'der Gegenseite'} am {dayText(report.created_at)} – {STATUS_TEXT[report.status] || report.status}
                </p>
            ) : purged ? (
                <p className="mt-1 text-xs text-gray-600">Der digitale Bericht und die Fotos wurden nach der Aufbewahrungsfrist gelöscht.</p>
            ) : (
                <p className="mt-1 text-xs text-gray-600">Noch kein digitaler Bericht – bitte vor Ort von Hand ausfüllen.</p>
            )}
            <table className="mt-2 w-full text-sm">
                <thead>
                    <tr className="text-left text-xs text-gray-600">
                        <th className="py-1 font-normal">Punkt</th>
                        <th className="w-24 py-1 text-center font-normal">in Ordnung</th>
                        <th className="w-24 py-1 text-center font-normal">Mangel</th>
                    </tr>
                </thead>
                <tbody>
                    {(report && Array.isArray(report.checklist) && report.checklist.length > 0
                        ? report.checklist.map(item => ({ label: item.label, state: item.checked ? 'ok' : 'bad' }))
                        : items.map(label => ({ label, state: null }))
                    ).map((row, index) => (
                        <tr key={index} className="border-t border-gray-300">
                            <td className="py-1.5 pr-2">{row.label}</td>
                            <td className="py-1.5 text-center" aria-label={row.state === 'ok' ? 'in Ordnung' : undefined}>{row.state === 'ok' ? '☒' : '☐'}</td>
                            <td className="py-1.5 text-center" aria-label={row.state === 'bad' ? 'Mangel' : undefined}>{row.state === 'bad' ? '☒' : '☐'}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
            <div className="mt-2 text-sm">
                <p className="text-xs text-gray-600">Bemerkungen / Mängel</p>
                {report?.notes
                    ? <p className="whitespace-pre-wrap">{report.notes}</p>
                    : <div className="space-y-5 pt-4"><div className="border-b border-gray-400" /><div className="border-b border-gray-400" /></div>}
                {report?.status === 'disputed' && report.dispute_notes && (
                    <p className="mt-1 whitespace-pre-wrap">Einwand: {report.dispute_notes}</p>
                )}
            </div>
            {report && Array.isArray(report.photos) && report.photos.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-2">
                    {report.photos.map(photo => (
                        <img key={photo.id} {...imgProps(photo.image_url, SIZES.thumb, { lazy: false })} alt={photo.caption || 'Foto zum Zustand'}
                            className="h-24 w-24 rounded border border-gray-400 object-cover" />
                    ))}
                </div>
            )}
        </section>
    )
}

function HandoverProtocol() {
    const apiUrl = useContext(ApiUrlContext)
    const { currentUser, role, checkSession } = UserSessionContext()
    const { rental_agreement_id } = useParams()
    const [reports, setReports] = useState(null)
    const [sessionFresh, setSessionFresh] = useState(false)

    // Frisch laden wie auf der Ausleih-Seite (Links aus E-Mail/Glocke zeigen oft eine NEUERE Ausleihe als die Sitzung kennt)
    useEffect(() => {
        Promise.resolve(checkSession()).finally(() => setSessionFresh(true))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur beim Öffnen bzw. bei anderer Ausleihe
    }, [rental_agreement_id])

    const entry = useMemo(() => findEntry(currentUser, role, rental_agreement_id), [currentUser, role, rental_agreement_id])
    const found = Boolean(entry)

    // Berichte nur holen, wenn die Ausleihe zum eigenen Konto gehört (sonst ein unnötiger 403)
    useEffect(() => {
        if (!sessionFresh || !found) return undefined
        let cancelled = false
        setReports(null)   // andere Ausleihe geöffnet: alte Berichte nicht stehen lassen
        fetch(`${apiUrl}rental/agreements/${rental_agreement_id}/condition-reports`, { credentials: 'include' })
            .then(r => (r.ok ? r.json() : []))
            .then(data => { if (!cancelled) setReports(Array.isArray(data) ? data : []) })
            .catch(() => { if (!cancelled) setReports([]) })
        return () => { cancelled = true }
    }, [apiUrl, rental_agreement_id, sessionFresh, found])

    if (!sessionFresh || (found && reports === null)) return <LoadingPage loadDetails="Übergabeprotokoll" />
    if (!entry) {
        return (
            <div className="mx-auto max-w-xl px-4 py-16 text-center text-fp-silver">
                <h1 className="ck-pixelschrift mb-2 text-xl font-bold">Ausleihe nicht gefunden</h1>
                <p className="mb-6 text-fp-silver/70">Diese Ausleihe gibt es nicht, oder sie gehört nicht zu deinem Konto.</p>
                <Link to="/dashboard" className="text-fp-cyan underline">Zurück zum Dashboard</Link>
            </div>
        )
    }

    const { agreement, side, me, other, equipment, quantity } = entry
    const isPlace = ['location', 'studio'].includes(equipment?.listing_type)
    const items = isPlace ? PLACE_CHECKLIST_ITEMS : DEFAULT_CHECKLIST_ITEMS
    const phaseTitle = isPlace ? { pickup: 'Zu Beginn der Nutzung', return: 'Am Ende der Nutzung' } : { pickup: 'Bei der Abholung', return: 'Bei der Rückgabe' }
    // Der jeweils jüngste Bericht je Phase zählt (die Liste kommt aufsteigend nach Datum)
    const latest = (phase) => [...reports].reverse().find(r => r.phase === phase)
    const renter = side === 'user' ? me : other
    const lender = side === 'user' ? other : me
    const place = [equipment?.postal_code, equipment?.city].filter(Boolean).join(' ')
    const money = (cents) => `${(cents / 100).toLocaleString('de-DE', { minimumFractionDigits: 2 })} €`
    // Paket 3, B4: vereinbarter Wert und vereinbarte Kaution (beim Zusagen festgehalten, von der Mieter:in quittiert) gehen vor der alten Kautions-Spalte
    const agreedValue = agreement.agreed_value_cents != null ? money(agreement.agreed_value_cents) : null
    const deposit = agreement.agreed_deposit_cents != null
        ? (agreement.agreed_deposit_cents > 0 ? money(agreement.agreed_deposit_cents) : 'keine')
        : (Number(agreement.deposit_amount_cents) > 0 ? money(agreement.deposit_amount_cents) : null)
    const printedOn = new Date().toLocaleDateString('de-DE')
    const purged = Boolean(agreement.content_purged_at)

    return (
        <div className="mx-auto w-full max-w-3xl px-3 py-4 md:py-8">
            <style>{PRINT_CSS}</style>
            <div className="no-print mb-3 flex flex-wrap items-center gap-2">
                <Link to={`/handle/agreements/${agreement.id}`} className="inline-flex items-center gap-1.5 rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-sm text-fp-cyan hover:bg-fp-cyan/10">
                    <ArrowLeft className="h-4 w-4" /> Zurück zur Ausleihe
                </Link>
                <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-1.5 rounded-lg bg-fp-cyan px-3 py-1.5 text-sm font-semibold text-fp-dark hover:bg-fp-amber">
                    <Printer className="h-4 w-4" /> Drucken / PDF
                </button>
            </div>

            <article className="protokoll rounded-lg bg-white p-5 text-black shadow md:p-8">
                <h1 className="ck-pixelschrift text-2xl font-bold">Übergabeprotokoll</h1>
                <p className="text-xs text-gray-600">CrewKit · Ausleihe Nr. {agreement.id} · gedruckt am {printedOn}</p>

                <div className="mt-4">
                    <Line label={isPlace ? 'Ort / Drehort' : 'Gegenstand'}>{equipment?.name || 'gelöschte Anzeige'}{!isPlace && quantity > 1 ? ` (${quantity} Stück)` : ''}</Line>
                    <Line label="Stand der Ausleihe">{statusLabel(agreement.agreement_status, agreement.owner_decision)}</Line>
                    <Line label="Zeitraum">{dayText(agreement.rental_start_date)}{agreement.rental_end_date && agreement.rental_end_date !== agreement.rental_start_date ? ` bis ${dayText(agreement.rental_end_date)}` : ''}</Line>
                    <Line label={isPlace ? 'Verleihende Seite' : 'Verleiher:in'}>{side === 'owner' ? fullName(lender) : shortName(lender)}</Line>
                    <Line label={isPlace ? 'Nutzende Seite' : 'Ausleiher:in'}>{side === 'user' ? fullName(renter) : shortName(renter)}</Line>
                    {agreement.delivery
                        ? <Line label="Lieferung">Der Gegenstand wird geliefert.</Line>
                        : place && <Line label={isPlace ? 'Ort' : 'Abholort'}>{place} <span className="font-normal text-gray-600">(genaue Adresse steht in der Ausleihe)</span></Line>}
                    {!isPlace && equipment?.serial_number && <Line label="Seriennummer">{equipment.serial_number}</Line>}
                    {agreedValue && <Line label="Vereinbarter Wert">{agreedValue}</Line>}
                    {deposit && <Line label="Kaution">{deposit}</Line>}
                    {agreement.handed_over_at && <Line label="Übergabe">{dayText(agreement.handed_over_at)}{agreement.handover_verified ? ' – mit Übergabe-Code bestätigt' : ''}</Line>}
                </div>

                <PhaseBlock title={phaseTitle.pickup} report={latest('pickup')} items={items} mine={side} purged={purged} />
                <PhaseBlock title={phaseTitle.return} report={latest('return')} items={items} mine={side} purged={purged} />

                <section className="keep mt-8 grid grid-cols-2 gap-8 text-sm">
                    {[{ title: isPlace ? 'Verleihende Seite' : 'Verleiher:in', name: side === 'owner' ? fullName(lender) : shortName(lender) },
                      { title: isPlace ? 'Nutzende Seite' : 'Ausleiher:in', name: side === 'user' ? fullName(renter) : shortName(renter) }].map(party => (
                        <div key={party.title}>
                            <div className="h-14 border-b border-black" />
                            <p className="mt-1 font-medium">{party.name}</p>
                            <p className="text-xs text-gray-600">{party.title} · Ort, Datum, Unterschrift</p>
                        </div>
                    ))}
                </section>

                <p className="mt-6 text-xs text-gray-600">
                    Die digitalen Zustandsberichte und alle Fotos stehen weiter in der Ausleihe auf CrewKit. Dieses Blatt ersetzt keine Absprache zwischen euch beiden.
                </p>
            </article>
        </div>
    )
}

export default HandoverProtocol
