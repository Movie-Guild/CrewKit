import React, { useContext, useState } from 'react'
import ApiUrlContext from '../Api'
import { toast } from 'react-toastify'
import { X, Send } from 'lucide-react'
import { getCookie } from '../utils/apiRequest'

function AdminMessageModal({ show, onClose, recipientId, recipientType, recipientName }) {
  const apiUrl = useContext(ApiUrlContext)
  const [subject, setSubject] = useState('')
  const [content, setContent] = useState('')
  const [sending, setSending] = useState(false)

  if (!show) return null

  const handleSend = () => {
    if (!content.trim()) {
      toast.error('Bitte Nachricht eingeben')
      return
    }
    setSending(true)
    fetch(`${apiUrl}admin/message`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({
        recipient_id: recipientId,
        recipient_type: recipientType,
        subject: subject.trim() || 'Nachricht vom Admin',
        content: content.trim()
      })
    })
      .then(r => {
        if (r.ok) {
          toast.success(`Nachricht an ${recipientName} gesendet`)
          setSubject('')
          setContent('')
          onClose()
        } else {
          r.json().then(d => toast.error(d.error || 'Fehler beim Senden'))
        }
      })
      .catch(() => toast.error('Netzwerkfehler'))
      .finally(() => setSending(false))
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="bg-fp-dark-50 border border-fp-cyan/30 rounded-xl w-full max-w-lg mx-4 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-fp-cyan/20">
          <h3 className="text-fp-silver font-semibold">Nachricht an {recipientName}</h3>
          <button aria-label="Schließen" onClick={onClose} className="text-fp-silver/60 hover:text-fp-silver transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-4">
          <div>
            <label className="block text-fp-silver/70 text-xs font-medium mb-1.5">Betreff</label>
            <input aria-label="Betreff"
              type="text"
              value={subject}
              onChange={e => setSubject(e.target.value)}
              placeholder="Betreff (optional)"
              className="w-full px-3 py-2.5 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm placeholder-fp-silver/55 focus:outline-none focus:border-fp-cyan"
            />
          </div>
          <div>
            <label className="block text-fp-silver/70 text-xs font-medium mb-1.5">Nachricht</label>
            <textarea aria-label="Nachricht"
              value={content}
              onChange={e => setContent(e.target.value)}
              placeholder="Nachricht eingeben..."
              rows={5}
              className="w-full px-3 py-2.5 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm placeholder-fp-silver/55 focus:outline-none focus:border-fp-cyan resize-none"
            />
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-3 px-5 py-4 border-t border-fp-cyan/20">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-fp-silver/70 hover:text-fp-silver transition-colors"
          >
            Abbrechen
          </button>
          <button
            onClick={handleSend}
            disabled={sending || !content.trim()}
            className="flex items-center gap-2 px-4 py-2 bg-fp-cyan/20 text-fp-cyan border border-fp-cyan/30 rounded-lg text-sm font-medium hover:bg-fp-cyan/30 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
          >
            <Send className="w-4 h-4" />
            {sending ? 'Wird gesendet...' : 'Senden'}
          </button>
        </div>
      </div>
    </div>
  )
}

export default AdminMessageModal
