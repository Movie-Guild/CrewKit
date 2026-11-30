import React, { useContext, useEffect, useState } from 'react'
import ApiUrlContext from '../Api'
import { toast } from 'react-toastify'
import { authFetch } from '../utils/authFetch'
import { Search, ExternalLink, Trash2, ClipboardCheck } from 'lucide-react'
import { apiRequest, errorText, getCookie } from '../utils/apiRequest'

const TIER_LABELS = { 1: 'T1 Einsteiger', 2: 'T2 Mittelklasse', 3: 'T3 Profi', 4: 'T4 Kino' }

function AdminEquipmentList() {
  const apiUrl = useContext(ApiUrlContext)
  const [equipment, setEquipment] = useState([])
  const [search, setSearch] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(null)
  const [reviewTarget, setReviewTarget] = useState(null)
  const [reviewValue, setReviewValue] = useState('')
  const [reviewTier, setReviewTier] = useState(1)

  const fetchEquipment = () => {
    authFetch(`${apiUrl}admin/equipment`)
      .then(r => r.ok ? r.json() : [])
      .then(data => setEquipment(data))
      .catch(() => {})
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst nur bei Seitenaufruf neu laden; die Lade-Funktion entsteht bei jedem Rendern neu (als Abhaengigkeit: Endlosschleife)
  useEffect(() => { fetchEquipment() }, [apiUrl])

  // Tipp der Woche (2026-10-22, server core/listing_promo.py): aktuelle Tipps markieren, setzen/beenden
  const [tipIds, setTipIds] = useState(new Set())
  const loadTips = () => fetch(`${apiUrl}equipment/tips`).then(r => (r.ok ? r.json() : []))
    .then(d => setTipIds(new Set((Array.isArray(d) ? d : []).map(t => t.id)))).catch(() => {})
  useEffect(() => { loadTips() }, [apiUrl])  // eslint-disable-line react-hooks/exhaustive-deps
  const toggleTip = async (eq) => {
    const on = !tipIds.has(eq.id)
    let body = {}
    if (on) {
      const note = window.prompt(`„${eq.name}“ als Tipp der Woche (7 Tage). Kurzer Satz, warum (optional, öffentlich):`, '')
      if (note === null) return
      body = { note }
    }
    const { ok, data } = await apiRequest(apiUrl, `admin/equipment/${eq.id}/tip`, on ? 'POST' : 'DELETE', body)
    if (!ok) return toast.error(errorText(data))
    toast.success(on ? 'Tipp der Woche gesetzt – Anbieter:in bekommt Bescheid' : 'Tipp beendet')
    loadTips()
  }

  const openReview = (eq) => {
    setReviewTarget(eq)
    setReviewValue(eq.estimated_value ? String(eq.estimated_value) : '')
    setReviewTier(eq.value_tier || 1)
  }

  const confirmReview = () => {
    fetch(`${apiUrl}admin/equipment/${reviewTarget.id}`, {
      method: 'PATCH',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({
        estimated_value: parseFloat(reviewValue) || 0,
        value_tier: reviewTier,
        value_status: 'auto_approved',
      })
    }).then(r => {
      if (r.ok) {
        toast.success('Wert bestätigt')
        setReviewTarget(null)
        fetchEquipment()
      } else {
        r.json().then(d => toast.error(d.error || 'Fehler'))
      }
    }).catch(() => toast.error('Netzwerkfehler'))
  }

  const unhide = async (eq) => {
    if (!window.confirm(`„${eq.name}“ wieder erlauben?`)) return
    const r = await fetch(`${apiUrl}admin/moderate`, {
      method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ kind: 'equipment', id: eq.id, action: 'unhide' }),
    })
    if (r.ok) { toast.success('Wieder erlaubt – Anbieter:in kann reaktivieren'); fetchEquipment() } else toast.error('Fehler')
  }

  // Entfernen nur mit Begründung (geht an den Anbieter); mit Historie wird archiviert statt gelöscht (2026-10-20)
  const deleteEquipment = (eqId) => {
    const reason = window.prompt('Begründung für den Anbieter (mind. 10 Zeichen):')
    if (reason === null) return
    fetch(`${apiUrl}admin/equipment/${eqId}`, {
      method: 'DELETE',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ reason }),
    }).then(r => r.json().then(d => {
      if (r.ok) {
        toast.success(d.message || 'Entfernt')
        setConfirmDelete(null)
        fetchEquipment()
      } else toast.error(d.error || 'Fehler')
    })).catch(() => toast.error('Netzwerkfehler'))
  }

  const filtered = equipment.filter(e => {
    const term = search.toLowerCase()
    return !term ||
      e.name?.toLowerCase().includes(term) ||
      e.make?.toLowerCase().includes(term) ||
      e.model?.toLowerCase().includes(term) ||
      e.city?.toLowerCase().includes(term) ||
      e.owner?.firstName?.toLowerCase().includes(term) ||
      e.owner?.lastName?.toLowerCase().includes(term)
  })

  const listingTypeLabel = (type) => {
    switch (type) {
      case 'studio': return 'Studio'
      case 'location': return 'Drehort'
      default: return 'Equipment'
    }
  }

  const needsReview = filtered.filter(e => e.value_status === 'needs_review' || e.value_status === 'manual_required')

  return (
    <div>
      <div className="flex items-center gap-4 mb-6">
        <h2 className="text-2xl font-bold text-fp-silver">Equipment ({equipment.length})</h2>
        {needsReview.length > 0 && (
          <span className="px-3 py-1 bg-fp-amber/20 border border-fp-amber/40 text-fp-amber text-sm rounded-full font-medium">
            {needsReview.length} Wert-Review ausstehend
          </span>
        )}
      </div>

      <div className="relative mb-4">
        <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-fp-silver/60" />
        <input aria-label="Anzeigen suchen"
          type="text"
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Name, Marke, Stadt oder Anbieter suchen..."
          className="w-full pl-10 pr-4 py-2.5 bg-fp-dark-50 border border-fp-cyan/20 rounded-lg text-fp-silver text-sm placeholder-fp-silver/55 focus:outline-none focus:border-fp-cyan"
        />
      </div>

      <div tabIndex={0} role="region" aria-label="Tabelle Anzeigen (seitlich scrollbar)" className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-fp-cyan/20">
              <th className="text-left px-2 md:px-4 py-3 text-fp-silver/70 font-medium">Name</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden md:table-cell">Wert</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden md:table-cell">Typ</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden lg:table-cell">Anbieter</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden lg:table-cell">Stadt</th>
              <th className="text-right px-2 md:px-4 py-3 text-fp-silver/70 font-medium">Aktionen</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map(eq => (
              <tr key={eq.id} className="border-b border-fp-cyan/10 hover:bg-fp-dark-100 transition-colors">
                <td className="px-2 md:px-4 py-3">
                  <div>
                    <span className="text-fp-silver">{eq.name}</span>
                    {eq.moderation_hidden_at ? <span className="ml-2 text-[10px] text-fp-magenta-50">von der Moderation entfernt</span>
                      : eq.is_active === false && <span className="ml-2 text-[10px] text-fp-silver/60">inaktiv</span>}
                    {eq.make && <span className="text-fp-silver/60 text-xs ml-2">{eq.make} {eq.model}</span>}
                  </div>
                </td>
                <td className="px-4 py-3 hidden md:table-cell">
                  {eq.estimated_value ? (
                    <div className="flex flex-col gap-0.5">
                      <span className="text-fp-silver text-xs font-medium">{eq.estimated_value.toFixed(0)}€</span>
                      <span className={`text-[10px] ${eq.value_status === 'auto_approved' ? 'text-green-400' : eq.value_status === 'needs_review' ? 'text-fp-amber' : 'text-fp-magenta-50'}`}>
                        {eq.value_status === 'auto_approved' ? '✓ OK' : eq.value_status === 'needs_review' ? '⚠ Review' : '✗ Manuell'}
                      </span>
                    </div>
                  ) : (
                    <span className="text-fp-silver/30 text-xs">—</span>
                  )}
                </td>
                <td className="px-4 py-3 text-fp-silver/70 hidden md:table-cell">{listingTypeLabel(eq.listing_type)}</td>
                <td className="px-4 py-3 text-fp-silver/70 hidden lg:table-cell">
                  {eq.owner ? `${eq.owner.firstName} ${eq.owner.lastName}` : '-'}
                </td>
                <td className="px-4 py-3 text-fp-silver/70 hidden lg:table-cell">{eq.city || '-'}</td>
                <td className="px-2 md:px-4 py-3">
                  <div className="flex items-center justify-end gap-1">
                    {(eq.value_status === 'needs_review' || eq.value_status === 'manual_required') && (
                      <button
                        onClick={() => openReview(eq)}
                        className="p-1.5 text-fp-amber hover:text-fp-amber/70 transition-colors rounded hover:bg-fp-dark"
                        title="Wert prüfen und bestätigen"
                      >
                        <ClipboardCheck className="w-4 h-4" />
                      </button>
                    )}
                    {eq.is_active !== false && (
                      <button onClick={() => toggleTip(eq)} aria-pressed={tipIds.has(eq.id)}
                        title={tipIds.has(eq.id) ? 'Tipp der Woche beenden' : 'Als Tipp der Woche oben in Entdecken zeigen'}
                        className={`px-2 py-1 text-xs rounded border ${tipIds.has(eq.id) ? 'border-fp-amber bg-fp-amber/15 text-fp-amber' : 'border-fp-cyan/20 text-fp-silver/60 hover:text-fp-amber'}`}>
                        ⭐ {tipIds.has(eq.id) ? 'Tipp' : 'Tipp?'}
                      </button>
                    )}
                    <button
                      onClick={() => window.open(`/equipment/${eq.id}`, '_blank')}
                      className="p-1.5 text-fp-silver/60 hover:text-fp-cyan transition-colors rounded hover:bg-fp-dark"
                      title="Anzeige ansehen"
                    >
                      <ExternalLink className="w-4 h-4" />
                    </button>
                    {/* Von der Moderation entfernt: wieder erlauben (Anbieter:in kann dann selbst reaktivieren) */}
                    {eq.moderation_hidden_at ? (
                      <button onClick={() => unhide(eq)} title={`Entfernt: ${eq.moderation_reason || ''}`}
                        className="px-2 py-1 text-xs rounded border border-green-500/40 text-green-400">Wieder erlauben</button>
                    ) : confirmDelete === eq.id ? (
                      <div className="flex items-center gap-1">
                        <button
                          onClick={() => deleteEquipment(eq.id)}
                          className="px-2 py-1 text-xs bg-fp-magenta-200 text-white rounded hover:bg-red-600"
                        >
                          Ja
                        </button>
                        <button
                          onClick={() => setConfirmDelete(null)}
                          className="px-2 py-1 text-xs bg-fp-dark border border-fp-cyan/20 text-fp-silver rounded"
                        >
                          Nein
                        </button>
                      </div>
                    ) : (
                      <button
                        onClick={() => setConfirmDelete(eq.id)}
                        className="p-1.5 text-fp-silver/60 hover:text-fp-magenta-50 transition-colors rounded hover:bg-fp-dark"
                        title="Entfernen (mit Begründung; mit Verlauf nur archiviert)"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {filtered.length === 0 && (
          <div className="text-fp-silver/60 text-center py-8 text-sm">Kein Equipment gefunden.</div>
        )}
      </div>

      {reviewTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="bg-fp-dark-50 border border-fp-amber/30 rounded-xl w-full max-w-md mx-4 shadow-2xl p-6 space-y-4">
            <h3 className="text-fp-silver font-semibold flex items-center gap-2">
              <ClipboardCheck className="w-5 h-5 text-fp-amber" />
              Wert prüfen: {reviewTarget.name}
            </h3>
            <p className="text-fp-silver/60 text-xs">
              {reviewTarget.make} {reviewTarget.model} — aktueller Status:{' '}
              {reviewTarget.value_status === 'needs_review' ? 'Review ausstehend' : 'Manuelle Prüfung nötig'}
            </p>
            <div>
              <label className="block text-fp-silver/70 text-xs font-medium mb-1.5">Wert für die Wertklasse (€)</label>
              <input aria-label="Wert für die Wertklasse (€)"
                type="number"
                min="0"
                step="1"
                value={reviewValue}
                onChange={e => setReviewValue(e.target.value)}
                className="w-full px-3 py-2 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm focus:outline-none focus:border-fp-cyan"
              />
            </div>
            <div>
              <label className="block text-fp-silver/70 text-xs font-medium mb-1.5">Tier</label>
              <select aria-label="Tier"
                value={reviewTier}
                onChange={e => setReviewTier(parseInt(e.target.value, 10))}
                className="w-full px-3 py-2 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm focus:outline-none focus:border-fp-cyan"
              >
                {Object.entries(TIER_LABELS).map(([tier, label]) => (
                  <option key={tier} value={tier}>{label}</option>
                ))}
              </select>
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={() => setReviewTarget(null)}
                className="px-4 py-2 text-sm text-fp-silver/70 hover:text-fp-silver transition-colors"
              >
                Abbrechen
              </button>
              <button
                onClick={confirmReview}
                className="px-4 py-2 text-sm bg-fp-amber/20 text-fp-amber border border-fp-amber/30 rounded-lg hover:bg-fp-amber/30 transition-colors font-medium"
              >
                Bestätigen
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default AdminEquipmentList
