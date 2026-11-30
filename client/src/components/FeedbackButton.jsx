import React, { useContext, useEffect, useState } from 'react';
import { useLocation } from 'react-router';
import { MessageCircle, X, Bug, Lightbulb, MessageSquareText } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import { UserSessionContext } from '../UserComponents/SessionContext';

const CATEGORIES = [
  { value: 'bug', label: 'Fehler melden', icon: Bug },
  { value: 'idea', label: 'Idee vorschlagen', icon: Lightbulb },
  { value: 'other', label: 'Sonstiges Feedback', icon: MessageSquareText },
];

// Schwebender Feedback-Button, auf jeder Seite verfuegbar (auch ohne Login) --
// ermoeglicht Fehlererkennung ohne eigenes Support-Team, siehe CREWKIT_CORE.md.
function FeedbackButton() {
  const apiUrl = useContext(ApiUrlContext);
  const { currentUser } = UserSessionContext();
  const location = useLocation();
  const [open, setOpen] = useState(false);
  // Handy (2026-10-19): kein schwebender Knopf mehr ueber dem Inhalt -- der Ich-Bereich oeffnet das Formular
  // ueber dieses Ereignis (window.dispatchEvent(new Event('ck-open-feedback'))).
  useEffect(() => {
    const openIt = () => setOpen(true);
    window.addEventListener('ck-open-feedback', openIt);
    return () => window.removeEventListener('ck-open-feedback', openIt);
  }, []);
  const [category, setCategory] = useState('bug');
  const [message, setMessage] = useState('');
  const [contactEmail, setContactEmail] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const reset = () => {
    setMessage('');
    setContactEmail('');
    setCategory('bug');
  };

  const handleSubmit = async () => {
    if (!message.trim()) {
      toast.warn('Bitte kurz beschreiben, worum es geht.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await fetch(`${apiUrl}feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          category,
          message: message.trim(),
          contact_email: currentUser ? undefined : (contactEmail.trim() || undefined),
          page_url: window.location.href,
        }),
      });
      if (res.ok) {
        toast.success('Danke für dein Feedback!');
        reset();
        setOpen(false);
      } else {
        const data = await res.json().catch(() => ({}));
        toast.error(data.error || 'Feedback konnte nicht gesendet werden.');
      }
    } catch (e) {
      toast.error('Netzwerkfehler -- bitte später erneut versuchen.');
    } finally {
      setSubmitting(false);
    }
  };

  // Auf Admin-Seiten nicht einblenden -- Admins haben ihre eigenen Werkzeuge
  if (location.pathname.startsWith('/admin')) return null;

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="hidden md:flex fixed bottom-5 right-5 z-40 items-center gap-2 px-4 py-3 bg-fp-cyan text-fp-dark font-semibold rounded-full shadow-[0_0_20px_rgba(0,217,255,0.4)] hover:bg-fp-amber transition-colors"
        title="Feedback geben"
      >
        <MessageCircle className="w-5 h-5" />
        <span className="hidden sm:inline text-sm">Feedback</span>
      </button>

      {open && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/60 p-4" onClick={() => setOpen(false)}>
          <div
            className="w-full max-w-md bg-fp-dark-50 border border-fp-cyan/30 rounded-xl p-6 space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-semibold text-fp-silver">Feedback geben</h3>
              <button aria-label="Schließen" onClick={() => setOpen(false)} className="text-fp-silver/60 hover:text-fp-magenta-50">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex gap-2">
              {CATEGORIES.map(c => {
                const Icon = c.icon;
                const active = category === c.value;
                return (
                  <button
                    key={c.value}
                    onClick={() => setCategory(c.value)}
                    className={`flex-1 flex flex-col items-center gap-1 px-2 py-2.5 rounded-lg border text-xs transition-all ${
                      active
                        ? 'bg-fp-cyan/20 border-fp-cyan text-fp-cyan'
                        : 'bg-fp-dark border-fp-cyan/20 text-fp-silver/70 hover:border-fp-cyan/50'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    {c.label}
                  </button>
                );
              })}
            </div>

            <textarea aria-label="Deine Nachricht"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Was ist passiert? Was schlägst du vor?"
              rows={4}
              maxLength={5000}
              className="w-full px-4 py-2.5 bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none resize-none"
            />

            {!currentUser && (<>
              <label htmlFor="feedback-email" className="block text-xs text-fp-silver/70 -mb-2">Deine E-Mail (optional, für Rückmeldung)</label>
              <input
                id="feedback-email"
                type="email"
                autoComplete="email"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                placeholder="name@beispiel.de"
                className="w-full px-4 py-2.5 bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none"
              />
            </>)}

            <button
              onClick={handleSubmit}
              disabled={submitting}
              className="w-full py-2.5 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white transition-all disabled:opacity-50"
            >
              {submitting ? 'Wird gesendet...' : 'Absenden'}
            </button>
          </div>
        </div>
      )}
    </>
  );
}

export default FeedbackButton;
