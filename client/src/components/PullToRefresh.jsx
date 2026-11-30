import React, { useEffect, useRef, useState } from 'react'
import { RefreshCw } from 'lucide-react'

// Ziehen zum Aktualisieren (2026-10-20, Vorbild Instagram/Airbnb). Nur in der installierten App (display-mode: standalone):
// Dort fehlt das eingebaute Neuladen des Browsers. Im normalen Browser-Tab macht das der Browser selbst -- doppelt wäre störend.
const THRESHOLD = 70

const isStandalone = () => {
  try {
    return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true
  } catch {
    return false
  }
}

export default function PullToRefresh({ onRefresh, children }) {
  const [pull, setPull] = useState(0)
  const [busy, setBusy] = useState(false)
  const start = useRef(null)

  useEffect(() => {
    if (!isStandalone()) return undefined
    const down = (e) => { start.current = window.scrollY <= 0 && !busy ? e.touches[0].clientY : null }
    const move = (e) => {
      if (start.current === null) return
      const dy = e.touches[0].clientY - start.current
      setPull(dy > 0 ? Math.min(dy * 0.5, THRESHOLD * 1.4) : 0)
    }
    const up = async () => {
      if (start.current === null) return
      start.current = null
      if (pull >= THRESHOLD) {
        setBusy(true)
        try { await onRefresh() } finally { setBusy(false) }
      }
      setPull(0)
    }
    window.addEventListener('touchstart', down, { passive: true })
    window.addEventListener('touchmove', move, { passive: true })
    window.addEventListener('touchend', up)
    return () => {
      window.removeEventListener('touchstart', down)
      window.removeEventListener('touchmove', move)
      window.removeEventListener('touchend', up)
    }
  }, [onRefresh, pull, busy])

  const shown = busy ? THRESHOLD : pull
  return (
    <>
      {shown > 0 && (
        <div className="pointer-events-none fixed inset-x-0 top-16 z-30 flex justify-center" style={{ transform: `translateY(${shown - 40}px)` }} aria-hidden="true">
          <span className="rounded-full border border-fp-cyan/30 bg-fp-dark-50 p-2 shadow-lg">
            <RefreshCw className={`h-5 w-5 text-fp-cyan ${busy ? 'animate-spin' : ''}`} style={busy ? undefined : { transform: `rotate(${shown * 4}deg)` }} />
          </span>
        </div>
      )}
      {children}
    </>
  )
}
