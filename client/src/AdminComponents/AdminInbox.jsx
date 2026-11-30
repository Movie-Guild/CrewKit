import React, { useContext, useEffect, useState } from 'react'
import ApiUrlContext from '../Api'
import { authFetch } from '../utils/authFetch'
import { MessageSquare, Clock, ChevronDown } from 'lucide-react'

function AdminInbox({ adminId }) {
  const apiUrl = useContext(ApiUrlContext)
  const [threads, setThreads] = useState([])
  const [expandedId, setExpandedId] = useState(null)

  useEffect(() => {
    if (!adminId) return
    authFetch(`${apiUrl}thread/user/${adminId}`)
      .then(r => r.ok ? r.json() : [])
      .then(data => {
        const sorted = Array.isArray(data)
          ? data.sort((a, b) => {
              const aDate = a.thread?.messages?.[a.thread.messages.length - 1]?.created_at || ''
              const bDate = b.thread?.messages?.[b.thread.messages.length - 1]?.created_at || ''
              return bDate.localeCompare(aDate)
            })
          : []
        setThreads(sorted)
      })
      .catch(() => {})
  }, [apiUrl, adminId])

  return (
    <div>
      <h2 className="text-2xl font-bold text-fp-silver mb-6">Nachrichten</h2>

      {threads.length === 0 ? (
        <div className="text-fp-silver/60 text-center py-12 flex flex-col items-center gap-3">
          <MessageSquare className="w-8 h-8 text-fp-silver/30" />
          <span>Keine Nachrichten vorhanden.</span>
        </div>
      ) : (
        <div className="space-y-2">
          {threads.map(inbox => {
            const thread = inbox.thread
            if (!thread) return null
            const messages = thread.messages || []
            const lastMessage = messages[messages.length - 1]
            const isExpanded = expandedId === thread.id

            return (
              <div key={inbox.id} className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg overflow-hidden">
                <div
                  role="button" tabIndex={0} aria-expanded={isExpanded} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.currentTarget.click() } }}
                  className="flex items-center gap-3 p-4 cursor-pointer hover:bg-fp-dark-100 transition-colors"
                  onClick={() => setExpandedId(isExpanded ? null : thread.id)}
                >
                  <MessageSquare className="w-4 h-4 text-fp-cyan/50 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-fp-silver text-sm font-medium truncate">{thread.subject || 'Kein Betreff'}</p>
                    {lastMessage && (
                      <p className="text-fp-silver/60 text-xs mt-0.5 truncate">{lastMessage.content}</p>
                    )}
                  </div>
                  <div className="flex items-center gap-2 flex-shrink-0">
                    <span className="text-fp-silver/55 text-xs">
                      {messages.length} {messages.length === 1 ? 'Nachricht' : 'Nachrichten'}
                    </span>
                    <ChevronDown className={`w-4 h-4 text-fp-silver/55 transition-transform ${isExpanded ? 'rotate-180' : ''}`} />
                  </div>
                </div>

                {isExpanded && (
                  <div className="border-t border-fp-cyan/10 p-4 space-y-3 max-h-96 overflow-y-auto">
                    {messages.map(msg => (
                      <div key={msg.id} className={`p-3 rounded-lg text-sm ${
                        msg.sender_id === adminId
                          ? 'bg-fp-cyan/10 border border-fp-cyan/20 ml-8'
                          : 'bg-fp-dark border border-fp-cyan/10 mr-8'
                      }`}>
                        <p className="text-fp-silver">{msg.content}</p>
                        <div className="flex items-center gap-1 mt-1.5 text-fp-silver/55 text-xs">
                          <Clock className="w-3 h-3" />
                          {new Date(msg.created_at).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit' })}
                          <span className="mx-1">·</span>
                          {msg.sender_id === adminId ? 'Du' : `${msg.user_type || 'Nutzer'} #${msg.sender_id}`}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default AdminInbox
