import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { Gift, Trash2 } from 'lucide-react'
import ApiUrlContext from '../Api'
import { useConfirm } from './ConfirmDialog'
import { getCookie } from '../utils/apiRequest'

// Rabatt-Regeln einer verleihenden Person (2026-10-06, server/routes/discounts.py):
// für diese Anzeige oder für alle eigenen Anzeigen. Es gilt immer die beste passende Regel.

const KINDS = [
  { key: 'min_days', label: 'Ab X Tagen', hint: 'längere Ausleihen fördern' },
  { key: 'min_items', label: 'Ab X Teilen', hint: 'Sammelausleihen (Bulk) fördern' },
  { key: 'period', label: 'Zeitraum', hint: 'z. B. Feiertage, ruhige Zeiten' },
]

function DiscountRulesManager({ equipmentId, equipmentName }) {
  const apiUrl = useContext(ApiUrlContext)
  const [rules, setRules] = useState([])
  const [kind, setKind] = useState('min_days')
  const [percent, setPercent] = useState('10')
  const [minDays, setMinDays] = useState('7')
  const [minItems, setMinItems] = useState('4')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [label, setLabel] = useState('')
  const [scope, setScope] = useState('this')
  const [dialog, ask] = useConfirm()

  const load = useCallback(() => {
    fetch(`${apiUrl}my/discount-rules`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : []))
      .then(d => setRules(Array.isArray(d) ? d.filter(r => r.equipment_id == null || r.equipment_id === equipmentId) : []))
      .catch(() => {})
  }, [apiUrl, equipmentId])

  useEffect(() => { load() }, [load])

  const add = async () => {
    const body = { kind, percent: Number(percent), label, equipment_id: scope === 'this' ? equipmentId : null }
    let what = ''
    if (kind === 'min_days') { body.min_days = Number(minDays); what = `ab ${minDays} Tagen` }
    if (kind === 'min_items') { body.min_items = Number(minItems); what = `ab ${minItems} Teilen in einer Sammelausleihe` }
    if (kind === 'period') {
      body.start_date = startDate; body.end_date = endDate
      what = `bei Beginn zwischen ${startDate ? new Date(startDate).toLocaleDateString('de-DE') : '?'} und ${endDate ? new Date(endDate).toLocaleDateString('de-DE') : '?'}`
    }
    const ok = await ask({
      title: 'Rabatt-Regel anlegen?',
      text: `Wirklich ${percent} % Rabatt ${what} – für ${scope === 'this' ? `„${equipmentName || 'diese Anzeige'}“` : 'alle deine Anzeigen'}?\nGilt für neue Anfragen. Bestehende Ausleihen bleiben unverändert.`,
      confirmLabel: `Ja, ${percent} % Rabatt`,
    })
    if (!ok) return
    const r = await fetch(`${apiUrl}my/discount-rules`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      credentials: 'include',
      body: JSON.stringify(body),
    })
    const data = await r.json().catch(() => ({}))
    if (!r.ok) { toast.error(data.error || 'Regel konnte nicht gespeichert werden', { autoClose: 4000 }); return }
    toast.success('🎁 Rabatt-Regel gespeichert', { autoClose: 2500 })
    setLabel('')
    load()
  }

  const remove = async (rule) => {
    if (!(await ask({ title: 'Regel löschen?', text: `„${rule.text}“ löschen? Bestehende Ausleihen behalten ihren Rabatt.`, confirmLabel: 'Löschen' }))) return
    const r = await fetch(`${apiUrl}my/discount-rules/${rule.id}`, {
      method: 'DELETE', headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') }, credentials: 'include',
    })
    if (r.ok) load()
  }

  const input = 'rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-2 py-1.5 text-sm text-fp-silver'
  return (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4">
      {dialog}
      <h3 className="flex items-center gap-2 font-semibold text-fp-silver"><Gift className="w-4 h-4 text-fp-amber" /> Rabatte</h3>
      <p className="mt-1 text-xs text-fp-silver/60">Es gilt immer der beste passende Rabatt. Einzelnen Anfragen kannst du zusätzlich in der Ausleihe einen Rabatt geben.</p>

      {rules.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {rules.map(rule => (
            <li key={rule.id} className="flex items-center justify-between gap-2 text-sm text-fp-silver/80">
              <span>{rule.text} <span className="text-xs text-fp-silver/60">({rule.equipment_id == null ? 'alle Anzeigen' : 'diese Anzeige'})</span></span>
              <button type="button" onClick={() => remove(rule)} className="text-fp-silver/55 hover:text-fp-magenta-50" aria-label="Regel löschen"><Trash2 className="w-4 h-4" /></button>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        {KINDS.map(k => (
          <button key={k.key} type="button" onClick={() => setKind(k.key)} title={k.hint}
            className={`px-3 py-1.5 rounded-full text-xs border ${kind === k.key ? 'bg-fp-cyan/20 border-fp-cyan/50 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/60'}`}>{k.label}</button>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-3 text-sm text-fp-silver/70">
        <label>Rabatt %<br /><input type="number" min="1" max="90" value={percent} onChange={(e) => setPercent(e.target.value)} className={`${input} w-20`} /></label>
        {kind === 'min_days' && <label>ab Tagen<br /><input type="number" min="2" value={minDays} onChange={(e) => setMinDays(e.target.value)} className={`${input} w-20`} /></label>}
        {kind === 'min_items' && <label>ab Teilen<br /><input type="number" min="2" value={minItems} onChange={(e) => setMinItems(e.target.value)} className={`${input} w-20`} /></label>}
        {kind === 'period' && <>
          <label>von<br /><input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className={input} /></label>
          <label>bis<br /><input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className={input} /></label>
        </>}
        <label>Name (optional)<br /><input type="text" maxLength={60} value={label} placeholder={kind === 'period' ? 'Weihnachtsrabatt' : 'Langzeit-Rabatt'} onChange={(e) => setLabel(e.target.value)} className={input} /></label>
        <label>gilt für<br />
          <select value={scope} onChange={(e) => setScope(e.target.value)} className={input}>
            <option value="this">diese Anzeige</option>
            <option value="all">alle meine Anzeigen</option>
          </select>
        </label>
        <button type="button" onClick={add} className="px-4 py-2 rounded-lg bg-fp-amber text-fp-dark text-sm font-medium hover:bg-fp-cyan">Regel anlegen</button>
      </div>
    </div>
  )
}

export default DiscountRulesManager
