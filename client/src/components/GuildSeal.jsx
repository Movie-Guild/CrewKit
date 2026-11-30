import { useId } from 'react';
import { istPixel } from '../design/design';

// Gilden-Siegel als Sticker (2026-10-05, Abzeichen aus server/core/badges.py).
// Komplett als SVG gezeichnet -- keine Bilddateien, nichts von fremden Servern.
// Farbe steigt mit dem Rang: Bronze (Novize) -> Silber (Lehrling) -> Gold (Geselle) ->
// CrewKit-Neon (Meister). Sterne oben zeigen den Rang auf einen Blick.
const METALS = {
  0: ['#3a3f5c', '#6b7280'],          // noch nicht erreicht
  1: ['#8c5a2b', '#e0a96d'],          // Novize: Bronze
  2: ['#7d8896', '#eef2f6'],          // Lehrling: Silber
  3: ['#b8860b', '#ffe08a'],          // Geselle: Gold
  4: ['#00D9FF', '#FF006E'],          // Meister: Neon
  special: ['#7c3aed', '#00D9FF'],    // Sonderabzeichen
};
// Pixel-Design (28.11.2026): Meister und Sonderabzeichen in den Pixel-Farben, "noch nicht" in den Pixel-Grautoenen
const METALS_PIXEL = { ...METALS, 0: ['#3B3556', '#6E668C'], 4: ['#7CC4FF', '#FF8A80'], special: ['#B68CFF', '#7CC4FF'] };

// Gezackter Siegelrand: abwechselnd aeusserer und innerer Radius
const SEAL_POINTS = Array.from({ length: 48 }, (_, i) => {
  const r = i % 2 === 0 ? 48 : 44.5;
  const a = (Math.PI * 2 * i) / 48 - Math.PI / 2;
  return `${(50 + r * Math.cos(a)).toFixed(2)},${(50 + r * Math.sin(a)).toFixed(2)}`;
}).join(' ');

export default function GuildSeal({ emoji, rank = 0, label, special = false, size = 92, title }) {
  const uid = useId().replace(/:/g, '');
  const metalle = istPixel() ? METALS_PIXEL : METALS;
  const [dark, light] = special ? metalle.special : metalle[rank] || metalle[0];
  const locked = !special && rank === 0;
  const stars = special ? 0 : rank;

  return (
    // Waechst mit dem Platz mit (hoechstens `size` Pixel), damit es auch in schmale Spalten passt
    <svg viewBox="0 0 100 100" width="100%" style={{ maxWidth: size }} role="img" aria-label={title || label}
      className={`mx-auto block ${locked ? 'opacity-40' : 'drop-shadow-[0_0_6px_rgba(0,217,255,0.15)]'}`}>
      {title && <title>{title}</title>}
      <defs>
        <linearGradient id={`${uid}-metal`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor={light} />
          <stop offset="55%" stopColor={dark} />
          <stop offset="100%" stopColor={light} />
        </linearGradient>
        <radialGradient id={`${uid}-shine`} cx="35%" cy="30%" r="70%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.18" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
      </defs>

      <polygon points={SEAL_POINTS} fill={`url(#${uid}-metal)`} />
      <circle cx="50" cy="50" r="38" style={{ fill: 'rgb(var(--fp-dark))' }} stroke={`url(#${uid}-metal)`} strokeWidth="2.5" />
      <circle cx="50" cy="50" r="33.5" fill="none" stroke={light} strokeOpacity="0.35" strokeWidth="1" strokeDasharray="2 2.5" />
      <circle cx="50" cy="50" r="38" fill={`url(#${uid}-shine)`} />

      {/* Sterne = Rang */}
      {stars > 0 && Array.from({ length: stars }, (_, i) => (
        <text key={i} x={50 + (i - (stars - 1) / 2) * 8} y="25" textAnchor="middle" fontSize="8" fill={light}>★</text>
      ))}

      <text x="50" y="53" textAnchor="middle" dominantBaseline="middle" fontSize="25"
        style={locked ? { filter: 'grayscale(1)' } : undefined}>{locked ? '🔒' : emoji}</text>

      {/* Band mit Rangname */}
      {label && (
        <g>
          <path d="M10 70 L18 66 L82 66 L90 70 L84 77 L90 84 L18 84 L10 84 L16 77 Z" fill={`url(#${uid}-metal)`} />
          <path d="M18 66 L82 66 L82 84 L18 84 Z" fill={`url(#${uid}-metal)`} style={{ stroke: 'rgb(var(--fp-dark))' }} strokeOpacity="0.25" strokeWidth="0.6" />
          <text x="50" y="76.5" textAnchor="middle" dominantBaseline="middle" fontSize="8.5" fontWeight="700"
            style={{ fill: 'rgb(var(--fp-dark))' }} letterSpacing="0.6">{label.toUpperCase()}</text>
        </g>
      )}
    </svg>
  );
}
