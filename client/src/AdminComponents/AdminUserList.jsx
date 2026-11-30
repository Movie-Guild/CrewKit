import React, { useContext, useEffect, useState } from 'react'
import ApiUrlContext from '../Api'
import { toast } from 'react-toastify'
import { authFetch } from '../utils/authFetch'
import { Search, ExternalLink, Ban, Trash2, Shield, ShieldOff, MessageSquare, ChevronDown, BadgeCheck, BadgeAlert } from 'lucide-react'
import AdminMessageModal from './AdminMessageModal'
import TwoFactorAdmin from './TwoFactorAdmin'
import AdminRestrictionModal from './AdminRestrictionModal'
import { getCookie } from '../utils/apiRequest'
import { AccountFilterChips, applyAccountFilter } from './accountFilters'

function AdminUserList({ isSuperAdmin }) {
  const apiUrl = useContext(ApiUrlContext)
  const [users, setUsers] = useState([])
  const [search, setSearch] = useState('')
  const [accountFilter, setAccountFilter] = useState('all')
  const [confirmDelete, setConfirmDelete] = useState(null)
  const [confirmAdmin, setConfirmAdmin] = useState(null) // { id, name, currentAdmin }
  const [messageTarget, setMessageTarget] = useState(null)
  const [restrictionTarget, setRestrictionTarget] = useState(null)
  const [expandedId, setExpandedId] = useState(null)
  const [detailData, setDetailData] = useState({})

  const fetchUsers = () => {
    authFetch(`${apiUrl}admin/users`)
      .then(r => r.ok ? r.json() : [])
      .then(data => setUsers(data))
      .catch(() => {})
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst nur bei Seitenaufruf neu laden; die Lade-Funktion entsteht bei jedem Rendern neu (als Abhaengigkeit: Endlosschleife)
  useEffect(() => { fetchUsers() }, [apiUrl])

  const isRestrictionActive = (flag, until) => {
    if (!flag) return false
    if (!until) return true
    return new Date(until) > new Date()
  }

  const toggleAdmin = (userId, currentAdmin) => {
    fetch(`${apiUrl}admin/user/${userId}`, {
      method: 'PATCH',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ is_admin: !currentAdmin })
    }).then(r => {
      if (r.ok) {
        toast.success(!currentAdmin ? 'Admin-Rechte vergeben' : 'Admin-Rechte entzogen')
        fetchUsers()
      } else {
        r.json().then(d => toast.error(d.error || 'Fehler'))
      }
    }).catch(() => toast.error('Netzwerkfehler'))
  }

  const deleteUser = (userId) => {
    fetch(`${apiUrl}admin/user/${userId}`, {
      method: 'DELETE',
      credentials: 'include',
      headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
    }).then(r => {
      if (r.ok) {
        toast.success('Benutzer gelöscht')
        setConfirmDelete(null)
        fetchUsers()
      } else {
        r.json().then(d => toast.error(d.error || 'Fehler'))
      }
    }).catch(() => toast.error('Netzwerkfehler'))
  }

  const toggleExpand = (userId) => {
    if (expandedId === userId) {
      setExpandedId(null)
      return
    }
    setExpandedId(userId)
    if (!detailData[userId]) {
      fetch(`${apiUrl}admin/user/${userId}/detail`, { credentials: 'include' })
        .then(r => r.ok ? r.json() : null)
        .then(data => { if (data) setDetailData(prev => ({ ...prev, [userId]: data })) })
        .catch(() => {})
    }
  }

  const filtered = applyAccountFilter(users, accountFilter).filter(u => {
    const term = search.toLowerCase()
    return !term ||
      `${u.firstName} ${u.lastName}`.toLowerCase().includes(term) ||
      u.email?.toLowerCase().includes(term) ||
      u.city?.toLowerCase().includes(term)
  })

  return (
    <div>
      <h2 className="text-2xl font-bold text-fp-silver mb-6">Benutzer ({users.length})</h2>

      <AccountFilterChips value={accountFilter} onChange={setAccountFilter} rows={users} hide={[]} />
      {/* Search */}
      <div className="relative mb-4">
        <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-fp-silver/60" />
        <input aria-label="Nutzer suchen"
          type="text"
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Name, E-Mail oder Stadt suchen..."
          className="w-full pl-10 pr-4 py-2.5 bg-fp-dark-50 border border-fp-cyan/20 rounded-lg text-fp-silver text-sm placeholder-fp-silver/55 focus:outline-none focus:border-fp-cyan"
        />
      </div>

      {/* Table */}
      <div tabIndex={0} role="region" aria-label="Tabelle Nutzer:innen (seitlich scrollbar)" className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-fp-cyan/20">
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium">Name</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden md:table-cell">E-Mail</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden lg:table-cell">Stadt</th>
              <th className="text-left px-4 py-3 text-fp-silver/70 font-medium">Status</th>
              <th className="text-right px-4 py-3 text-fp-silver/70 font-medium">Aktionen</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map(user => {
              const isExpanded = expandedId === user.id
              const detail = detailData[user.id]
              return (
                <React.Fragment key={user.id}>
                  <tr className="border-b border-fp-cyan/10 hover:bg-fp-dark-100 transition-colors">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <button onClick={() => toggleExpand(user.id)} aria-expanded={isExpanded} aria-label={isExpanded ? 'Details zuklappen' : 'Details aufklappen'} className="text-fp-silver/55 hover:text-fp-cyan transition-colors">
                          <ChevronDown className={`w-4 h-4 transition-transform ${isExpanded ? 'rotate-180' : ''}`} />
                        </button>
                        <span className="text-fp-silver">{user.firstName} {user.lastName}</span>
                        {user.is_admin && (
                          <span className="text-xs bg-fp-magenta/20 text-fp-magenta-50 px-1.5 py-0.5 rounded">Admin</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-fp-silver/70 hidden md:table-cell">
                      <div className="flex items-center gap-1.5">
                        {user.email}
                        {user.email_verified_at ? (
                          <BadgeCheck className="w-3.5 h-3.5 text-green-400 flex-shrink-0" title="E-Mail verifiziert" />
                        ) : (
                          <BadgeAlert className="w-3.5 h-3.5 text-fp-amber flex-shrink-0" title="E-Mail nicht verifiziert" />
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-fp-silver/70 hidden lg:table-cell">{user.city || '-'}</td>
                    <td className="px-4 py-3">
                      {isRestrictionActive(user.is_account_locked, user.account_locked_until) ? (
                        <span className="text-xs bg-fp-magenta/20 text-fp-magenta-50 px-2 py-0.5 rounded-full">Gesperrt</span>
                      ) : isRestrictionActive(user.is_activity_restricted, user.activity_restricted_until) ? (
                        <span className="text-xs bg-fp-amber/20 text-fp-amber px-2 py-0.5 rounded-full">Eingeschränkt</span>
                      ) : (
                        <span className="text-xs bg-green-500/20 text-green-400 px-2 py-0.5 rounded-full">Aktiv</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          onClick={() => setMessageTarget({ id: user.id, type: 'user', name: `${user.firstName} ${user.lastName}` })}
                          className="p-1.5 text-fp-silver/60 hover:text-fp-cyan transition-colors rounded hover:bg-fp-dark"
                          title="Nachricht senden"
                        >
                          <MessageSquare className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => window.open(`/user/profile/${user.id}`, '_blank')}
                          className="p-1.5 text-fp-silver/60 hover:text-fp-cyan transition-colors rounded hover:bg-fp-dark"
                          title="Profil ansehen"
                        >
                          <ExternalLink className="w-4 h-4" />
                        </button>
                        {isSuperAdmin && (
                          <button
                            onClick={() => setConfirmAdmin({ id: user.id, name: `${user.firstName} ${user.lastName}`, currentAdmin: user.is_admin })}
                            className={`p-1.5 transition-colors rounded hover:bg-fp-dark ${user.is_admin ? 'text-fp-magenta-50 hover:text-fp-silver' : 'text-fp-silver/60 hover:text-fp-magenta-50'}`}
                            title={user.is_admin ? 'Moderator-Rechte entziehen' : 'Zum Moderator machen'}
                          >
                            {user.is_admin ? <ShieldOff className="w-4 h-4" /> : <Shield className="w-4 h-4" />}
                          </button>
                        )}
                        <button
                          onClick={() => setRestrictionTarget(user)}
                          className={`p-1.5 transition-colors rounded hover:bg-fp-dark ${(isRestrictionActive(user.is_account_locked, user.account_locked_until) || isRestrictionActive(user.is_activity_restricted, user.activity_restricted_until)) ? 'text-fp-magenta-50' : 'text-fp-silver/60 hover:text-fp-magenta-50'}`}
                          title="Sperren / Einschränken"
                        >
                          <Ban className="w-4 h-4" />
                        </button>
                        {isSuperAdmin && (
                          confirmDelete === user.id ? (
                            <div className="flex items-center gap-1">
                              <button
                                onClick={() => deleteUser(user.id)}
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
                              onClick={() => setConfirmDelete(user.id)}
                              className="p-1.5 text-fp-silver/60 hover:text-fp-magenta-50 transition-colors rounded hover:bg-fp-dark"
                              title="Löschen"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )
                        )}
                      </div>
                    </td>
                  </tr>
                  {isExpanded && (
                    <tr className="border-b border-fp-cyan/10">
                      <td colSpan={5} className="px-4 py-3 bg-fp-dark/50">
                        {detail ? (
                          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                            <div>
                              <span className="text-fp-silver/60 text-xs">Registriert</span>
                              <p className="text-fp-silver">{detail.created_at ? new Date(detail.created_at).toLocaleDateString('de-DE') : '-'}</p>
                            </div>
                            <div>
                              <span className="text-fp-silver/60 text-xs">Vereinbarungen</span>
                              <p className="text-fp-silver">{detail.agreement_count}</p>
                            </div>
                            <div>
                              <span className="text-fp-silver/60 text-xs">Meldungen gegen</span>
                              <p className={detail.reports_against > 0 ? 'text-fp-magenta-50 font-medium' : 'text-fp-silver'}>{detail.reports_against}</p>
                            </div>
                            <div>
                              <span className="text-fp-silver/60 text-xs">Meldungen erstellt</span>
                              <p className="text-fp-silver">{detail.reports_filed}</p>
                            </div>
                            <TwoFactorAdmin type="user" id={user.id} enabled={detail.two_factor} isSuperAdmin={isSuperAdmin} />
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
          <div className="text-fp-silver/60 text-center py-8 text-sm">Keine Benutzer gefunden.</div>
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
        targetType="user"
        targetName={restrictionTarget ? `${restrictionTarget.firstName} ${restrictionTarget.lastName}` : ''}
        currentState={restrictionTarget}
        onApplied={fetchUsers}
      />

      {/* Admin-Promotion Bestätigungsdialog */}
      {confirmAdmin && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="bg-fp-dark-50 border border-fp-magenta/30 rounded-xl w-full max-w-md mx-4 shadow-2xl p-6 space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-full bg-fp-magenta/20 flex items-center justify-center flex-shrink-0">
                <Shield className="w-5 h-5 text-fp-magenta-50" />
              </div>
              <h3 className="text-fp-silver font-semibold">
                {confirmAdmin.currentAdmin ? 'Moderator-Rechte entziehen' : 'Zum Moderator ernennen'}
              </h3>
            </div>
            <p className="text-fp-silver/70 text-sm">
              {confirmAdmin.currentAdmin
                ? `Sollen die Moderator-Rechte von ${confirmAdmin.name} wirklich entzogen werden? Der Account verliert sofort den Zugriff auf das Admin-Panel.`
                : `Soll ${confirmAdmin.name} zum Moderator ernannt werden? Der Account erhält Zugriff auf das Admin-Panel, kann aber keine weiteren Admins ernennen oder Accounts löschen.`
              }
            </p>
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={() => setConfirmAdmin(null)}
                className="px-4 py-2 text-sm text-fp-silver/70 hover:text-fp-silver transition-colors"
              >
                Abbrechen
              </button>
              <button
                onClick={() => { toggleAdmin(confirmAdmin.id, confirmAdmin.currentAdmin); setConfirmAdmin(null) }}
                className="px-4 py-2 text-sm bg-fp-magenta/20 text-fp-magenta-50 border border-fp-magenta/30 rounded-lg hover:bg-fp-magenta/30 transition-colors font-medium"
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

export default AdminUserList
