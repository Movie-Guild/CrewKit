// Bau-Werkzeug Vite (2026-10-28, vorher Create React App; Plan: recherche/2026-10-28_Vite_Umstieg_Plan.md im Doku-Repo).
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { cpSync, readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

// Design-Schalter (src/design/design.js): gleiche Wahl wie die App -- VITE_DESIGN beim Bau, sonst src/design/standard.json.
const pfad = (p) => fileURLToPath(new URL(p, import.meta.url))
const DESIGN = process.env.VITE_DESIGN || JSON.parse(readFileSync(pfad('./src/design/standard.json'), 'utf8')).design

// Im Design "klassik": alte App-Symbole und altes Vorschaubild (Sicherung in design-klassik/public/) ueber die neuen legen,
// dazu die alte Fensterfarbe. Gleiche Dateinamen -> index.html, Manifest, Service Worker und Server bleiben unveraendert.
// Die Pixel-Bilder baut tools/pixel_bilder.py.
function klassikBilder() {
  const zurueck = (text) => text.replaceAll('#15121F', '#0A0E27').replace('data-design="pixel"', 'data-design="klassik"')
  return {
    name: 'crewkit-klassik-bilder',
    apply: 'build',
    transformIndexHtml: (html) => (DESIGN === 'klassik' ? zurueck(html) : html),
    closeBundle() {
      if (DESIGN !== 'klassik') return
      cpSync(pfad('./design-klassik/public'), pfad('./build'), { recursive: true })
      for (const datei of ['./build/manifest.json', './build/offline.html']) writeFileSync(pfad(datei), zurueck(readFileSync(pfad(datei), 'utf8')))
    },
  }
}

export default defineConfig({
  plugins: [react(), klassikBilder()],
  // Lokal wie bisher http://localhost:3000 (Flask erlaubt diesen Ursprung, .claude/launch.json, smoke_test.py)
  // Server-Seiten (Ratgeber, Stadt-Seiten, freiwillige Seiten) kommen live per nginx von Flask -- lokal dasselbe per Proxy,
  // damit Links und Vorschaubilder auf :3000 funktionieren (2026-10-29)
  server: {
    port: 3000, strictPort: true, host: '127.0.0.1',
    proxy: Object.fromEntries(['/ratgeber', '/leihen', '/institution/', '/film/', '/sitemap.xml']
      .map(path => [path, 'http://127.0.0.1:5555'])),
  },
  preview: { port: 3000, strictPort: true, host: '127.0.0.1' },
  build: {
    // Ausgabe wie bei CRA: build/ (Dockerfile, gzip-Schritt) und Programm-Dateien unter /static/ (nginx: Cache 1 Jahr und 404
    // statt Startseite, robots.txt erlaubt Google /static/, Service Worker speichert /static/).
    outDir: 'build',
    assetsDir: 'static',
    // Vite 8 baut sonst nur fuer Safari 16.4+/Chrome 111+ -> aeltere iPhones (iOS 15) bekaemen eine leere Seite.
    // Gleiche Grenze wie Vite 6 ("modules"); CRA lag aehnlich (browserslist >0.2%, not dead).
    target: ['es2020', 'edge88', 'firefox78', 'chrome87', 'safari14'],
    sourcemap: false,   // Quelltext nicht veroeffentlichen (wie GENERATE_SOURCEMAP=false bei CRA, 2026-10-14)
    rolldownOptions: {
      output: {
        // Symbole (lucide-react) in EINE Datei statt ~50 Mini-Dateien je Symbol (gemessen 28.10.)
        codeSplitting: { groups: [{ name: 'icons', test: /node_modules[\\/]lucide-react/ }] },
      },
      onwarn(warning, warn) {
        // Bekannt und gewollt (App.jsx): CommunityEdits/Rankings bleiben lazy, das Haupt-Paket wird so ~40 KB kleiner.
        // Alle anderen Hinweise bleiben sichtbar.
        if (warning.code === 'INEFFECTIVE_DYNAMIC_IMPORT' && /components\/(CommunityEdits|Rankings)\.jsx/.test(warning.message)) return
        warn(warning)
      },
    },
  },
})
