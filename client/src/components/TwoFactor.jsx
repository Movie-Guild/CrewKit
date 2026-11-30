import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { ShieldCheck, Copy, Download, Loader2, KeyRound } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// Zwei-Faktor-Anmeldung (2026-10-20, server core/two_factor.py): Einrichten (QR + Schlüssel), Wiederherstellungs-Codes,
// Einstellungen. Genutzt im Login (UserLogin.jsx: Pflicht-Einrichtung für Admins) und in den Einstellungen (alle, freiwillig).
const field = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2.5 text-base text-fp-silver outline-none focus:border-fp-cyan tracking-widest'
const btn = 'inline-flex items-center justify-center gap-2 rounded-lg bg-fp-amber px-4 py-2.5 text-sm font-semibold text-fp-dark hover:bg-fp-cyan disabled:opacity-60'
const btn2 = 'inline-flex items-center justify-center gap-2 rounded-lg border border-fp-cyan/30 px-3 py-2 text-sm text-fp-cyan hover:bg-fp-cyan/10'

// Kein <form>: die Einstellungen stecken in OwnerEditForm im Profil-Formular. Ein inneres <form> löste dort zusätzlich
// „Änderungen speichern“ aus und verließ die Seite, bevor der Code geprüft war (Fund 2026-10-21). Enter im Feld startet
// hier nur die eigene Aktion.
function SubForm({ onSubmit, className, children }) {
  const onKeyDown = (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); onSubmit() } }
  return <div role="group" className={className} onKeyDown={onKeyDown}>{children}</div>
}

export const APPS_TEXT = 'Zum Beispiel Aegis (Android), Ente Auth oder 2FAS (Android und iPhone) – alle Open Source. Andere Authenticator-Apps gehen auch.'

// Eingabe für den 6-stelligen Code; mit recovery=true auch für Wiederherstellungs-Codes (xxxx-xxxx)
export function CodeInput({ value, onChange, recovery = false, autoFocus = true, id = 'totp-code' }) {
  return (
    <input id={id} value={value} onChange={(e) => onChange(e.target.value)} autoFocus={autoFocus}
      inputMode={recovery ? 'text' : 'numeric'} autoComplete={recovery ? 'off' : 'one-time-code'}
      maxLength={recovery ? 12 : 9} placeholder={recovery ? 'abcd-efgh' : '123 456'} className={field} />
  )
}

// Einrichtung (Nutzerfund 2026-10-21, iPhone): Wege für Computer UND Handy erklären. Am Handy kann man den QR-Code auf dem
// eigenen Bildschirm nicht scannen; „In App öffnen“ öffnet am iPhone Apples App „Passwörter“ (geht auch, ist aber unerwartet).
// Der Schlüssel bleibt 24 h gleich (server core/two_factor.py), onFresh erzeugt bewusst einen neuen.
export function SetupPanel({ setup, onSubmit, onFresh, busy, error, submitLabel = 'Bestätigen' }) {
  const [code, setCode] = useState('')
  const [offset, setOffset] = useState(0)
  // Touch-Gerät: Weg „Schlüssel kopieren“ zuerst zeigen, QR-Code danach (den eigenen Bildschirm kann man nicht scannen)
  const onPhone = typeof window !== 'undefined' && !!window.matchMedia?.('(pointer: coarse)').matches
  useEffect(() => { if (setup?.server_time) setOffset(Math.round((Date.now() - setup.server_time) / 1000)) }, [setup])
  const grouped = (setup?.secret || '').replace(/(.{4})/g, '$1 ').trim()
  const copy = () => { navigator.clipboard?.writeText(setup.secret).then(() => toast.success('Schlüssel kopiert')).catch(() => {}) }
  const ready = code.replace(/\D/g, '').length === 6
  const submit = () => { if (ready && !busy) onSubmit(code) }
  if (!setup) return <p className="text-sm text-fp-silver/60"><Loader2 className="mr-2 inline h-4 w-4 animate-spin" />Lädt …</p>
  return (
    <SubForm onSubmit={submit} className="space-y-4">
      <ol className="list-decimal space-y-2 pl-5 text-sm text-fp-silver/80">
        <li>Installiere eine Authenticator-App auf deinem Handy. {APPS_TEXT}</li>
        <li>Füge CrewKit in der App hinzu:
          <ul className={`mt-1 flex list-disc gap-1 pl-4 text-fp-silver/70 ${onPhone ? 'flex-col-reverse' : 'flex-col'}`}>
            <li><span className="text-fp-silver">Diese Seite ist am Computer offen:</span> In der App „Hinzufügen“ wählen und den QR-Code scannen.</li>
            <li><span className="text-fp-silver">Diese Seite ist am Handy offen:</span> „Schlüssel kopieren“ tippen. In der App „Schlüssel eingeben“ (oder „Manuell“) wählen und einfügen.</li>
          </ul>
        </li>
        <li>Gib den 6-stelligen Code ein, den die App jetzt zeigt.</li>
      </ol>
      {Math.abs(offset) > 30 && (
        <p role="alert" className="rounded-lg border border-fp-magenta/40 bg-fp-magenta/10 p-3 text-sm text-fp-silver">
          Die Uhr an diesem Gerät geht etwa {Math.abs(offset)} Sekunden {offset > 0 ? 'vor' : 'nach'}. Die Codes hängen an der Uhrzeit.
          Stelle Datum und Uhrzeit auf „automatisch“ – am Handy mit der App auch.
        </p>
      )}
      {setup.reused && <p className="text-xs text-fp-silver/60">Gleicher Schlüssel wie bei deinem letzten Versuch. Ein Eintrag, den du schon in der App hast, passt weiter.</p>}
      <div className={`flex items-center gap-4 sm:flex-row sm:items-start ${onPhone ? 'flex-col-reverse' : 'flex-col'}`}>
        <img src={setup.qr} alt="QR-Code für die Authenticator-App" width="208" height="208" className="h-52 w-52 shrink-0 rounded-lg bg-white" />
        <div className="w-full min-w-0 flex-1 space-y-2 text-sm">
          <p className="text-fp-silver/70">Schlüssel zum Eingeben:</p>
          <code className="block break-all rounded bg-fp-dark-100 px-2 py-1.5 font-mono text-fp-silver">{grouped}</code>
          <p className="text-xs text-fp-silver/60">Art: zeitbasiert (TOTP) · 6 Ziffern · 30 Sekunden</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={copy} className={btn2}><Copy className="h-4 w-4" /> Schlüssel kopieren</button>
            <a href={setup.otpauth_uri} className={btn2}><KeyRound className="h-4 w-4" /> In Standard-App öffnen</a>
          </div>
          <p className="text-xs text-fp-silver/60">„In Standard-App öffnen“ geht nur am Handy. Am iPhone öffnet sich Apples App „Passwörter“: Das geht auch.
            Dort ein Passwort wählen oder neu anlegen; der Code steht dann unter „Bestätigungscode“.</p>
        </div>
      </div>
      <div>
        <label htmlFor="totp-setup-code" className="mb-1 block text-sm text-fp-silver/80">Code aus der App</label>
        <CodeInput id="totp-setup-code" value={code} onChange={setCode} autoFocus={false} />
      </div>
      {error && (
        <div role="alert" className="space-y-1 rounded-lg border border-fp-magenta/40 bg-fp-magenta/10 p-3 text-sm">
          <p className="text-fp-magenta-50">{error}</p>
          <ul className="list-disc pl-4 text-xs text-fp-silver/80">
            <li>Nimm den Eintrag, den du gerade hinzugefügt hast. Lösche ältere CrewKit-Einträge in der App.</li>
            <li>Stelle die Uhrzeit am Handy auf „automatisch“.</li>
            {onFresh && <li>Hilft nichts? „Neuen Schlüssel erzeugen“, den alten Eintrag in der App löschen und neu hinzufügen.</li>}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" onClick={submit} disabled={busy || !ready} className={btn}>
          {busy && <Loader2 className="h-4 w-4 animate-spin" />}{submitLabel}
        </button>
        {onFresh && <button type="button" onClick={() => { setCode(''); onFresh() }} disabled={busy} className="text-sm text-fp-silver/60 underline">Neuen Schlüssel erzeugen</button>}
      </div>
    </SubForm>
  )
}

export function RecoveryCodes({ codes, onDone, doneLabel = 'Weiter' }) {
  const [saved, setSaved] = useState(false)
  const text = `CrewKit – Wiederherstellungs-Codes (jeder Code gilt einmal)\n\n${codes.join('\n')}\n`
  const copy = () => { navigator.clipboard?.writeText(text).then(() => toast.success('Codes kopiert')).catch(() => {}) }
  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
    const a = document.createElement('a')
    a.href = url; a.download = 'crewkit-wiederherstellungs-codes.txt'; a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return (
    <div className="space-y-3">
      <p className="text-sm text-fp-silver/80">
        <strong className="text-fp-amber">Wiederherstellungs-Codes:</strong> Damit kommst du rein, wenn dein Handy weg ist. Jeder Code gilt einmal.
        Speichere sie jetzt (z. B. im Passwort-Manager oder ausgedruckt) – wir zeigen sie nur dieses eine Mal.
      </p>
      <ul className="grid grid-cols-2 gap-2 rounded-lg bg-fp-dark-100 p-3 font-mono text-sm text-fp-silver">
        {codes.map(c => <li key={c}>{c}</li>)}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={copy} className={btn2}><Copy className="h-4 w-4" /> Kopieren</button>
        <button type="button" onClick={download} className={btn2}><Download className="h-4 w-4" /> Als Datei speichern</button>
      </div>
      <label className="flex items-center gap-2 text-sm text-fp-silver/80">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} /> Ich habe die Codes sicher gespeichert.
      </label>
      {onDone && <button type="button" disabled={!saved} onClick={onDone} className={btn}>{doneLabel}</button>}
    </div>
  )
}

// Einstellungen → Sicherheit (alle Konten). Admins: Pflicht, Ausschalten nicht möglich.
export default function TwoFactorSettings() {
  const apiUrl = useContext(ApiUrlContext)
  const [state, setState] = useState(null)
  const [mode, setMode] = useState('')          // '' | 'setup' | 'codes' | 'disable' | 'newcodes' | 'device'
  const [setup, setSetup] = useState(null)
  const [codes, setCodes] = useState([])
  const [form, setForm] = useState({ password: '', code: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, 'account/2fa')
    if (ok) setState(data)
  }, [apiUrl])
  useEffect(() => { load() }, [load])

  const reset = () => { setMode(''); setSetup(null); setForm({ password: '', code: '' }); setError('') }
  const call = async (path, body) => {
    setBusy(true); setError('')
    const res = await apiRequest(apiUrl, path, 'POST', body)
    setBusy(false)
    if (!res.ok) setError(errorText(res.data))
    return res
  }
  const startSetup = async (code, fresh = false) => {
    const { ok, data } = await call('account/2fa/setup', { ...(code ? { code } : {}), ...(fresh ? { fresh: true } : {}) })
    if (ok) { setSetup(data); setMode('setup'); setForm({ password: '', code: '' }) }
  }
  const activate = async (code) => {
    const { ok, data } = await call('account/2fa/activate', { code })
    if (ok) { setCodes(data.recovery_codes); setMode('codes'); setSetup(null); load() }
  }
  const newCodes = async () => {
    const { ok, data } = await call('account/2fa/recovery', { code: form.code })
    if (ok) { setCodes(data.recovery_codes); setMode('codes'); load() }
  }
  const disable = async () => {
    const { ok } = await call('account/2fa/disable', { password: form.password, code: form.code })
    if (ok) { toast.success('Zwei-Faktor-Anmeldung ausgeschaltet'); reset(); load() }
  }

  const confirm = () => {
    if (busy || !form.code) return
    if (mode === 'newcodes') newCodes(); else if (mode === 'device') startSetup(form.code); else disable()
  }

  if (!state) return null
  return (
    <div className="max-w-xl space-y-4">
      <h3 className="hidden items-center gap-2 text-lg font-semibold text-fp-silver md:flex">
        <ShieldCheck className="h-5 w-5 text-fp-cyan" /> Zwei-Faktor-Anmeldung
      </h3>
      <p className="text-sm text-fp-silver/70">
        Beim Anmelden fragt CrewKit zusätzlich nach einem Code aus einer Authenticator-App auf deinem Handy. Wer nur dein Passwort kennt, kommt nicht rein.
        {state.required && <strong className="text-fp-amber"> Für Admin-Konten Pflicht.</strong>}
      </p>
      <p className={`text-sm font-medium ${state.enabled ? 'text-green-400' : 'text-fp-silver/60'}`}>
        {state.enabled ? `Aktiv seit ${new Date(state.enabled_at).toLocaleDateString('de-DE')} · ${state.recovery_left} Wiederherstellungs-Codes übrig` : 'Aus'}
      </p>

      {mode === '' && (
        <div className="flex flex-wrap gap-2">
          {!state.enabled && <button type="button" onClick={() => startSetup()} className={btn} disabled={busy}>Einrichten</button>}
          {state.enabled && <button type="button" onClick={() => setMode('newcodes')} className={btn2}>Neue Wiederherstellungs-Codes</button>}
          {state.enabled && <button type="button" onClick={() => setMode('device')} className={btn2}>Neues Handy</button>}
          {state.enabled && !state.required && <button type="button" onClick={() => setMode('disable')} className={btn2}>Ausschalten</button>}
        </div>
      )}
      {error && mode === '' && <p role="alert" className="text-sm text-fp-magenta-50">{error}</p>}

      {mode === 'setup' && (
        <div className="rounded-lg border border-fp-cyan/20 p-4">
          <SetupPanel setup={setup} onSubmit={activate} busy={busy} error={error} submitLabel="Einschalten"
            onFresh={state.enabled ? undefined : () => startSetup(undefined, true)} />
          <button type="button" onClick={reset} className="mt-3 text-sm text-fp-silver/60 underline">Abbrechen</button>
        </div>
      )}
      {mode === 'codes' && <div className="rounded-lg border border-fp-amber/30 p-4"><RecoveryCodes codes={codes} onDone={reset} doneLabel="Fertig" /></div>}

      {(mode === 'newcodes' || mode === 'device' || mode === 'disable') && (
        <SubForm onSubmit={confirm} className="space-y-3 rounded-lg border border-fp-cyan/20 p-4">
          <p className="text-sm text-fp-silver/80">
            {mode === 'newcodes' && 'Die alten Codes gelten danach nicht mehr.'}
            {mode === 'device' && 'Bestätige mit einem Code der bisherigen App. Danach richtest du die neue App ein.'}
            {mode === 'disable' && 'Zum Ausschalten brauchst du dein Passwort und einen Code (aus der App oder einen Wiederherstellungs-Code).'}
          </p>
          {mode === 'disable' && (
            <div>
              <label htmlFor="totp-pw" className="mb-1 block text-sm text-fp-silver/80">Passwort</label>
              <input id="totp-pw" type="password" autoComplete="current-password" value={form.password}
                onChange={(e) => setForm(f => ({ ...f, password: e.target.value }))} className={field.replace(' tracking-widest', '')} />
            </div>
          )}
          <div>
            <label htmlFor="totp-confirm" className="mb-1 block text-sm text-fp-silver/80">Code aus der App</label>
            <CodeInput id="totp-confirm" value={form.code} onChange={(v) => setForm(f => ({ ...f, code: v }))} recovery={mode === 'disable'} />
          </div>
          {error && <p role="alert" className="text-sm text-fp-magenta-50">{error}</p>}
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={confirm} disabled={busy || !form.code} className={btn}>{busy && <Loader2 className="h-4 w-4 animate-spin" />}
              {mode === 'newcodes' ? 'Neue Codes erzeugen' : mode === 'device' ? 'Weiter' : 'Ausschalten'}</button>
            <button type="button" onClick={reset} className={btn2}>Abbrechen</button>
          </div>
        </SubForm>
      )}
    </div>
  )
}
