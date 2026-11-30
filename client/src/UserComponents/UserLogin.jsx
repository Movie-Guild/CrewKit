import React, { useContext, useState } from 'react';
import { useNavigate, useLocation, Link } from "react-router"
import { UserSessionContext } from './SessionContext';
import ApiUrlContext from '../Api';
import { useAnalytics } from '../hooks/useAnalytics';
import { Eye, EyeOff, ShieldCheck, Loader2 } from 'lucide-react';
import { toast } from 'react-toastify';
import { apiRequest, errorText } from '../utils/apiRequest';
import { CodeInput, RecoveryCodes, SetupPanel } from '../components/TwoFactor';
import { safeReturnPath, LOGIN_FROM_KEY } from '../utils/links';
import { PixelBild } from '../design/PixelIcon';

function UserLogin(){

    const navigate = useNavigate();
    const location = useLocation();
    // Zurück zur Seite, von der man zum Login kam (App.jsx RequireLogin, 2026-10-21) bzw. auf der die Sitzung ablief
    // (utils/authFetch.js, 2026-10-27). Nur eigene Pfade (utils/links.safeReturnPath).
    const stored = (() => { try { return sessionStorage.getItem(LOGIN_FROM_KEY) } catch (e) { return null } })()
    const from = safeReturnPath(location.state?.from) || safeReturnPath(stored)
    const [error, setError] = useState(null)
    const [showPassword, setShowPassword] = useState(false)
    const [needsVerification, setNeedsVerification] = useState(false)
    const [lockedRef, setLockedRef] = useState(null)   // gesperrtes Konto: Link zum Widerspruch (2026-10-20)
    const [lastEmail, setLastEmail] = useState('')
    const [resending, setResending] = useState(false)
    // Zwei-Faktor (2026-10-20, components/TwoFactor.jsx): Schritt nach dem Passwort -- Code eingeben bzw. (Admins) App einrichten
    const [step, setStep] = useState('password')   // password | code | setup | codes
    const [ticket, setTicket] = useState('')
    const [setupData, setSetupData] = useState(null)
    const [code, setCode] = useState('')
    const [useRecovery, setUseRecovery] = useState(false)
    const [pending, setPending] = useState(null)    // Login-Antwort nach der Einrichtung, bis die Codes gesichert sind
    const [recoveryCodes, setRecoveryCodes] = useState([])
    const [busy, setBusy] = useState(false)
    const [submitting, setSubmitting] = useState(false)   // Login-Knopf: kein doppeltes Absenden
    const apiUrl = useContext(ApiUrlContext)
    const { setCurrentUser, setRole } = UserSessionContext()
    const { track } = useAnalytics()

    // Nutzerfeedback 2026-09-30: Login verlangt jetzt eine bestaetigte E-Mail-Adresse
    // (siehe Login-Klasse im Backend) -- wer die urspruengliche Mail verpasst hat, kann
    // sich sonst nicht mehr einloggen, also auch nicht ueber den (JWT-geschuetzten)
    // Banner-Button eine neue anfordern. /resend-verification-email-public braucht
    // dafuer kein Login.
    const handleResend = () => {
      setResending(true)
      fetch(`${apiUrl}resend-verification-email-public`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: lastEmail }),
      })
        .then(() => setError('Falls das Konto existiert, haben wir eine neue Bestätigungs-Mail geschickt.'))
        .catch(() => setError('Netzwerkfehler — bitte später erneut versuchen.'))
        .finally(() => setResending(false))
    }


    function finish(data) {
      track('login', { role: data.role })
      if (data.recovery_left !== undefined) toast.warn(`Nur noch ${data.recovery_left} Wiederherstellungs-Codes übrig – erzeuge neue in den Einstellungen.`)
      setCurrentUser(data.role === 'owner' ? data.owner : data.user)
      setRole(data.role)
      try { sessionStorage.removeItem(LOGIN_FROM_KEY) } catch (e) { /* privat-Modus */ }
      // Ohne Rückweg nach Entdecken statt „Mein Bereich“ (Gründer 27.10.); Admins in den Admin-Bereich
      navigate(from || (data.role === 'admin' ? '/admin' : '/equipment'))
    }

    function backToPassword(message) {
      setStep('password'); setTicket(''); setSetupData(null); setCode(''); setUseRecovery(false)
      setError(message || null)
    }

    async function startSetup(t, fresh = false) {
      setError(null)
      const { ok, data } = await apiRequest(apiUrl, 'login/2fa/setup', 'POST', { ticket: t, ...(fresh ? { fresh: true } : {}) })
      if (!ok) return backToPassword(errorText(data))
      setSetupData(data)
    }

    async function submitCode(e) {
      e.preventDefault()
      setBusy(true); setError(null)
      const { ok, data } = await apiRequest(apiUrl, 'login/2fa', 'POST', { ticket, code })
      setBusy(false)
      if (ok) return finish(data)
      if (data.relogin) return backToPassword(errorText(data))
      setError(errorText(data))
    }

    async function activate(firstCode) {
      setBusy(true); setError(null)
      const { ok, data } = await apiRequest(apiUrl, 'login/2fa/activate', 'POST', { ticket, code: firstCode })
      setBusy(false)
      if (!ok) return data.relogin ? backToPassword(errorText(data)) : setError(errorText(data))
      setPending(data); setRecoveryCodes(data.recovery_codes || []); setStep('codes')
    }

    // sends information to server-side, sets session, and sets state
    function handleLogin(e) {
      e.preventDefault()
  
      let email = e.target.email.value
      let password = e.target.password.value
      if (submitting) return
      setLastEmail(email)
      setNeedsVerification(false)
      setSubmitting(true)

      fetch(`${apiUrl}login`, {
          method: "POST",
          credentials: 'include',
          headers: {
              "Content-Type": "application/json",
          },
          body: JSON.stringify({ email, password }),
      }).then((resp) => {
          if (resp.ok) {
              resp.json().then((data) => {
                  setError(null); setLockedRef(null)
                  if (data.totp_required) { setTicket(data.ticket); setCode(''); setStep('code'); return }
                  if (data.totp_setup_required) { setTicket(data.ticket); setStep('setup'); startSetup(data.ticket); return }
                  finish(data)
              })
          } else {
              resp.json().then((data) => {
                  setError(data.error || 'Anmeldung fehlgeschlagen. E-Mail oder Passwort falsch.')
                  setNeedsVerification(!!data.unverified)
                  setLockedRef(data.locked ? (data.reference || '') : null)
              }).catch(() => {
                  setError('Anmeldung fehlgeschlagen. E-Mail oder Passwort falsch.')
              })
          }
      })
      .catch(() => setError('Keine Verbindung zum Server – bitte später erneut versuchen.'))
      .finally(() => setSubmitting(false))
  }



    return(
      <section className="min-h-screen bg-gradient-to-br from-fp-dark to-fp-dark-300">
  <div className="px-4 py-12 mx-auto max-w-7xl sm:px-6 md:px-12 lg:px-24 lg:py-24">
    <div className="justify-center mx-auto text-left align-bottom transition-all transform bg-fp-dark border border-fp-cyan/30 rounded-xl shadow-[0_0_30px_rgba(0,217,255,0.15)] sm:align-middle sm:max-w-2xl sm:w-full">
      <div className="grid flex-wrap items-center justify-center grid-cols-1 mx-auto lg:grid-cols-2 rounded-xl">
        <div className="w-full px-6 py-8">
          <div>
            <div className="mt-3 text-left sm:mt-5">
              <div className="inline-flex items-center w-full">
                <h1 className="text-lg font-bold text-fp-silver leading-6 lg:text-5xl">{step === 'password' ? 'Anmelden' : 'Zwei-Faktor'}</h1>
              </div>
              <div className="mt-4 text-base text-fp-silver/70">
                <p>{step === 'password' ? 'Willkommen zurück!' : step === 'code' ? 'Gib den Code aus deiner Authenticator-App ein.'
                  : step === 'setup' ? 'Für Admin-Konten ist die Zwei-Faktor-Anmeldung Pflicht. Richte sie jetzt einmal ein.' : 'Fast geschafft.'}</p>
              </div>
            </div>
          </div>

          {step === 'code' && (
            <form onSubmit={submitCode} className="mt-6 space-y-3">
              <label htmlFor="login-code" className="flex items-center gap-2 text-sm text-fp-silver/80"><ShieldCheck className="h-4 w-4 text-fp-cyan" />
                {useRecovery ? 'Wiederherstellungs-Code' : '6-stelliger Code'}</label>
              <CodeInput id="login-code" value={code} onChange={setCode} recovery={useRecovery} />
              {error && <p role="alert" className="text-sm text-fp-magenta-50">{error}</p>}
              <button type="submit" disabled={busy || !code.trim()} className="flex w-full items-center justify-center gap-2 rounded-xl bg-fp-amber px-10 py-4 text-base font-bold text-fp-dark hover:bg-fp-magenta disabled:opacity-60">
                {busy && <Loader2 className="h-4 w-4 animate-spin" />}Anmelden</button>
              <div className="flex flex-wrap justify-between gap-2 text-sm">
                <button type="button" onClick={() => { setUseRecovery(v => !v); setCode('') }} className="text-fp-cyan underline">
                  {useRecovery ? 'Code aus der App nutzen' : 'Handy nicht da? Wiederherstellungs-Code'}</button>
                <button type="button" onClick={() => backToPassword()} className="text-fp-silver/60 underline">Zurück</button>
              </div>
              {useRecovery && <p className="text-xs text-fp-silver/60">Alles verloren? Schreib uns über das <Link to="/contact/us" className="underline">Kontaktformular</Link>.</p>}
            </form>
          )}
          {step === 'setup' && (
            <div className="mt-6 space-y-3">
              <SetupPanel setup={setupData} onSubmit={activate} busy={busy} error={error} submitLabel="Einrichten und anmelden"
                onFresh={() => startSetup(ticket, true)} />
              <button type="button" onClick={() => backToPassword()} className="text-sm text-fp-silver/60 underline">Abbrechen</button>
            </div>
          )}
          {step === 'codes' && (
            <div className="mt-6"><RecoveryCodes codes={recoveryCodes} onDone={() => finish(pending)} doneLabel="Weiter zum Admin-Bereich" /></div>
          )}
          {step === 'password' && (
          <div className="mt-6 space-y-2">
              <form onSubmit = {handleLogin}>
            <div>
              <label htmlFor="email" className="sr-only">E-Mail-Adresse</label>
              <input type="email" name="email" id="email" autoComplete="username" autoCapitalize="none" spellCheck={false} required className="block w-full px-5 py-3 text-base text-fp-silver placeholder-fp-silver/55 transition-all duration-300 transform border border-fp-cyan/50 rounded-lg bg-fp-dark-100 focus:outline-none focus:border-fp-cyan focus:ring-2 focus:ring-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.5)]" placeholder="E-Mail-Adresse"/>
            </div>
            <div className="relative mt-5">
              <label htmlFor="password" className="sr-only">Passwort</label>
              <input type={showPassword ? "text" : "password"} name="password" id="password" autoComplete="current-password" required className="block w-full px-5 py-3 pr-12 text-base text-fp-silver placeholder-fp-silver/55 transition-all duration-300 transform border border-fp-cyan/50 rounded-lg bg-fp-dark-100 focus:outline-none focus:border-fp-cyan focus:ring-2 focus:ring-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.5)]" placeholder="Passwort"/>
              <button
                type="button"
                onClick={() => setShowPassword(v => !v)}
                className="absolute right-2 top-1/2 -translate-y-1/2 p-2 text-fp-silver/60 hover:text-fp-cyan transition-colors"
                title={showPassword ? "Passwort verbergen" : "Passwort anzeigen"}
                aria-label={showPassword ? "Passwort verbergen" : "Passwort anzeigen"}
              >
                {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
              </button>
            </div>
            <p className="text-right text-sm mt-2">
              <Link to="/forgot-password" className="text-fp-silver/60 hover:text-fp-cyan underline">Passwort vergessen?</Link>
            </p>
            <div className="flex flex-col mt-4 lg:space-y-2">
              {error && (
              <div className="text-fp-magenta-50 text-sm bg-fp-dark-100 border border-fp-magenta/30 rounded-lg px-4 py-2">
                <p>{error}</p>
                {lockedRef !== null && (
                  <Link to={`/contact/us${lockedRef ? `?bezug=${lockedRef}` : ''}`} className="mt-2 inline-block text-fp-cyan underline hover:text-fp-amber">Widerspruch einlegen</Link>
                )}
                {needsVerification && (
                  <button
                    type="button"
                    onClick={handleResend}
                    disabled={resending}
                    className="mt-2 text-fp-cyan hover:text-fp-amber underline disabled:opacity-50"
                  >
                    {resending ? 'Wird gesendet…' : 'Bestätigungs-E-Mail erneut senden'}
                  </button>
                )}
              </div>
              )}
               {/* LOG IN BUTTON */}
              <button type="submit" disabled={submitting} className="flex items-center justify-center gap-2 w-full px-10 py-4 disabled:opacity-60 text-base font-bold text-center text-fp-dark transition-all duration-300 transform bg-fp-amber rounded-xl hover:bg-fp-magenta hover:shadow-[0_0_20px_rgba(255,0,110,0.5)] focus:outline-none focus:ring-2 focus:ring-fp-cyan focus:ring-offset-2 focus:ring-offset-fp-dark">{submitting && <Loader2 className="w-5 h-5 animate-spin" />}Anmelden</button>

              {/* 2026-09-27: bisher gab es diesen Link nicht -- wer per Redirect
                  (z.B. beim Versuch, ein Profil ohne Login zu sehen) hier landete,
                  sah nur "Anmelden", nicht auch die Option "Registrieren", obwohl
                  beides fuer jeden Fall sichtbar sein muss (auch ohne die Navbar
                  zu bemerken). */}
              <p className="text-center text-sm text-fp-silver/70 mt-2">
                Noch kein Konto? <Link to="/signup" className="text-fp-cyan hover:text-fp-amber underline">Jetzt registrieren</Link>
              </p>

            </div>
            </form>
          </div>
          )}
        </div>
        <div className="order-first hidden w-full lg:block h-full min-h-[400px] bg-gradient-to-br from-fp-dark-100 to-fp-dark rounded-l-xl border-r border-fp-cyan/30 flex items-center justify-center p-8">
          {/* Pixel-Design: grobe Pixel-Kamera; altes Design: Neon-Kamera wie bis 11/2026 */}
          <PixelBild name="kamera" scale={10} klassik={
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" className="w-full h-full max-w-[280px] opacity-90">
              {/* Film Camera Icon */}
              <defs>
                <linearGradient id="loginGradient" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" style={{stopColor:'#F4A460', stopOpacity:1}} />
                  <stop offset="100%" style={{stopColor:'#00D9FF', stopOpacity:1}} />
                </linearGradient>
              </defs>
              {/* Camera Body */}
              <rect x="30" y="60" width="110" height="80" rx="10" fill="url(#loginGradient)" opacity="0.9"/>
              {/* Lens */}
              <circle cx="85" cy="100" r="30" fill="#0A0E27" stroke="#00D9FF" strokeWidth="4"/>
              <circle cx="85" cy="100" r="18" fill="#0A0E27" stroke="#00D9FF" strokeWidth="2"/>
              <circle cx="85" cy="100" r="8" fill="#00D9FF"/>
              {/* Film Reel */}
              <circle cx="55" cy="45" r="20" fill="#F4A460"/>
              <circle cx="55" cy="45" r="10" fill="#0A0E27"/>
              <circle cx="55" cy="45" r="4" fill="#F4A460"/>
              {/* Viewfinder */}
              <rect x="110" y="40" width="30" height="25" rx="5" fill="#F4A460"/>
              {/* Film Strip */}
              <rect x="150" y="70" width="20" height="60" fill="#00D9FF" rx="3"/>
              <rect x="153" y="75" width="14" height="10" fill="#0A0E27"/>
              <rect x="153" y="90" width="14" height="10" fill="#0A0E27"/>
              <rect x="153" y="105" width="14" height="10" fill="#0A0E27"/>
              {/* Tripod hint */}
              <line x1="85" y1="140" x2="50" y2="190" stroke="#00D9FF" strokeWidth="4" strokeLinecap="round" opacity="0.6"/>
              <line x1="85" y1="140" x2="120" y2="190" stroke="#00D9FF" strokeWidth="4" strokeLinecap="round" opacity="0.6"/>
              <line x1="85" y1="140" x2="85" y2="180" stroke="#00D9FF" strokeWidth="4" strokeLinecap="round" opacity="0.6"/>
            </svg>
          } />
        </div>
      </div>
    </div>
  </div>
</section>


    )
}

export default UserLogin;