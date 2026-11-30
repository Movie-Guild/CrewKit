import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Bell } from 'lucide-react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { currentSubscription, disablePush, enablePush, isIosDevice, isStandalone, pushConfig, pushSupported } from '../utils/push'

// „Hinweise aufs Gerät“ (2026-11-21, Web-Push, Server: core/push.py): freiwillig, je Gerät. Zeigt nur die Überschrift und einen Link – nie Namen oder
// Texte. Ohne eingeschalteten Server (kein VAPID-Schlüssel) erscheint der Kasten gar nicht.
const REASONS = {
  server: 'Hinweise sind auf diesem Server gerade nicht eingeschaltet.',
  denied: 'Du hast Hinweise für CrewKit im Browser blockiert. Erlaube sie in den Einstellungen deines Browsers für diese Seite und versuche es noch einmal.',
  worker: 'Der Browser hat die Hinweis-Funktion noch nicht bereit. Lade die Seite neu und versuche es noch einmal.',
  subscribe: 'Der Browser hat das Einschalten abgelehnt. Versuche es später noch einmal.',
}

function PushSettings() {
  const apiUrl = useContext(ApiUrlContext)
  const [config, setConfig] = useState(undefined)   // undefined = lädt, null = Server hat es aus
  const [devices, setDevices] = useState([])
  const [here, setHere] = useState(false)            // dieses Gerät ist eingeschaltet
  const [busy, setBusy] = useState(false)
  const [permission, setPermission] = useState(() => (typeof Notification === 'undefined' ? 'unsupported' : Notification.permission))

  const refresh = useCallback(async () => {
    const [{ ok, data }, sub] = await Promise.all([apiRequest(apiUrl, 'my/push'), currentSubscription().catch(() => null)])
    if (ok) setDevices(data.devices || [])
    setHere(!!sub && Notification.permission === 'granted')
    setPermission(Notification.permission)
  }, [apiUrl])

  useEffect(() => {
    let cancelled = false
    pushConfig(apiUrl).then((c) => {
      if (cancelled) return
      setConfig(c)
      if (c && pushSupported()) refresh()
    })
    return () => { cancelled = true }
  }, [apiUrl, refresh])

  if (!config) return null   // lädt oder aus

  const turnOn = async () => {
    setBusy(true)
    const result = await enablePush(apiUrl)
    setBusy(false)
    if (!result.ok) { toast.error(result.error || REASONS[result.reason] || 'Das hat leider nicht geklappt'); await refresh(); return }
    toast.success('Hinweise sind auf diesem Gerät eingeschaltet.')
    await refresh()
  }
  const turnOff = async () => {
    setBusy(true)
    await disablePush(apiUrl)
    setBusy(false)
    toast.success('Hinweise sind auf diesem Gerät ausgeschaltet.')
    await refresh()
  }
  const turnOffAll = async () => {
    setBusy(true)
    const { ok, data } = await apiRequest(apiUrl, 'push/subscriptions', 'DELETE', { all: true })
    await disablePush(apiUrl).catch(() => {})
    setBusy(false)
    if (!ok) { toast.error(errorText(data)); return }
    toast.success('Hinweise sind auf allen Geräten ausgeschaltet.')
    await refresh()
  }
  const test = async () => {
    setBusy(true)
    const { ok, data } = await apiRequest(apiUrl, 'push/test', 'POST', {})
    setBusy(false)
    if (ok) toast.info('Der Test-Hinweis ist unterwegs.')
    else toast.error(errorText(data))
  }

  const needsInstall = isIosDevice() && !isStandalone()
  const others = devices.length - (here ? 1 : 0)
  const button = 'rounded-lg px-3 py-2 text-sm font-medium disabled:opacity-50'

  return (
    <div className="mt-6 bg-fp-dark-50 rounded-lg p-4 border border-fp-cyan/10" data-testid="push-settings">
      <h4 className="text-fp-silver/70 text-sm font-semibold mb-2 flex items-center gap-2"><Bell className="w-4 h-4" aria-hidden="true" />Hinweise aufs Gerät</h4>
      <p className="text-fp-silver/60 text-xs mb-3">
        Du bekommst einen Hinweis, wenn etwas auf dich wartet (z. B. eine Anfrage), auch wenn CrewKit nicht offen ist. Freiwillig und je Gerät.
        Auf dem Hinweis stehen nur die Überschrift und ein Link, nie Namen oder Texte. Er läuft verschlüsselt über den Dienst deines Browsers
        (Google, Apple, Mozilla oder Microsoft). Auf geteilten Geräten bitte ausgeschaltet lassen. Mehr in der <Link to="/datenschutz" className="underline">Datenschutzerklärung</Link>.
      </p>
      {!pushSupported() ? (
        needsInstall ? (
          <p className="text-fp-amber text-sm">Auf dem iPhone und iPad gehen Hinweise nur, wenn du CrewKit zum Home-Bildschirm hinzufügst: Teilen-Knopf, dann „Zum Home-Bildschirm“. Öffne CrewKit dort und schalte die Hinweise hier ein.</p>
        ) : (
          <p className="text-fp-silver/70 text-sm">Dein Browser kann keine Hinweise aufs Gerät zeigen.</p>
        )
      ) : permission === 'denied' ? (
        <p className="text-fp-amber text-sm">{REASONS.denied}</p>
      ) : (
        <div className="space-y-3">
          <p className="text-fp-silver text-sm" role="status">{here ? 'Auf diesem Gerät eingeschaltet.' : 'Auf diesem Gerät ausgeschaltet.'}</p>
          <div className="flex flex-wrap gap-2">
            {here ? (
              <>
                <button type="button" onClick={test} disabled={busy} className={`${button} bg-fp-cyan text-fp-dark hover:bg-fp-amber`}>Test-Hinweis senden</button>
                <button type="button" onClick={turnOff} disabled={busy} className={`${button} border border-fp-cyan/30 text-fp-silver hover:border-fp-cyan`}>Hier ausschalten</button>
              </>
            ) : (
              <button type="button" onClick={turnOn} disabled={busy} className={`${button} bg-fp-cyan text-fp-dark hover:bg-fp-amber`}>Hinweise einschalten</button>
            )}
            {(others > 0 || (devices.length > 0 && !here)) && (
              <button type="button" onClick={turnOffAll} disabled={busy} className={`${button} border border-fp-magenta-50/40 text-fp-magenta-50 hover:border-fp-magenta-50`}>
                Auf allen Geräten ausschalten ({devices.length})
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export default PushSettings
