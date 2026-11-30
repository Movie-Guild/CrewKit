import { useEffect, useRef } from 'react'

// Regelmaessig nachsehen -- aber nur, wenn der Tab sichtbar ist (2026-10-14). Vorher fragten Glocke und
// Ausleih-Uebersicht auch in Hintergrund-Tabs jede Minute beim Server nach (Akku am Handy, Server-Last).
// Kommt man zurueck in den Tab, wird sofort einmal aktualisiert.
export default function useVisibleInterval(callback, ms, enabled = true) {
  const saved = useRef(callback)
  useEffect(() => { saved.current = callback }, [callback])
  useEffect(() => {
    if (!enabled) return undefined
    const tick = () => { if (document.visibilityState === 'visible') saved.current() }
    const id = setInterval(tick, ms)
    document.addEventListener('visibilitychange', tick)
    return () => { clearInterval(id); document.removeEventListener('visibilitychange', tick) }
  }, [ms, enabled])
}
