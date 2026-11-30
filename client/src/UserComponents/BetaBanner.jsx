import React, { useState } from 'react';
import { Link } from 'react-router';
import { FlaskConical } from 'lucide-react';

// Auf Wunsch des Betreibers: erscheint bei jedem (Neu-)Laden der Website,
// nicht nur auf Login/Registrierung (site-weit, siehe App.jsx) -- kein
// "dauerhaft ausblenden", die Warnung soll bei jedem frischen Seitenaufruf
// wieder sichtbar sein. 2026-09-28. Haftungs-Hinweis auf Betreiberwunsch 2026-09-30.
// 2026-10-17 (Handy-Ansicht, CREWKIT_PROJEKTAUFBAU.md 21): auf dem Handy eine Zeile mit den Kernaussagen
// (Beta, keine sensiblen Daten, eigene Gefahr, Link Haftungsausschluss); der volle Text per Tipp auf "mehr".
// Vorher nahm der Hinweis auf dem Handy rund ein Drittel des Bildschirms ein, auf jeder Seite.
function FullText() {
  return (
    <>
      Das ist ein Beta-Test — gib bitte keine sensiblen Daten ein. Dein Account und
      alle deine Daten könnten bei zukünftigen Updates gelöscht werden. Die Nutzung
      erfolgt auf eigene Gefahr — für Datenverlust, Ausfälle oder Fehler übernehmen wir
      keine Haftung (soweit gesetzlich zulässig, siehe{' '}
      <Link to="/haftungsausschluss" className="underline hover:text-fp-amber">Haftungsausschluss</Link>).
    </>
  );
}

function BetaBanner({ className = '' }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className={`flex items-start gap-2 md:gap-3 rounded-lg border border-fp-amber/40 bg-fp-amber/10 px-3 py-2 md:px-4 md:py-3 text-xs md:text-sm text-fp-silver ${className}`}>
      <FlaskConical className="w-4 h-4 md:w-5 md:h-5 text-fp-amber flex-shrink-0 mt-0.5" />
      <p className="hidden md:block"><FullText /></p>
      <p className="md:hidden">
        {expanded ? <FullText /> : <>
          {/* Wortlaut auf Wunsch des Gruenders (2026-10-17) */}
          <strong className="text-fp-amber">Beta:</strong> keine sensiblen Daten angeben, Nutzung auf eigene Gefahr –{' '}
          <Link to="/haftungsausschluss" className="underline">Haftung</Link> ·{' '}
        </>}
        <button type="button" onClick={() => setExpanded(e => !e)} className="underline text-fp-silver/70 hover:text-fp-amber">
          {expanded ? 'weniger' : 'mehr'}
        </button>
      </p>
    </div>
  );
}

export default BetaBanner;
