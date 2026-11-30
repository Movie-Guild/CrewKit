import React from 'react'
import { Ruler, Users, Zap, Car, Accessibility, Bath, Clock, Volume2, FileCheck, Sun, Moon, Lightbulb, Home, Lock, Link2, Camera } from 'lucide-react'

// Angaben für Drehorte und Studios (2026-10-06, server/core/place_details.py).
// Hersteller, Modell, Stückzahl, Kaufpreis und Zustand passen für Orte nicht -- diese schon.
export const isPlaceType = (listingType) => ['location', 'studio'].includes(listingType)

const CHOICES = {
  setting: ['innen', 'außen', 'beides'],
  power: ['kein Strom', 'Haushaltsstrom', 'Starkstrom (CEE)'],
  noise: ['ruhig', 'mittel', 'laut'],
  permit: ['nicht nötig', 'nicht nötig (Bedingungen beachten)', 'liegt vor', 'muss beantragt werden'],
}

const field = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan'

export function PlaceDetailsFields({ listingType, value, onChange }) {
  const v = value || {}
  const set = (key, val) => onChange({ ...v, [key]: val })
  const isStudio = listingType === 'studio'
  const select = (key, label) => (
    <label className="text-sm text-fp-silver/80">{label}
      <select value={v[key] || ''} onChange={(e) => set(key, e.target.value || null)} className={`mt-1 ${field}`}>
        <option value="">– keine Angabe –</option>
        {CHOICES[key].map(c => <option key={c} value={c}>{c}</option>)}
      </select>
    </label>
  )
  const number = (key, label, step = '1') => (
    <label className="text-sm text-fp-silver/80">{label}
      <input type="number" min="0" step={step} value={v[key] ?? ''} onChange={(e) => set(key, e.target.value === '' ? null : e.target.value)} className={`mt-1 ${field}`} />
    </label>
  )
  const flag = (key, label) => (
    <label className="flex items-center gap-2 text-sm text-fp-silver cursor-pointer">
      <input type="checkbox" checked={Boolean(v[key])} onChange={(e) => set(key, e.target.checked)} className="w-4 h-4 accent-fp-cyan" /> {label}
    </label>
  )
  const text = (key, label, placeholder, rows = 0) => (
    <label className="text-sm text-fp-silver/80 sm:col-span-2">{label}
      {rows ? (
        <textarea rows={rows} value={v[key] || ''} placeholder={placeholder} onChange={(e) => set(key, e.target.value)} className={`mt-1 ${field}`} />
      ) : (
        <input type="text" value={v[key] || ''} placeholder={placeholder} onChange={(e) => set(key, e.target.value)} className={`mt-1 ${field}`} />
      )}
    </label>
  )
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {number('size_m2', 'Fläche (m²)')}
        {number('max_people', 'Max. Personen am Set')}
        {!isStudio && select('setting', 'Innen oder außen')}
        {isStudio && number('ceiling_height_m', 'Deckenhöhe (m)', '0.1')}
        {select('power', 'Strom')}
        {select('noise', 'Umgebungslärm (wichtig für Ton)')}
        {select('permit', 'Drehgenehmigung')}
        {number('parking_spots', 'Parkplätze')}
        {text('opening_hours', 'Nutzungszeiten', 'z. B. 8–22 Uhr, sonntags nicht')}
        {text('crew_pricing', 'Preis nach Stunden/Crew-Größe', 'z. B. bis 5 Personen 25 €/h, bis 15 Personen 45 €/h')}
        {isStudio && text('cyclorama', 'Hohlkehle', 'z. B. weiß, 6 m breit')}
        {isStudio && text('lighting_included', 'Vorhandenes Licht', 'z. B. 2 Blitze, 4 LED-Flächen')}
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {flag('vehicle_access', 'Zufahrt für Transporter')}
        {flag('accessible', 'Barrierefrei')}
        {flag('toilet', 'WC vorhanden')}
        {flag('green_room', 'Aufenthalts-/Maskenraum')}
        {flag('daylight', 'Tageslicht')}
        {isStudio && flag('blackout', 'Verdunkelbar')}
      </div>
      {text('house_rules', 'Hausregeln', 'z. B. nicht rauchen, keine Pyrotechnik, Nachbarn informieren', 3)}
      {(v.permit || '').startsWith('nicht nötig') && text('permit_rules', 'Was ist ohne Genehmigung erlaubt?', 'z. B. nur privat, max. 5 Personen, Handkamera, keine Drohne', 3)}
      {text('sources', 'Quellen (eine pro Zeile)', 'z. B. Link zu den offiziellen Regeln des Ortes', 2)}
      <div className="rounded-lg border border-fp-amber/30 bg-fp-amber/10 p-3">
        {flag('address_public', 'Genaue Adresse öffentlich zeigen')}
        <p className="mt-1 text-xs text-fp-silver/60">Aus: Andere sehen nur Ort und PLZ. Die genaue Adresse steht dann erst in der Ausleihe. Für Wohnungen und private Grundstücke empfohlen.</p>
      </div>
    </div>
  )
}

function Row({ icon: Icon, label, children }) {
  return (
    <div className="flex items-start gap-2 text-sm">
      <Icon className="w-4 h-4 mt-0.5 text-fp-cyan shrink-0" />
      <span className="text-fp-silver/60">{label}:</span>
      <span className="text-fp-silver">{children}</span>
    </div>
  )
}

export function PlaceDetailsView({ listingType, details, addressHidden }) {
  const d = details || {}
  const flags = [
    d.vehicle_access && 'Zufahrt für Transporter', d.accessible && 'barrierefrei', d.toilet && 'WC',
    d.green_room && 'Aufenthalts-/Maskenraum', d.daylight && 'Tageslicht', d.blackout && 'verdunkelbar',
  ].filter(Boolean)
  const any = Object.keys(d).some(k => k !== 'address_public' && d[k] !== null && d[k] !== '' && d[k] !== false)
  if (!any && !addressHidden) return null
  return (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4 space-y-2">
      <p className="font-semibold text-fp-silver flex items-center gap-2"><Home className="w-4 h-4 text-fp-cyan" /> {listingType === 'studio' ? 'Zum Studio' : 'Zum Drehort'}</p>
      {d.size_m2 && <Row icon={Ruler} label="Fläche">{d.size_m2} m²{d.ceiling_height_m ? ` · Decke ${d.ceiling_height_m} m` : ''}</Row>}
      {d.max_people && <Row icon={Users} label="Max. Personen">{d.max_people}</Row>}
      {d.setting && listingType !== 'studio' && <Row icon={Sun} label="Lage">{d.setting}</Row>}
      {d.power && <Row icon={Zap} label="Strom">{d.power}</Row>}
      {d.noise && <Row icon={Volume2} label="Umgebungslärm">{d.noise}</Row>}
      {d.permit && <Row icon={FileCheck} label="Drehgenehmigung">{d.permit}</Row>}
      {d.permit_rules && <Row icon={FileCheck} label="Ohne Genehmigung erlaubt"><span className="whitespace-pre-line">{d.permit_rules}</span></Row>}
      {(d.parking_spots || d.parking_spots === 0) && <Row icon={Car} label="Parkplätze">{d.parking_spots}</Row>}
      {d.opening_hours && <Row icon={Clock} label="Nutzungszeiten">{d.opening_hours}</Row>}
      {d.crew_pricing && <Row icon={Users} label="Preise">{d.crew_pricing}</Row>}
      {d.cyclorama && <Row icon={Moon} label="Hohlkehle">{d.cyclorama}</Row>}
      {d.lighting_included && <Row icon={Lightbulb} label="Licht vor Ort">{d.lighting_included}</Row>}
      {flags.length > 0 && <Row icon={Accessibility} label="Ausstattung">{flags.join(' · ')}</Row>}
      {d.house_rules && <Row icon={Bath} label="Hausregeln"><span className="whitespace-pre-line">{d.house_rules}</span></Row>}
      {addressHidden && <Row icon={Lock} label="Adresse">Die genaue Adresse steht nach der Anfrage in der Ausleihe.</Row>}
      {d.sources && (
        <Row icon={Link2} label="Quellen">
          <span className="flex flex-col gap-0.5">
            {d.sources.split('\n').map(line => line.trim()).filter(Boolean).map(line => (
              /^https:\/\/\S+$/.test(line)
                ? <a key={line} href={line} target="_blank" rel="noopener noreferrer nofollow" className="text-fp-cyan hover:text-fp-amber break-all">{line.replace(/^https:\/\/(www\.)?/, '')}</a>
                : <span key={line}>{line}</span>
            ))}
          </span>
        </Row>
      )}
      {d.photo_credit && <Row icon={Camera} label="Foto">{d.photo_credit}</Row>}
    </div>
  )
}
