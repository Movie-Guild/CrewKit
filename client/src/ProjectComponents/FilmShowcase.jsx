import React, { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Clapperboard, ExternalLink, Film, Users } from 'lucide-react'
import ApiUrlContext from '../Api'
import { imgProps, SIZES } from '../utils/images'
import { safeHref } from '../utils/links'
import { SkeletonCards } from '../components/Skeleton'
import { ACCENTS } from './ProjectCard'
import { PixelBild } from '../design/PixelIcon';

// "Mit CrewKit gedreht" (2026-10-20, Vorbild Letterboxd/Vimeo-Showcase): fertige Filme aus abgeschlossenen Projekten.
// Nur Links zum Film, keine eingebetteten Player (die laden Tracker der Video-Plattform). Namen sieht nur, wer eingeloggt ist.
function FilmShowcase() {
  const apiUrl = useContext(ApiUrlContext)
  const [films, setFilms] = useState(null)
  useEffect(() => {
    fetch(`${apiUrl}projects/gallery`).then(r => (r.ok ? r.json() : [])).then(d => setFilms(Array.isArray(d) ? d : [])).catch(() => setFilms([]))
  }, [apiUrl])

  return (
    <div className="min-h-screen bg-fp-dark p-3 md:p-6">
      <div className="mx-auto max-w-6xl">
        <h1 className="flex items-center gap-2 text-2xl font-bold text-fp-silver md:text-3xl"><Clapperboard className="h-7 w-7 text-fp-amber" /> Mit CrewKit gedreht</h1>
        <p className="mt-1 max-w-2xl text-sm text-fp-silver/70">Fertige Filme aus Projekten, die ihr Team, Equipment oder Drehorte über CrewKit gefunden hat. Der Link führt zur Video-Seite des Teams.</p>
        <div className="mt-5">
          {films === null ? <SkeletonCards count={6} label="Filme werden geladen" /> : films.length === 0 ? (
            <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-8 text-center">
              <PixelBild name="klappe" scale={4} klassik={<Film className="mx-auto h-10 w-10 text-fp-silver/30" />} />
              <p className="mt-3 text-fp-silver/80">Noch keine fertigen Filme.</p>
              <p className="mt-1 text-sm text-fp-silver/60">Projekt abgeschlossen? Trag den Link zum Film im Projekt ein – dann erscheint er hier.</p>
              <Link to="/projects" className="mt-3 inline-block text-sm text-fp-cyan hover:underline">Zu den Projekten ›</Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {films.map(f => {
                const accent = ACCENTS?.[f.accent_color] || ACCENTS?.cyan || {}
                const href = safeHref(f.video_url)
                return (
                  <article key={f.id} className="flex flex-col overflow-hidden rounded-lg border border-fp-cyan/20 bg-fp-dark-50">
                    <Link to={`/project/${f.id}`} className="relative block aspect-video bg-fp-dark-100">
                      {f.cover_image ? <img alt="" className="h-full w-full object-cover" {...imgProps(f.cover_image, SIZES.card)} />
                        : <span className={`flex h-full items-center justify-center ${accent.text || 'text-fp-cyan'}`}><Film className="h-12 w-12 opacity-40" /></span>}
                      {f.year && <span className="absolute right-2 top-2 rounded bg-black/60 px-1.5 py-0.5 text-xs text-white">{f.year}</span>}
                    </Link>
                    <div className="flex flex-1 flex-col p-4">
                      <p className="text-xs uppercase tracking-wide text-fp-silver/60">{f.genre || 'Film'}</p>
                      <h2 className="text-lg font-semibold text-fp-silver"><Link to={`/project/${f.id}`} className="hover:text-fp-cyan">{f.title}</Link></h2>
                      {f.tagline && <p className="text-sm italic text-fp-silver/70">{f.tagline}</p>}
                      {f.result_description && <p className="mt-2 line-clamp-3 text-sm text-fp-silver/80">{f.result_description}</p>}
                      {f.credits.length > 0 && (
                        <p className="mt-2 flex items-start gap-1.5 text-xs text-fp-silver/60"><Users className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                          <span>{f.credits.map(c => [c.role, c.name].filter(Boolean).join(': ')).filter(Boolean).join(' · ')}</span></p>
                      )}
                      <div className="mt-auto flex items-center gap-3 pt-3">
                        {href && <a href={href} target="_blank" rel="noopener noreferrer nofollow"
                          className="inline-flex items-center gap-1.5 rounded-lg bg-fp-amber px-3 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-cyan">
                          Film ansehen <ExternalLink className="h-3.5 w-3.5" /></a>}
                        <span className="text-xs text-fp-silver/60">{f.video_host}</span>
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default FilmShowcase
