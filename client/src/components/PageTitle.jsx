import { useEffect } from 'react'
import { useLocation } from 'react-router'

const SITE = 'CrewKit'
const DEFAULT_TITLE = 'CrewKit – Film-Equipment leihen, Crew finden, Projekte planen'

// WCAG 2.4.2 „Seite mit Titel“ (28.11.2026): vorher trug jede Seite denselben Fenstertitel – im Browser-Verlauf, in Tabs und
// für Screenreader war nicht zu unterscheiden, wo man ist. Jetzt folgt der Titel der Überschrift (h1) der Seite. Seiten laden
// ihren Inhalt nach (lazy, Daten) -- darum beobachtet ein MutationObserver den Inhalt, höchstens einmal je Bild-Takt.
export default function PageTitle() {
  const { pathname } = useLocation()
  useEffect(() => {
    let frame = 0
    const update = () => {
      frame = 0
      const h1 = document.querySelector('main h1')
      const text = (h1?.textContent || '').replace(/\p{Extended_Pictographic}\uFE0F?/gu, '').replace(/\s+/g, ' ').trim().slice(0, 70)
      const next = text && text !== SITE ? `${text} · ${SITE}` : DEFAULT_TITLE
      if (document.title !== next) document.title = next
    }
    update()
    const observer = new MutationObserver(() => { if (!frame) frame = requestAnimationFrame(update) })
    observer.observe(document.body, { childList: true, subtree: true, characterData: true })
    return () => { observer.disconnect(); if (frame) cancelAnimationFrame(frame) }
  }, [pathname])
  return null
}
