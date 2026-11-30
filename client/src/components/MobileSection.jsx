import React, { useEffect, useState } from 'react'
import { ChevronDown } from 'lucide-react'

// Einklappbare Abschnitte NUR auf dem Handy (2026-10-17, Nutzerwunsch: "auf dem Smartphone muss man sehr weit
// scrollen, z. B. bei einer aktiven Ausleihe"). Ab 768 px Breite (Tailwind md) sieht alles aus wie vorher --
// der Inhalt wird einfach angezeigt. Auf dem Handy: eine Zeile mit Titel und kurzer Zusammenfassung, ein Tipp
// klappt auf. Es geht keine Funktion verloren, alles ist mit einem Tipp erreichbar.
const MOBILE_QUERY = '(max-width: 767px)'

export function useIsMobile() {
  const get = () => typeof window !== 'undefined' && window.matchMedia && window.matchMedia(MOBILE_QUERY).matches
  const [mobile, setMobile] = useState(get)
  useEffect(() => {
    if (!window.matchMedia) return undefined
    const mq = window.matchMedia(MOBILE_QUERY)
    const onChange = () => setMobile(mq.matches)
    mq.addEventListener ? mq.addEventListener('change', onChange) : mq.addListener(onChange)
    return () => (mq.removeEventListener ? mq.removeEventListener('change', onChange) : mq.removeListener(onChange))
  }, [])
  return mobile
}

/**
 * title:       Ueberschrift der Zeile (nur Handy)
 * summary:     kurzer Text rechts/unter dem Titel, z. B. "2 Berichte" (nur Handy)
 * defaultOpen: auf dem Handy schon offen (z. B. wenn gerade etwas zu tun ist)
 * highlight:   Zeile hervorheben (z. B. offene Aufgabe)
 * className:   Abstand/Rahmen der Zeile auf dem Handy
 * id:          Sprungmarke (z. B. "drehtage"): steht auf der Zeile, und ein Link mit #id oeffnet den Abschnitt
 */
export default function MobileSection({ title, summary, defaultOpen = false, highlight = false, className = 'mt-4', id, children }) {
  const mobile = useIsMobile()
  const hashOpen = Boolean(id) && typeof window !== 'undefined' && window.location.hash === `#${id}`
  const [open, setOpen] = useState(defaultOpen || hashOpen)
  useEffect(() => { setOpen(defaultOpen || hashOpen) }, [defaultOpen, hashOpen])
  if (!mobile) return <>{children}</>
  return (
    <div className={`${className} scroll-mt-24`} id={open ? undefined : id}>
      <button
        type="button"
        onClick={() => setOpen(o => !o)}
        aria-expanded={open}
        className={`w-full flex items-center justify-between gap-3 rounded-lg border px-4 py-3 text-left transition ${
          highlight ? 'border-fp-amber/50 bg-fp-amber/10' : 'border-fp-cyan/20 bg-fp-dark-50'
        }`}
      >
        <span className="min-w-0">
          <span className="block text-sm font-semibold text-fp-silver">{title}</span>
          {summary && <span className="block text-xs text-fp-silver/60 truncate">{summary}</span>}
        </span>
        <ChevronDown className={`w-5 h-5 shrink-0 text-fp-cyan transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && <div className="mt-2">{children}</div>}
    </div>
  )
}
