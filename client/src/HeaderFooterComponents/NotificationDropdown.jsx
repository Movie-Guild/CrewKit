import React from 'react'
import { useNavigate } from 'react-router'
import { Info, AlertTriangle, Zap, CheckCheck } from 'lucide-react'
import { getCookie } from '../utils/apiRequest'

const TYPE_ICON = {
  info: <Info className="w-4 h-4 text-fp-cyan flex-shrink-0" />,
  warning: <AlertTriangle className="w-4 h-4 text-fp-amber flex-shrink-0" />,
  action: <Zap className="w-4 h-4 text-fp-magenta-50 flex-shrink-0" />,
}

function NotificationDropdown({ notifications, apiUrl, onClose, onRefresh }) {
  const navigate = useNavigate()

  const markRead = (id) => {
    fetch(`${apiUrl}my/notifications/${id}/read`, {
      method: 'PATCH',
      headers: { "X-CSRF-TOKEN": getCookie('csrf_access_token') },
      credentials: 'include',
    }).then(() => onRefresh())
  }

  const markAllRead = () => {
    fetch(`${apiUrl}my/notifications/read-all`, {
      method: 'PATCH',
      headers: { "X-CSRF-TOKEN": getCookie('csrf_access_token') },
      credentials: 'include',
    }).then(() => onRefresh())
  }

  const handleAction = (n) => {
    markRead(n.id)
    if (n.action_url) {
      navigate(n.action_url)
    }
    onClose()
  }

  // Alle geladenen (Server: höchstens 50) zeigen – die Liste scrollt. Vorher nur 10 und „+ N weitere“ ohne Weg dorthin.
  const visible = notifications
  const unreadCount = notifications.filter(n => !n.is_read).length

  return (
    <div className="absolute right-0 top-full mt-2 w-80 bg-fp-dark-50 border border-fp-cyan/20 rounded-xl shadow-2xl z-50 overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-fp-cyan/10">
        <span className="text-fp-silver font-semibold text-sm">Benachrichtigungen</span>
        {unreadCount > 0 && (
          <button
            onClick={markAllRead}
            className="flex items-center gap-1 text-xs text-fp-cyan hover:text-fp-cyan/80 transition-colors"
          >
            <CheckCheck className="w-3.5 h-3.5" />
            Alle gelesen
          </button>
        )}
      </div>

      {/* List */}
      <div className="max-h-96 overflow-y-auto">
        {visible.length === 0 ? (
          <div className="text-fp-silver/55 text-sm text-center py-8">Keine Benachrichtigungen</div>
        ) : (
          visible.map(n => {
            // Die GANZE Zeile ist klickbar, wenn eine Ziel-Adresse hinterlegt ist --
            // führt zum auslösenden Ereignis und markiert dabei als gelesen.
            const clickable = !!n.action_url
            return (
            <div
              key={n.id}
              onClick={clickable ? () => handleAction(n) : undefined}
              // Tastatur: Tab + Enter öffnet wie ein Klick (vorher nur mit Maus/Finger erreichbar)
              role={clickable ? 'button' : undefined}
              tabIndex={clickable ? 0 : undefined}
              onKeyDown={clickable ? (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); handleAction(n) } } : undefined}
              className={`flex gap-3 px-4 py-3 border-b border-fp-cyan/5 transition-colors ${
                clickable ? 'cursor-pointer' : ''
              } ${!n.is_read ? 'bg-fp-cyan/5 hover:bg-fp-cyan/10' : 'hover:bg-fp-dark-100'}`}
            >
              <div className="mt-0.5">
                {TYPE_ICON[n.type] || TYPE_ICON.info}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-fp-silver text-sm font-medium leading-tight">{n.title}</p>
                <p className="text-fp-silver/60 text-xs mt-0.5 leading-snug">{n.body}</p>
                <div className="flex items-center gap-3 mt-1.5">
                  {clickable && (
                    <span className="text-xs text-fp-cyan">
                      {n.action_label || 'Ansehen →'}
                    </span>
                  )}
                  {!n.is_read && (
                    <button
                      onClick={(e) => { e.stopPropagation(); markRead(n.id) }}
                      className="text-xs text-fp-silver/55 hover:text-fp-silver transition-colors"
                    >
                      Als gelesen markieren
                    </button>
                  )}
                </div>
                <p className="text-fp-silver/55 text-[10px] mt-1">
                  {new Date(n.created_at).toLocaleDateString('de-DE', {
                    day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'
                  })}
                </p>
              </div>
            </div>
          )})
        )}
      </div>

    </div>
  )
}

export default NotificationDropdown
