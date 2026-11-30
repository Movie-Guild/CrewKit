import React from 'react'

// Konten-Überblick (2026-10-20): schnell sehen, wer gesperrt/eingeschränkt ist, Löschung beantragt hat, minderjährig ohne
// Zustimmung der Eltern ist oder die E-Mail nicht bestätigt hat. Werte kommen aus /admin/users bzw. /admin/owners.
const active = (flag, until) => !!flag && (!until || new Date(until) > new Date())

export const ACCOUNT_FILTERS = [
  ['all', 'Alle', () => true],
  ['locked', 'Gesperrt', (p) => active(p.is_account_locked, p.account_locked_until)],
  ['restricted', 'Eingeschränkt', (p) => active(p.is_activity_restricted, p.activity_restricted_until)],
  ['deletion', 'Löschung beantragt', (p) => !!p.deletion_requested_at && !p.anonymized_at],
  ['minor', 'Minderjährig ohne Zustimmung', (p) => !!p.minor_pending],
  ['unverified', 'E-Mail unbestätigt', (p) => !p.email_verified_at && !p.anonymized_at && !p.system],
  ['admins', 'Admins', (p) => !!p.is_admin],
]

export const applyAccountFilter = (rows, key) => rows.filter((ACCOUNT_FILTERS.find(f => f[0] === key) || ACCOUNT_FILTERS[0])[2])

export function AccountFilterChips({ value, onChange, rows, hide = [] }) {
  return (
    <div className="no-scrollbar mb-3 flex gap-2 overflow-x-auto">
      {ACCOUNT_FILTERS.filter(([k]) => !hide.includes(k)).map(([k, label]) => {
        const n = k === 'all' ? rows.length : applyAccountFilter(rows, k).length
        return (
          <button key={k} type="button" onClick={() => onChange(k)}
            className={`shrink-0 rounded-full border px-3 py-1 text-xs ${value === k ? 'border-fp-cyan bg-fp-cyan/15 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>
            {label} ({n})
          </button>
        )
      })}
    </div>
  )
}
