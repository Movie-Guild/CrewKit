import React, { useState, useEffect, useContext } from 'react';
import { Sparkles, Clock } from 'lucide-react';
import ApiUrlContext from "../Api";

const SATISFACTION_TONE = {
  top: 'border-green-500/50 bg-green-500/15 text-green-300',
  gut: 'border-green-500/30 bg-green-500/10 text-green-400',
  ok: 'border-fp-amber/40 bg-fp-amber/10 text-fp-amber',
  naja: 'border-fp-magenta/40 bg-fp-magenta/10 text-fp-magenta-50',
};

// Neutrale Nennung (kommt in Bewertungen vor)
const ATTRIBUTE_LABELS = {
  zuverlaessig: 'Zuverlässig',
  freundlich: 'Freundlich',
  puenktlich: 'Pünktlich',
  professionell: 'Professionell',
  gute_kommunikation: 'Gute Kommunikation',
  unzuverlaessig: 'Unzuverlässig',
  unfreundlich: 'Unfreundlich',
  unpuenktlich: 'Unpünktlich',
  unprofessionell: 'Unprofessionell',
  schlechte_kommunikation: 'Schlechte Kommunikation',
};

// VERDIENTES Abzeichen: erst wenn die Eigenschaft oft UND anteilig deutlich
// genannt wurde (Schwellen liegen im Backend). Bewusst die eBay-Formulierung --
// "Besonders X" liest sich als Auszeichnung, nicht als bloße Zählung.
const BADGE_LABELS = {
  zuverlaessig: 'Besonders zuverlässig',
  freundlich: 'Besonders freundlich',
  puenktlich: 'Besonders pünktlich',
  professionell: 'Besonders professionell',
  gute_kommunikation: 'Besonders gute Kommunikation',
};

function RatingBadge({ targetId, targetRole }) {
  const [rating, setRating] = useState(null);
  const apiUrl = useContext(ApiUrlContext);

  useEffect(() => {
    if (!targetId || !targetRole) return;
    const endpoint = targetRole === 'user'
      ? `${apiUrl}user/${targetId}/rating`
      : `${apiUrl}owner/${targetId}/rating`;

    fetch(endpoint)
      .then(res => res.json())
      .then(data => setRating(data))
      .catch(() => {});
  }, [targetId, targetRole, apiUrl]);

  if (!rating) return null;

  // Bewertungen, die noch auf die Gegenseite warten (Doppelblind-Schutz gegen
  // Rache-Bewertungen). Transparent anzeigen, damit niemand denkt, seine
  // Bewertung sei verschwunden.
  const pendingNote = rating.pending_reviews > 0 && (
    <div className="flex items-center gap-1.5 text-xs text-fp-silver/55">
      <Clock className="w-3 h-3" />
      {rating.pending_reviews === 1
        ? '1 Bewertung wird sichtbar, sobald beide Seiten bewertet haben'
        : `${rating.pending_reviews} Bewertungen werden sichtbar, sobald beide Seiten bewertet haben`}
    </div>
  );

  // Noch keine sichtbaren Bewertungen: bewusst NICHT als Makel darstellen.
  // "Neu hier" ist ehrlich und schreckt nicht ab -- eine 0-Bewertung würde
  // Neulinge unfair aussehen lassen (Kaltstart-Problem).
  if (rating.total_reviews === 0) {
    return (
      <div className="space-y-1">
        <span className="inline-flex items-center gap-1.5 px-2 py-0.5 bg-fp-cyan/10 border border-fp-cyan/30 text-fp-cyan/80 rounded-full text-xs">
          <Sparkles className="w-3 h-3" /> Neu dabei
        </span>
        {pendingNote}
      </div>
    );
  }

  // Zu wenige UNTERSCHIEDLICHE Bewertende -> Zahl wäre nicht aussagekräftig.
  if (!rating.sufficient) {
    const from = rating.distinct_reviewers ?? rating.total_reviews;
    return (
      <div className="space-y-1">
        <div className="text-fp-silver/60 text-sm italic">
          Noch nicht genug Bewertungen ({from} von 3 Personen)
        </div>
        {pendingNote}
      </div>
    );
  }

  const badges = rating.badges || [];
  const badgedKeys = new Set(badges.map(b => b.attribute));

  // Genannt, aber (noch) nicht als Abzeichen verdient -- dezenter dargestellt,
  // damit der Unterschied zwischen "einmal gelobt" und "durchgehend gelobt" sichtbar bleibt.
  const otherPositives = Object.entries(rating.attributes || {})
    .filter(([key]) => BADGE_LABELS[key] && !badgedKeys.has(key))
    .sort((a, b) => b[1] - a[1])
    .slice(0, 2);

  return (
    <div className="space-y-2">
      {/* Gesamt-Zufriedenheit wie bei Kleinanzeigen (2026-10-06): nur die Stufe ist öffentlich,
          Kritik-Texte bleiben privat (server/core/ratings.py) */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm font-semibold ${SATISFACTION_TONE[rating.satisfaction?.level] || SATISFACTION_TONE.ok}`}>
          <span className="text-lg leading-none">{rating.satisfaction?.emoji}</span> {rating.satisfaction?.label}
        </span>
        <span className="text-fp-silver/60 text-sm">
          ({rating.total_reviews} {rating.total_reviews === 1 ? 'Bewertung' : 'Bewertungen'}
          {rating.distinct_reviewers ? ` von ${rating.distinct_reviewers} Personen` : ''})
        </span>
      </div>

      {/* Verdiente Abzeichen -- die eigentliche Aussage für Fremde */}
      {badges.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {badges.map(b => (
            <span
              key={b.attribute}
              title={`${b.count}× genannt (${Math.round(b.share * 100)} % der Bewertungen)`}
              className="inline-flex items-center gap-1 px-2.5 py-1 bg-green-500/15 border border-green-500/40 text-green-300 rounded-full text-xs font-medium"
            >
              <Sparkles className="w-3 h-3" />
              {BADGE_LABELS[b.attribute] || ATTRIBUTE_LABELS[b.attribute] || b.attribute}
            </span>
          ))}
        </div>
      )}

      {/* Weitere Nennungen, dezent */}
      {otherPositives.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {otherPositives.map(([key, count]) => (
            <span
              key={key}
              className="px-2 py-0.5 bg-fp-dark-100 border border-fp-silver/15 text-fp-silver/60 rounded-full text-xs"
            >
              {ATTRIBUTE_LABELS[key] || key} ({count}×)
            </span>
          ))}
        </div>
      )}

      {pendingNote}
    </div>
  );
}

export default RatingBadge;
