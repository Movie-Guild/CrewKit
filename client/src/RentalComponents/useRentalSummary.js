import { useCallback, useEffect, useState } from 'react'
import useVisibleInterval from '../utils/useVisibleInterval'

// "Was wartet auf mich?" -- GET /my/rentals/summary (server/routes/rentals.py MyRentalSummary).
// Fuer die Zahl am Reiter "Anfragen" und den Kasten in der Uebersicht. Ueber BEIDE Konten
// einer Person (als Mieter:in UND fuer die eigenen Anzeigen).
// Nach einer Aenderung (Annehmen, Ablehnen, Rueckgabe ...) aktualisieren sich alle Stellen
// sofort ueber das Ereignis RENTALS_CHANGED -- nicht erst beim naechsten 60-s-Abruf.
export const RENTALS_CHANGED = 'crewkit:rentals-changed'

// Kopfleiste, Tab-Leiste und „Mein Bereich“ fragen im selben Takt -- ein gemeinsamer Abruf statt 2-3 gleicher
// (2026-10-27, B12). Nach einer Änderung (announceRentalsChanged) immer frisch.
let shared = { key: null, at: 0, promise: null }
function fetchSummary(apiUrl, userId) {
  const key = `${apiUrl}|${userId}`
  if (shared.key === key && shared.promise && Date.now() - shared.at < 2000) return shared.promise
  const promise = fetch(`${apiUrl}my/rentals/summary`, { credentials: 'include' })
    .then(r => (r.ok ? r.json() : null))
    .catch(() => null)
  shared = { key, at: Date.now(), promise }
  return promise
}

export function announceRentalsChanged() {
  shared.at = 0
  window.dispatchEvent(new Event(RENTALS_CHANGED))
}

export default function useRentalSummary(apiUrl, userId, intervalMs = 60000) {
  const [summary, setSummary] = useState({ count: 0, todo: [], active: [] })
  const [loaded, setLoaded] = useState(false)

  const refresh = useCallback(() => {
    if (!userId) return
    fetchSummary(apiUrl, userId).then(data => {
      if (data) setSummary(data)
      setLoaded(true)
    })
  }, [apiUrl, userId])

  useEffect(() => {
    refresh()
    if (!userId) return undefined
    window.addEventListener(RENTALS_CHANGED, refresh)
    return () => window.removeEventListener(RENTALS_CHANGED, refresh)
  }, [refresh, userId])
  useVisibleInterval(refresh, intervalMs, !!userId)   // nur im sichtbaren Tab

  return { ...summary, loaded, refresh }
}
