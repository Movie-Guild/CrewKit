import React, { useContext, useState } from "react"
import { uploadImage } from "../CloudComponents/uploadImage"
import { UserSessionContext } from "../UserComponents/SessionContext"
import ApiUrlContext from "../Api"
import { toast } from 'react-toastify'
import { announceRentalsChanged } from './useRentalSummary'
import ReportModal from '../ReportComponents/ReportModal'
import { getCookie } from '../utils/apiRequest'

const DEPOSIT_STATUS = { authorized: 'reserviert', released: 'freigegeben', captured: 'einbehalten', partially_captured: 'teilweise einbehalten' }

// Zeigt den Rueckgabe-Bestaetigungs-Schritt und die Schadensmeldung fuer eine
// aktive (bezahlte) Ausleihe. Wird von RentalAgreementDisplay.jsx gerendert.
function RentalReturnAndDamage({ agreement, onUpdated, side, isPlace = false }) {
    const apiUrl = useContext(ApiUrlContext)
    const { role: loginRole, checkSession } = UserSessionContext()
    // Seite pro Vereinbarung (siehe RentalAgreementDisplay) statt Login-Rolle -- Shadow-Owner
    const role = side || loginRole

    const [showDamageForm, setShowDamageForm] = useState(false)
    const [description, setDescription] = useState("")
    const [amountClaimed, setAmountClaimed] = useState("")
    const [photoFile, setPhotoFile] = useState(null)
    const [isSubmitting, setIsSubmitting] = useState(false)
    // Bewertung bei der Rückgabe (2026-10-05, fließt in die Zuverlässigkeit ein):
    // Verleiher:in -> "pünktlich zurück?", Mieter:in -> "Übergabe hat geklappt?"
    const [askMark, setAskMark] = useState(false)
    const [showReport, setShowReport] = useState(false)

    if (!agreement || agreement.agreement_status !== 'active') {
        return null
    }

    // Schaden melden erst nach der Übergabe (Server prüft das auch, F48); vorher hilft der Zustandsbericht mit Fotos
    const handedOver = Boolean(agreement.handed_over_at || agreement.user_return_confirmed || agreement.owner_return_confirmed)
    const myConfirmation = role === 'owner' ? agreement.owner_return_confirmed : agreement.user_return_confirmed

    const handleConfirmReturn = async (mark) => {
        setAskMark(false)
        try {
            const response = await fetch(`${apiUrl}rental/agreements/${agreement.id}/confirm-return`, {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-TOKEN": getCookie("csrf_access_token"),
                },
                credentials: 'include',
                body: JSON.stringify(role === 'owner' ? { on_time: mark } : { handover_ok: mark }),
            })
            if (response.ok) {
                toast.success(`✅ Rückgabe bestätigt!`, { "autoClose": 3000 })
                announceRentalsChanged()
                checkSession()
                if (onUpdated) onUpdated()
            } else {
                const errorData = await response.json()
                toast.error(`Fehler: ${errorData.error || 'Unbekannter Fehler'}`, { "autoClose": 3000 })
            }
        } catch (error) {
            console.error('Fetch Error:', error)
            toast.error('Netzwerkfehler beim Bestätigen der Rückgabe', { "autoClose": 3000 })
        }
    }

    const handleSubmitDamageClaim = async (e) => {
        e.preventDefault()
        setIsSubmitting(true)
        try {
            let photos = []
            if (photoFile) {
                const url = await uploadImage(apiUrl, photoFile, 'damage')
                photos = [{ url, phase: 'after' }]
            }

            const response = await fetch(`${apiUrl}damage-claims`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-TOKEN": getCookie("csrf_access_token"),
                },
                credentials: 'include',
                body: JSON.stringify({
                    agreement_id: agreement.id,
                    description,
                    amount_claimed_cents: amountClaimed ? Math.round(parseFloat(amountClaimed) * 100) : null,
                    photos,
                }),
            })

            if (response.ok) {
                toast.success(`📋 Schaden gemeldet. Die andere Seite und die Moderation sind informiert – den Fall seht ihr unten.`, { "autoClose": 5000 })
                setShowDamageForm(false)
                setDescription("")
                setAmountClaimed("")
                setPhotoFile(null)
                if (onUpdated) onUpdated()
            } else {
                const errorData = await response.json()
                toast.error(`Fehler: ${errorData.error || 'Unbekannter Fehler'}`, { "autoClose": 3000 })
            }
        } catch (error) {
            console.error('Fetch Error:', error)
            toast.error(error instanceof TypeError ? 'Netzwerkfehler beim Melden des Schadens' : error.message, { "autoClose": 6000 })
        } finally {
            setIsSubmitting(false)
        }
    }

    return (
        <div className="mt-6 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-6">
            <h3 className="mb-2 text-lg font-semibold text-fp-cyan">Ausleihe abschließen</h3>

            {agreement.deposit_amount_cents > 0 && (
                <p className="mb-4 text-sm text-fp-silver/70">
                    Kaution: {(agreement.deposit_amount_cents / 100).toFixed(2)} € ({DEPOSIT_STATUS[agreement.deposit_status] || 'offen'}).
                    Wird nach Rückgabe-Bestätigung beider Seiten automatisch freigegeben, sofern kein Schaden gemeldet wurde.
                </p>
            )}

            {/* Wer schon bestätigt hat, steht oben im Stand der Ausleihe (AgreementStatusPanel) -- hier nur, was zu tun ist (28.11.2026, stand doppelt) */}
            {!myConfirmation && (
            <p className="mb-4 text-sm text-fp-silver">
                {isPlace ? "Bitte bestätige, sobald der Dreh vorbei ist und der Ort übergeben ist (z. B. Schlüssel zurück)."
                    : "Bitte bestätige, sobald das Equipment zurückgegeben wurde."}
            </p>
            )}

            {!myConfirmation && !askMark && (
                <button
                    onClick={() => setAskMark(true)}
                    className="rounded-md bg-fp-cyan px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-cyan/80 transition-colors"
                >
                    Rückgabe bestätigen
                </button>
            )}
            {!myConfirmation && askMark && (
                <div className="rounded-lg border border-fp-cyan/30 bg-fp-dark p-4">
                    <p className="text-sm text-fp-silver">
                        {role === 'owner' ? 'Kam alles pünktlich zurück?' : 'Hat die Übergabe geklappt (pünktlich und wie beschrieben)?'}
                    </p>
                    <p className="mt-1 text-xs text-fp-silver/60">Die Antwort fließt in die Zuverlässigkeit ein, die Mitglieder sehen. Bitte ehrlich und fair.</p>
                    <div className="mt-3 flex flex-wrap gap-2">
                        <button onClick={() => handleConfirmReturn(true)}
                            className="rounded-md bg-fp-amber px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-cyan">Ja</button>
                        <button onClick={() => handleConfirmReturn(false)}
                            className="rounded-md border border-fp-magenta/50 px-4 py-2 text-sm text-fp-magenta-50">
                            {role === 'owner' ? 'Nein, verspätet' : 'Nein, es gab Probleme'}
                        </button>
                        <button onClick={() => setAskMark(false)} className="rounded-md px-3 py-2 text-sm text-fp-silver/60">Abbrechen</button>
                    </div>
                </div>
            )}

            <div className="mt-4">
                {handedOver ? (
                    <button
                        onClick={() => setShowDamageForm(!showDamageForm)}
                        className="text-sm text-fp-magenta-50 underline hover:text-fp-magenta-50/90"
                    >
                        {showDamageForm ? 'Schadensmeldung schließen' : 'Schaden melden'}
                    </button>
                ) : (
                    <span className="text-sm text-fp-silver/60">Schaden melden geht ab der Übergabe</span>
                )}
                <span className="mx-2 text-fp-silver/30">·</span>
                {/* Anderes Problem (z. B. nicht erreichbar, falsche Angaben): an den Support (2026-10-06) */}
                <button onClick={() => setShowReport(true)} className="text-sm text-fp-silver/70 underline hover:text-fp-cyan">
                    Anderes Problem melden (Support)
                </button>
            </div>
            {showReport && (
                <ReportModal reportType="rental" targetId={agreement.id} targetName="Ausleihe" onClose={() => setShowReport(false)} />
            )}

            {showDamageForm && handedOver && (
                <form onSubmit={handleSubmitDamageClaim} className="mt-4 space-y-3 border-t border-fp-cyan/20 pt-4">
                    <div>
                        <label className="mb-1 block text-sm text-fp-silver">Beschreibung des Schadens</label>
                        <textarea aria-label="Beschreibung des Schadens"
                            value={description}
                            onChange={(e) => setDescription(e.target.value)}
                            required minLength={10} maxLength={2000}
                            placeholder="Was ist kaputt, wann ist es aufgefallen? (mind. 10 Zeichen)"
                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan"
                            rows={3}
                        />
                    </div>
                    <div>
                        <label className="mb-1 block text-sm text-fp-silver">Geschätzte Schadenshöhe (€, optional)</label>
                        <input aria-label="Geschätzte Schadenshöhe (€, optional)"
                            type="number"
                            step="0.01"
                            min="0"
                            value={amountClaimed}
                            onChange={(e) => setAmountClaimed(e.target.value)}
                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan"
                        />
                    </div>
                    <div>
                        <label className="mb-1 block text-sm text-fp-silver">Foto (optional)</label>
                        <input
                            type="file"
                            accept="image/*"
                            onChange={(e) => setPhotoFile(e.target.files[0])}
                            className="w-full text-sm text-fp-silver"
                        />
                    </div>
                    <button
                        type="submit"
                        disabled={isSubmitting}
                        className="rounded-md bg-fp-magenta-200 px-4 py-2 text-sm font-semibold text-white hover:bg-fp-magenta/80 transition-colors disabled:opacity-50"
                    >
                        {isSubmitting ? 'Wird gesendet...' : 'Schadensmeldung einreichen'}
                    </button>
                </form>
            )}
        </div>
    )
}

export default RentalReturnAndDamage
