import React from 'react'
import { Link } from 'react-router'
import { profilePath } from '../utils/links'
import { imgProps, SIZES } from '../utils/images'

// Snapshot einer Meldung = Stand zum Meldezeitpunkt (server core/report_snapshot.py, 2026-10-20). Liest das neue Format
// ({person|equipment|rental: {...}}) und das alte flache Format (vor dem 20.10. -- wurde bis dahin nie angezeigt).

const Row = ({ label, children }) => (children || children === 0 ? (
  <p className="text-sm text-fp-silver"><span className="text-fp-silver/60">{label}:</span> {children}</p>
) : null)

const personLink = (p) => {
  if (!p) return null
  const name = `${p.firstName || ''} ${p.lastName || ''}`.trim() || 'Unbekannt'
  const to = p.id ? profilePath(p.type === 'owner' ? 'owner' : 'user', p.id) : null
  return to ? <Link to={to} className="text-fp-cyan underline">{name}</Link> : name
}

function normalize(raw, report) {
  if (!raw) return {}
  if (raw.person || raw.equipment || raw.rental || raw.content || raw.project || raw.review || raw.place_review) return raw
  // Altes flaches Format
  if (report.report_type === 'person') return { person: { ...raw, id: report.reported_owner_id || report.reported_user_id } }
  if (report.report_type === 'equipment') return { equipment: { ...raw, id: report.reported_equipment_id, daily_rate: raw.equipment_price } }
  if (report.report_type === 'rental') return { rental: { status: raw.agreement_status, start: raw.rental_start_date, end: raw.rental_end_date, equipment: raw.equipment_name ? { name: raw.equipment_name } : null } }
  return {}
}

export default function ReportSnapshot({ report }) {
  let raw = null
  try { raw = report.snapshot ? JSON.parse(report.snapshot) : null } catch { raw = null }
  const s = normalize(raw, report)
  if (!s.person && !s.equipment && !s.rental && !s.project && !s.review && !s.place_review) {
    // Datenschutz-Frist: 90 Tage nach Abschluss geloescht (server core/moderation.purge_expired_evidence)
    return report.evidence_deleted_at
      ? <p className="text-xs text-fp-silver/60">Snapshot am {new Date(report.evidence_deleted_at).toLocaleDateString('de-DE')} gelöscht (90 Tage nach Abschluss, Datenschutz).</p>
      : null
  }
  return (
    <div>
      <h4 className="mb-2 text-xs font-semibold text-fp-silver/70">Snapshot (so sah es beim Melden aus)</h4>
      <div className="space-y-2 rounded-lg border border-fp-cyan/10 bg-fp-dark p-3">
        {s.person && (
          <div className="flex gap-3">
            {s.person.profileImage && <img alt="Profilbild zum Meldezeitpunkt" className="h-16 w-16 shrink-0 rounded-full object-cover" {...imgProps(s.person.profileImage, SIZES.thumb)} />}
            <div className="min-w-0 space-y-1">
              <Row label="Name">{personLink(s.person)}</Row>
              <Row label="Beruf">{s.person.profession}</Row>
              <Row label="Ort">{s.person.city}</Row>
              {s.person.bio && <p className="whitespace-pre-line rounded bg-fp-dark-100 p-2 text-sm text-fp-silver/90">{s.person.bio}</p>}
            </div>
          </div>
        )}
        {s.equipment && (
          <div className="space-y-1">
            <Row label="Anzeige">{s.equipment.id ? <Link to={`/equipment/${s.equipment.id}`} className="text-fp-cyan underline">{s.equipment.name}</Link> : s.equipment.name}</Row>
            <Row label="Marke/Modell">{[s.equipment.make, s.equipment.model].filter(Boolean).join(' ')}</Row>
            <Row label="Anbieter:in">{personLink(s.equipment.owner)}</Row>
            <Row label="Preis/Tag">{s.equipment.daily_rate != null ? `${s.equipment.daily_rate} €` : null}</Row>
            {(s.equipment.equipment_image || (s.equipment.images || []).length > 0) && (
              <div className="flex flex-wrap gap-2">
                {[s.equipment.equipment_image, ...(s.equipment.images || [])].filter(Boolean).map(u => (
                  <a key={u} href={u} target="_blank" rel="noreferrer"><img alt="Bild zum Meldezeitpunkt" className="h-20 w-20 rounded object-cover" {...imgProps(u, SIZES.thumb)} /></a>
                ))}
              </div>
            )}
            {s.equipment.description && <p className="whitespace-pre-line rounded bg-fp-dark-100 p-2 text-sm text-fp-silver/90">{s.equipment.description}</p>}
          </div>
        )}
        {s.project && (
          <div className="space-y-1">
            <Row label="Projekt">{s.project.id ? <Link to={`/project/${s.project.id}`} className="text-fp-cyan underline">{s.project.title}</Link> : s.project.title}</Row>
            <Row label="Untertitel">{s.project.tagline}</Row>
            <Row label="Erstellt von">{personLink(s.project.creator)}</Row>
            <Row label="Film-Link">{s.project.result_video_url}</Row>
            {s.project.cover_image && <img alt="Titelbild zum Meldezeitpunkt" className="h-24 rounded object-cover" {...imgProps(s.project.cover_image, SIZES.thumb)} />}
            {s.project.description && <p className="whitespace-pre-line rounded bg-fp-dark-100 p-2 text-sm text-fp-silver/90">{s.project.description}</p>}
          </div>
        )}
        {s.review && (
          <div className="space-y-1">
            <Row label="Bewertung von">{personLink(s.review.author)}</Row>
            <Row label="über">{personLink(s.review.about)}</Row>
            <Row label="Ausleihe">{s.review.rental}</Row>
            <Row label="Wertung">{s.review.stars != null ? `${s.review.stars}/5` : null}</Row>
            {s.review.comment && <p className="whitespace-pre-line rounded bg-fp-dark-100 p-2 text-sm text-fp-silver/90">{s.review.comment}</p>}
          </div>
        )}
        {s.place_review && (
          <div className="space-y-1">
            <Row label="Ortsbericht von">{personLink(s.place_review.author)}</Row>
            <Row label="Ort">{s.place_review.place ? <Link to={`/equipment/${s.place_review.place.id}`} className="text-fp-cyan underline">{s.place_review.place.name}</Link> : null}</Row>
            {s.place_review.notes && <p className="whitespace-pre-line rounded bg-fp-dark-100 p-2 text-sm text-fp-silver/90">{s.place_review.notes}</p>}
          </div>
        )}
        {s.rental && (
          <div className="space-y-1">
            <Row label="Ausleihe">{s.rental.label || s.rental.equipment?.name}</Row>
            <Row label="Status">{s.rental.status}</Row>
            <Row label="Zeitraum">{[s.rental.start, s.rental.end].filter(Boolean).join(' – ')}</Row>
            <Row label="Mieter:in">{personLink(s.rental.renter)}</Row>
            <Row label="Anbieter:in">{personLink(s.rental.owner)}</Row>
            <Row label="Übergabe">{s.rental.handed_over_at ? new Date(s.rental.handed_over_at).toLocaleString('de-DE') : null}</Row>
            {s.rental.id && <Link to={`/admin/agreements/${s.rental.id}`} className="text-sm text-fp-cyan underline">Ausleihe ansehen</Link>}
          </div>
        )}
      </div>
    </div>
  )
}
