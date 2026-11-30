import React, { useContext, useEffect, useState } from "react"
import { Link } from "react-router"
import { uploadImage } from "../CloudComponents/uploadImage"
import { UserSessionContext } from "../UserComponents/SessionContext"
import ApiUrlContext from "../Api"
import { toast } from 'react-toastify'
import { getCookie } from '../utils/apiRequest'
import { imgProps, SIZES } from '../utils/images'

// Hoechstens 10 Fotos pro Zustandsbericht (2026-10-16): Die Upload-Grenze liegt bei 20 Bildern pro Stunde --
// vorher brach ein Bericht mit vielen Fotos mittendrin ab, und die schon hochgeladenen Bilder blieben liegen.
const MAX_REPORT_PHOTOS = 10

export const DEFAULT_CHECKLIST_ITEMS = [
    'Äußerlich unbeschädigt',
    'Alle Zubehörteile vollständig',
    'Funktioniert einwandfrei',
    'Akku/Batterie enthalten (falls zutreffend)',
]
// Drehorte/Studios: kein Zubehör/Akku, dafür Räume, Einrichtung, Zugang
export const PLACE_CHECKLIST_ITEMS = [
    'Räume/Fläche sauber und unbeschädigt',
    'Einrichtung vollständig an ihrem Platz',
    'Strom, Licht und Wasser funktionieren (falls zutreffend)',
    'Schlüssel/Zugang übergeben',
]

const PHASE_LABELS = { pickup: 'Abholung', return: 'Rückgabe' }
const PLACE_PHASE_LABELS = { pickup: 'Beginn', return: 'Ende' }
const STATUS_LABELS = { pending: 'Ausstehend', confirmed: 'Bestätigt', disputed: 'Angefochten' }
const STATUS_COLORS = {
    pending: 'text-fp-amber border-fp-amber/40 bg-fp-amber/10',
    confirmed: 'text-green-400 border-green-400/40 bg-green-400/10',
    disputed: 'text-fp-magenta-50 border-fp-magenta/40 bg-fp-magenta/10',
}

// Zustandsdokumentation (Etappe E): Beide Seiten koennen bei Abholung und
// Rueckgabe den Zustand des Equipments per Checkliste + Fotos festhalten.
// Die jeweils andere Seite bestaetigt oder ficht den Bericht an. Dient als
// Beweismittel bei Streitfaellen (z.B. rund um eine Schadensmeldung).
function ConditionReportSection({ agreement, side, isPlace = false, serialNumber = '', onWaiting }) {
    const apiUrl = useContext(ApiUrlContext)
    const { role: loginRole } = UserSessionContext()
    // Seite pro Vereinbarung (siehe RentalAgreementDisplay) statt Login-Rolle -- Shadow-Owner
    const role = side || loginRole

    const [reports, setReports] = useState([])
    const [loading, setLoading] = useState(true)
    const [showForm, setShowForm] = useState(false)
    const [phase, setPhase] = useState('pickup')
    const checklistItems = isPlace ? PLACE_CHECKLIST_ITEMS : DEFAULT_CHECKLIST_ITEMS
    const phaseLabels = isPlace ? PLACE_PHASE_LABELS : PHASE_LABELS
    // Keine Vorauswahl (28.11.2026, fairer): jeder Punkt wird bewusst mit Ja oder Nein beantwortet; Unbeantwortetes
    // (z. B. „falls zutreffend“) kommt nicht in den Bericht. Vorher waren alle Häkchen gesetzt -- man bestätigte leicht ungeprüft.
    const [checklist, setChecklist] = useState(
        checklistItems.map(label => ({ label, checked: null }))
    )
    const [notes, setNotes] = useState("")
    const [photoFiles, setPhotoFiles] = useState([])
    const [isSubmitting, setIsSubmitting] = useState(false)
    const [disputeOpenFor, setDisputeOpenFor] = useState(null)
    const [disputeNotes, setDisputeNotes] = useState("")

    const fetchReports = () => {
        if (!agreement?.id) return
        fetch(`${apiUrl}rental/agreements/${agreement.id}/condition-reports`, {
            credentials: 'include',
        })
            .then(r => r.ok ? r.json() : [])
            .then(data => setReports(Array.isArray(data) ? data : []))
            .catch(() => setReports([]))
            .finally(() => setLoading(false))
    }

    useEffect(() => {
        setLoading(true)
        fetchReports()
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [agreement?.id])

    // Wie viele Berichte der Gegenseite warten auf meine Bestätigung? Für die eingeklappte Zeile am Handy (28.11.2026)
    const waiting = reports.filter(r => r.status === 'pending' && r.created_by !== role).length
    useEffect(() => { if (onWaiting) onWaiting(waiting) }, [waiting, onWaiting])

    if (!agreement || agreement.agreement_status !== 'active') {
        return null
    }

    const answerChecklistItem = (index, value) => {
        setChecklist(prev => prev.map((item, i) => i === index ? { ...item, checked: item.checked === value ? null : value } : item))
    }

    const resetForm = () => {
        setPhase('pickup')
        setChecklist(checklistItems.map(label => ({ label, checked: null })))
        setNotes("")
        setPhotoFiles([])
    }

    const handleSubmitReport = async (e) => {
        e.preventDefault()
        setIsSubmitting(true)
        try {
            const photos = []
            for (const file of photoFiles) {
                const url = await uploadImage(apiUrl, file, 'condition_report')
                photos.push({ image_url: url })
            }

            const response = await fetch(`${apiUrl}condition-reports`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-TOKEN": getCookie("csrf_access_token"),
                },
                credentials: 'include',
                body: JSON.stringify({
                    agreement_id: agreement.id,
                    phase,
                    checklist: checklist.filter(item => item.checked !== null),
                    notes,
                    photos,
                }),
            })

            if (response.ok) {
                toast.success(`📋 Zustandsbericht (${phaseLabels[phase]}) gespeichert.`, { "autoClose": 3000 })
                setShowForm(false)
                resetForm()
                fetchReports()
            } else {
                const errorData = await response.json()
                toast.error(`Fehler: ${errorData.error || 'Unbekannter Fehler'}`, { "autoClose": 3000 })
            }
        } catch (error) {
            console.error('Fetch Error:', error)
            // Upload-Fehler (z. B. Grenze erreicht, Format) mit echter Meldung -- nur bei echtem Verbindungsfehler
            // (TypeError von fetch) "Netzwerkfehler" (2026-10-16, Sicherheits-Pruefung)
            toast.error(error instanceof TypeError ? 'Netzwerkfehler beim Speichern des Zustandsberichts' : error.message, { "autoClose": 6000 })
        } finally {
            setIsSubmitting(false)
        }
    }

    const handleConfirmReport = async (reportId) => {
        try {
            const response = await fetch(`${apiUrl}condition-reports/${reportId}`, {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-TOKEN": getCookie("csrf_access_token"),
                },
                credentials: 'include',
                body: JSON.stringify({ action: 'confirm' }),
            })
            if (response.ok) {
                toast.success(`✅ Zustandsbericht bestätigt!`, { "autoClose": 3000 })
                fetchReports()
            } else {
                const errorData = await response.json()
                toast.error(`Fehler: ${errorData.error || 'Unbekannter Fehler'}`, { "autoClose": 3000 })
            }
        } catch (error) {
            console.error('Fetch Error:', error)
            toast.error('Netzwerkfehler beim Bestätigen', { "autoClose": 3000 })
        }
    }

    const handleDisputeReport = async (reportId) => {
        try {
            const response = await fetch(`${apiUrl}condition-reports/${reportId}`, {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-TOKEN": getCookie("csrf_access_token"),
                },
                credentials: 'include',
                body: JSON.stringify({ action: 'dispute', dispute_notes: disputeNotes }),
            })
            if (response.ok) {
                toast.warn(`⚠ Zustandsbericht angefochten.`, { "autoClose": 3000 })
                setDisputeOpenFor(null)
                setDisputeNotes("")
                fetchReports()
            } else {
                const errorData = await response.json()
                toast.error(`Fehler: ${errorData.error || 'Unbekannter Fehler'}`, { "autoClose": 3000 })
            }
        } catch (error) {
            console.error('Fetch Error:', error)
            toast.error('Netzwerkfehler beim Anfechten', { "autoClose": 3000 })
        }
    }

    return (
        <div className="mt-6 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-6">
            <h3 className="mb-2 text-lg font-semibold text-fp-cyan">Zustandsdokumentation</h3>
            <p className="mb-4 text-sm text-fp-silver/70">
                Haltet den Zustand zu Beginn und am Ende fest — schützt beide Seiten im Streitfall.
                {' '}<Link to={`/handle/agreements/${agreement.id}/protokoll`} className="text-fp-cyan underline hover:text-fp-cyan/80">Übergabeprotokoll drucken</Link>
            </p>

            {!loading && reports.length === 0 && (
                <p className="mb-4 text-sm text-fp-silver/60">Noch kein Zustandsbericht vorhanden.</p>
            )}

            {reports.map(report => (
                <div key={report.id} className="mb-4 rounded-lg border border-fp-cyan/10 bg-fp-dark-100 p-4">
                    <div className="flex flex-wrap items-center gap-2 mb-2">
                        <span className="px-2 py-0.5 rounded-full border border-fp-cyan/30 bg-fp-cyan/10 text-fp-cyan text-xs font-medium">
                            {phaseLabels[report.phase] || report.phase}
                        </span>
                        <span className={`px-2 py-0.5 rounded-full border text-xs font-medium ${STATUS_COLORS[report.status] || ''}`}>
                            {STATUS_LABELS[report.status] || report.status}
                        </span>
                        <span className="text-xs text-fp-silver/60">
                            erstellt von {report.created_by === role ? 'dir' : 'der Gegenseite'}
                        </span>
                    </div>

                    {Array.isArray(report.checklist) && report.checklist.length > 0 && (
                        <ul className="mb-2 space-y-1">
                            {report.checklist.map((item, i) => (
                                <li key={i} className="flex items-center gap-2 text-sm text-fp-silver">
                                    <span>{item.checked ? '✅' : '❌'}</span>
                                    <span>{item.label}</span>
                                </li>
                            ))}
                        </ul>
                    )}

                    {report.notes && (
                        <p className="mb-2 text-sm text-fp-silver/80">Notiz: {report.notes}</p>
                    )}

                    {Array.isArray(report.photos) && report.photos.length > 0 && (
                        <div className="mb-2 flex flex-wrap gap-2">
                            {report.photos.map(photo => (
                                <a key={photo.id} href={photo.image_url} target="_blank" rel="noreferrer">
                                    <img {...imgProps(photo.image_url, SIZES.thumb)} alt={photo.caption || ''} className="h-20 w-20 object-cover rounded-md border border-fp-cyan/20" />
                                </a>
                            ))}
                        </div>
                    )}

                    {report.status === 'disputed' && report.dispute_notes && (
                        <p className="mb-2 text-sm text-fp-magenta-50">Einwand: {report.dispute_notes}</p>
                    )}

                    {report.status === 'pending' && report.created_by !== role && (
                        <div className="mt-2 flex flex-wrap gap-2">
                            <button
                                onClick={() => handleConfirmReport(report.id)}
                                className="rounded-md bg-fp-cyan px-3 py-1.5 text-xs font-semibold text-fp-dark hover:bg-fp-cyan/80 transition-colors"
                            >
                                Bestätigen
                            </button>
                            <button
                                onClick={() => setDisputeOpenFor(disputeOpenFor === report.id ? null : report.id)}
                                className="rounded-md bg-fp-dark-50 border border-fp-magenta/50 px-3 py-1.5 text-xs font-semibold text-fp-magenta-50 hover:bg-fp-magenta-200 hover:text-white transition-colors"
                            >
                                Anfechten
                            </button>
                        </div>
                    )}

                    {disputeOpenFor === report.id && (
                        <div className="mt-3 space-y-2">
                            <label htmlFor={`dispute-${report.id}`} className="block text-xs text-fp-silver/70">Warum widersprichst du diesem Bericht?</label>
                            <textarea
                                id={`dispute-${report.id}`}
                                value={disputeNotes}
                                onChange={(e) => setDisputeNotes(e.target.value)}
                                placeholder="z. B. Der Kratzer war schon bei der Übergabe da (siehe Foto)"
                                className="w-full rounded-lg border border-fp-magenta/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-magenta"
                                rows={2}
                            />
                            <button
                                onClick={() => handleDisputeReport(report.id)}
                                disabled={!disputeNotes.trim()}
                                className="rounded-md bg-fp-magenta-200 px-3 py-1.5 text-xs font-semibold text-white hover:bg-fp-magenta/80 transition-colors disabled:opacity-50"
                            >
                                Einwand absenden
                            </button>
                        </div>
                    )}
                </div>
            ))}

            <button
                onClick={() => setShowForm(!showForm)}
                className="text-sm text-fp-cyan underline hover:text-fp-cyan/80"
            >
                {showForm ? 'Formular schließen' : '+ Zustandsbericht erstellen'}
            </button>

            {showForm && (
                <form onSubmit={handleSubmitReport} className="mt-4 space-y-3 border-t border-fp-cyan/20 pt-4">
                    <div>
                        <label className="mb-1 block text-sm text-fp-silver">Phase</label>
                        <div className="flex gap-4">
                            <label className="inline-flex items-center text-sm text-fp-silver">
                                <input
                                    type="radio"
                                    className="form-radio text-fp-cyan"
                                    name="phase"
                                    value="pickup"
                                    checked={phase === 'pickup'}
                                    onChange={() => setPhase('pickup')}
                                />
                                <span className="ml-2">{phaseLabels.pickup}</span>
                            </label>
                            <label className="inline-flex items-center text-sm text-fp-silver">
                                <input
                                    type="radio"
                                    className="form-radio text-fp-cyan"
                                    name="phase"
                                    value="return"
                                    checked={phase === 'return'}
                                    onChange={() => setPhase('return')}
                                />
                                <span className="ml-2">{phaseLabels.return}</span>
                            </label>
                        </div>
                    </div>

                    <div>
                        <p className="mb-1 text-sm text-fp-silver">Checkliste <span className="text-xs text-fp-silver/60">– Unbeantwortetes kommt nicht in den Bericht</span></p>
                        <ul className="space-y-1.5">
                            {checklist.map((item, i) => (
                                <li key={i} className="flex flex-wrap items-center justify-between gap-2 text-sm text-fp-silver">
                                    <span>{item.label}</span>
                                    <span className="flex gap-1.5" role="group" aria-label={item.label}>
                                        {[[true, 'Ja'], [false, 'Nein']].map(([value, text]) => (
                                            <button key={text} type="button" aria-pressed={item.checked === value} onClick={() => answerChecklistItem(i, value)}
                                                className={`min-h-[32px] min-w-[44px] rounded-md border px-2 text-xs font-medium ${item.checked === value
                                                    ? (value ? 'border-green-400/60 bg-green-400/15 text-green-400' : 'border-fp-magenta/60 bg-fp-magenta/15 text-fp-magenta-50')
                                                    : 'border-fp-silver/25 text-fp-silver/70 hover:border-fp-cyan/50'}`}>
                                                {text}
                                            </button>
                                        ))}
                                    </span>
                                </li>
                            ))}
                        </ul>
                        {/* Seriennummer (Paket 3, B5): steht sie in der Anzeige, abgleichen; sonst Foto vom Typenschild anregen */}
                        {!isPlace && (
                            <p className="mt-2 text-xs text-fp-silver/70">
                                {serialNumber
                                    ? <>Seriennummer laut Anzeige: <strong className="font-mono text-fp-silver">{serialNumber}</strong>. Vergleicht sie am Gerät und macht ein Foto davon.</>
                                    : 'Tipp: Macht ein Foto von der Seriennummer (Typenschild). So ist später klar, um welches Gerät es ging.'}
                            </p>
                        )}
                    </div>

                    <div>
                        <label className="mb-1 block text-sm text-fp-silver">Notizen (optional)</label>
                        <textarea aria-label="Notizen (optional)"
                            value={notes}
                            onChange={(e) => setNotes(e.target.value)}
                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan"
                            rows={2}
                        />
                    </div>

                    <div>
                        <label htmlFor="report-photos" className="mb-1 block text-sm text-fp-silver">Fotos (optional, bis zu {MAX_REPORT_PHOTOS})</label>
                        <input
                            id="report-photos"
                            type="file"
                            accept="image/*"
                            multiple
                            onChange={(e) => {
                                const files = Array.from(e.target.files)
                                if (files.length > MAX_REPORT_PHOTOS) {
                                    toast.info(`Es werden nur die ersten ${MAX_REPORT_PHOTOS} Fotos verwendet.`, { "autoClose": 4000 })
                                }
                                setPhotoFiles(files.slice(0, MAX_REPORT_PHOTOS))
                            }}
                            className="w-full text-sm text-fp-silver"
                        />
                    </div>

                    <button
                        type="submit"
                        disabled={isSubmitting}
                        className="rounded-md bg-fp-amber px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-cyan transition-colors disabled:opacity-50"
                    >
                        {isSubmitting ? 'Wird gespeichert...' : 'Zustandsbericht speichern'}
                    </button>
                </form>
            )}
        </div>
    )
}

export default ConditionReportSection
