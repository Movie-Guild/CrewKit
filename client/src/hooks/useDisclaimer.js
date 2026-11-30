import { useState } from 'react'
import { UserSessionContext } from '../UserComponents/SessionContext'

const STORAGE_KEY = 'crewkit_disclaimer_accepted'

// Haftungs-Hinweis vor Anfrage/Nachricht. 28.11.2026: Wer den Haftungsausschluss bei der Registrierung bestätigt hat
// (accepted_disclaimer_at, Pflicht-Haken im Formular), sieht das Fenster nicht mehr vor jeder Anfrage -- die Regeln stehen
// dort, wo entschieden wird (Regel-Kasten, „So bist du abgesichert“). Nur Konten ohne Bestätigung bekommen es (einmal je Sitzung).
function readSession() {
  try { return !!sessionStorage.getItem(STORAGE_KEY) } catch { return false }
}

function useDisclaimer() {
  const [showModal, setShowModal] = useState(false)
  const [pendingAction, setPendingAction] = useState(null)
  const { currentUser } = UserSessionContext()

  const isAccepted = () => Boolean(currentUser?.accepted_disclaimer_at) || readSession()

  const requireDisclaimer = (action) => {
    if (isAccepted()) {
      action()
    } else {
      setPendingAction(() => action)
      setShowModal(true)
    }
  }

  const onAccept = () => {
    try { sessionStorage.setItem(STORAGE_KEY, 'true') } catch { /* privates Fenster: nur diesmal */ }
    setShowModal(false)
    if (pendingAction) {
      pendingAction()
      setPendingAction(null)
    }
  }

  const onClose = () => {
    setShowModal(false)
    setPendingAction(null)
  }

  return { showModal, requireDisclaimer, onAccept, onClose }
}

export default useDisclaimer
