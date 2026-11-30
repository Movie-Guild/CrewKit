// Passende Bildgroesse statt Original (2026-10-14, recherche/2026-10-07_Leistung_Server.md):
// Der Server legt zu jedem Upload WebP-Dateien in 400/800/1600 px Breite an (<name>_400.webp usw.,
// server/core/uploads.py). Mit srcset waehlt der Browser die kleinste passende Datei -- eine Kachel laedt
// dann z. B. 8 KB statt eines 384-KB-Originals. Fehlt eine WebP-Datei, faellt das Bild auf das Original zurueck.
const UPLOAD_RE = /^(.*\/uploads\/[a-z_]+\/[0-9a-f]{32})\.(?:jpe?g|png|webp)$/i
const STATIC_RE = /^(\/community-orte\/[a-z0-9-]+)\.jpg$/i

export const SIZES = {
  card: '(min-width: 1280px) 25vw, (min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw',
  detail: '(min-width: 1024px) 50vw, 100vw',
  thumb: '64px',
  avatar: '80px',
  carousel: '350px',   // Dashboard-Karussells: Bild hoechstens 350 px breit (28.11.2026)
}

export function srcSetFor(url) {
  if (!url) return undefined
  let match = url.match(UPLOAD_RE)
  if (match) return [400, 800, 1600].map(w => `${match[1]}_${w}.webp ${w}w`).join(', ')
  match = url.match(STATIC_RE)
  if (match) return `${match[1]}_400.webp 400w, ${match[1]}_800.webp 800w, ${url} 1200w`
  return undefined
}

// Props fuer <img>: src, srcSet, sizes, Lazy Loading, Rueckfall aufs Original bei fehlender WebP-Datei.
// onError (optional) laeuft erst, wenn auch das Original nicht laedt.
export function imgProps(url, sizes = SIZES.card, { lazy = true, onError } = {}) {
  const srcSet = srcSetFor(url)
  return {
    src: url,
    ...(srcSet ? { srcSet, sizes } : {}),
    ...(lazy ? { loading: 'lazy' } : {}),
    decoding: 'async',
    onError: (event) => {
      const img = event.currentTarget
      if (img.hasAttribute('srcset')) {
        img.removeAttribute('srcset')
        img.removeAttribute('sizes')
        img.src = url
        return
      }
      if (onError) onError(event)
    },
  }
}
