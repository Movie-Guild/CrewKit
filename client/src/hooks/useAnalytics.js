/**
 * useAnalytics — Anonymes Ereignis-Tracking
 *
 * DSGVO-konform: Keine User-IDs, keine IP-Adressen, keine persistenten Cookies.
 * Session-ID wird nur in sessionStorage gespeichert (endet bei Tab-Schließen).
 */
import { useContext, useCallback } from 'react'
import ApiUrlContext from '../Api'

function getOrCreateSessionId() {
  let sid = sessionStorage.getItem('ck_sid')
  if (!sid) {
    sid = Math.random().toString(36).slice(2) + Date.now().toString(36)
    sessionStorage.setItem('ck_sid', sid)
  }
  return sid
}

export function useAnalytics() {
  const apiUrl = useContext(ApiUrlContext)

  const track = useCallback((eventType, eventData = {}) => {
    const sessionId = getOrCreateSessionId()
    fetch(`${apiUrl}analytics/event`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        event_type: eventType,
        event_data: eventData,
        session_id: sessionId,
      }),
    }).catch(() => {})  // Fehler stillschweigend ignorieren — Tracking nie blockieren
  }, [apiUrl])

  return { track }
}
