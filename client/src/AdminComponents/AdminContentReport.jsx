import { useContext, useState } from 'react'
import { Eye, AlertOctagon, MessageSquarePlus, Gavel } from 'lucide-react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// Inhalts-Meldung pruefen (Moderations-Konzept 2026-10-05, server/core/moderation.py).
// Der Beweis-Ausschnitt wird NICHT automatisch geladen: erst ein bewusster Klick, und jeder
// Abruf steht im Admin-Protokoll. Admins sehen nie den ganzen Chat.
const ROLE_STYLE = {
  gemeldet: 'border-fp-magenta/40 bg-fp-magenta/10',
  meldend: 'border-fp-cyan/30 bg-fp-cyan/5',
  andere: 'border-fp-silver/15 bg-fp-dark',
}
const ROLE_LABEL = { gemeldet: 'gemeldete Person', meldend: 'meldende Person', andere: 'weitere Person' }
const STATE_LABEL = { hidden: 'vorläufig ausgeblendet', removed: 'entfernt', deleted: 'vom Verfasser gelöscht' }

const DECISION_LABELS = { no_violation: 'Kein Verstoß', warning: 'Verwarnung', content_removed: 'Beitrag entfernt' }

export default function AdminContentReport({ report, onChanged }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [decision, setDecision] = useState('')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const open = report.status === 'pending' || report.status === 'investigating'

  const load = async () => {
    const { ok, data: d } = await apiRequest(apiUrl, `admin/report/${report.id}/evidence`)
    if (!ok) { setError(errorText(d, 'Ausschnitt nicht verfügbar')); return }
    setData(d)
  }

  const requestMore = async () => {
    setBusy(true)
    const { ok, data: d } = await apiRequest(apiUrl, `admin/report/${report.id}/request-expansion`, 'POST')
    setBusy(false)
    if (!ok) { toast.error(errorText(d, 'Anfrage fehlgeschlagen')); return }
    toast.success('Anfrage gesendet – die meldende Person entscheidet')
    load()
  }

  const decide = async () => {
    if (!decision) return
    setBusy(true)
    const { ok, data: d } = await apiRequest(apiUrl, `admin/report/${report.id}/decide`, 'POST', { decision, reason })
    setBusy(false)
    if (!ok) { toast.error(errorText(d, 'Entscheidung fehlgeschlagen')); return }
    toast.success(`Entschieden – ${d.reports.length} Meldung(en) zu diesem Inhalt abgeschlossen`)
    onChanged?.()
  }

  return (
    <div className="space-y-3">
      {report.is_emergency && (
        <div className="flex gap-2 rounded-lg border border-red-500/50 bg-red-500/10 p-3 text-sm text-fp-silver">
          <AlertOctagon className="mt-0.5 h-4 w-4 flex-shrink-0 text-red-400" />
          <span><strong>Notfall-Kategorie.</strong> Besteht der Verdacht einer Straftat mit Gefahr für Leib oder Leben, muss die Plattform das unverzüglich dem BKA melden (Art. 18 DSA):{' '}
            <a href="https://u-entrance.bka.de" target="_blank" rel="noopener noreferrer" className="text-fp-cyan underline">BKA-Meldeportal</a>.</span>
        </div>
      )}

      {!data ? (
        <div>
          <button type="button" onClick={load} className="inline-flex items-center gap-1.5 rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-xs text-fp-cyan hover:bg-fp-cyan/10">
            <Eye className="h-3.5 w-3.5" /> Ausschnitt anzeigen (wird protokolliert)
          </button>
          {error && <p className="mt-2 text-xs text-fp-amber">{error}</p>}
        </div>
      ) : (
        <div>
          <p className="mb-2 text-xs text-fp-silver/60">
            {data.evidence.context} · Fenster {data.window}/{data.window} · {data.reporters} meldende {data.reporters === 1 ? 'Person' : 'Personen'}
            {data.state && <> · Inhalt: {STATE_LABEL[data.state]}</>}
          </p>
          <div className="max-h-96 space-y-1.5 overflow-y-auto rounded-lg border border-fp-cyan/10 bg-fp-dark p-2">
            {data.evidence.entries.map(e => (
              <div key={e.id} className={`rounded border px-2 py-1.5 ${ROLE_STYLE[e.role]} ${e.reported ? 'ring-1 ring-fp-magenta' : ''}`}>
                <p className="text-[11px] text-fp-silver/60">
                  <strong className="text-fp-silver/80">{e.author}</strong> ({ROLE_LABEL[e.role]}) · {e.created_at ? new Date(e.created_at).toLocaleString('de-DE') : ''}
                  {e.reported && <span className="ml-1 font-semibold text-fp-magenta-50">· GEMELDET</span>}
                </p>
                <p className="whitespace-pre-wrap break-words text-sm text-fp-silver">{e.removed ? <em className="text-fp-silver/55">(gelöscht)</em> : e.content}</p>
              </div>
            ))}
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-fp-silver/60">
            {report.content_kind !== 'comment' && !data.expansion_requested_at && open && (
              <button type="button" disabled={busy} onClick={requestMore}
                className="inline-flex items-center gap-1 rounded-lg border border-fp-amber/30 px-3 py-1.5 text-fp-amber hover:bg-fp-amber/10 disabled:opacity-50">
                <MessageSquarePlus className="h-3.5 w-3.5" /> Mehr Zusammenhang anfragen (10/10)
              </button>
            )}
            {data.expansion_requested_at && (
              <span>Mehr Zusammenhang angefragt – Antwort: {data.expansion_answer === 'granted' ? 'freigegeben' : data.expansion_answer === 'declined' ? 'abgelehnt' : 'steht noch aus'}</span>
            )}
          </div>
        </div>
      )}

      {open && (
        <div className="rounded-lg border border-fp-cyan/10 bg-fp-dark p-3">
          <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-fp-silver/70"><Gavel className="h-3.5 w-3.5" /> Entscheidung (gilt für alle offenen Meldungen zu diesem Inhalt)</p>
          <div className="flex flex-wrap gap-2">
            {[['no_violation', 'Kein Verstoß (wieder einblenden)'], ['warning', 'Verwarnung'], ['content_removed', 'Beitrag entfernen']].map(([value, label]) => (
              <button key={value} type="button" onClick={() => setDecision(value)} aria-pressed={decision === value}
                className={`rounded-lg border px-3 py-1.5 text-xs ${decision === value ? 'border-fp-cyan bg-fp-cyan/15 text-fp-cyan' : 'border-fp-silver/20 text-fp-silver/60'}`}>{label}</button>
            ))}
          </div>
          {decision && decision !== 'no_violation' && (
            <textarea aria-label="Begründung" value={reason} onChange={e => setReason(e.target.value)} rows={2} maxLength={2000}
              placeholder="Begründung – geht wörtlich an die gemeldete Person (Pflicht)"
              className="mt-2 w-full resize-none rounded-lg border border-fp-cyan/20 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan" />
          )}
          <button type="button" disabled={!decision || busy || (decision !== 'no_violation' && !reason.trim())} onClick={decide}
            className="mt-2 rounded-lg bg-fp-cyan px-4 py-1.5 text-xs font-semibold text-fp-dark disabled:opacity-40">Entscheiden</button>
        </div>
      )}
      {!open && report.decision && (
        <p className="text-xs text-fp-silver/60">Entscheidung: {DECISION_LABELS[report.decision] || report.decision}{report.decision_reason ? ` – „${report.decision_reason}“` : ''}</p>
      )}
    </div>
  )
}
