import React from 'react'

// "Leihregeln gelesen" (Fahrplan I27, 4.11.2026): gehört das Gerät einer Institution mit Ausleih-Regeln (org.rules aus GET /equipment/<id>),
// muss die anfragende Person vor dem Senden bestätigen, dass sie sie gelesen hat. Der Server verlangt dasselbe (rules_accepted) und speichert den Zeitpunkt.
export const needsRules = (equipment) => Boolean(equipment?.org?.rules?.length)

function RulesAcceptance({ equipment, accepted, onChange }) {
  if (!needsRules(equipment)) return null
  return (
    <div className="mb-4 rounded-lg border border-fp-amber/40 bg-fp-dark-100 p-3">
      <p className="mb-2 text-sm font-semibold text-fp-amber">Leihregeln von {equipment.org.name}</p>
      <ul className="mb-3 list-disc space-y-1 pl-5 text-sm text-fp-silver/80">
        {equipment.org.rules.map((line, index) => <li key={index}>{line}</li>)}
      </ul>
      <label className="inline-flex items-start gap-2 text-sm text-fp-silver">
        <input type="checkbox" className="mt-1 form-checkbox text-fp-cyan" checked={accepted} onChange={(e) => onChange(e.target.checked)} />
        <span>Ich habe die Leihregeln gelesen und halte sie ein.</span>
      </label>
    </div>
  )
}

export default RulesAcceptance
