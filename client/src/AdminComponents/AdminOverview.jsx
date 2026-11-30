import React, { useContext, useEffect, useState } from 'react'
import ApiUrlContext from '../Api'
import { authFetch } from '../utils/authFetch'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { Users, Building2, Camera, Handshake, AlertOctagon, Clock, HelpCircle, ChevronRight } from 'lucide-react'

// Startseite des Admin-Bereichs (2026-10-20): EINE Liste aller offenen Fälle (Vorbild Moderations-Warteschlange bei
// Discord/Reddit, Ticket-Eingang bei Zendesk): Notfälle zuerst, dann die ältesten; Rückfragen, die auf Antwort warten,
// stehen hinten. Klick öffnet den Fall direkt (/admin/<ansicht>/<nr>). Kennzahlen darunter.

const AGE = (iso) => {
  if (!iso) return ''
  const h = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 36e5))
  return h < 1 ? 'gerade eben' : h < 24 ? `vor ${h} Std.` : `vor ${Math.round(h / 24)} Tag${Math.round(h / 24) === 1 ? '' : 'en'}`
}
const FILTERS = [['all', 'Alle'], ['mine', 'Meine'], ['free', 'Ohne Zuständigkeit'], ['waiting', 'Warten auf Antwort']]

function AdminOverview({ stats = {}, onGo, onNavigate }) {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const [items, setItems] = useState(null)
  const [filter, setFilter] = useState('all')

  useEffect(() => {
    authFetch(`${apiUrl}admin/queue`).then(r => (r.ok ? r.json() : [])).then(d => setItems(Array.isArray(d) ? d : [])).catch(() => setItems([]))
  }, [apiUrl])

  const shown = (items || []).filter(i => filter === 'all' || (filter === 'mine' && i.assigned_admin_id === currentUser?.id)
    || (filter === 'free' && !i.assigned_admin_id) || (filter === 'waiting' && i.waiting_on === 'parties'))
  const cards = [
    { label: 'Benutzer', value: stats.total_users, icon: Users, view: 'users' },
    { label: 'Anbieter', value: stats.total_owners, icon: Building2, view: 'owners' },
    { label: 'Anzeigen', value: stats.total_equipment, icon: Camera, view: 'equipment' },
    { label: 'Laufende Ausleihen', value: stats.active_agreements, icon: Handshake },
  ]

  return (
    <div>
      <h2 className="text-xl font-bold text-fp-silver md:text-2xl">Offene Aufgaben {items && <span className="text-fp-silver/60">({items.length})</span>}</h2>
      <div className="no-scrollbar mt-3 flex gap-2 overflow-x-auto">
        {FILTERS.map(([k, l]) => (
          <button key={k} type="button" onClick={() => setFilter(k)}
            className={`shrink-0 rounded-full border px-3 py-1 text-sm ${filter === k ? 'border-fp-cyan bg-fp-cyan/15 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>{l}</button>
        ))}
      </div>
      <div className="mt-3 overflow-hidden rounded-lg border border-fp-cyan/20">
        {items === null ? <p className="p-4 text-sm text-fp-silver/60">Lädt…</p> : shown.length === 0 ? (
          <p className="p-6 text-center text-sm text-fp-silver/60">{items.length ? 'Nichts in diesem Filter.' : 'Alles erledigt 🎉'}</p>
        ) : (
          <ul className="divide-y divide-fp-cyan/10">
            {shown.map(i => (
              <li key={`${i.case_type}-${i.case_id}`}>
                <button type="button" onClick={() => onGo(i.url)} className="flex w-full items-center gap-3 bg-fp-dark-50 px-3 py-3 text-left hover:bg-fp-dark-100">
                  {i.urgent ? <AlertOctagon className="h-5 w-5 shrink-0 text-fp-magenta-50" /> : i.waiting_on === 'parties' ? <HelpCircle className="h-5 w-5 shrink-0 text-fp-amber" /> : <Clock className="h-5 w-5 shrink-0 text-fp-silver/55" />}
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-x-2 text-xs text-fp-silver/60">
                      <span className={i.urgent ? 'font-semibold text-fp-magenta-50' : 'text-fp-cyan'}>{i.label}</span>
                      <span>{AGE(i.created_at)}</span>
                      {i.waiting_on === 'parties' && <span className="text-fp-amber">wartet auf Antwort</span>}
                    </span>
                    <span className="block truncate text-sm text-fp-silver">{i.title}</span>
                  </span>
                  <span className="hidden shrink-0 text-xs text-fp-silver/60 sm:block">{i.assigned_admin_name || 'frei'}</span>
                  <ChevronRight className="h-4 w-4 shrink-0 text-fp-silver/55" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {cards.map(card => {
          const Tag = card.view ? 'button' : 'div'
          return (
            <Tag key={card.label} type={card.view ? 'button' : undefined} onClick={card.view ? () => onNavigate(card.view) : undefined}
              className={`rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4 text-left ${card.view ? 'hover:border-fp-cyan/50' : ''}`}>
              <span className="flex items-center gap-2 text-xs text-fp-silver/60"><card.icon className="h-4 w-4" /> {card.label}</span>
              <span className="mt-1 block text-2xl font-bold text-fp-silver">{card.value ?? '–'}</span>
            </Tag>
          )
        })}
      </div>
    </div>
  )
}

export default AdminOverview
