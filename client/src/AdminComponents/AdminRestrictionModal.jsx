import React, { useContext, useEffect, useState } from 'react'
import ApiUrlContext from '../Api'
import { toast } from 'react-toastify'
import { X, Lock, ShieldAlert } from 'lucide-react'
import { getCookie } from '../utils/apiRequest'

const DURATION_OPTIONS = [
  { value: '', label: 'Unbefristet' },
  { value: '3', label: '3 Tage' },
  { value: '7', label: '7 Tage' },
  { value: '30', label: '30 Tage' },
  { value: '90', label: '90 Tage' },
  { value: '365', label: '1 Jahr' },
]

function isActive(flag, until) {
  if (!flag) return false
  if (!until) return true
  return new Date(until) > new Date()
}

function formatUntil(until) {
  return until ? `bis ${new Date(until).toLocaleDateString('de-DE')}` : 'unbefristet'
}

// Sperr-Typ 1 ('lock', kompletter Zugriffsentzug) und Typ 2 ('activity', gezielte
// Aktivitätssperre -- Nachrichten/Suche/Projekt-Teilnahme bleiben davon
// ausdrücklich unberührt). Beide unabhängig vom freiwilligen Urlaubsschalter,
// siehe apply_admin_restriction() in app.py.
function AdminRestrictionModal({ show, onClose, targetId, targetType, targetName, currentState, onApplied }) {
  const apiUrl = useContext(ApiUrlContext)
  const [restrictionType, setRestrictionType] = useState('lock')
  const [duration, setDuration] = useState('')
  const [reason, setReason] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (show) {
      setRestrictionType('lock')
      setDuration('')
      setReason('')
    }
  }, [show])

  if (!show) return null

  const lockActive = isActive(currentState?.is_account_locked, currentState?.account_locked_until)
  const activityActive = isActive(currentState?.is_activity_restricted, currentState?.activity_restricted_until)

  const sendRequest = (type, action, extra = {}) => {
    setSubmitting(true)
    fetch(`${apiUrl}admin/${targetType}/${targetId}/restriction`, {
      method: 'PATCH',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ type, action, ...extra }),
    })
      .then(r => {
        if (r.ok) {
          toast.success(action === 'apply' ? 'Maßnahme angewendet' : 'Maßnahme aufgehoben')
          if (onApplied) onApplied()
          onClose()
        } else {
          r.json().then(d => toast.error(d.error || 'Fehler'))
        }
      })
      .catch(() => toast.error('Netzwerkfehler'))
      .finally(() => setSubmitting(false))
  }

  const handleApply = () => {
    if (!reason.trim()) {
      toast.error('Bitte eine Begründung angeben')
      return
    }
    sendRequest(restrictionType, 'apply', {
      duration_days: duration ? parseInt(duration, 10) : null,
      reason: reason.trim(),
    })
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="bg-fp-dark-50 border border-fp-magenta/30 rounded-xl w-full max-w-lg mx-4 shadow-2xl">
        <div className="flex items-center justify-between px-5 py-4 border-b border-fp-cyan/20">
          <h3 className="text-fp-silver font-semibold">Sperren/Einschränken: {targetName}</h3>
          <button aria-label="Schließen" onClick={onClose} className="text-fp-silver/60 hover:text-fp-silver transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {(lockActive || activityActive) && (
            <div className="space-y-2 border border-fp-cyan/20 rounded-lg p-3">
              <p className="text-fp-silver/70 text-xs font-medium">Aktuell aktiv:</p>
              {lockActive && (
                <div className="flex items-center justify-between gap-2 text-sm">
                  <span className="flex items-center gap-1.5 text-fp-magenta-50">
                    <Lock className="w-3.5 h-3.5" /> Kontosperre ({formatUntil(currentState.account_locked_until)})
                    {currentState.account_locked_reason && ` — ${currentState.account_locked_reason}`}
                  </span>
                  <button
                    onClick={() => sendRequest('lock', 'lift')}
                    disabled={submitting}
                    className="text-xs px-2 py-1 rounded bg-fp-dark border border-fp-cyan/20 text-fp-silver hover:text-fp-cyan transition-colors disabled:opacity-50"
                  >
                    Aufheben
                  </button>
                </div>
              )}
              {activityActive && (
                <div className="flex items-center justify-between gap-2 text-sm">
                  <span className="flex items-center gap-1.5 text-fp-amber">
                    <ShieldAlert className="w-3.5 h-3.5" /> Aktivitätssperre ({formatUntil(currentState.activity_restricted_until)})
                    {currentState.activity_restricted_reason && ` — ${currentState.activity_restricted_reason}`}
                  </span>
                  <button
                    onClick={() => sendRequest('activity', 'lift')}
                    disabled={submitting}
                    className="text-xs px-2 py-1 rounded bg-fp-dark border border-fp-cyan/20 text-fp-silver hover:text-fp-cyan transition-colors disabled:opacity-50"
                  >
                    Aufheben
                  </button>
                </div>
              )}
            </div>
          )}

          <div>
            <label className="block text-fp-silver/70 text-xs font-medium mb-1.5">Neue Maßnahme anwenden</label>
            <div className="space-y-2">
              <label className="flex items-start gap-2 text-sm text-fp-silver cursor-pointer">
                <input
                  type="radio"
                  className="mt-1"
                  checked={restrictionType === 'lock'}
                  onChange={() => setRestrictionType('lock')}
                />
                <span>
                  <strong>Komplett sperren</strong>
                  <span className="block text-fp-silver/60 text-xs">Kein Login mehr möglich, bestehende Sitzungen werden sofort beendet.</span>
                </span>
              </label>
              <label className="flex items-start gap-2 text-sm text-fp-silver cursor-pointer">
                <input
                  type="radio"
                  className="mt-1"
                  checked={restrictionType === 'activity'}
                  onChange={() => setRestrictionType('activity')}
                />
                <span>
                  <strong>Aktivität einschränken</strong>
                  <span className="block text-fp-silver/60 text-xs">Keine neuen Anzeigen/Anfragen/Buchungen. Nachrichten, Suche und Projekt-Teilnahme bleiben möglich.</span>
                </span>
              </label>
            </div>
          </div>

          <div>
            <label className="block text-fp-silver/70 text-xs font-medium mb-1.5">Dauer</label>
            <select aria-label="Dauer"
              value={duration}
              onChange={e => setDuration(e.target.value)}
              className="w-full px-3 py-2.5 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm focus:outline-none focus:border-fp-cyan"
            >
              {DURATION_OPTIONS.map(opt => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-fp-silver/70 text-xs font-medium mb-1.5">Begründung (Pflichtfeld — der Account erhält eine Benachrichtigung mit diesem Grund)</label>
            <textarea aria-label="Interne Notiz"
              value={reason}
              onChange={e => setReason(e.target.value)}
              placeholder="z.B. Bezug auf Meldung #12, wiederholt verspätete Rückgaben..."
              rows={3}
              className="w-full px-3 py-2.5 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm placeholder-fp-silver/55 focus:outline-none focus:border-fp-cyan resize-none"
            />
          </div>
        </div>

        <div className="flex items-center justify-end gap-3 px-5 py-4 border-t border-fp-cyan/20">
          <button onClick={onClose} className="px-4 py-2 text-sm text-fp-silver/70 hover:text-fp-silver transition-colors">
            Abbrechen
          </button>
          <button
            onClick={handleApply}
            disabled={submitting || !reason.trim()}
            className="flex items-center gap-2 px-4 py-2 bg-fp-magenta/20 text-fp-magenta-50 border border-fp-magenta/30 rounded-lg text-sm font-medium hover:bg-fp-magenta/30 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {submitting ? 'Wird angewendet...' : 'Maßnahme anwenden'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default AdminRestrictionModal
