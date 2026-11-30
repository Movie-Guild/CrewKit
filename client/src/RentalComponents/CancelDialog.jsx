import React, { useContext, useState } from 'react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { formatDeadline } from '../utils/rentalPolicy'
import { getCookie } from '../utils/apiRequest'

// Bestätigte Ausleihe absagen (2026-10-05). Zeigt VOR dem Absagen klar, wie es zählt:
// rechtzeitig (ohne Folgen) / kurzfristig / nach Beginn. Die Einordnung macht am Ende der
// Server (server/core/rental_policy.classify_cancel) -- diese Vorschau nutzt dieselben Regeln.

export function startMoment(agreement) {
  const d = new Date(agreement?.rental_start_date)
  if (isNaN(d)) return null
  return new Date(d.getFullYear(), d.getMonth(), d.getDate(), 0, 0, 0)
}

export function cancelClass(agreement, policy, now = new Date()) {
  const confirmed = agreement?.confirmed_at ? new Date(agreement.confirmed_at) : null
  const grace = (policy?.grace_minutes || 30) * 60 * 1000
  if (confirmed && now - confirmed <= grace) return 'free'
  const deadlineIso = agreement?.cancel_deadline_at || policy?.deadline
  const deadline = deadlineIso ? new Date(deadlineIso) : null
  const start = startMoment(agreement)
  if (!deadline || now < deadline) return 'free'
  if (!start || now < start) return 'late'
  return 'after_start'
}

const CLASS_TEXT = {
  free: { title: 'Rechtzeitig', text: 'Die Absage ist kostenlos und hat keine Folgen.', cls: 'border-green-500/30 text-green-400' },
  late: { title: 'Kurzfristig', text: 'Die Frist ist vorbei. Die Absage kommt als negativer Eintrag in dein Zuverlässigkeits-Profil. Mehrere kurzfristige Absagen können dich als unzuverlässig markieren – das sehen Personen, bei denen du künftig anfragst. Bei Anzeigen mit Mietpreis kann später ein Teil der Miete fällig werden. Grund ist höhere Gewalt? Schreib ihn unten auf: Die andere Seite kann die Absage dann „nicht werten“.', cls: 'border-fp-amber/40 text-fp-amber' },
  after_start: { title: 'Nach Beginn', text: 'Die Ausleihe hat schon begonnen. Die Absage wiegt doppelt so schwer (zwei negative Einträge) und kann dich als unzuverlässig markieren. Bei Anzeigen mit Mietpreis kann später ein Teil der Miete fällig werden. Grund ist höhere Gewalt? Schreib ihn unten auf.', cls: 'border-fp-magenta/40 text-fp-magenta-50' },
}

function CancelDialog({ agreement, policy, otherName, onClose, onDone }) {
  const apiUrl = useContext(ApiUrlContext)
  const [reason, setReason] = useState('')
  const [noShow, setNoShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const cls = cancelClass(agreement, policy)
  const info = noShow
    ? { title: `${otherName || 'Die andere Seite'} ist nicht erschienen`, text: `Dann zählt die Absage für ${otherName || 'die andere Seite'}, nicht für dich. ${otherName || 'Die andere Seite'} bekommt Bescheid und kann widersprechen.`, cls: 'border-fp-cyan/30 text-fp-cyan' }
    : CLASS_TEXT[cls]

  const send = async () => {
    if (busy) return
    setBusy(true)
    try {
      const r = await fetch(`${apiUrl}rental/agreements/${agreement.id}/cancel`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ reason, no_show: noShow }),
      })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) {
        toast.error(data.error || 'Absagen hat nicht geklappt', { autoClose: 5000 })
        return
      }
      toast.info(`Ausleihe abgesagt – ${otherName || 'die andere Seite'} bekommt Bescheid.`, { autoClose: 5000 })
      onDone && onDone()
      onClose()
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-fp-dark/80 overflow-y-auto px-4 py-10" onClick={onClose}>
      <div role="dialog" aria-modal="true" className="mx-auto w-full max-w-md bg-fp-dark-50 border border-fp-magenta/40 rounded-lg p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}>
        <h3 className="text-lg font-semibold text-fp-silver">Ausleihe absagen?</h3>
        <div className={`mt-3 rounded-lg border p-3 text-sm ${info.cls}`}>
          <p className="font-semibold">{info.title}</p>
          <p className="mt-1 text-fp-silver/80">{info.text}</p>
          {!noShow && (agreement.cancel_deadline_at || policy?.deadline) && (
            <p className="mt-1 text-xs text-fp-silver/60">Kostenlose Frist: bis {formatDeadline(agreement.cancel_deadline_at || policy?.deadline)}</p>
          )}
        </div>
        {cls === 'after_start' && (
          <label className="mt-3 flex items-start gap-2 text-sm text-fp-silver cursor-pointer">
            <input type="checkbox" checked={noShow} onChange={(e) => setNoShow(e.target.checked)} className="mt-0.5 w-4 h-4 accent-fp-cyan" />
            <span>{otherName || 'Die andere Seite'} ist nicht erschienen (Übergabe hat nicht stattgefunden).</span>
          </label>
        )}
        <label className="mt-4 block text-sm text-fp-silver/80">
          Grund (optional, sieht {otherName || 'die andere Seite'})
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} rows={3}
            className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 p-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
        </label>
        <div className="mt-5 flex flex-wrap justify-end gap-3">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-fp-cyan/30 text-fp-silver text-sm">Doch nicht</button>
          <button type="button" onClick={send} disabled={busy}
            className="px-4 py-2 rounded-lg bg-fp-magenta-200 text-white text-sm font-medium hover:bg-red-600 disabled:opacity-50">
            Verbindlich absagen
          </button>
        </div>
      </div>
    </div>
  )
}

export default CancelDialog
