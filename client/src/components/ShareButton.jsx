import React from 'react'
import { Share2 } from 'lucide-react'
import { toast } from 'react-toastify'

// Teilen (Audit I21, 29.10.2026): am Handy das System-Fenster (WhatsApp, Nachrichten, Mail …), sonst Link kopieren.
// Geteilt wird nur Adresse + Titel -- nie Zusaetze wie ?join=<Einladungs-Schluessel> (nur Pfad, ohne Query).
function ShareButton({ title, text = '', className = '' }) {
  const share = async () => {
    const url = `${window.location.origin}${window.location.pathname}`
    if (navigator.share) {
      try {
        await navigator.share({ title, text, url })
        return
      } catch (error) {
        if (error && error.name === 'AbortError') return   // Fenster geschlossen: kein Fehler
      }
    }
    try {
      await navigator.clipboard.writeText(url)
      toast.success('Link kopiert')
    } catch {
      toast.info(url)   // letzter Ausweg: Adresse zeigen, damit man sie markieren kann
    }
  }
  return (
    <button
      type="button"
      onClick={share}
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-sm text-fp-cyan transition-colors hover:bg-fp-cyan/10 ${className}`}
    >
      <Share2 aria-hidden="true" className="h-4 w-4" /> Teilen
    </button>
  )
}

export default ShareButton
