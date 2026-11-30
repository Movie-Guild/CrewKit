import React, { useContext, useState } from 'react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { useConfirm } from '../components/ConfirmDialog'
import { formatCents } from '../utils/rentalPolicy'
import { getCookie } from '../utils/apiRequest'

// Individueller Rabatt der verleihenden Person auf eine Anfrage (2026-10-06,
// server/routes/discounts.py). Prozent ODER fester Betrag, mit Rückfrage.
// Nach der verbindlichen Bestätigung kann ein Rabatt nur noch steigen.

function DiscountDialog({ agreementId, basePriceCents, otherName, onClose, onDone }) {
  const apiUrl = useContext(ApiUrlContext)
  const [mode, setMode] = useState('percent')
  const [value, setValue] = useState('')
  const [label, setLabel] = useState('')
  const [busy, setBusy] = useState(false)
  const [dialog, ask] = useConfirm()

  const number = parseFloat(String(value).replace(',', '.')) || 0
  const amountCents = mode === 'percent' ? Math.round((basePriceCents || 0) * number / 100) : Math.round(number * 100)

  const send = async () => {
    if (number <= 0 || busy) return
    const what = mode === 'percent' ? `${number} %` : formatCents(amountCents)
    const ok = await ask({
      title: 'Rabatt geben?',
      text: `Wirklich ${what} Rabatt für ${otherName || 'diese Anfrage'} geben?` +
        (basePriceCents > 0 ? `\nMiete: ${formatCents(basePriceCents)} → ${formatCents(Math.max(0, basePriceCents - amountCents))}` : ''),
      confirmLabel: `Ja, ${what} Rabatt geben`,
    })
    if (!ok) return
    setBusy(true)
    try {
      const r = await fetch(`${apiUrl}rental/agreements/${agreementId}/discount`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify(mode === 'percent' ? { percent: number, label } : { amount_cents: amountCents, label }),
      })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) {
        toast.error(data.error || 'Rabatt hat nicht geklappt', { autoClose: 5000 })
        return
      }
      toast.success(`🎁 Rabatt gegeben – ${otherName || 'die andere Seite'} bekommt Bescheid.`, { autoClose: 4000 })
      onDone && onDone()
      onClose()
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-fp-dark/80 overflow-y-auto px-4 py-10" onClick={onClose}>
      {dialog}
      <div role="dialog" aria-modal="true" className="mx-auto w-full max-w-md bg-fp-dark-50 border border-fp-amber/40 rounded-lg p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}>
        <h3 className="text-lg font-semibold text-fp-silver">🎁 Rabatt geben</h3>
        <p className="mt-1 text-sm text-fp-silver/70">
          Zum Beispiel für eine lange Ausleihe, viele Teile oder eine ruhige Zeit. {basePriceCents > 0 ? `Miete laut Anzeige: ${formatCents(basePriceCents)}.` : 'Diese Ausleihe ist kostenlos.'}
        </p>
        <div className="mt-4 flex gap-2">
          {[['percent', 'Prozent'], ['amount', 'Betrag (€)']].map(([key, text]) => (
            <button key={key} type="button" onClick={() => setMode(key)}
              className={`px-3 py-1.5 rounded-full text-sm border ${mode === key ? 'bg-fp-cyan/20 border-fp-cyan/50 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/60'}`}>
              {text}
            </button>
          ))}
        </div>
        <label className="mt-3 block text-sm text-fp-silver/80">{mode === 'percent' ? 'Rabatt in %' : 'Rabatt in €'}
          <input type="number" min="0" step={mode === 'percent' ? '1' : '0.5'} value={value} onChange={(e) => setValue(e.target.value)}
            className="mt-1 w-32 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-2 py-1.5 text-fp-silver" />
        </label>
        {number > 0 && basePriceCents > 0 && (
          <p className="mt-2 text-sm text-fp-amber">= {formatCents(amountCents)} weniger, neu {formatCents(Math.max(0, basePriceCents - amountCents))}</p>
        )}
        <label className="mt-3 block text-sm text-fp-silver/80">Hinweis (optional, sieht {otherName || 'die andere Seite'})
          <input type="text" maxLength={60} value={label} onChange={(e) => setLabel(e.target.value)} placeholder="z. B. Studi-Rabatt"
            className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-2 py-1.5 text-fp-silver" />
        </label>
        <div className="mt-5 flex flex-wrap justify-end gap-3">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-fp-cyan/30 text-fp-silver text-sm">Abbrechen</button>
          <button type="button" onClick={send} disabled={busy || number <= 0}
            className="px-4 py-2 rounded-lg bg-fp-amber text-fp-dark text-sm font-medium hover:bg-fp-cyan disabled:opacity-50">Weiter</button>
        </div>
      </div>
    </div>
  )
}

export default DiscountDialog
