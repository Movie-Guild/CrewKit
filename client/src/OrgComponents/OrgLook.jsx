import React, { useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Building2, Clock, ExternalLink, Globe, ImagePlus, Loader2, Lock, Plus, Trash2, UserCheck } from 'lucide-react'
import ApiUrlContext from '../Api'
import { uploadImage } from '../CloudComponents/uploadImage'
import { ACCENTS } from '../ProjectComponents/ProjectCard'
import AccentPicker from '../ProjectComponents/edit/AccentPicker'
import CoverImageField from '../ProjectComponents/edit/CoverImageField'
import { imgProps, SIZES } from '../utils/images'
import { firstChar, firstChars } from '../utils/names'

// Erscheinungsbild + Sichtbarkeit einer Institution (2026-10-29, Gründer: „einstellen können, ob man sie von
// außen finden soll“ und „mehr Gestaltung wie bei Projekten“). Server: routes/orgs.py PATCH, core/orgs.py.
const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan'
const card = 'rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-5'

export const KIND_OPTIONS = [['hochschule', 'Hochschule'], ['schule', 'Schule'], ['verein', 'Verein'], ['kollektiv', 'Kollektiv'], ['firma', 'Firma']]
const LINK_TYPES = [['instagram', 'Instagram'], ['youtube', 'YouTube'], ['vimeo', 'Vimeo'], ['tiktok', 'TikTok'], ['other', 'Link']]
const LINK_LABEL = Object.fromEntries(LINK_TYPES)
const MAX_LINKS = 4

export const VISIBILITY_OPTIONS = [
  { value: 'public', label: 'Öffentlich', icon: Globe, badge: null,
    hint: 'Alle finden euch, auch ohne Konto. Eure Seite ist für alle offen.' },
  { value: 'members', label: 'Nur angemeldete', icon: UserCheck, badge: 'Nur für Angemeldete sichtbar',
    hint: 'Nur wer bei CrewKit angemeldet ist, sieht eure Seite. Gäste und Suchmaschinen nicht.' },
  { value: 'hidden', label: 'Versteckt', icon: Lock, badge: 'Versteckt – nur Mitglieder und Einladungs-Link',
    hint: 'Nur Mitglieder sehen eure Seite. Neue kommen über den Einladungs-Link oder ihre E-Mail-Adresse bei euch.' },
]

export const accentOf = (org) => ACCENTS[org?.accent_color] || ACCENTS.cyan

function initials(name) {
  const words = String(name || '').split(/\s+/).filter(w => /[A-Za-zÄÖÜäöü0-9]/.test(w))
  return (words.length > 1 ? firstChar(words[0]) + firstChar(words[1]) : firstChars(words[0] || '?', 2)).toUpperCase()
}

// Logo oder Initialen in der Akzentfarbe
export function OrgLogo({ org, className = 'h-12 w-12 text-base' }) {
  const [broken, setBroken] = useState(false)
  useEffect(() => { setBroken(false) }, [org?.logo_url])
  const accent = accentOf(org)
  if (org?.logo_url && !broken) {
    return <img {...imgProps(org.logo_url, SIZES.avatar, { onError: () => setBroken(true) })} alt="" className={`${className} shrink-0 rounded-xl border ${accent.border} bg-fp-dark-100 object-cover`} />
  }
  return (
    <span aria-hidden="true" className={`${className} flex shrink-0 items-center justify-center rounded-xl border ${accent.border} bg-gradient-to-br ${accent.from} to-fp-dark-100 font-semibold ${accent.text}`}>
      {initials(org?.name)}
    </span>
  )
}

// Karte für „Alle Institutionen“ / „Meine Institutionen“
export function OrgListCard({ org, sub }) {
  const accent = accentOf(org)
  return (
    <Link to={`/org/${org.slug}`} className={`${card} flex h-full items-center gap-3 p-4 transition-colors ${accent.ring}`}>
      <OrgLogo org={org} />
      <span className="min-w-0">
        <span className="block truncate font-medium">{org.name}</span>
        {org.tagline && <span className="block truncate text-sm text-fp-silver/70">{org.tagline}</span>}
        <span className="block text-xs text-fp-silver/60">{sub}</span>
      </span>
    </Link>
  )
}

// Kopfbereich der Institutions-Seite: Titelbild (oder Verlauf), Logo, Name, Kurzzeile -- wie bei Projekten
export function OrgHero({ org, role }) {
  const [coverFailed, setCoverFailed] = useState(false)
  useEffect(() => { setCoverFailed(false) }, [org.cover_image])
  const accent = accentOf(org)
  const badge = VISIBILITY_OPTIONS.find(o => o.value === org.visibility)?.badge
  return (
    <div className={`relative overflow-hidden rounded-xl border ${accent.border} bg-fp-dark-100`}>
      <div className="absolute inset-0">
        {org.cover_image && !coverFailed
          ? <img {...imgProps(org.cover_image, SIZES.detail, { lazy: false, onError: () => setCoverFailed(true) })} alt="" className="h-full w-full object-cover" />
          : <div className={`flex h-full w-full items-center justify-center bg-gradient-to-br ${accent.from} via-fp-dark-100 to-fp-dark`}>
              <Building2 className={`h-16 w-16 ${accent.text} opacity-20`} />
            </div>}
      </div>
      <div className="absolute inset-0 bg-gradient-to-t from-fp-dark via-fp-dark/60 to-transparent" />
      {/* wächst mit dem Text (lange Namen + Kurzzeile auf dem Handy) */}
      <div className="relative flex min-h-[11rem] items-end gap-3 p-4 pt-16 md:min-h-[14rem] md:p-5">
        <OrgLogo org={org} className="h-14 w-14 text-lg md:h-20 md:w-20 md:text-2xl" />
        <div className="min-w-0">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
            <span className={`rounded-full border ${accent.border} bg-fp-dark/60 px-2 py-0.5 font-medium ${accent.text}`}>{org.kind_text}{org.city ? ` · ${org.city}` : ''}</span>
            {org.plan === 'pro' && <span className="rounded-full bg-fp-dark/60 px-2 py-0.5 text-fp-silver/80">Lizenz</span>}
            {role && badge && <span className="rounded-full bg-fp-dark/60 px-2 py-0.5 text-fp-silver/80">{badge}</span>}
          </p>
          <h1 className="mt-1 text-xl font-bold text-white drop-shadow-lg sm:text-2xl md:text-3xl">{org.name}</h1>
          {org.tagline && <p className="mt-0.5 text-sm text-white/80 drop-shadow md:text-base">{org.tagline}</p>}
        </div>
      </div>
    </div>
  )
}

// Webseite, Links und Ausgabe-Zeiten unter dem Kopfbereich
export function OrgFacts({ org }) {
  const links = [...(org.website ? [{ type: 'website', url: org.website }] : []), ...(org.links || [])]
  if (!links.length && !org.pickup_info) return null
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
      {org.pickup_info && (
        <span className="inline-flex items-center gap-1.5 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 px-3 py-1.5 text-fp-silver/80">
          <Clock className="h-4 w-4 shrink-0 text-fp-amber" /> {org.pickup_info}
        </span>
      )}
      {links.map(l => (
        <a key={l.url} href={l.url} target="_blank" rel="noopener noreferrer nofollow"
          className="inline-flex items-center gap-1 rounded-lg border border-fp-cyan/20 px-3 py-1.5 text-fp-silver/80 hover:border-fp-cyan hover:text-fp-cyan">
          {l.type === 'website' ? 'Webseite' : LINK_LABEL[l.type] || 'Link'} <ExternalLink className="h-3.5 w-3.5" />
        </a>
      ))}
    </div>
  )
}

function LogoField({ value, onChange, org }) {
  const apiUrl = useContext(ApiUrlContext)
  const inputRef = useRef(null)
  const [uploading, setUploading] = useState(false)
  const handleFile = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setUploading(true)
    try { onChange(await uploadImage(apiUrl, file, 'org')) } catch (err) { toast.error(err.message || 'Upload fehlgeschlagen') } finally { setUploading(false) }
  }
  return (
    <div>
      <div className="flex items-center gap-3">
        <span className="relative">
          <OrgLogo org={{ ...org, logo_url: value }} className="h-20 w-20 text-2xl" />
          {uploading && <span className="absolute inset-0 flex items-center justify-center rounded-xl bg-fp-dark/70"><Loader2 className="h-5 w-5 animate-spin text-fp-cyan" /></span>}
        </span>
        <span className="flex flex-col items-start gap-2">
          <button type="button" onClick={() => inputRef.current?.click()} disabled={uploading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-sm text-fp-silver hover:border-fp-cyan disabled:opacity-50">
            <ImagePlus className="h-4 w-4" /> {value ? 'Logo ändern' : 'Logo hochladen'}
          </button>
          {value && <button type="button" onClick={() => onChange(null)} className="inline-flex items-center gap-1.5 text-sm text-fp-silver/60 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /> Entfernen</button>}
          <input ref={inputRef} type="file" accept="image/png,image/jpeg,image/gif,image/webp,image/heic,.heic" className="hidden" onChange={handleFile} />
        </span>
      </div>
      <p className="mt-1 text-xs text-fp-silver/60">Quadratisch wirkt am besten. Ohne Logo zeigen wir eure Anfangsbuchstaben.</p>
    </div>
  )
}

const FIELDS = ['name', 'kind', 'city', 'tagline', 'description', 'website', 'pickup_info', 'logo_url', 'cover_image', 'accent_color', 'links']
const pick = (org) => ({ ...Object.fromEntries(FIELDS.map(k => [k, org[k] ?? ''])), accent_color: org.accent_color || 'cyan', links: org.links || [] })

// Einstellungen → Erscheinungsbild: alles, was andere von euch sehen
export function OrgAppearanceCard({ org, save }) {
  const [form, setForm] = useState(() => pick(org))
  const [busy, setBusy] = useState(false)
  useEffect(() => { setForm(pick(org)) }, [org])
  const set = (key) => (e) => setForm(f => ({ ...f, [key]: e.target.value }))
  const setLink = (i, key, value) => setForm(f => ({ ...f, links: f.links.map((l, j) => j === i ? { ...l, [key]: value } : l) }))
  const changed = JSON.stringify(form) !== JSON.stringify(pick(org))
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    await save({ ...form, links: form.links.filter(l => l.url.trim()) })
    setBusy(false)
  }
  const preview = { ...org, ...form }
  return (
    <form onSubmit={submit} className={`${card} md:col-span-2`}>
      <h2 className="ck-pixelschrift font-semibold">Erscheinungsbild</h2>
      <p className="mt-1 text-xs text-fp-silver/60">So sehen andere eure Seite und eure Karte in der Liste. Bitte keine Namen von Personen in Texte schreiben.</p>
      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="space-y-3">
          <label className="block text-sm">Name
            <input value={form.name} onChange={set('name')} required minLength={3} maxLength={80} className={`mt-1 block w-full ${field}`} />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="block text-sm">Art
              <select value={form.kind} onChange={set('kind')} className={`mt-1 block w-full ${field}`}>
                {KIND_OPTIONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </label>
            <label className="block text-sm">Stadt
              <input value={form.city} onChange={set('city')} maxLength={80} className={`mt-1 block w-full ${field}`} />
            </label>
          </div>
          <label className="block text-sm">Kurzzeile <span className="text-xs text-fp-silver/60">({form.tagline.length}/120)</span>
            <input value={form.tagline} onChange={set('tagline')} maxLength={120} placeholder="z. B. Der Technik-Verleih der Medienfakultät" className={`mt-1 block w-full ${field}`} />
          </label>
          <label className="block text-sm">Beschreibung
            <textarea value={form.description} onChange={set('description')} maxLength={2000} rows={5} className={`mt-1 block w-full ${field}`} />
          </label>
          <label className="block text-sm">Ausgabe und Erreichbarkeit
            <input value={form.pickup_info} onChange={set('pickup_info')} maxLength={300} placeholder="z. B. Ausgabe Di + Do 14–16 Uhr, Raum B 0.12" className={`mt-1 block w-full ${field}`} />
          </label>
        </div>
        <div className="space-y-4">
          <div>
            <p className="text-sm">Logo</p>
            <div className="mt-1"><LogoField value={form.logo_url} org={preview} onChange={(url) => setForm(f => ({ ...f, logo_url: url || '' }))} /></div>
          </div>
          <div>
            <p className="text-sm">Titelbild</p>
            <div className="mt-1"><CoverImageField value={form.cover_image || null} category="org" onChange={(url) => setForm(f => ({ ...f, cover_image: url || '' }))} /></div>
          </div>
          <div>
            <p className="text-sm">Akzentfarbe</p>
            <div className="mt-1"><AccentPicker value={form.accent_color} onChange={(v) => setForm(f => ({ ...f, accent_color: v }))} /></div>
          </div>
        </div>
      </div>
      {/* min-w-0: fieldset ist sonst mindestens so breit wie sein Inhalt (Handy lief über) */}
      <fieldset className="mt-4 min-w-0">
        <legend className="text-sm">Webseite und Links</legend>
        <input value={form.website} onChange={set('website')} maxLength={200} placeholder="https://eure-webseite.de" aria-label="Webseite" className={`mt-1 block w-full ${field}`} />
        {form.links.map((l, i) => (
          <div key={i} className="mt-2 flex gap-2">
            <select value={l.type} onChange={(e) => setLink(i, 'type', e.target.value)} aria-label={`Art von Link ${i + 1}`} className={`${field} w-28 shrink-0 sm:w-32`}>
              {LINK_TYPES.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>
            <input value={l.url} onChange={(e) => setLink(i, 'url', e.target.value)} maxLength={300} placeholder="https://…" aria-label={`Adresse von Link ${i + 1}`} className={`${field} w-full min-w-0 flex-1`} />
            <button type="button" onClick={() => setForm(f => ({ ...f, links: f.links.filter((_, j) => j !== i) }))} aria-label={`Link ${i + 1} entfernen`}
              className="shrink-0 rounded-lg border border-fp-silver/20 p-2 text-fp-silver/60 hover:text-fp-magenta-50"><Trash2 className="h-4 w-4" /></button>
          </div>
        ))}
        {form.links.length < MAX_LINKS && (
          <button type="button" onClick={() => setForm(f => ({ ...f, links: [...f.links, { type: 'instagram', url: '' }] }))}
            className="mt-2 inline-flex items-center gap-1 text-sm text-fp-cyan"><Plus className="h-4 w-4" /> Link hinzufügen</button>
        )}
      </fieldset>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button type="submit" disabled={!changed || busy} className="rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark disabled:opacity-50">
          {busy ? 'Speichert …' : 'Speichern'}
        </button>
        {changed && <button type="button" onClick={() => setForm(pick(org))} className="text-sm text-fp-silver/60 underline">Verwerfen</button>}
      </div>
    </form>
  )
}

// Einstellungen → Sichtbarkeit: wer euch findet (Liste, Seite, Suchmaschinen)
export function OrgVisibilityCard({ org, save }) {
  const p = org.privacy || {}
  const mode = p.visibility || 'public'
  return (
    <div className={`${card} md:col-span-2`}>
      <h2 className="ck-pixelschrift font-semibold">Sichtbarkeit</h2>
      <fieldset className="mt-3 min-w-0">
        <legend className="text-sm text-fp-silver/80">Wer sieht eure Seite?</legend>
        <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3">
          {VISIBILITY_OPTIONS.map(({ value, label, hint, icon: Icon }) => (
            <label key={value} className={`flex cursor-pointer items-start gap-2 rounded-lg border p-3 text-sm ${mode === value ? 'border-fp-cyan bg-fp-cyan/5' : 'border-fp-cyan/20'}`}>
              <input type="radio" name="org-visibility" checked={mode === value} onChange={() => save({ visibility: value })} className="mt-1 shrink-0" />
              <span><span className="flex items-center gap-1.5"><Icon className="h-4 w-4 text-fp-cyan" /> {label}</span>
                <span className="block text-xs text-fp-silver/60">{hint}</span></span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
        {mode !== 'hidden' && (
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={p.listed !== false} onChange={(e) => save({ listed: e.target.checked })} className="mt-1 shrink-0" />
            <span>In der Liste „Alle Institutionen“ zeigen
              <span className="block text-xs text-fp-silver/60">Aus: Eure Seite ist nur über den direkten Link erreichbar.</span></span>
          </label>
        )}
        {/* Freiwillig in Suchmaschinen (2026-10-28, server core/seo_public.py): Standard aus, nur bei „Öffentlich“ */}
        <label className={`flex items-start gap-2 text-sm ${mode === 'public' ? '' : 'opacity-60'}`}>
          <input type="checkbox" disabled={mode !== 'public'} checked={mode === 'public' && !!p.search_visible} onChange={(e) => save({ search_visible: e.target.checked })} className="mt-1 shrink-0" />
          <span>In Google und anderen Suchmaschinen zeigen
            <span className="block text-xs text-fp-silver/60">
              {mode === 'public'
                ? 'Eine öffentliche Seite mit Name, Logo, Beschreibung, Links und grober Anzahl eurer Technik je Kategorie. Nie: Mitglieder, Namen von Personen, einzelne Anzeigen. Ausschalten geht jederzeit – Suchmaschinen entfernen die Seite dann nach einigen Tagen.'
                : 'Nur bei „Öffentlich“ möglich.'}
            </span>
            {mode === 'public' && p.search_visible && (
              <a href={`/institution/${org.slug}`} target="_blank" rel="noopener noreferrer" className="mt-1 inline-block text-xs text-fp-cyan underline underline-offset-2">
                Öffentliche Seite ansehen
              </a>
            )}
          </span>
        </label>
      </div>
      {mode !== 'public' && <p className="mt-3 text-xs text-fp-amber">Anzeigen, die ihr auf „öffentlich“ stellt, sehen trotzdem alle – mit eurem Namen. Stellt sie auf „nur Mitglieder“, wenn das nicht passen soll.</p>}
    </div>
  )
}
