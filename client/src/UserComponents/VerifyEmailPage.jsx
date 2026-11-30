import React, { useContext, useEffect, useState } from 'react';
import { useParams, Link } from 'react-router';
import ApiUrlContext from '../Api';
import { UserSessionContext } from './SessionContext';
import { CheckCircle, XCircle, Loader } from 'lucide-react';

// mode 'change' (2026-10-16): Link aus der Mail an eine NEUE Adresse (server/core/email_change.py).
// Dort POST statt GET, damit Mail-Programme, die Links vorab oeffnen, nichts ausloesen.
function VerifyEmailPage({ mode = 'verify' }) {
  const { token } = useParams();
  const apiUrl = useContext(ApiUrlContext);
  const { checkSession } = UserSessionContext();
  const [status, setStatus] = useState('loading'); // loading | success | error
  const [message, setMessage] = useState('');

  useEffect(() => {
    const request = mode === 'change'
      ? fetch(`${apiUrl}confirm-email-change/${token}`, { method: 'POST', credentials: 'include' })
      : fetch(`${apiUrl}verify-email/${token}`)
    request
      .then(r => r.json().then(data => ({ ok: r.ok, data })))
      .then(({ ok, data }) => {
        setStatus(ok ? 'success' : 'error');
        setMessage(data.message || data.error || '');
        // Session neu laden, damit der "E-Mail bestätigen"-Banner sofort
        // verschwindet, statt erst beim naechsten Login.
        if (ok) checkSession();
      })
      .catch(() => {
        setStatus('error');
        setMessage('Netzwerkfehler -- bitte später erneut versuchen.');
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiUrl, token, mode]);

  return (
    <div className="min-h-screen bg-fp-dark flex items-center justify-center px-4 py-16">
      <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-8 max-w-md w-full text-center space-y-4">
        {status === 'loading' && <Loader className="w-10 h-10 text-fp-cyan animate-spin mx-auto" />}
        {status === 'success' && <CheckCircle className="w-10 h-10 text-green-400 mx-auto" />}
        {status === 'error' && <XCircle className="w-10 h-10 text-fp-magenta-50 mx-auto" />}

        <h1 className="text-xl font-bold text-fp-silver">
          {status === 'loading' ? 'Wird geprüft…' : status === 'success' ? (mode === 'change' ? 'Neue E-Mail bestätigt!' : 'E-Mail bestätigt!') : 'Das hat nicht geklappt'}
        </h1>
        <p className="text-fp-silver/70 text-sm">{message}</p>

        {status !== 'loading' && (
          <Link
            to="/dashboard"
            className="inline-block mt-2 px-4 py-2 bg-fp-cyan/20 text-fp-cyan border border-fp-cyan/30 rounded-lg hover:bg-fp-cyan/30 transition-colors text-sm font-medium"
          >
            Zurück zur Plattform
          </Link>
        )}
      </div>
    </div>
  );
}

export default VerifyEmailPage;
