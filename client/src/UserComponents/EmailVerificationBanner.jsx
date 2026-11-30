import React, { useContext, useState } from 'react';
import { UserSessionContext } from './SessionContext';
import ApiUrlContext from '../Api';
import { toast } from 'react-toastify';
import { Mail, X } from 'lucide-react';
import { getCookie } from '../utils/apiRequest';

// Global sichtbarer Hinweis solange die E-Mail nicht bestaetigt ist. Blockiert
// nichts selbst -- die eigentliche Sperre sitzt serverseitig am Checkout
// (siehe CheckingOut in app.py). Das hier ist nur die sichtbare Erinnerung.
function EmailVerificationBanner() {
  const { currentUser, role } = UserSessionContext();
  const apiUrl = useContext(ApiUrlContext);
  const [sending, setSending] = useState(false);
  const [dismissed, setDismissed] = useState(false);

  if (!currentUser?.id || role === 'admin' || currentUser.email_verified_at || dismissed) {
    return null;
  }

  const handleResend = () => {
    setSending(true);
    fetch(`${apiUrl}resend-verification-email`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
    })
      .then(r => r.json().then(data => ({ ok: r.ok, data })))
      .then(({ ok, data }) => {
        if (ok) toast.success(data.message || 'E-Mail gesendet');
        else toast.error(data.error || 'Fehler beim Senden');
      })
      .catch(() => toast.error('Netzwerkfehler'))
      .finally(() => setSending(false));
  };

  return (
    <div className="bg-fp-dark border-b-2 border-fp-amber px-4 py-2.5 text-sm text-fp-silver flex items-center justify-center gap-3 flex-wrap">
      <Mail className="w-4 h-4 text-fp-amber flex-shrink-0" />
      <span>Bitte bestätige deine E-Mail-Adresse, um bezahlte Ausleihen nutzen zu können.</span>
      <button
        onClick={handleResend}
        disabled={sending}
        className="underline text-fp-amber hover:text-fp-amber/70 disabled:opacity-50 transition-colors font-medium"
      >
        {sending ? 'Wird gesendet…' : 'E-Mail erneut senden'}
      </button>
      <button onClick={() => setDismissed(true)} className="text-fp-silver/60 hover:text-fp-silver ml-1" title="Ausblenden">
        <X className="w-4 h-4" />
      </button>
    </div>
  );
}

export default EmailVerificationBanner;
