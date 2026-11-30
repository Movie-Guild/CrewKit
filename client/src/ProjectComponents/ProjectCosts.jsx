import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { Wallet, Trash2, ArrowRight, Plus } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// Kosten im Projekt teilen (2026-10-20, Vorbild Splitwise/Tricount, server core/project_costs.py): wer hat was
// ausgelegt, wer schuldet wem, mit wenigen Überweisungen ausgleichen. Kein Geld fließt über CrewKit.

const euro = (cents) => (cents / 100).toLocaleString('de-DE', { style: 'currency', currency: 'EUR' })

export default function ProjectCosts({ projectId }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  const [form, setForm] = useState({ title: '', amount: '', paid_by: '', split: [] })
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    const { ok, data: d } = await apiRequest(apiUrl, `project/${projectId}/expenses`)
    if (ok) {
      setData(d)
      setForm(f => ({ ...f, paid_by: f.paid_by || d.me || '', split: f.split.length ? f.split : d.people.map(p => p.key) }))
    }
  }, [apiUrl, projectId])
  useEffect(() => { load() }, [load])

  if (!data) return null
  const name = (k) => (k === data.me ? 'Du' : data.names[k] || 'Mitglied')

  const save = async (payload, msg) => {
    setBusy(true)
    const { ok, data: d } = await apiRequest(apiUrl, `project/${projectId}/expenses`, 'POST', payload)
    setBusy(false)
    if (!ok) return toast.error(errorText(d))
    setData(d)
    toast.success(msg)
    return true
  }
  const add = async (e) => {
    e.preventDefault()
    const cents = Math.round(parseFloat(String(form.amount).replace(',', '.')) * 100)
    if (!cents || cents < 1) return toast.error('Bitte einen Betrag eingeben')
    if (await save({ kind: 'expense', title: form.title, amount_cents: cents, paid_by: form.paid_by, split_among: form.split }, 'Ausgabe eingetragen')) {
      setForm(f => ({ ...f, title: '', amount: '' }))
    }
  }
  const remove = async (id) => {
    if (!window.confirm('Eintrag löschen?')) return
    const { ok, data: d } = await apiRequest(apiUrl, `project/${projectId}/expenses/${id}`, 'DELETE')
    if (!ok) return toast.error(errorText(d))
    load()
  }
  const input = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-base text-fp-silver outline-none focus:border-fp-cyan'

  return (
    <div id="kosten" className="scroll-mt-24 space-y-4">
      <p className="text-sm text-fp-silver/70">Wer hat was ausgelegt? CrewKit rechnet aus, wer wem wie viel schuldet. Bezahlt wird direkt untereinander.
        {data.total_cents > 0 && <> Gesamt: <strong className="text-fp-silver">{euro(data.total_cents)}</strong>.</>}</p>

      {data.balances.length > 0 ? (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <ul className="space-y-1 rounded-lg border border-fp-cyan/10 bg-fp-dark-100 p-3 text-sm">
            {data.balances.map(b => (
              <li key={b.key} className="flex justify-between gap-2">
                <span className="text-fp-silver">{name(b.key)}</span>
                <span className={b.cents > 0 ? 'text-green-400' : 'text-fp-magenta-50'}>{b.cents > 0 ? `bekommt ${euro(b.cents)}` : `schuldet ${euro(-b.cents)}`}</span>
              </li>
            ))}
          </ul>
          <ul className="space-y-2 rounded-lg border border-fp-amber/30 bg-fp-amber/5 p-3 text-sm">
            <li className="text-xs uppercase tracking-wide text-fp-amber">So gleicht ihr aus</li>
            {data.settle.map((t, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2">
                <span className="text-fp-silver">{name(t.from)}</span><ArrowRight className="h-3.5 w-3.5 text-fp-silver/60" />
                <span className="text-fp-silver">{name(t.to)}</span><strong className="ml-auto text-fp-silver">{euro(t.amount_cents)}</strong>
                {(t.from === data.me || data.can_edit) && (
                  <button type="button" disabled={busy} onClick={() => save({ kind: 'payment', amount_cents: t.amount_cents, paid_by: t.from, split_among: [t.to] }, 'Als bezahlt eingetragen')}
                    className="w-full rounded border border-green-500/40 px-2 py-1 text-xs text-green-400 sm:w-auto">Als bezahlt eintragen</button>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : data.expenses.length > 0 && <p className="text-sm text-green-400">Alles ausgeglichen 🎉</p>}

      <form onSubmit={add} className="space-y-3 rounded-lg border border-fp-cyan/10 p-3">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_8rem]">
          <label className="block text-sm text-fp-silver/70">Wofür
            <input value={form.title} onChange={(e) => setForm(f => ({ ...f, title: e.target.value }))} maxLength={120} required placeholder="z. B. Catering Drehtag 1" className={`${input} mt-1`} />
          </label>
          <label className="block text-sm text-fp-silver/70">Betrag (€)
            <input value={form.amount} onChange={(e) => setForm(f => ({ ...f, amount: e.target.value }))} inputMode="decimal" required placeholder="0,00" className={`${input} mt-1`} />
          </label>
        </div>
        <label className="block text-sm text-fp-silver/70">Bezahlt von
          <select value={form.paid_by} onChange={(e) => setForm(f => ({ ...f, paid_by: e.target.value }))} disabled={!data.can_edit} className={`${input} mt-1 disabled:opacity-60`}>
            {data.people.map(p => <option key={p.key} value={p.key}>{p.key === data.me ? 'Du' : p.name}</option>)}
          </select>
        </label>
        <fieldset>
          <legend className="text-sm text-fp-silver/70">Geteilt durch</legend>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {data.people.map(p => {
              const on = form.split.includes(p.key)
              return (
                <button key={p.key} type="button" aria-pressed={on} onClick={() => setForm(f => ({ ...f, split: on ? f.split.filter(k => k !== p.key) : [...f.split, p.key] }))}
                  className={`rounded-full border px-3 py-1.5 text-sm ${on ? 'border-fp-cyan bg-fp-cyan/15 text-fp-cyan' : 'border-fp-silver/20 text-fp-silver/60'}`}>
                  {p.key === data.me ? 'Du' : p.name}
                </button>
              )
            })}
          </div>
        </fieldset>
        <button type="submit" disabled={busy || !form.split.length} className="inline-flex items-center gap-1.5 rounded-lg bg-fp-cyan px-4 py-2 text-sm font-semibold text-fp-dark disabled:opacity-40">
          <Plus className="h-4 w-4" /> Ausgabe eintragen
        </button>
      </form>

      {data.expenses.length > 0 && (
        <ul className="divide-y divide-fp-cyan/10 rounded-lg border border-fp-cyan/10 text-sm">
          {data.expenses.slice(0, 30).map(e => (
            <li key={e.id} className="flex items-start gap-2 px-3 py-2">
              <Wallet className={`mt-0.5 h-4 w-4 shrink-0 ${e.kind === 'payment' ? 'text-green-400' : 'text-fp-silver/55'}`} />
              <span className="min-w-0 flex-1">
                <span className="block text-fp-silver">{e.kind === 'payment' ? `${name(e.paid_by)} → ${name(e.split_among[0])}` : e.title}</span>
                <span className="block text-xs text-fp-silver/60">{e.kind === 'payment' ? 'Ausgleich' : `${e.paid_by === data.me ? 'Du hast' : `${name(e.paid_by)} hat`} bezahlt · geteilt durch ${e.split_among.length}`} · {new Date(e.created_at).toLocaleDateString('de-DE')}</span>
              </span>
              <strong className="shrink-0 text-fp-silver">{euro(e.amount_cents)}</strong>
              {(e.created_by === data.me || data.can_edit) && (
                <button type="button" onClick={() => remove(e.id)} aria-label="Eintrag löschen" className="p-1 text-fp-silver/55 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /></button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
