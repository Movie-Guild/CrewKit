import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ArrowLeft, Clock, MapPin, Phone, Printer, Pencil, Users, Camera, AlertTriangle, ExternalLink } from 'lucide-react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import LoadingPage from '../ExtraPageComponents/LoadingPage'
import { apiRequest, errorText } from '../utils/apiRequest'
import { departmentLabel } from '../data/departments'

// Dispo / Call Sheet je Drehtag (2026-10-19, Vorbild StudioBinder/Celtx). Server: GET /project/<id>/date/<id>/callsheet
// (nur Team). Drucken oder "Als PDF speichern" über den Druck-Dialog des Browsers -- kein PDF-Dienst nötig.

const PRINT_CSS = `
@media print {
  body * { visibility: hidden !important; }
  .callsheet, .callsheet * { visibility: visible !important; color: #000 !important; background: transparent !important; border-color: #999 !important; box-shadow: none !important; }
  .callsheet { position: absolute; left: 0; top: 0; width: 100%; padding: 0 !important; }
  .callsheet .no-print { display: none !important; }
  body { padding: 0 !important; background: #fff !important; }
}`

const dayText = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString('de-DE', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' })

function Box({ icon: Icon, title, children }) {
  return (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-3">
      <p className="flex items-center gap-1.5 text-xs uppercase tracking-wide text-fp-silver/60"><Icon className="h-3.5 w-3.5" /> {title}</p>
      <div className="mt-1 text-fp-silver">{children}</div>
    </div>
  )
}

function EditForm({ sheet, onSaved, onCancel }) {
  const apiUrl = useContext(ApiUrlContext)
  const d = sheet.day
  const [form, setForm] = useState({
    call_time: d.call_time, meeting_point: d.meeting_point, location_id: d.location_id || '',
    emergency_contact: d.emergency_contact, day_notes: d.day_notes,
  })
  const [saving, setSaving] = useState(false)
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }))
  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    const { ok, data } = await apiRequest(apiUrl, `project/${sheet.project.id}/date/${d.id}`, 'PATCH', form)
    setSaving(false)
    if (!ok) return toast.error(errorText(data))
    toast.success('Dispo gespeichert')
    onSaved()
  }
  const input = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan [color-scheme:dark]'
  return (
    <form onSubmit={save} className="no-print mb-4 space-y-3 rounded-lg border border-fp-amber/40 bg-fp-dark-50 p-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="text-sm text-fp-silver/70">Treffen um
          <input type="time" value={form.call_time} onChange={set('call_time')} className={`${input} mt-1`} />
        </label>
        <label className="text-sm text-fp-silver/70">Treffpunkt
          <input value={form.meeting_point} onChange={set('meeting_point')} maxLength={200} placeholder="z. B. Haupteingang, Parkplatz Nord" className={`${input} mt-1`} />
        </label>
        <label className="text-sm text-fp-silver/70">Drehort an diesem Tag
          <select value={form.location_id} onChange={set('location_id')} className={`${input} mt-1`}>
            <option value="">Alle Drehorte des Projekts</option>
            {sheet.all_locations.map(l => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
        </label>
        <label className="text-sm text-fp-silver/70">Notfallkontakt (Name + Telefon)
          <input value={form.emergency_contact} onChange={set('emergency_contact')} maxLength={200} placeholder="z. B. Sara (Produktion) 0170 …" className={`${input} mt-1`} />
        </label>
      </div>
      <label className="block text-sm text-fp-silver/70">Ablauf und Hinweise
        <textarea value={form.day_notes} onChange={set('day_notes')} maxLength={1500} rows={5}
          placeholder={'08:00 Aufbau Licht\n09:30 Szene 3 …\nWarme Kleidung, Verpflegung bringt Produktion mit'} className={`${input} mt-1`} />
      </label>
      <p className="text-xs text-fp-silver/60">Nur euer Team sieht diese Seite. Der Notfallkontakt wird verschlüsselt gespeichert.</p>
      <div className="flex gap-2">
        <button type="submit" disabled={saving} className="rounded-lg bg-fp-cyan px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-amber disabled:opacity-50">{saving ? 'Speichert…' : 'Speichern'}</button>
        <button type="button" onClick={onCancel} className="rounded-lg border border-fp-silver/30 px-4 py-2 text-sm text-fp-silver/70">Abbrechen</button>
      </div>
    </form>
  )
}

function CallSheet() {
  const { id, dateId } = useParams()
  const apiUrl = useContext(ApiUrlContext)
  const navigate = useNavigate()
  const [sheet, setSheet] = useState(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(false)

  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, `project/${id}/date/${dateId}/callsheet`)
    if (ok) { setSheet(data); setError('') } else setError(errorText(data, 'Dispo nicht gefunden'))
  }, [apiUrl, id, dateId])
  useEffect(() => { load() }, [load])

  if (error) return (
    <div className="mx-auto max-w-xl p-6 text-center text-fp-silver">
      <p>{error}</p>
      <Link to={`/project/${id}`} className="mt-3 inline-block text-fp-cyan hover:underline">Zum Projekt</Link>
    </div>
  )
  if (!sheet) return <LoadingPage />
  const d = sheet.day
  const idx = sheet.days.findIndex(x => x.id === d.id)
  const prev = sheet.days[idx - 1], next = sheet.days[idx + 1]

  return (
    <div className="callsheet mx-auto max-w-3xl p-3 md:p-6">
      <style>{PRINT_CSS}</style>
      <div className="no-print mb-3 flex flex-wrap items-center gap-2">
        <button onClick={() => navigate(`/project/${id}`)} className="inline-flex items-center gap-1 text-sm text-fp-silver/70 hover:text-fp-cyan"><ArrowLeft className="h-4 w-4" /> Projekt</button>
        <span className="flex-1" />
        {sheet.can_edit && !editing && (
          <button onClick={() => setEditing(true)} className="inline-flex items-center gap-1.5 rounded-lg border border-fp-amber/50 px-3 py-1.5 text-sm text-fp-amber"><Pencil className="h-4 w-4" /> Ergänzen</button>
        )}
        <button onClick={() => window.print()} className="inline-flex items-center gap-1.5 rounded-lg bg-fp-cyan px-3 py-1.5 text-sm font-semibold text-fp-dark hover:bg-fp-amber"><Printer className="h-4 w-4" /> Drucken / PDF</button>
      </div>

      <header className="mb-4 border-b border-fp-cyan/20 pb-3">
        <p className="text-xs uppercase tracking-widest text-fp-silver/60">Dispo · Drehtag {d.number} von {d.of}</p>
        <h1 className="text-2xl font-bold text-fp-silver">{sheet.project.title}</h1>
        <p className="text-fp-cyan">{dayText(d.date)}{d.label ? ` · ${d.label}` : ''}</p>
      </header>

      {editing && <EditForm sheet={sheet} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); load() }} />}

      <div className="mb-4 grid grid-cols-1 gap-2 sm:grid-cols-3">
        <Box icon={Clock} title="Treffen">
          <p className="text-xl font-bold">{d.call_time || '–'}</p>
          {d.meeting_point && <p className="text-sm text-fp-silver/70">{d.meeting_point}</p>}
        </Box>
        <Box icon={Clock} title="Drehzeit">
          <p className="text-xl font-bold">{d.start_time || '–'}{d.end_time ? `–${d.end_time}` : ''}</p>
        </Box>
        <Box icon={Phone} title="Notfall">
          <p className="text-sm">{d.emergency_contact || 'Kein Kontakt eingetragen'}</p>
          <p className="text-sm font-semibold text-fp-magenta-50">Notruf 112</p>
        </Box>
      </div>

      <section className="mb-4">
        <h2 className="mb-2 flex items-center gap-1.5 font-semibold text-fp-silver"><MapPin className="h-4 w-4 text-fp-cyan" /> {sheet.locations.length === 1 ? 'Drehort' : 'Drehorte'}</h2>
        {sheet.locations.length === 0 ? <p className="text-sm text-fp-silver/60">Noch kein Drehort im Projekt.</p> : (
          <ul className="space-y-2">
            {sheet.locations.map(l => (
              <li key={l.id} className="rounded-lg border border-fp-cyan/10 bg-fp-dark-50 p-3">
                <p className="font-medium text-fp-silver">{l.name}</p>
                <p className="text-sm text-fp-silver/70">{[l.address, [l.postal_code, l.city].filter(Boolean).join(' ')].filter(Boolean).join(', ') || 'Ohne Adresse'}</p>
                {l.notes && <p className="mt-1 whitespace-pre-line text-sm text-fp-silver/60">{l.notes}</p>}
                {l.map_url && <a href={l.map_url} target="_blank" rel="noopener noreferrer" className="no-print mt-1 inline-flex items-center gap-1 text-xs text-fp-cyan hover:underline">Karte (OpenStreetMap) <ExternalLink className="h-3 w-3" /></a>}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mb-4">
        <h2 className="mb-2 flex items-center gap-1.5 font-semibold text-fp-silver"><Users className="h-4 w-4 text-fp-cyan" /> Team ({sheet.team.length})</h2>
        <div className="overflow-hidden rounded-lg border border-fp-cyan/10">
          <table className="w-full text-left text-sm">
            <thead className="bg-fp-dark-100 text-xs text-fp-silver/60"><tr><th className="px-3 py-2">Name</th><th className="px-3 py-2">Rolle</th><th className="hidden px-3 py-2 sm:table-cell">Bereich</th></tr></thead>
            <tbody>
              {sheet.team.map((t, i) => (
                <tr key={i} className="border-t border-fp-cyan/10 text-fp-silver">
                  <td className="px-3 py-2">{t.name}{t.contact_person && <span className="ml-1.5 rounded bg-fp-amber/20 px-1.5 py-0.5 text-[10px] text-fp-amber">Ansprechperson</span>}</td>
                  <td className="px-3 py-2 text-fp-silver/80">{t.role || '–'}{t.cast && ' (Cast)'}</td>
                  <td className="hidden px-3 py-2 text-fp-silver/60 sm:table-cell">{t.department ? departmentLabel(t.department) : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {sheet.open_roles.length > 0 && (
          <p className="mt-2 flex items-start gap-1.5 text-sm text-fp-amber"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> Noch offen: {sheet.open_roles.map(r => r.role).join(', ')}</p>
        )}
        <p className="no-print mt-1 text-xs text-fp-silver/60">Telefonnummern stehen hier bewusst nicht – schreibt euch im Team-Chat.</p>
      </section>

      <section className="mb-4">
        <h2 className="mb-2 flex items-center gap-1.5 font-semibold text-fp-silver"><Camera className="h-4 w-4 text-fp-cyan" /> Equipment ({sheet.equipment.length})</h2>
        {sheet.equipment.length === 0 ? <p className="text-sm text-fp-silver/60">Kein Bedarf für diesen Tag.</p> : (
          <ul className="divide-y divide-fp-cyan/10 rounded-lg border border-fp-cyan/10">
            {sheet.equipment.map((e, i) => (
              <li key={i} className="flex flex-wrap items-baseline gap-x-2 px-3 py-2 text-sm">
                <span className="font-medium text-fp-silver">{e.equipment_id ? <Link to={`/equipment/${e.equipment_id}`} className="hover:text-fp-cyan">{e.name}</Link> : e.name}</span>
                {e.category && <span className="text-xs text-fp-silver/60">{e.category}</span>}
                <span className={`ml-auto text-xs ${e.status === 'gesichert' ? 'text-green-400' : e.status === 'offen' ? 'text-fp-magenta-50' : 'text-fp-amber'}`}>{e.status}</span>
                {e.from && <span className="w-full text-xs text-fp-silver/60">von {e.from}{e.rental ? ` · ${e.rental}` : ''}</span>}
              </li>
            ))}
          </ul>
        )}
      </section>

      {d.day_notes && (
        <section className="mb-4">
          <h2 className="ck-pixelschrift mb-2 font-semibold text-fp-silver">Ablauf und Hinweise</h2>
          <p className="whitespace-pre-line rounded-lg border border-fp-cyan/10 bg-fp-dark-50 p-3 text-sm text-fp-silver/90">{d.day_notes}</p>
        </section>
      )}

      {sheet.days.length > 1 && (
        <nav className="no-print flex justify-between gap-2 text-sm">
          {prev ? <Link to={`/project/${id}/dispo/${prev.id}`} className="text-fp-cyan hover:underline">← Drehtag {idx}</Link> : <span />}
          {next ? <Link to={`/project/${id}/dispo/${next.id}`} className="text-fp-cyan hover:underline">Drehtag {idx + 2} →</Link> : <span />}
        </nav>
      )}
    </div>
  )
}

export default CallSheet
