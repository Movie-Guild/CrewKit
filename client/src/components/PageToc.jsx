import React, { useEffect, useState } from 'react'
import { ChevronDown, List } from 'lucide-react'
import { useIsMobile } from './MobileSection'

// Inhaltsverzeichnis fuer lange Textseiten auf dem Handy (2026-10-17, CREWKIT_PROJEKTAUFBAU.md 21.4): die
// Datenschutzerklaerung ist auf dem Handy ~17 Bildschirme lang. Liest die Abschnitts-Ueberschriften (section h2)
// der Seite und zeigt sie eingeklappt als Sprungliste. Der Text selbst bleibt vollstaendig. Ab 768 px: nichts.
export default function PageToc() {
  const mobile = useIsMobile()
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState([])

  useEffect(() => {
    if (!mobile) return
    const heads = [...document.querySelectorAll('section h2')]
    heads.forEach((h, i) => {
      if (!h.id) h.id = `abschnitt-${i + 1}`
      h.style.scrollMarginTop = '5rem'   // nicht unter der Kopfleiste verschwinden
    })
    setItems(heads.map(h => ({ id: h.id, text: h.innerText.trim() })))
  }, [mobile])

  if (!mobile || items.length < 3) return null
  const jump = (e, id) => {
    e.preventDefault()
    // Erst zuklappen, dann springen -- sonst verschiebt das Zuklappen den Text waehrend des Sprungs
    setOpen(false)
    requestAnimationFrame(() => requestAnimationFrame(() =>
      document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })))
  }
  return (
    <nav aria-label="Inhalt" className="mb-3">
      <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open}
        className="w-full flex items-center justify-between gap-3 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 px-4 py-3 text-left">
        <span className="flex items-center gap-2 text-sm font-semibold text-fp-silver">
          <List className="w-4 h-4 text-fp-cyan" /> Inhalt <span className="font-normal text-fp-silver/60">({items.length} Abschnitte)</span>
        </span>
        <ChevronDown className={`w-5 h-5 text-fp-cyan transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <ol className="mt-2 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 px-4 py-2 text-sm">
          {items.map(it => (
            <li key={it.id}>
              <a href={`#${it.id}`} onClick={(e) => jump(e, it.id)} className="block py-1.5 text-fp-silver/80 hover:text-fp-cyan">
                {it.text}
              </a>
            </li>
          ))}
        </ol>
      )}
    </nav>
  )
}
