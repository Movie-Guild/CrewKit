import React from 'react'
import { AlertTriangle } from 'lucide-react'

function DisclaimerModal({ show, onAccept, onClose }) {
  if (!show) return null

  return (
    <div
      className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-fp-dark-50 border border-fp-amber/30 rounded-xl max-w-lg w-full p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 mb-4">
          <AlertTriangle className="w-8 h-8 text-fp-amber flex-shrink-0" />
          <h2 className="text-xl font-bold text-fp-amber">Wichtiger Hinweis</h2>
        </div>
        <div className="space-y-3 text-fp-silver mb-6">
          <p>
            Die Ausleihe von Equipment über CrewKit erfolgt direkt zwischen Privatpersonen.
            Du leihst an bzw. von <strong className="text-fp-amber">fremden Personen</strong>.
          </p>
          <p>
            <strong className="text-fp-amber">CrewKit übernimmt keinerlei Haftung</strong> für
            Schäden an Equipment, Personen oder sonstige Verluste, die im Zusammenhang
            mit der Ausleihe entstehen.
          </p>
          <p className="text-fp-silver/70 text-sm">
            Bitte überprüfe den Zustand des Equipments vor jeder Übergabe und dokumentiere
            eventuelle Vorschäden.
          </p>
        </div>
        <button
          onClick={onAccept}
          className="w-full py-3 bg-fp-amber text-fp-dark font-bold rounded-lg hover:bg-fp-amber/90 transition-colors"
        >
          Verstanden
        </button>
      </div>
    </div>
  )
}

export default DisclaimerModal
