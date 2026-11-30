import React, { useContext, useState } from 'react';
import { Link } from 'react-router';
import ApiUrlContext from '../Api';

function ForgotPassword() {
  const apiUrl = useContext(ApiUrlContext);
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = (e) => {
    e.preventDefault();
    setSending(true);
    setError(null);
    fetch(`${apiUrl}forgot-password`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email }),
    })
      .then((resp) => {
        if (resp.status === 429) throw new Error('rate')   // Grenze erreicht: ehrlich sagen statt „gesendet“
        return resp.json()
      })
      .then(() => {
        // Immer den gleichen Erfolgs-Zustand zeigen, egal was der Server sagt --
        // der Server antwortet absichtlich auch immer gleich (siehe app.py
        // ForgotPassword), damit man ueber diese Seite nicht herausfinden kann,
        // welche E-Mail-Adressen registriert sind.
        setSent(true);
      })
      .catch((err) => setError(err.message === 'rate' ? 'Zu viele Versuche. Bitte warte ein paar Minuten.' : 'Netzwerkfehler, bitte später erneut versuchen.'))
      .finally(() => setSending(false));
  };

  return (
    <section className="min-h-screen bg-gradient-to-br from-fp-dark to-fp-dark-300">
      <div className="px-4 py-12 mx-auto max-w-7xl sm:px-6 md:px-12 lg:px-24 lg:py-24">
        <div className="justify-center max-w-lg mx-auto text-left align-bottom transition-all transform bg-fp-dark border border-fp-cyan/30 rounded-xl shadow-[0_0_30px_rgba(0,217,255,0.15)] sm:align-middle sm:w-full">
          <div className="w-full px-6 py-8">
            <h1 className="ck-pixelschrift text-lg font-bold text-fp-silver leading-6 lg:text-4xl">Passwort vergessen</h1>
            <p className="mt-4 text-base text-fp-silver/70">
              Gib deine E-Mail-Adresse ein, wir senden dir einen Link zum Zurücksetzen.
            </p>

            <div className="mt-6">

              {sent ? (
                <p className="text-fp-cyan bg-fp-dark-100 border border-fp-cyan/30 rounded-lg px-4 py-3 text-sm">
                  Falls ein Konto mit dieser E-Mail-Adresse existiert, haben wir einen Link zum
                  Zurücksetzen des Passworts gesendet. Bitte prüfe dein Postfach (auch den Spam-Ordner).
                </p>
              ) : (
                <form onSubmit={handleSubmit}>
                  <label htmlFor="email" className="sr-only">E-Mail</label>
                  <input
                    type="email" name="email" id="email" value={email} autoComplete="username" autoCapitalize="none" required
                    onChange={(e) => setEmail(e.target.value)}
                    className="block w-full px-5 py-3 text-base text-fp-silver placeholder-fp-silver/55 transition-all duration-300 transform border border-fp-cyan/50 rounded-lg bg-fp-dark-100 focus:outline-none focus:border-fp-cyan focus:ring-2 focus:ring-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.5)]"
                    placeholder="E-Mail-Adresse"
                  />
                  {error && (
                    <p className="text-fp-magenta-50 text-sm bg-fp-dark-100 border border-fp-magenta/30 rounded-lg px-4 py-2 mt-4">{error}</p>
                  )}
                  <button
                    type="submit" disabled={sending}
                    className="flex items-center justify-center w-full px-10 py-4 mt-4 text-base font-bold text-center text-fp-dark transition-all duration-300 transform bg-fp-amber rounded-xl hover:bg-fp-magenta hover:shadow-[0_0_20px_rgba(255,0,110,0.5)] focus:outline-none focus:ring-2 focus:ring-fp-cyan focus:ring-offset-2 focus:ring-offset-fp-dark disabled:opacity-50"
                  >
                    {sending ? 'Wird gesendet…' : 'Link zum Zurücksetzen senden'}
                  </button>
                </form>
              )}

              <p className="text-center text-sm text-fp-silver/70 mt-4">
                <Link to="/login" className="text-fp-cyan hover:text-fp-amber underline">Zurück zum Login</Link>
              </p>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

export default ForgotPassword;
