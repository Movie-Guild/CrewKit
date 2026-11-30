import React, { useState, useEffect } from 'react'
import { Link } from 'react-router'
import { Cookie, X } from 'lucide-react'

// Reiner Hinweis (kein Einwilligungs-Dialog): CrewKit speichert nur technisch Notwendiges, dafuer braucht es keine Einwilligung.
// Am Handy (unter 640 px) eine schmale Zeile statt einer Karte, die ein Viertel des Bildschirms verdeckte (Audit F140, 29.10.2026).
function CookieBanner() {
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    if (!localStorage.getItem('cookie_consent')) {
      setVisible(true)
    }
  }, [])

  const accept = () => {
    localStorage.setItem('cookie_consent', 'accepted')
    setVisible(false)
  }

  if (!visible) return null

  return (
    <div role="region" aria-label="Cookie-Hinweis" className="ck-cookie-banner fixed bottom-[calc(56px+env(safe-area-inset-bottom))] md:bottom-0 left-0 right-0 z-40 px-3 py-2 sm:p-4 bg-fp-dark-50 border-t border-fp-cyan/20 shadow-[0_-4px_20px_rgba(0,0,0,0.3)]">
      {/* md:pr-36: rechts sitzt ab 768 px der Feedback-Knopf (fixed) und verdeckte das ✕ (axe target-size, 28.10.) */}
      <div className="max-w-5xl mx-auto flex items-center gap-3 sm:gap-4 md:pr-36">
        <Cookie aria-hidden="true" className="hidden sm:block w-5 h-5 text-fp-amber shrink-0" />
        <p className="text-fp-silver/80 text-xs sm:text-sm flex-1">
          <span className="sm:hidden">Nur technisch nötiger Speicher, kein Tracking.</span>
          <span className="hidden sm:inline">
            CrewKit verwendet ausschließlich technisch notwendige Cookies für die Authentifizierung.
            Keine Tracking- oder Werbe-Cookies.
          </span>{' '}
          <Link to="/datenschutz" className="text-fp-cyan hover:text-fp-amber underline transition-colors">
            Datenschutz
          </Link>
          <span className="hidden sm:inline">
            {' · '}
            <Link to="/cookies" className="text-fp-cyan hover:text-fp-amber underline transition-colors">
              Cookie-Richtlinie
            </Link>
          </span>
        </p>
        <button
          onClick={accept}
          className="shrink-0 flex items-center gap-2 px-4 sm:px-5 py-2 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-cyan transition-colors text-sm"
        >
          Verstanden
        </button>
        <button
          onClick={accept}
          className="hidden sm:block shrink-0 rounded p-1.5 text-fp-silver/55 hover:text-fp-silver transition-colors"
          title="Schließen"
          aria-label="Cookie-Hinweis schließen"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    </div>
  )
}

export default CookieBanner
