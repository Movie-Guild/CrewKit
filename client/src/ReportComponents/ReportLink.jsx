import React, { useState } from 'react'
import { Flag } from 'lucide-react'
import ReportModal from './ReportModal'
import { UserSessionContext } from '../UserComponents/SessionContext'

// Kleiner "Melden"-Knopf für Inhalte ohne eigenen Melde-Weg (2026-10-20): Projekte, Bewertungen, Ortsberichte.
export default function ReportLink({ reportType, targetId, targetName, label = 'Melden', className = '' }) {
  const { currentUser } = UserSessionContext()
  const [open, setOpen] = useState(false)
  if (!currentUser) return null
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}
        className={`inline-flex items-center gap-1 text-xs text-fp-silver/60 hover:text-fp-magenta-50 ${className}`}>
        <Flag className="h-3 w-3" /> {label}
      </button>
      {open && <ReportModal reportType={reportType} targetId={targetId} targetName={targetName} onClose={() => setOpen(false)} />}
    </>
  )
}
