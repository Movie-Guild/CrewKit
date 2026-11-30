import React, { useContext, useState } from 'react'
import { Link } from 'react-router'
import { UserPlus } from 'lucide-react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// „Zum Dreh einladen“ (2026-11-07): Geräte mit „Ich bringe es selbst mit“ werden nicht verliehen. Wer die Person samt
// Gerät braucht, lädt sie in ein eigenes Projekt ein (Server: routes/projects.request_bring_along). Sagt die Person zu,
// ist der Bedarf „gesichert“; sagt sie ab, steht er wieder auf „gesucht“.
function BringAlongInvite({ equipment }) {
  const apiUrl = useContext(ApiUrlContext)
  const [open, setOpen] = useState(false)
  const [projects, setProjects] = useState(null)
  const [busy, setBusy] = useState(false)

  const openModal = () => {
    setOpen(true)
    if (projects === null) {
      fetch(`${apiUrl}my/projects`, { credentials: 'include' })
        .then(r => (r.ok ? r.json() : []))
        // Nur Projekte, in denen ich Inhalte ändern darf (wie bei „Zu Projekt“)
        .then(data => setProjects(Array.isArray(data) ? data.filter(p => ['creator', 'admin', 'editor'].includes(p.viewer?.permission)) : []))
        .catch(() => setProjects([]))
    }
  }

  const invite = async (project) => {
    if (busy) return
    setBusy(true)
    try {
      // Bedarf wiederverwenden, falls das Gerät schon im Projekt steht (kein Doppel bei zweitem Klick)
      const detail = await apiRequest(apiUrl, `project/${project.id}`)
      const existing = (detail.data?.equipment_needs || []).find(n => n.equipment_id === equipment.id && n.status !== 'secured')
      let needId = existing?.id
      if (!needId) {
        const need = await apiRequest(apiUrl, `project/${project.id}/equipment`, 'POST', { equipment_id: equipment.id })
        if (!need.ok) { toast.error(errorText(need.data)); return }
        needId = need.data.id
      }
      const sent = await apiRequest(apiUrl, `project/${project.id}/equipment/${needId}/request`, 'POST', {})
      if (!sent.ok) { toast.error(errorText(sent.data)); return }
      toast.success(sent.data.message || 'Einladung gesendet', { autoClose: 5000 })
      setOpen(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <button type="button" onClick={openModal}
        className="w-full flex items-center justify-center gap-2 rounded-lg bg-fp-amber px-8 py-3 text-center font-semibold text-fp-dark transition duration-200 hover:bg-fp-cyan hover:shadow-[0_0_15px_rgba(0,217,255,0.4)]">
        <UserPlus className="w-5 h-5" />
        Zum Dreh einladen
      </button>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-fp-dark/80 p-4" onClick={() => setOpen(false)}>
          <div className="w-full max-w-sm rounded-lg border border-fp-cyan/30 bg-fp-dark-50 p-6" role="dialog" aria-modal="true" onClick={e => e.stopPropagation()}>
            {/* Ablauf und Verantwortung stehen einmal im Kasten „So läuft es ab“ direkt unter dem Knopf (SafetyBox) */}
            <h3 className="mb-4 text-lg font-semibold text-fp-silver">In welches Projekt einladen?</h3>
            {projects === null ? (
              <p className="text-sm text-fp-silver/60">Lädt…</p>
            ) : projects.length === 0 ? (
              <p className="mb-4 text-sm text-fp-silver/60">
                Du hast noch kein Projekt, in dem du Leute einladen darfst.{' '}
                <Link to="/project/new" className="text-fp-cyan underline hover:text-fp-amber">Projekt anlegen</Link>
              </p>
            ) : (
              <div className="mb-4 max-h-60 space-y-1.5 overflow-y-auto">
                {projects.map(p => (
                  <button key={p.id} type="button" disabled={busy} onClick={() => invite(p)}
                    className="w-full rounded-lg border border-fp-cyan/10 px-3 py-2 text-left text-sm text-fp-silver transition-colors hover:bg-fp-cyan/10 disabled:opacity-50">
                    {p.title || p.name}
                  </button>
                ))}
              </div>
            )}
            <button type="button" onClick={() => setOpen(false)} className="w-full rounded-lg bg-fp-dark-100 px-4 py-2 text-fp-silver transition-colors hover:bg-fp-dark">
              Abbrechen
            </button>
          </div>
        </div>
      )}
    </>
  )
}

export default BringAlongInvite
