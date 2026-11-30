import React, { useContext, useState, useEffect } from 'react'
import ApiUrlContext from '../Api'
import {toast} from 'react-toastify'
import { X } from 'lucide-react'
import { Link } from 'react-router'
import { UserSessionContext } from '../UserComponents/SessionContext'
import useDisclaimer from '../hooks/useDisclaimer'
import DisclaimerModal from '../ExtraPageComponents/DisclaimerModal'
import { getCookie } from '../utils/apiRequest'
import { QuickReplyChips, firstContactReplies, withReply } from './quickReplies'

// Entwurf je Empfänger:in im Browser (nur Komfort; ohne Speicher geht es auch).
const readDraft = (key) => { try { return localStorage.getItem(key) || '' } catch { return '' } }
const writeDraft = (key, value) => { try { value ? localStorage.setItem(key, value) : localStorage.removeItem(key) } catch { /* privat */ } }

function ContactModal({recipientID, recipientType = 'owner', firstName, lastName, source = 'profile', equipmentId, listingType, intent, buttonClassName, buttonText, buttonIcon}){
    const { currentUser, checkSession } = UserSessionContext()

    const apiUrl = useContext(ApiUrlContext)
    const { showModal: showDisclaimer, requireDisclaimer, onAccept: onDisclaimerAccept, onClose: onDisclaimerClose } = useDisclaimer()

    const [isModalOpen, setIsModalOpen] = useState(false)
    const [message, setMessage] = useState("")
    const [sending, setSending] = useState(false)
    const draftKey = `draft_${currentUser?.id}_${recipientID}`

    useEffect(() => {
        if (isModalOpen && recipientID) setMessage(readDraft(draftKey))
    }, [isModalOpen, recipientID, draftKey])

    useEffect(() => {
        if (recipientID && currentUser && isModalOpen) writeDraft(draftKey, message)
    }, [message, recipientID, currentUser, isModalOpen, draftKey])

    useEffect(() => {
        if (!isModalOpen) return
        const onKey = (e) => { if (e.key === 'Escape') setIsModalOpen(false) }
        window.addEventListener('keydown', onKey)
        return () => window.removeEventListener('keydown', onKey)
    }, [isModalOpen])

    function toggleModal() {
        setIsModalOpen(!isModalOpen)
    }

    async function handleSendMessage(event) {
        event.preventDefault()
        if (!message.trim() || sending) return
        setSending(true)
        // Ein Aufruf für jede Kombination (User<->User, Owner<->Owner, User<->Owner):
        // der Server bildet über ThreadParticipant ab, wer teilnimmt.
        const response = await fetch(`${apiUrl}thread/start`, {
            method: "POST",
            body: JSON.stringify({
                recipient_id: recipientID,
                recipient_type: recipientType,   // 'user' | 'owner' -- explizit, nicht geraten
                content: message,
                subject: `Nachricht von ${currentUser?.firstName || 'Nutzer'}`,
                source: source,
                equipment_id: equipmentId || null,
            }),
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-TOKEN": getCookie('csrf_access_token')
            },
            credentials: 'include'
        }).catch(() => null)
        setSending(false)

        if (response?.ok) {
            const summary = await response.json().catch(() => ({}))
            await checkSession()
            writeDraft(draftKey, '')
            setMessage("")
            setIsModalOpen(false)
            // Direktnachricht an jemanden ohne gemeinsames Projekt = Nachrichtenanfrage
            toast.success(summary.request === 'outgoing'
                ? `✉️ Als Nachrichtenanfrage gesendet – ${firstName} entscheidet, ob sie angenommen wird.`
                : `✉️ Nachricht an ${firstName} ${lastName || ''} gesendet!`, {
                autoClose: summary.request === 'outgoing' ? 5000 : 2000
            })
        } else {
            const err = await response?.json().catch(() => ({}))
            toast.error(err?.error || 'Nachricht konnte nicht gesendet werden')
        }
    }

return(
<>
<button
    onClick={() => requireDisclaimer(toggleModal)}
    className={buttonClassName || "inline-flex items-center gap-2 rounded-lg bg-fp-cyan px-5 py-2.5 text-sm font-semibold text-fp-dark hover:bg-fp-amber transition-colors"}
    type="button"
>
    {buttonIcon && <span className="inline-flex items-center">{buttonIcon}</span>}
    {buttonText || 'Kontakt'}
</button>
<DisclaimerModal show={showDisclaimer} onAccept={onDisclaimerAccept} onClose={onDisclaimerClose} />
{isModalOpen && (
<div
    role="dialog" aria-modal="true" aria-labelledby="contact-modal-title"
    className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/60 sm:p-4"
    onClick={toggleModal}
>
    <div className="relative w-full max-w-md rounded-t-2xl sm:rounded-lg border border-fp-cyan/30 bg-fp-dark-50 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <button onClick={toggleModal} type="button" aria-label="Schließen"
            className="absolute top-3 right-3 rounded-lg p-1.5 text-fp-silver/60 hover:bg-fp-dark-100 hover:text-fp-silver">
            <X className="h-5 w-5" />
        </button>

        <form className="px-5 py-5 space-y-4" onSubmit={handleSendMessage}>
            <h3 id="contact-modal-title" className="pr-8 text-lg font-semibold text-fp-silver">Nachricht an {firstName}</h3>
            <QuickReplyChips replies={firstContactReplies({ source, listingType, intent })}
                onPick={(r) => setMessage(m => withReply(m, r, firstName))} />
            <div>
                <label htmlFor="contact-message" className="sr-only">Nachricht</label>
                <textarea id="contact-message" name="message" placeholder="Schreibe deine Nachricht…" value={message}
                    onChange={(e) => setMessage(e.target.value)} required maxLength={5000}
                    className="block w-full h-32 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 p-3 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan"/>
            </div>
            <button type="submit" disabled={!message.trim() || sending}
                className="w-full rounded-lg bg-fp-cyan px-5 py-2.5 text-sm font-semibold text-fp-dark hover:bg-fp-amber transition-colors disabled:opacity-40 disabled:cursor-not-allowed">
                {sending ? 'Wird gesendet…' : 'Nachricht senden'}
            </button>
            {/* Vorher „Verhaltenskodex“ ohne Link – die Seite gab es nicht (B4) */}
            <p className="text-xs text-fp-silver/60">Bitte bleib freundlich. Es gelten unsere <Link to="/terms/and/conditions" className="underline hover:text-fp-cyan" onClick={() => setIsModalOpen(false)}>Nutzungsregeln</Link>.</p>
        </form>
    </div>
</div>
)}
</>
)}

export default ContactModal;
