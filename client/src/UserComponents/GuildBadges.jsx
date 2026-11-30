import { useState } from 'react';
import { Award, HelpCircle } from 'lucide-react';
import GuildSeal from '../components/GuildSeal';

// Gilden-Abzeichen auf dem Profil (2026-10-05). Daten: "guild" aus GET /user/<id> bzw.
// /equipment_owner/<id> (server/core/badges.py, live berechnet). Eigenes Profil: alle
// Kategorien mit Fortschritt bis zum naechsten Rang; fremde Profile: nur Erreichtes.

function BadgeTile({ badge, isOwn }) {
  const [open, setOpen] = useState(false);
  const earned = badge.rank > 0;
  const progress = badge.next_threshold ? Math.min(100, Math.round((badge.value / badge.next_threshold) * 100)) : 100;
  const missing = badge.next_threshold ? badge.next_threshold - badge.value : 0;
  const tooltip = `${badge.name}${earned ? ` · ${badge.rank_name}` : ''} – ${badge.value} ${badge.unit}. ${badge.hint}`;

  return (
    <button type="button" onClick={() => setOpen(o => !o)} title={tooltip} aria-expanded={open}
      className="group flex w-full flex-col items-center rounded-xl border border-transparent p-1.5 text-center transition-colors hover:border-fp-cyan/20 hover:bg-fp-dark-100 focus:outline-none focus-visible:border-fp-cyan">
      <span className="block w-full transition-transform duration-200 group-hover:-rotate-6 group-hover:scale-105">
        <GuildSeal emoji={badge.emoji} rank={badge.rank} label={badge.rank_name || 'gesperrt'} title={tooltip} />
      </span>
      <span className={`mt-1 text-sm font-medium ${earned ? 'text-fp-silver' : 'text-fp-silver/60'}`}>{badge.name}</span>
      <span className="text-xs text-fp-silver/60">{badge.value} {badge.unit}</span>
      {isOwn && badge.next_threshold && (
        <span className="mt-1.5 w-full max-w-[7rem]">
          <span className="block h-1.5 overflow-hidden rounded-full bg-fp-dark">
            <span className="block h-full rounded-full bg-gradient-to-r from-fp-cyan to-fp-magenta" style={{ width: `${progress}%` }} />
          </span>
          <span className="mt-0.5 block text-[11px] text-fp-silver/55">noch {missing} bis {badge.next_rank_name}</span>
        </span>
      )}
      {isOwn && !badge.next_threshold && <span className="mt-1 text-[11px] text-fp-amber">Höchster Rang erreicht ✨</span>}
      {open && <span className="mt-2 text-xs text-fp-silver/70">{badge.hint}</span>}
    </button>
  );
}

export default function GuildBadges({ guild, isOwn = false, name }) {
  const [showHelp, setShowHelp] = useState(false);
  if (!guild) return null;
  const earned = guild.badges.filter(b => b.rank > 0).sort((a, b) => b.rank - a.rank);
  const shown = isOwn ? [...earned, ...guild.badges.filter(b => b.rank === 0)] : earned;
  const special = guild.special || [];
  const traveling = guild.traveling || [];

  return (
    <section className="rounded-xl border border-fp-cyan/10 bg-fp-dark p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-semibold text-fp-silver">
          <Award className="h-4 w-4 text-fp-amber" /> Abzeichen
          <span className="text-xs font-normal text-fp-silver/60">{earned.length} von {guild.badges.length} Gilden</span>
        </h2>
        <button type="button" onClick={() => setShowHelp(v => !v)} className="flex items-center gap-1 text-xs text-fp-silver/60 hover:text-fp-cyan">
          <HelpCircle className="h-3.5 w-3.5" /> Wie funktioniert das?
        </button>
      </div>

      {showHelp && (
        <div className="mb-4 rounded-lg border border-fp-cyan/10 bg-fp-dark-100 p-3 text-xs text-fp-silver/70">
          <p className="mb-2">
            Jede Gilde hat vier Ränge: <strong className="text-fp-silver">{guild.ranks.join(' → ')}</strong>. Die Abzeichen
            berechnen sich automatisch aus dem, was du auf CrewKit tust – du musst nichts beantragen.
          </p>
          <ul className="space-y-1">
            {guild.badges.map(b => (
              <li key={b.key}><span className="mr-1">{b.emoji}</span><strong className="text-fp-silver/90">{b.name}:</strong> {b.hint}{' '}
                <span className="text-fp-silver/55">({guild.ranks.map((r, i) => `${r} ab ${b.thresholds[i]}`).join(' · ')})</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Wanderpokale (2026-10-06): gehören immer der aktuell führenden Person */}
      {traveling.length > 0 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {traveling.map(t => (
            <span key={t.kind} title={t.hint} className="inline-flex items-center gap-1.5 rounded-full border border-fp-amber/50 bg-fp-amber/10 px-3 py-1 text-sm font-medium text-fp-amber">
              {t.emoji} {t.name} <span className="text-xs font-normal text-fp-amber/70">· Wanderpokal seit {new Date(t.since).toLocaleDateString('de-DE')}</span>
            </span>
          ))}
        </div>
      )}

      {shown.length === 0 && special.length === 0 ? (
        <p className="text-sm text-fp-silver/60">{name ? `${name} hat` : 'Hier gibt es'} noch keine Abzeichen – jede:r fängt als Novize an.</p>
      ) : (
        // Spalten nach verfuegbarer Breite: passt in die schmale Seitenleiste (Anbieter-Profil)
        // genauso wie in die breite Profilspalte
        <div className="grid grid-cols-[repeat(auto-fill,minmax(4.25rem,1fr))] gap-2">
          {special.map(s => (
            <div key={s.key} title={s.hint} className="flex w-full flex-col items-center p-2 text-center">
              <GuildSeal emoji={s.emoji} special label="Sonder" title={`${s.name} – ${s.hint}`} />
              <span className="mt-1 text-sm font-medium text-fp-silver">{s.name}</span>
              <span className="text-xs text-fp-silver/60">Sonderabzeichen</span>
            </div>
          ))}
          {shown.map(b => <BadgeTile key={b.key} badge={b} isOwn={isOwn} />)}
        </div>
      )}
      {isOwn && guild.community_score !== undefined && (
        <p className="mt-3 text-xs text-fp-silver/60">
          Community-Score: <strong className="text-fp-silver">{guild.community_score}</strong>
          {guild.community_trusted
            ? ' – du darfst Community-Drehorte direkt bearbeiten und Vorschläge prüfen.'
            : ' – ab 50 darfst du Community-Drehorte direkt bearbeiten und Vorschläge anderer prüfen (10 je geteiltem Drehort, 5 je angenommenem Vorschlag, 3 je Prüfung, 2 je Ortsbericht).'}
          {' '}Abzüge (schonend): ab dem 3. abgelehnten Vorschlag je −2, Drehort laut Ortsberichten weg oder verboten −3, bestätigte Meldung −10. Nie unter 0.
        </p>
      )}
      {isOwn && <p className="mt-3 text-xs text-fp-silver/55">Andere sehen nur deine erreichten Abzeichen, keine gesperrten.</p>}
    </section>
  );
}
