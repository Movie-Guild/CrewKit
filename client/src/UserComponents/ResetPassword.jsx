import React, { useContext, useState } from 'react';
import { useParams, useNavigate, Link } from 'react-router';
import ApiUrlContext from '../Api';
import { Eye, EyeOff } from 'lucide-react';

function ResetPassword() {
  const { token } = useParams();
  const navigate = useNavigate();
  const apiUrl = useContext(ApiUrlContext);
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = (e) => {
    e.preventDefault();
    setError(null);

    if (newPassword.length < 12) {
      setError('Neues Passwort braucht mindestens 12 Zeichen. Tipp: ein Satz aus 3–4 Wörtern.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('Die beiden Passwörter stimmen nicht überein.');
      return;
    }

    setSubmitting(true);
    fetch(`${apiUrl}reset-password/${token}`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_password: newPassword }),
    })
      .then((resp) => resp.json().then((data) => ({ ok: resp.ok, data })))
      .then(({ ok, data }) => {
        if (ok) {
          setSuccess(true);
          setTimeout(() => navigate('/login'), 2500);
        } else {
          setError(data.error || 'Der Link ist ungültig oder abgelaufen.');
        }
      })
      .catch(() => setError('Netzwerkfehler, bitte später erneut versuchen.'))
      .finally(() => setSubmitting(false));
  };

  return (
    <section className="min-h-screen bg-gradient-to-br from-fp-dark to-fp-dark-300">
      <div className="px-4 py-12 mx-auto max-w-7xl sm:px-6 md:px-12 lg:px-24 lg:py-24">
        <div className="justify-center max-w-lg mx-auto text-left align-bottom transition-all transform bg-fp-dark border border-fp-cyan/30 rounded-xl shadow-[0_0_30px_rgba(0,217,255,0.15)] sm:align-middle sm:w-full">
          <div className="w-full px-6 py-8">
            <h1 className="ck-pixelschrift text-lg font-bold text-fp-silver leading-6 lg:text-4xl">Neues Passwort</h1>

            {success ? (
              <p className="mt-6 text-fp-cyan bg-fp-dark-100 border border-fp-cyan/30 rounded-lg px-4 py-3 text-sm">
                Passwort erfolgreich zurückgesetzt. Aus Sicherheitsgründen sind alle Geräte abgemeldet. Du wirst gleich zum Login weitergeleitet…
              </p>
            ) : (
              <form onSubmit={handleSubmit} className="mt-6">
                <div className="relative">
                  <label htmlFor="new_password" className="sr-only">Neues Passwort</label>
                  <input
                    type={showPassword ? "text" : "password"} name="new_password" id="new_password" autoComplete="new-password"
                    value={newPassword} onChange={(e) => setNewPassword(e.target.value)}
                    className="block w-full px-5 py-3 pr-12 text-base text-fp-silver placeholder-fp-silver/55 transition-all duration-300 transform border border-fp-cyan/50 rounded-lg bg-fp-dark-100 focus:outline-none focus:border-fp-cyan focus:ring-2 focus:ring-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.5)]"
                    placeholder="Neues Passwort"
                  />
                  <button
                    type="button" onClick={() => setShowPassword(v => !v)}
                    className="absolute right-2 top-1/2 -translate-y-1/2 p-2 text-fp-silver/60 hover:text-fp-cyan transition-colors"
                    title={showPassword ? "Passwort verbergen" : "Passwort anzeigen"} aria-label={showPassword ? "Passwort verbergen" : "Passwort anzeigen"}
                  >
                    {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                  </button>
                </div>
                <div className="relative mt-5">
                  <label htmlFor="confirm_password" className="sr-only">Neues Passwort bestätigen</label>
                  <input
                    type={showPassword ? "text" : "password"} name="confirm_password" id="confirm_password" autoComplete="new-password"
                    value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)}
                    className="block w-full px-5 py-3 pr-12 text-base text-fp-silver placeholder-fp-silver/55 transition-all duration-300 transform border border-fp-cyan/50 rounded-lg bg-fp-dark-100 focus:outline-none focus:border-fp-cyan focus:ring-2 focus:ring-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.5)]"
                    placeholder="Neues Passwort bestätigen"
                  />
                  <button
                    type="button" onClick={() => setShowPassword(v => !v)}
                    className="absolute right-2 top-1/2 -translate-y-1/2 p-2 text-fp-silver/60 hover:text-fp-cyan transition-colors"
                    title={showPassword ? "Passwort verbergen" : "Passwort anzeigen"} aria-label={showPassword ? "Passwort verbergen" : "Passwort anzeigen"}
                  >
                    {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                  </button>
                </div>
                {error && (
                  <p className="text-fp-magenta-50 text-sm bg-fp-dark-100 border border-fp-magenta/30 rounded-lg px-4 py-2 mt-4">{error}</p>
                )}
                <button
                  type="submit" disabled={submitting}
                  className="flex items-center justify-center w-full px-10 py-4 mt-4 text-base font-bold text-center text-fp-dark transition-all duration-300 transform bg-fp-amber rounded-xl hover:bg-fp-magenta hover:shadow-[0_0_20px_rgba(255,0,110,0.5)] focus:outline-none focus:ring-2 focus:ring-fp-cyan focus:ring-offset-2 focus:ring-offset-fp-dark disabled:opacity-50"
                >
                  {submitting ? 'Wird gespeichert…' : 'Passwort speichern'}
                </button>
              </form>
            )}

            <p className="text-center text-sm text-fp-silver/70 mt-4">
              <Link to="/login" className="text-fp-cyan hover:text-fp-amber underline">Zurück zum Login</Link>
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}

export default ResetPassword;
