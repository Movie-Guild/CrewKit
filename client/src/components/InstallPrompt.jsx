import React, { useEffect, useState } from 'react'
import { Download, Share, X } from 'lucide-react'

// "Als App installieren" (2026-10-20): Android/Chrome liefern ein Installations-Ereignis, iPhone/Safari nicht --
// dort ein kurzer Hinweis "Teilen → Zum Home-Bildschirm". Erst ab dem 2. Besuch, nur auf dem Handy, nicht in der
// installierten App; "Später" blendet 30 Tage aus. Speicher nur im Browser (ohne Speicher: einfach kein Hinweis).
const KEY = 'ck_install_prompt'
const read = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') } catch { return null } }
const write = (v) => { try { localStorage.setItem(KEY, JSON.stringify(v)) } catch { /* privat */ } }

export default function InstallPrompt() {
  const [deferred, setDeferred] = useState(null)
  const [ios, setIos] = useState(false)
  const [show, setShow] = useState(false)

  useEffect(() => {
    const standalone = window.matchMedia?.('(display-mode: standalone)').matches || window.navigator.standalone === true
    const state = read()
    if (standalone || !state || window.innerWidth >= 768) return undefined
    state.visits = (state.visits || 0) + 1
    write(state)
    const snoozed = state.snoozed_until && Date.now() < state.snoozed_until
    if (state.visits < 2 || snoozed) return undefined
    const onPrompt = (e) => { e.preventDefault(); setDeferred(e); setShow(true) }
    window.addEventListener('beforeinstallprompt', onPrompt)
    const isIos = /iphone|ipad|ipod/i.test(navigator.userAgent) && !/crios|fxios/i.test(navigator.userAgent)
    if (isIos) { setIos(true); setShow(true) }
    return () => window.removeEventListener('beforeinstallprompt', onPrompt)
  }, [])

  const later = () => { write({ ...(read() || {}), snoozed_until: Date.now() + 30 * 864e5 }); setShow(false) }
  const install = async () => {
    if (!deferred) return
    deferred.prompt()
    await deferred.userChoice.catch(() => null)
    setDeferred(null)
    later()
  }

  if (!show) return null
  return (
    <div role="dialog" aria-label="CrewKit als App installieren"
      className="fixed inset-x-3 z-40 rounded-xl border border-fp-cyan/30 bg-fp-dark-50 p-3 shadow-xl md:hidden"
      style={{ bottom: 'calc(64px + env(safe-area-inset-bottom))' }}>
      <div className="flex items-start gap-3">
        <img src="/logo192.png" alt="" className="h-10 w-10 rounded-lg" />
        <div className="min-w-0 flex-1 text-sm">
          <p className="font-semibold text-fp-silver">CrewKit als App</p>
          {ios
            ? <p className="text-fp-silver/70">Tippe unten auf <Share className="inline h-4 w-4 align-text-bottom" /> „Teilen“ und dann „Zum Home-Bildschirm“.</p>
            : <p className="text-fp-silver/70">Auf den Startbildschirm legen – startet schneller, ohne Browser-Leiste.</p>}
        </div>
        <button type="button" onClick={later} aria-label="Später" className="p-1 text-fp-silver/60"><X className="h-4 w-4" /></button>
      </div>
      {!ios && deferred && (
        <div className="mt-2 flex justify-end gap-2">
          <button type="button" onClick={later} className="rounded-lg px-3 py-2 text-sm text-fp-silver/70">Später</button>
          <button type="button" onClick={install} className="inline-flex items-center gap-1.5 rounded-lg bg-fp-cyan px-3 py-2 text-sm font-semibold text-fp-dark"><Download className="h-4 w-4" /> Installieren</button>
        </div>
      )}
    </div>
  )
}
