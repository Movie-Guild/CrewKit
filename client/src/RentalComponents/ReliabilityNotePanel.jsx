import React, { useContext, useState } from 'react'
import { toast } from 'react-toastify'
import { MessageSquareQuote, ShieldAlert, HeartHandshake } from 'lucide-react'
import ApiUrlContext from '../Api'
import { useConfirm } from '../components/ConfirmDialog'
import { getCookie } from '../utils/apiRequest'

// Negative Zuverlässigkeits-Einträge einer Ausleihe (2026-10-06, Kontext-Prinzip,
// server/core/reliability.py + POST /rental/agreements/<id>/reliability):
// - Wer den Eintrag bekommt: Stellungnahme schreiben, widersprechen (geht an die Moderation).
// - Die Gegenseite: bei höherer Gewalt „nicht werten“ -> der Eintrag zählt nicht.

const KIND_TEXT = {
  late_cancel: 'kurzfristige Absage', after_start: 'Absage nach Beginn', no_show: 'nicht erschienen',
  late_return: 'Rückgabe nicht pünktlich', handover_problem: 'Übergabe hat nicht geklappt',
}

// Spiegel von charged_sides() im Server
export function chargedSides(a) {
  const out = {}
  const add = (side, kind) => { (out[side] = out[side] || []).push(kind) }
  if (a.no_show_of === 'user' || a.no_show_of === 'owner') add(a.no_show_of, 'no_show')
  else if ((a.cancelled_by === 'user' || a.cancelled_by === 'owner') && a.cancel_class === 'late') add(a.cancelled_by, 'late_cancel')
  else if ((a.cancelled_by === 'user' || a.cancelled_by === 'owner') && a.cancel_class === 'after_start') add(a.cancelled_by, 'after_start')
  if (a.return_on_time === false) add('user', 'late_return')
  if (a.handover_ok === false) add('owner', 'handover_problem')
  return out
}

const parseNotes = (raw) => {
  if (!raw) return {}
  if (typeof raw === 'object') return raw
  try { return JSON.parse(raw) || {} } catch (e) { return {} }
}

function ReliabilityNotePanel({ agreement, side, otherName, onChanged }) {
  const apiUrl = useContext(ApiUrlContext)
  const [confirmDialog, confirm] = useConfirm()
  const [mode, setMode] = useState(null)   // 'statement' | 'objection'
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const charged = chargedSides(agreement)
  const notes = parseNotes(agreement.reliability_notes)
  const otherSide = side === 'owner' ? 'user' : 'owner'
  const mine = charged[side]
  const theirs = charged[otherSide]
  if (!mine && !theirs) return null
  const name = otherName || 'Die andere Seite'

  const send = async (action, body = {}) => {
    if (busy) return
    setBusy(true)
    try {
      const r = await fetch(`${apiUrl}rental/agreements/${agreement.id}/reliability`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ action, ...body }),
      })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) { toast.error(data.error || 'Hat nicht geklappt', { autoClose: 5000 }); return }
      toast.success(action === 'waive' ? 'Wird nicht gewertet.' : action === 'objection' ? 'Widerspruch ist bei der Moderation.' : 'Stellungnahme gespeichert.', { autoClose: 4000 })
      setMode(null); setText('')
      onChanged && onChanged()
    } finally {
      setBusy(false)
    }
  }

  const waive = async () => {
    const ok = await confirm({
      title: 'Wirklich nicht werten?',
      text: `Der Eintrag (${theirs.map(k => KIND_TEXT[k]).join(', ')}) zählt dann nicht für die Zuverlässigkeit von ${name}. Das passt bei höherer Gewalt, z. B. Krankheit oder Unfall. Du kannst es nicht selbst zurücknehmen.`,
      confirmLabel: 'Ja, nicht werten',
      cancelLabel: 'Abbrechen',
    })
    if (ok) send('waive', { text: '' })
  }

  const myNote = notes[side] || {}
  const theirNote = notes[otherSide] || {}
  return (
    <div className="mt-4 space-y-3">
      {mine && (
        <div className="rounded-lg border border-fp-amber/30 bg-fp-amber/5 p-3 text-sm">
          <p className="flex items-center gap-2 font-semibold text-fp-amber"><ShieldAlert className="w-4 h-4" /> Eintrag in deiner Zuverlässigkeit</p>
          {myNote.waived_at ? (
            <p className="mt-1 text-fp-silver/70">{mine.map(k => KIND_TEXT[k]).join(', ')} – <strong className="text-green-400">wird nicht gewertet</strong>{myNote.waived_by === 'admin' ? ' (Moderation)' : ` (${name} hat zugestimmt)`}.</p>
          ) : (
            <>
              <p className="mt-1 text-fp-silver/70">
                {mine.map(k => KIND_TEXT[k]).join(', ')}. Das sehen Personen, mit denen du künftig eine Anfrage hast – nicht die Allgemeinheit.
              </p>
              {myNote.statement && <p className="mt-1 italic text-fp-silver/60">Deine Stellungnahme: „{myNote.statement}“</p>}
              {myNote.objected_at && <p className="mt-1 text-fp-cyan">Dein Widerspruch liegt bei der Moderation.</p>}
              {!mode && (
                <div className="mt-2 flex flex-wrap gap-2">
                  <button type="button" onClick={() => { setMode('statement'); setText(myNote.statement || '') }}
                    className="inline-flex items-center gap-1 rounded-lg border border-fp-cyan/30 px-3 py-1 text-xs text-fp-cyan hover:bg-fp-cyan/10">
                    <MessageSquareQuote className="w-3.5 h-3.5" /> {myNote.statement ? 'Stellungnahme ändern' : 'Stellungnahme schreiben'}
                  </button>
                  {!myNote.objected_at && (
                    <button type="button" onClick={() => { setMode('objection'); setText('') }}
                      className="inline-flex items-center gap-1 rounded-lg border border-fp-magenta/30 px-3 py-1 text-xs text-fp-magenta-50 hover:bg-fp-magenta/10">
                      Widersprechen
                    </button>
                  )}
                </div>
              )}
              {mode && (
                <div className="mt-2">
                  <p className="text-xs text-fp-silver/60 mb-1">
                    {mode === 'statement'
                      ? 'Deine Sicht (10–500 Zeichen). Sie steht neben dem Eintrag, wenn ihn jemand sieht.'
                      : 'Warum stimmt der Eintrag nicht? (10–500 Zeichen). Die Moderation prüft das und meldet sich.'}
                  </p>
                  <textarea aria-label="Deine Anmerkung" value={text} onChange={(e) => setText(e.target.value)} rows={3} maxLength={500}
                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
                  <div className="mt-1 flex gap-2 justify-end">
                    <button type="button" onClick={() => setMode(null)} className="px-3 py-1 text-xs text-fp-silver/60">Abbrechen</button>
                    <button type="button" disabled={busy || text.trim().length < 10} onClick={() => send(mode, { text })}
                      className="rounded-lg bg-fp-amber px-3 py-1 text-xs font-medium text-fp-dark disabled:opacity-50">
                      {mode === 'statement' ? 'Speichern' : 'Widerspruch senden'}
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
      {theirs && (
        <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark p-3 text-sm">
          <p className="flex items-center gap-2 font-semibold text-fp-silver"><HeartHandshake className="w-4 h-4 text-fp-cyan" /> Eintrag für {name}</p>
          <p className="mt-1 text-fp-silver/70">{theirs.map(k => KIND_TEXT[k]).join(', ')}{theirNote.waived_at ? ' – wird nicht gewertet.' : '.'}</p>
          {theirNote.statement && <p className="mt-1 italic text-fp-silver/60">Stellungnahme von {name}: „{theirNote.statement}“</p>}
          {!theirNote.waived_at && (
            <button type="button" onClick={waive} disabled={busy}
              className="mt-2 rounded-lg border border-fp-cyan/30 px-3 py-1 text-xs text-fp-cyan hover:bg-fp-cyan/10 disabled:opacity-50">
              Höhere Gewalt? Nicht werten
            </button>
          )}
        </div>
      )}
      {confirmDialog}
    </div>
  )
}

export default ReliabilityNotePanel
