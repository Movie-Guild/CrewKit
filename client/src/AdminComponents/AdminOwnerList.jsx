import React, { useContext, useEffect, useState } from 'react'
import ApiUrlContext from '../Api'
import { toast } from 'react-toastify'
import { authFetch } from '../utils/authFetch'
import { Search, ExternalLink, Ban, Trash2, MessageSquare, ChevronDown, BadgeCheck, BadgeAlert } from 'lucide-react'
import AdminMessageModal from './AdminMessageModal'
import TwoFactorAdmin from './TwoFactorAdmin'
import AdminRestrictionModal from './AdminRestrictionModal'
import { getCookie } from '../utils/apiRequest'
import { AccountFilterChips, applyAccountFilter } from './accountFilters'

function AdminOwnerList({ isSuperAdmin }) {
  const apiUrl = useContext(ApiUrlContext)
  const [owners, setOwners] = useState([])
  const [search, setSearch] = useState('')
  const [accountFilter, setAccountFilter] = useState('all')
  const [confirmDelete, setConfirmDelete] = useState(null)
  const [messageTarget, setMessageTarget] = useState(null)
  const [restrictionTarget, setRestrictionTarget] = useState(null)
  const [expandedId, setExpandedId] = useState(null)
  const [detailData, setDetailData] = useState({})

  const fetchOwners = () => {
    authFetch(`${apiUrl}admin/owners`)
      .then(r => r.ok ? r.json() : [])
      .then(data => setOwners(data))
      .catch(() => {})
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst nur bei Seitenaufruf neu laden; die Lade-Funktion entsteht bei jedem Rendern neu (als Abhaengigkeit: Endlosschleife)
  useEffect(() => { fetchOwners() }, [apiUrl])

  const isRestrictionActive = (flag, until) => {
    if (!flag) return false
    if (!until) return true
    return new Date(until) > new Date()
  }

  const deleteOwner = (ownerId) => {
    fetch(`${apiUrl}admin/owner/${ownerId}`, {
      method: 'DELETE',
      credentials: 'include',
      headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
    }).then(r => {
      if (r.ok) {
        toast.success('Anbieter gelöscht')
        setConfirmDelete(null)
        fetchOwners()
      }
    }).catch(() => toast.error('Netzwerkfehler'))
  }

  const toggleExpand = (ownerId) => {
    if (expandedId === ownerId) {
      setExpandedId(null)
      return
    }
    setExpandedId(ownerId)
    if (!detailData[ownerId]) {
      fetch(`${apiUrl}admin/owner/${ownerId}/detail`, { credentials: 'include' })
        .then(r => r.ok ? r.json() : null)
        .then(data => { if (data) setDetailData(prev => ({ ...prev, [ownerId]: data })) })
        .catch(() => {})
    }
  }

  const filtered = applyAccountFilter(owners, accountFilter).filter(o => {
    const term = search.toLowerCase()
    return !term ||
      `${o.firstName} ${o.lastName}`.toLowerCase().includes(term) ||
      o.email?.toLowerCase().includes(term) ||
      o.city?.toLowerCase().includes(term)
  })

  return (
    <div>
      <h2 className="text-2xl font-bold text-fp-silver mb-6">Anbieter ({owners.length})</h2>

      <AccountFilterChips value={accountFilter} onChange={setAccountFilter} rows={owners} hide={['admins', 'minor']} />
      <div className="relative mb-4">
        <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-fp-silver/60" />
        <input aria-label="Anbieter suchen"
          type="text"
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Name, E-Mail oder Stadt suchen..."
          className="w-full pl-10 pr-4 py-2.5 bg-fp-dark-50 border border-fp-cyan/20 rounded-lg text-fp-silver text-sm placeholder-fp-silver/55 focus:outline-none focus:border-fp-cyan"
        />
      </div>

      <div tabIndex={0} role="region" aria-label="Tabelle Anbieter:innen (seitlich scrollbar)" className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-fp-cyan/20">
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium">Name</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden md:table-cell">E-Mail</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden lg:table-cell">Stadt</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden lg:table-cell">Equipment</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium">Status</th>
              <th className="text-right px-4 py-3 text-fp-silver/70 font-medium">Aktionen</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map(owner => {
              const isExpanded = expandedId === owner.id
              const detail = detailData[owner.id]
              return (
                <React.Fragment key={owner.id}>
                  <tr className="border-b border-fp-cyan/10 hover:bg-fp-dark-100 transition-colors">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <button onClick={() => toggleExpand(owner.id)} aria-expanded={isExpanded} aria-label={isExpanded ? 'Details zuklappen' : 'Details aufklappen'} className="text-fp-silver/55 hover:text-fp-cyan transition-colors">
                          <ChevronDown className={`w-4 h-4 transition-transform ${isExpanded ? 'rotate-180' : ''}`} />
                        </button>
                        <span className="text-fp-silver">{owner.firstName} {owner.lastName}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-fp-silver/70 hidden md:table-cell">
                      <div className="flex items-center gap-1.5">
                        {owner.email}
                        {owner.email_verified_at ? (
                          <BadgeCheck className="w-3.5 h-3.5 text-green-400 flex-shrink-0" title="E-Mail verifiziert" />
                        ) : (
                          <BadgeAlert className="w-3.5 h-3.5 text-fp-amber flex-shrink-0" title="E-Mail nicht verifiziert" />
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-fp-silver/70 hidden lg:table-cell">{owner.city || '-'}</td>
                    <td className="px-4 py-3 text-fp-silver/70 hidden lg:table-cell">{owner.equipment_count ?? 0}</td>
                    <td className="px-4 py-3">
                      {isRestrictionActive(owner.is_account_locked, owner.account_locked_until) ? (
                        <span className="text-xs bg-fp-magenta/20 text-fp-magenta-50 px-2 py-0.5 rounded-full">Gesperrt</span>
                      ) : isRestrictionActive(owner.is_activity_restricted, owner.activity_restricted_until) ? (
                        <span className="text-xs bg-fp-amber/20 text-fp-amber px-2 py-0.5 rounded-full">Eingeschränkt</span>
                      ) : (
                        <span className="text-xs bg-green-500/20 text-green-400 px-2 py-0.5 rounded-full">Aktiv</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          onClick={() => setMessageTarget({ id: owner.id, type: 'owner', name: `${owner.firstName} ${owner.lastName}` })}
                          className="p-1.5 text-fp-silver/60 hover:text-fp-cyan transition-colors rounded hover:bg-fp-dark"
                          title="Nachricht senden"
                        >
                          <MessageSquare className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => window.open(`/equipment_owner/${owner.id}`, '_blank')}
                          className="p-1.5 text-fp-silver/60 hover:text-fp-cyan transition-colors rounded hover:bg-fp-dark"
                          title="Profil ansehen"
                        >
                          <ExternalLink className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => setRestrictionTarget(owner)}
                          className={`p-1.5 transition-colors rounded hover:bg-fp-dark ${(isRestrictionActive(owner.is_account_locked, owner.account_locked_until) || isRestrictionActive(owner.is_activity_restricted, owner.activity_restricted_until)) ? 'text-fp-magenta-50' : 'text-fp-silver/60 hover:text-fp-magenta-50'}`}
                          title="Sperren / Einschränken"
                        >
                          <Ban className="w-4 h-4" />
                        </button>
                        {isSuperAdmin && (confirmDelete === owner.id ? (
                          <div className="flex items-center gap-1">
                            <button
                              onClick={() => deleteOwner(owner.id)}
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
                            onClick={() => setConfirmDelete(owner.id)}
                            className="p-1.5 text-fp-silver/60 hover:text-fp-magenta-50 transition-colors rounded hover:bg-fp-dark"
                            title="Löschen"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        ))}
                      </div>
                    </td>
                  </tr>
                  {isExpanded && (
                    <tr className="border-b border-fp-cyan/10">
                      <td colSpan={6} className="px-4 py-3 bg-fp-dark/50">
                        {detail ? (
                          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                            <div>
                              <span className="text-fp-silver/60 text-xs">Registriert</span>
                              <p className="text-fp-silver">{detail.created_at ? new Date(detail.created_at).toLocaleDateString('de-DE') : '-'}</p>
                            </div>
                            <div>
                              <span className="text-fp-silver/60 text-xs">Anzeigen</span>
                              <p className="text-fp-silver">{detail.equipment_count}</p>
                            </div>
                            <div>
                              <span className="text-fp-silver/60 text-xs">Meldungen gegen</span>
                              <p className={detail.reports_against > 0 ? 'text-fp-magenta-50 font-medium' : 'text-fp-silver'}>{detail.reports_against}</p>
                            </div>
                            <div>
                              <span className="text-fp-silver/60 text-xs">Vereinbarungen</span>
                              <p className="text-fp-silver">{detail.agreement_count}</p>
                            </div>
                            <TwoFactorAdmin type="owner" id={owner.id} enabled={detail.two_factor} isSuperAdmin={isSuperAdmin} />
                          </div>
                        ) : (
                          <span className="text-fp-silver/55 text-sm">Laden...</span>
                        )}
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              )
            })}
          </tbody>
        </table>
        {filtered.length === 0 && (
          <div className="text-fp-silver/60 text-center py-8 text-sm">Keine Anbieter gefunden.</div>
        )}
      </div>

      <AdminMessageModal
        show={!!messageTarget}
        onClose={() => setMessageTarget(null)}
        recipientId={messageTarget?.id}
        recipientType={messageTarget?.type}
        recipientName={messageTarget?.name}
      />

      <AdminRestrictionModal
        show={!!restrictionTarget}
        onClose={() => setRestrictionTarget(null)}
        targetId={restrictionTarget?.id}
        targetType="owner"
        targetName={restrictionTarget ? `${restrictionTarget.firstName} ${restrictionTarget.lastName}` : ''}
        currentState={restrictionTarget}
        onApplied={fetchOwners}
      />
    </div>
  )
}

export default AdminOwnerList
