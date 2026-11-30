import React, { useContext, useState, useEffect, useCallback } from 'react'
import { useNavigate, Navigate, useParams } from 'react-router'
import { UserSessionContext } from '../UserComponents/SessionContext'
import ApiUrlContext from '../Api'
import AdminOverview from './AdminOverview'
import AdminUserList from './AdminUserList'
import AdminOwnerList from './AdminOwnerList'
import AdminEquipmentList from './AdminEquipmentList'
import AdminReportList from './AdminReportList'
import AdminAuditLog from './AdminAuditLog'
import AdminInbox from './AdminInbox'
import AdminAnalytics from './AdminAnalytics'
import AdminDamageClaims from './AdminDamageClaims'
import AdminFeedbackList from './AdminFeedbackList'
import AdminAccountSettings from './AdminAccountSettings'
import AdminInstitutions from './AdminInstitutions'
import AdminLicenses from './AdminLicenses'
import AdminCommunityRequests from './AdminCommunityRequests'
import AdminAgreements from './AdminAgreements'
import AdminOrganizations from './AdminOrganizations'
import AdminVerifications from './AdminVerifications'
import AdminCsp from './AdminCsp'
import AdminAnnouncements from './AdminAnnouncements'
import { CommunityReviewQueue } from '../components/CommunityEdits'
import { authFetch } from '../utils/authFetch'
import { LayoutDashboard, Users, Building2, Camera, AlertTriangle, ArrowLeft, LogOut, Shield, ScrollText, MessageSquare, BarChart2, ShieldAlert, MessageCircle, Settings, School, Globe2, BadgeCheck, Handshake, Building, IdCard, ShieldCheck, Megaphone } from 'lucide-react'
import { getCookie } from '../utils/apiRequest'
import { leavePush } from '../utils/push'

// Admin-Bereich. Seit 2026-10-20 hat jede Ansicht und jeder Fall eine eigene Adresse: /admin/<ansicht>/<nr>
// (vorher nur ein interner Zustand -- Glocken konnten nie direkt auf einen Fall zeigen). Menü in Gruppen wie
// bei Zendesk/Discord-Moderation: erst die Arbeit (Fälle), dann Verwalten, dann System.
const GROUPS = [
  { title: 'Aufgaben', items: [
    { key: 'overview', label: 'Offene Aufgaben', icon: LayoutDashboard, stat: 'open_total' },
    { key: 'reports', label: 'Meldungen', icon: AlertTriangle, stat: 'open_reports' },
    { key: 'damage_claims', label: 'Schadensfälle', icon: ShieldAlert, stat: 'open_damage_claims' },
    { key: 'institutions', label: 'Bewerbungen', icon: School, stat: 'open_org_applications' },
    { key: 'licenses', label: 'Lizenzen', icon: BadgeCheck, stat: 'open_org_licenses' },
    { key: 'community', label: 'Community-Orte', icon: Globe2, stat: 'open_community_requests' },
    { key: 'community_edits', label: 'Community-Vorschläge', icon: Globe2, stat: 'open_community_edits' },
    { key: 'feedback', label: 'Feedback', icon: MessageCircle, stat: 'open_feedback' },
  ] },
  { title: 'Verwalten', items: [
    { key: 'users', label: 'Benutzer', icon: Users },
    { key: 'owners', label: 'Anbieter', icon: Building2 },
    { key: 'equipment', label: 'Anzeigen', icon: Camera, stat: 'open_value_reviews' },
    { key: 'agreements', label: 'Ausleihen', icon: Handshake },
    { key: 'orgs', label: 'Institutionen', icon: Building },
    { key: 'verifications', label: 'Ausweis-Prüfungen', icon: IdCard },
    { key: 'messages', label: 'Nachrichten', icon: MessageSquare },
    { key: 'announcements', label: 'Ankündigungen', icon: Megaphone },
  ] },
  { title: 'System', items: [
    { key: 'analytics', label: 'Analytics', icon: BarChart2 },
    { key: 'audit', label: 'Protokoll', icon: ScrollText },
    { key: 'csp', label: 'CSP-Meldungen', icon: ShieldCheck },
    { key: 'account', label: 'Mein Konto', icon: Settings },
  ] },
]
const ALL_KEYS = GROUPS.flatMap(g => g.items.map(i => i.key))

function AdminDashboard() {
  const { currentUser, role, setCurrentUser, setRole } = UserSessionContext()
  const apiUrl = useContext(ApiUrlContext)
  const navigate = useNavigate()
  const { view, caseId } = useParams()
  const currentView = ALL_KEYS.includes(view) ? view : 'overview'
  const focusId = caseId && /^\d+$/.test(caseId) ? Number(caseId) : null
  const [stats, setStats] = useState({})

  const fetchStats = useCallback(() => {
    authFetch(`${apiUrl}admin/stats`)
      .then(r => (r.ok ? r.json() : null))
      .then(data => data && setStats(data))
      .catch(() => {})
  }, [apiUrl])
  useEffect(() => { fetchStats() }, [fetchStats, currentView])

  // Erst warten, bis die Sitzung geprüft ist (undefined = lädt), sonst fliegt ein Admin beim Neuladen kurz zum Login
  if (currentUser === undefined) return null
  if (!currentUser || role !== 'admin') return <Navigate to="/login" replace />

  const isSuperAdmin = !!currentUser?.is_super_admin
  const go = (key, id) => navigate(id ? `/admin/${key}/${id}` : key === 'overview' ? '/admin' : `/admin/${key}`)

  function handleLogout() {
    // Web-Push (2026-11-21): dieses Gerät abmelden, solange die Sitzung noch gilt
    leavePush(apiUrl).then(() => fetch(`${apiUrl}logout`, { method: 'DELETE', credentials: 'include', headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') } }))
      .then(() => { setCurrentUser(null); setRole(''); navigate('/') })
  }

  const props = { onStatsChange: fetchStats, focusId, onOpen: (id) => go(currentView, id) }
  const renderView = () => {
    switch (currentView) {
      case 'analytics': return <AdminAnalytics />
      case 'users': return <AdminUserList isSuperAdmin={isSuperAdmin} />
      case 'owners': return <AdminOwnerList isSuperAdmin={isSuperAdmin} />
      case 'equipment': return <AdminEquipmentList />
      case 'agreements': return <AdminAgreements {...props} />
      case 'orgs': return <AdminOrganizations {...props} />
      case 'verifications': return <AdminVerifications />
      case 'csp': return <AdminCsp isSuperAdmin={isSuperAdmin} />
      case 'announcements': return <AdminAnnouncements />
      case 'community_edits': return <div><h2 className="mb-3 text-xl font-bold text-fp-silver md:text-2xl">Community-Vorschläge</h2><CommunityReviewQueue /></div>
      case 'institutions': return <AdminInstitutions {...props} />
      case 'licenses': return <AdminLicenses {...props} />
      case 'community': return <AdminCommunityRequests {...props} />
      case 'reports': return <AdminReportList {...props} />
      case 'damage_claims': return <AdminDamageClaims {...props} />
      case 'feedback': return <AdminFeedbackList {...props} />
      case 'messages': return <AdminInbox adminId={currentUser.id} />
      case 'audit': return <AdminAuditLog isSuperAdmin={isSuperAdmin} />
      case 'account': return <AdminAccountSettings />
      default: return <AdminOverview stats={stats} onGo={(url) => navigate(url)} onNavigate={(key) => go(key)} />
    }
  }

  return (
    <div className="min-h-screen bg-fp-dark md:flex">
      <h1 className="sr-only">Admin-Bereich</h1>
      {/* Menü ab 768 px */}
      <aside className="hidden w-64 flex-shrink-0 flex-col border-r border-fp-cyan/20 bg-fp-dark-50 md:flex">
        <div className="border-b border-fp-cyan/20 p-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-fp-magenta/20"><Shield className="h-5 w-5 text-fp-magenta-50" /></div>
            <div>
              <p className="text-sm font-semibold text-fp-silver">{currentUser.firstName}</p>
              <p className="text-xs font-medium text-fp-magenta-50">{isSuperAdmin ? 'Super-Admin' : 'Moderator'}</p>
            </div>
          </div>
          {!isSuperAdmin && <p className="mt-3 text-xs leading-snug text-fp-silver/60">Als Moderator bearbeitest du alle Fälle. Konten löschen, fremde Ausleihen entfernen und Rechte vergeben dürfen nur Super-Admins.</p>}
        </div>
        <nav className="flex-1 space-y-4 overflow-y-auto p-4">
          {GROUPS.map(group => (
            <div key={group.title}>
              <p className="mb-1 px-3 text-[11px] uppercase tracking-wider text-fp-silver/55">{group.title}</p>
              <div className="space-y-0.5">
                {group.items.map(item => (
                  <button key={item.key} type="button" onClick={() => go(item.key)}
                    className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${currentView === item.key ? 'border border-fp-cyan/30 bg-fp-cyan/10 text-fp-cyan' : 'text-fp-silver hover:bg-fp-dark-100 hover:text-fp-cyan'}`}>
                    <item.icon className="h-4 w-4" />
                    <span className="flex-1 text-left">{item.label}</span>
                    {item.stat && stats[item.stat] > 0 && <span className="rounded-full bg-fp-magenta-200 px-2 py-0.5 text-xs font-bold text-white">{stats[item.stat]}</span>}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </nav>
        <div className="space-y-1 border-t border-fp-cyan/20 p-4">
          <button type="button" onClick={() => navigate('/')} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-fp-silver hover:bg-fp-dark-100 hover:text-fp-cyan"><ArrowLeft className="h-4 w-4" /> Zur Plattform</button>
          <button type="button" onClick={handleLogout} className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-fp-silver hover:bg-fp-dark-100 hover:text-fp-magenta-50"><LogOut className="h-4 w-4" /> Abmelden</button>
        </div>
      </aside>

      {/* Handy: Auswahl oben statt Seitenleiste (vorher 256 px Leiste + Inhalt auf 375 px) */}
      <div className="sticky top-16 z-30 border-b border-fp-cyan/20 bg-fp-dark-50 px-3 py-2 md:hidden">
        <label className="sr-only" htmlFor="admin-view">Bereich</label>
        <select id="admin-view" value={currentView} onChange={(e) => go(e.target.value)}
          className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-base text-fp-silver">
          {GROUPS.map(group => (
            <optgroup key={group.title} label={group.title}>
              {group.items.map(item => <option key={item.key} value={item.key}>{item.label}{item.stat && stats[item.stat] > 0 ? ` (${stats[item.stat]})` : ''}</option>)}
            </optgroup>
          ))}
        </select>
      </div>

      <div className="min-w-0 flex-1 overflow-y-auto p-3 md:p-8">{renderView()}</div>
    </div>
  )
}

export default AdminDashboard
