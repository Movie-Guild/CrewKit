import React, { useContext, useEffect, useState } from 'react'
import ApiUrlContext from '../Api'
import QrCode from './QrCode'

// Übergabe-Code (Paket 3, B6, 2026-11-07, Server: core/handover.py). Die Mieter:in zeigt ihn, die Verleih-Seite gibt ihn ein –
// so ist klar, dass die richtige Person da ist. Freiwillig: ohne Code geht die Übergabe auch, ist dann nur nicht „geprüft“.
// QR-Code (2026-11-21): dieselbe Sache zum Scannen. Er öffnet die Ausleih-Seite der Verleih-Seite mit dem Code im Fragment (#code=…);
// dort ist das Feld vorausgefüllt, bestätigt wird weiter von Hand.
export function HandoverCodeCard({ agreement }) {
  const apiUrl = useContext(ApiUrlContext)
  const [info, setInfo] = useState(null)
  useEffect(() => {
    if (!agreement?.id || agreement.agreement_status !== 'active' || agreement.handed_over_at) { setInfo(null); return undefined }
    let cancelled = false
    fetch(`${apiUrl}rental/agreements/${agreement.id}/handover-code`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (!cancelled) setInfo(d?.code ? d : null) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [apiUrl, agreement?.id, agreement?.agreement_status, agreement?.handed_over_at])
  if (!info) return null
  const { code, qr } = info
  return (
    <div className="mt-4 rounded-lg border border-fp-amber/40 bg-fp-amber/10 p-4 text-center">
      <p className="text-xs uppercase tracking-wide text-fp-amber">Dein Übergabe-Code</p>
      <p className="ck-pixelschrift ck-code mt-1 font-mono text-3xl tracking-[0.3em] text-fp-silver" aria-label={`Code ${code.split('').join(' ')}`}>{`${code.slice(0, 3)} ${code.slice(3)}`}</p>
      {Array.isArray(qr) && qr.length > 0 && (
        <div className="mt-3">
          <QrCode rows={qr} label="QR-Code mit deinem Übergabe-Code zum Scannen für die verleihende Person" size={168} />
          <p className="mt-2 text-xs text-fp-silver/70">Oder die verleihende Person scannt den QR-Code mit der Handy-Kamera: Die Seite öffnet sich mit dem Code.</p>
        </div>
      )}
      <p className="mt-2 text-sm text-fp-silver/75">
        Nenne oder zeig der verleihenden Person bei der Übergabe diesen Code – so ist klar, dass die richtige Person da ist. Halte deinen Ausweis bereit.
        Gib den Code nie über den Chat weiter.
      </p>
    </div>
  )
}

// Code aus dem QR-Code: steht als #code=123456 in der Adresse. Einmal lesen, aus der Adresszeile räumen (Verlauf, Zurück-Knopf) und
// für DIESE Seite merken – ein Code einer anderen Ausleihe darf nie eingetragen werden (5 Fehlversuche, dann gesperrt).
let scanned = null
function readScannedCode() {
  const path = window.location.pathname
  if (scanned && scanned.path === path) return scanned.code
  const match = /(?:^#|&)code=(\d{6})(?:&|$)/.exec(window.location.hash || '')
  if (!match) return ''
  scanned = { path, code: match[1] }
  try { window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search) } catch { /* ohne Verlauf: egal */ }
  return match[1]
}

export function HandoverCodeInput({ onSubmit, busy, other }) {
  const [fromQr] = useState(() => readScannedCode())
  const [code, setCode] = useState(fromQr)
  const digits = code.replace(/\D/g, '')
  const wrongLength = digits.length > 0 && digits.length !== 6   // halb eingetippt: nicht still ohne Code bestätigen
  return (
    <div className="w-full rounded-lg border border-fp-cyan/20 bg-fp-dark p-3">
      <label className="block text-sm text-fp-silver">
        Code von {other || 'der anfragenden Person'} <span className="text-fp-silver/60">(6 Ziffern, freiwillig)</span>
        <div className="mt-1 flex flex-col gap-2 sm:flex-row">
          <input inputMode="numeric" autoComplete="off" maxLength={7} value={code} onChange={(e) => setCode(e.target.value)} placeholder="123 456"
            className="w-full min-w-0 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 font-mono tracking-widest text-fp-silver outline-none focus:border-fp-cyan sm:flex-1" />
          <button type="button" disabled={busy || wrongLength} onClick={() => onSubmit(digits)}
            className="rounded-lg bg-fp-cyan px-4 py-2 text-sm font-medium text-fp-dark hover:bg-fp-amber disabled:opacity-50 sm:shrink-0">Übergabe bestätigen</button>
        </div>
      </label>
      {wrongLength && <p role="alert" className="mt-2 text-sm text-fp-magenta-50">Der Code hat 6 Ziffern.</p>}
      {fromQr && digits === fromQr && <p className="mt-2 text-sm text-fp-cyan">Code aus dem QR-Code übernommen. Prüft den Ausweis und bestätigt dann die Übergabe.</p>}
      <p className="mt-2 text-xs text-fp-silver/60">
        Lass dir den Code und den Ausweis zeigen: Mit Code ist die Übergabe „geprüft“. Ohne Code (leer lassen) geht es auch.
      </p>
    </div>
  )
}
