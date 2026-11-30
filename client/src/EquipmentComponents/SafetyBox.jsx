import React from 'react'
import { Link } from 'react-router'
import { ShieldCheck, Lock } from 'lucide-react'

// Sicherheits-Kasten an der Anzeige (2026-11-07): dort, wo Mitglieder entscheiden (vorher stand die Liste nur auf der Gästeseite).
// Ehrlich bleiben: eine Versicherung gibt es noch nicht (siehe auch RentalComponents/PolicyBox.jsx).
export function SafetyBox({ bringAlong = false }) {
  return (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-3 text-sm">
      <p className="mb-1.5 flex items-center gap-2 font-semibold text-fp-silver"><ShieldCheck className="h-4 w-4 text-fp-cyan" /> {bringAlong ? 'So läuft es ab' : 'So bist du abgesichert'}</p>
      {bringAlong ? (
        <ul className="list-disc space-y-1 pl-5 text-fp-silver/75">
          <li>Kein Ausleihen: Die Person kommt mit dem Gerät und bedient es selbst.</li>
          <li>Sie bleibt dafür verantwortlich. Übergabe, Kaution und Schadensfall über CrewKit entfallen.</li>
          <li>Kosten und was bei einem Schaden am Set gilt, klärt ihr vorher direkt.</li>
          <li>Du lädst sie in dein Projekt ein. Sagt sie zu, ist das Gerät gesichert.</li>
        </ul>
      ) : (
        <ul className="list-disc space-y-1 pl-5 text-fp-silver/75">
          <li>Die verleihende Person entscheidet über jede Anfrage.</li>
          <li>Fotos bei Übergabe und Rückgabe halten den Zustand fest.</li>
          <li>Die genaue Adresse bekommst du erst nach der Zusage.</li>
          <li>Eine Versicherung gibt es noch nicht. Sprecht den Wert vorher ab.</li>
        </ul>
      )}
      {!bringAlong && <a href="/ratgeber/leihen-ohne-aerger" className="mt-2 inline-block text-xs text-fp-cyan underline hover:text-fp-amber">Mehr: Leihen ohne Ärger</a>}
    </div>
  )
}

// Wer diese Anzeige nicht anfragen darf (Server: core/request_gate.py, request_gate im Detail): Grund statt Knöpfe.
export function RequestGateNotice({ gate }) {
  if (!gate || gate.allowed !== false || gate.bring_only) return null
  return (
    <div className="rounded-lg border border-fp-amber/30 bg-fp-amber/10 p-3 text-sm" role="note">
      <p className="flex items-center gap-2 font-semibold text-fp-amber"><Lock className="h-4 w-4" /> Du kannst diese Anzeige nicht anfragen</p>
      <p className="mt-1 text-fp-silver/80">{gate.message}</p>
      {gate.mode === 'verified' && (
        <p className="mt-1 text-xs text-fp-silver/60">
          Die Ausweis-Prüfung gibt es im Moment nur persönlich (zum Beispiel bei einer Partner-Hochschule).{' '}
          <Link to="/contact/us" className="text-fp-cyan underline hover:text-fp-amber">Frag bei uns nach</Link>.
        </p>
      )}
      {gate.mode === 'known' && (
        <p className="mt-1 text-xs text-fp-silver/60">Schreib der Person eine Nachricht, verbindet euch oder arbeitet in einem Projekt zusammen.</p>
      )}
      {gate.reason === 'level' && (
        <p className="mt-1 text-xs text-fp-silver/60">
          Neue Konten starten mit einer Wertgrenze, die mit jeder abgeschlossenen Ausleihe wächst. Deine Stufe steht unter „Profil bearbeiten“ → „Dein Vertrauen“.
          Kennst du die Person (Verbindung, gemeinsames Projekt, gleiche Institution), gilt die Grenze nicht.
        </p>
      )}
    </div>
  )
}
