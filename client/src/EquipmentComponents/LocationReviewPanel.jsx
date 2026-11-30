import { toast } from 'react-toastify'
import React, { useContext, useState, useEffect } from 'react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { Star, CheckCircle, XCircle, HelpCircle, Send } from 'lucide-react'
import { getCookie } from '../utils/apiRequest'
import ReportLink from '../ReportComponents/ReportLink'

function StarRating({ value, onChange, disabled }) {
  const [hovered, setHovered] = useState(0)
  return (
    <div className="flex gap-1">
      {[1, 2, 3, 4, 5].map(star => (
        <button
          key={star}
          type="button"
          disabled={disabled}
          onClick={() => onChange && onChange(star)}
          onMouseEnter={() => !disabled && setHovered(star)}
          onMouseLeave={() => !disabled && setHovered(0)}
          className="focus:outline-none"
        >
          <Star
            className={`w-5 h-5 transition-colors ${
              star <= (hovered || value || 0)
                ? 'text-fp-amber fill-fp-amber'
                : 'text-fp-silver/55'
            }`}
          />
        </button>
      ))}
    </div>
  )
}

function TriState({ value, onChange, disabled }) {
  const options = [
    { val: true, label: 'Ja', icon: <CheckCircle className="w-4 h-4" />, color: 'text-green-400 border-green-500/50 bg-green-500/10' },
    { val: null, label: 'Unsicher', icon: <HelpCircle className="w-4 h-4" />, color: 'text-fp-silver/60 border-fp-silver/20 bg-fp-dark-100' },
    { val: false, label: 'Nein', icon: <XCircle className="w-4 h-4" />, color: 'text-fp-magenta-50 border-fp-magenta/50 bg-fp-magenta/10' },
  ]
  return (
    <div className="flex gap-2">
      {options.map(opt => (
        <button
          key={String(opt.val)}
          type="button"
          disabled={disabled}
          onClick={() => onChange && onChange(opt.val)}
          className={`flex items-center gap-1 px-3 py-1.5 rounded-lg border text-xs font-medium transition-all ${
            value === opt.val
              ? opt.color + ' ring-1 ring-offset-1 ring-offset-fp-dark'
              : 'text-fp-silver/60 border-fp-silver/10 hover:border-fp-silver/30'
          }`}
        >
          {opt.icon}
          {opt.label}
        </button>
      ))}
    </div>
  )
}

function LocationReviewPanel({ equipmentId }) {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser, role } = UserSessionContext()
  const [data, setData] = useState(null)
  const [showForm, setShowForm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [submitted, setSubmitted] = useState(false)

  const [stillExists, setStillExists] = useState(null)
  const [shootingAllowed, setShootingAllowed] = useState(null)
  const [accessQuality, setAccessQuality] = useState(0)
  const [atmosphere, setAtmosphere] = useState(0)
  const [notes, setNotes] = useState('')
  const [visitedAt, setVisitedAt] = useState('')

  const fetchReviews = () => {
    fetch(`${apiUrl}location/${equipmentId}/reviews`, { credentials: 'include' })
      .then(r => r.ok ? r.json() : null)
      .then(d => setData(d))
      .catch(() => {})
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst nur bei Wechsel des Drehorts neu laden; die Lade-Funktion entsteht bei jedem Rendern neu (als Abhaengigkeit: Endlosschleife)
  useEffect(() => { fetchReviews() }, [equipmentId, apiUrl])

  const handleSubmit = () => {
    if (submitting) return
    setSubmitting(true)
    fetch(`${apiUrl}location/${equipmentId}/reviews`, {
      method: 'POST',
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRF-TOKEN': getCookie('csrf_access_token'),
      },
      body: JSON.stringify({
        still_exists: stillExists,
        shooting_allowed: shootingAllowed,
        access_quality: accessQuality || null,
        atmosphere: atmosphere || null,
        notes: notes || null,
        visited_at: visitedAt || null,
      })
    }).then(async r => {
      if (r.ok) {
        setSubmitted(true)
        setShowForm(false)
        fetchReviews()
      } else {
        // Meldung des Servers zeigen (2026-10-21; vorher nur bei 429 ein alert(), sonst passierte nichts)
        const body = await r.json().catch(() => ({}))
        toast.error(body.error || 'Bericht konnte nicht gespeichert werden')
      }
    }).catch(() => toast.error('Keine Verbindung zum Server'))
      .finally(() => setSubmitting(false))
  }

  if (!data) return null

  const { stats, reviews } = data
  const canReview = !!(currentUser && (role === 'user' || role === 'owner'))

  return (
    <div className="mt-8 border-t border-fp-cyan/10 pt-6">
      <h3 className="text-fp-silver font-semibold mb-4 flex items-center gap-2">
        <span className="text-fp-magenta-50">📍</span>
        Drehort-Status
        {stats.total > 0 && (
          <span className="text-xs text-fp-silver/60 font-normal">({stats.total} {stats.total === 1 ? 'Bericht' : 'Berichte'})</span>
        )}
      </h3>

      {/* Aggregated Stats */}
      {stats.total > 0 && (
        <div className="grid grid-cols-2 gap-3 mb-4">
          {stats.still_exists_pct !== null && (
            <div className="bg-fp-dark-50 border border-fp-cyan/10 rounded-lg p-3 text-center">
              <p className="text-2xl font-bold text-fp-silver">{stats.still_exists_pct}%</p>
              <p className="text-xs text-fp-silver/60 mt-0.5">sagen: Existiert noch</p>
            </div>
          )}
          {stats.shooting_allowed_pct !== null && (
            <div className="bg-fp-dark-50 border border-fp-cyan/10 rounded-lg p-3 text-center">
              <p className="text-2xl font-bold text-fp-silver">{stats.shooting_allowed_pct}%</p>
              <p className="text-xs text-fp-silver/60 mt-0.5">sagen: Drehen erlaubt</p>
            </div>
          )}
          {stats.avg_access_quality !== null && (
            <div className="bg-fp-dark-50 border border-fp-cyan/10 rounded-lg p-3">
              <p className="text-xs text-fp-silver/60 mb-1">Zugänglichkeit</p>
              <StarRating value={Math.round(stats.avg_access_quality)} disabled />
              <p className="text-xs text-fp-silver/55 mt-0.5">{stats.avg_access_quality}/5</p>
            </div>
          )}
          {stats.avg_atmosphere !== null && (
            <div className="bg-fp-dark-50 border border-fp-cyan/10 rounded-lg p-3">
              <p className="text-xs text-fp-silver/60 mb-1">Atmosphäre</p>
              <StarRating value={Math.round(stats.avg_atmosphere)} disabled />
              <p className="text-xs text-fp-silver/55 mt-0.5">{stats.avg_atmosphere}/5</p>
            </div>
          )}
        </div>
      )}

      {/* No reviews yet */}
      {stats.total === 0 && (
        <p className="text-fp-silver/55 text-sm mb-4">Noch kein Erfahrungsbericht.</p>
      )}

      {/* Review Form */}
      {canReview && !submitted && (
        <>
          {!showForm ? (
            <button
              onClick={() => setShowForm(true)}
              className="text-sm text-fp-cyan hover:text-fp-cyan/80 transition-colors underline"
            >
              Erfahrung hinzufügen
            </button>
          ) : (
            <div className="bg-fp-dark-50 border border-fp-cyan/10 rounded-lg p-4 space-y-4">
              <h4 className="text-fp-silver text-sm font-semibold">Deine Erfahrung</h4>

              <div>
                <p className="text-fp-silver/60 text-xs mb-2">Ist dieser Drehort noch zugänglich?</p>
                <TriState value={stillExists} onChange={setStillExists} />
              </div>

              <div>
                <p className="text-fp-silver/60 text-xs mb-2">Darf man dort noch drehen?</p>
                <TriState value={shootingAllowed} onChange={setShootingAllowed} />
              </div>

              <div>
                <p className="text-fp-silver/60 text-xs mb-2">Zugänglichkeit</p>
                <StarRating value={accessQuality} onChange={setAccessQuality} />
              </div>

              <div>
                <p className="text-fp-silver/60 text-xs mb-2">Atmosphäre</p>
                <StarRating value={atmosphere} onChange={setAtmosphere} />
              </div>

              <div>
                <p className="text-fp-silver/60 text-xs mb-2">Wann warst du dort? (optional)</p>
                <input aria-label="Wann warst du dort? (optional)"
                  type="date"
                  value={visitedAt}
                  onChange={e => setVisitedAt(e.target.value)}
                  className="w-full px-3 py-1.5 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm focus:outline-none focus:border-fp-cyan"
                />
              </div>

              <div>
                <p className="text-fp-silver/60 text-xs mb-2">Notizen (optional)</p>
                <textarea aria-label="Deine Erfahrung mit diesem Drehort"
                  value={notes}
                  onChange={e => setNotes(e.target.value)}
                  rows={3}
                  placeholder="Deine Erfahrung mit diesem Drehort..."
                  className="w-full px-3 py-2 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm resize-none focus:outline-none focus:border-fp-cyan"
                />
              </div>

              <div className="flex gap-2 justify-end">
                <button
                  onClick={() => setShowForm(false)}
                  className="text-sm text-fp-silver/60 hover:text-fp-silver px-3 py-1.5 transition-colors"
                >
                  Abbrechen
                </button>
                <button
                  onClick={handleSubmit}
                  disabled={submitting}
                  className="flex items-center gap-1.5 text-sm px-4 py-1.5 bg-fp-magenta/20 text-fp-magenta-50 border border-fp-magenta/30 rounded-lg hover:bg-fp-magenta/30 transition-colors font-medium"
                >
                  <Send className="w-3.5 h-3.5" />
                  Senden
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {submitted && (
        <p className="text-green-400 text-sm mt-2">Danke für deinen Bericht!</p>
      )}

      {/* Recent reviews */}
      {reviews.length > 0 && (
        <div className="mt-4 space-y-2">
          {reviews.slice(0, 3).map(r => (
            <div key={r.id} className="bg-fp-dark-50 border border-fp-cyan/5 rounded-lg p-3 text-xs text-fp-silver/60">
              <div className="flex flex-wrap gap-2 mb-1">
                {r.still_exists !== null && (
                  <span className={r.still_exists ? 'text-green-400' : 'text-fp-magenta-50'}>
                    {r.still_exists ? '✓ Existiert' : '✗ Existiert nicht mehr'}
                  </span>
                )}
                {r.shooting_allowed !== null && (
                  <span className={r.shooting_allowed ? 'text-green-400' : 'text-fp-magenta-50'}>
                    {r.shooting_allowed ? '✓ Drehen erlaubt' : '✗ Drehen nicht erlaubt'}
                  </span>
                )}
              </div>
              {r.notes && <p className="italic">{r.notes}</p>}
              <p className="text-fp-silver/55 mt-1 flex flex-wrap items-center gap-2">
                <span>{r.visited_at ? `Besucht am ${new Date(r.visited_at).toLocaleDateString('de-DE')} · ` : ''}
                {new Date(r.created_at).toLocaleDateString('de-DE')}</span>
                <ReportLink reportType="place_review" targetId={r.id} targetName="Ortsbericht" className="ml-auto" />
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default LocationReviewPanel
