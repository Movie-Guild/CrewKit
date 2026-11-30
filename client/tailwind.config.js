/** @type {import('tailwindcss').Config} */
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`

module.exports = {
  content: [
    "./src/**/*.{js,jsx,ts,tsx}",
  ],
  theme: {
    extend: {
      // Tailwind 3.3 kennt nur 0/5/10/20/25/30/40/50/60/70/75/80/90/95/100: Klassen wie bg-fp-cyan/15 (Sprechblasen,
      // Status-Abzeichen) blieben durchsichtig (gefunden 2026-10-05), text-fp-silver/45 und /85 wirkungslos (B15, 2026-10-28).
      // 55 = Standard fuer Nebentext seit B15 (Kontrast >= 5:1 auf Karten, vorher /40 = 3,3:1 und /50 = 4,4:1).
      // Seit Tailwind 3.4 (npm update 28.11.2026) sind alle 5er-Stufen eingebaut; die Liste bleibt als Absicherung, gleiche Werte.
      opacity: {
        15: '0.15',
        35: '0.35',
        45: '0.45',
        55: '0.55',
        65: '0.65',
        85: '0.85',
      },
      // Farben als CSS-Variablen (27.11.2026, Design-Schalter): Werte stehen in src/design/pixel.css -- neu "Pixelkiste" (:root),
      // alt "klassik" ([data-design="klassik"], die bisherigen Neon-Werte). Die Klassennamen bleiben gleich, darum wechselt die ganze
      // App mit einem Schalter (src/design/design.js). <alpha-value> haelt Deckkraft-Stufen wie bg-fp-cyan/15 lauffaehig.
      // Kontrast-Regeln aus B15 gelten weiter (Nebentext mind. /55, Magenta-Schrift -50, gefuellt mit weisser Schrift -200).
      colors: {
        'fp-dark': { DEFAULT: v('fp-dark'), 50: v('fp-dark-50'), 100: v('fp-dark-100'), 200: v('fp-dark-200'), 300: v('fp-dark-300') },
        'fp-cyan': { DEFAULT: v('fp-cyan'), 50: v('fp-cyan-50'), 100: v('fp-cyan-100'), 200: v('fp-cyan-200') },
        'fp-amber': { DEFAULT: v('fp-amber'), 50: v('fp-amber-50'), 100: v('fp-amber-100'), 200: v('fp-amber-200') },
        'fp-magenta': { DEFAULT: v('fp-magenta'), 50: v('fp-magenta-50'), 100: v('fp-magenta-100'), 200: v('fp-magenta-200') },
        'fp-silver': { DEFAULT: v('fp-silver'), 50: v('fp-silver-50'), 100: v('fp-silver-100'), 200: v('fp-silver-200') },
        // DEPRECATED - kept for backwards compatibility (will be removed in next version)
        'fp-gray': { DEFAULT: v('fp-gray'), 50: v('fp-gray-50'), 100: v('fp-gray-100'), 200: v('fp-gray-200') },
      },
    },
  },
  plugins: [],
}

