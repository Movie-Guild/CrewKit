import { useContext, useState } from 'react';
import { Link } from 'react-router';
import { X, Flag, ShieldCheck, Phone } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import { apiRequest, errorText } from '../utils/apiRequest';

// Inhalt melden (Moderations-Konzept 2026-10-05, server/core/moderation.py).
// Kleines "Quiz": 1. Worum geht es?  2. Optional beschreiben + offen erklaert, was passiert.
// kind: 'direct' (private Nachricht) | 'team_chat' | 'comment'
export const CONTENT_CATEGORIES = [
  { key: 'harassment', emoji: '😠', label: 'Belästigung', hint: 'Beleidigen, bedrängen, nicht in Ruhe lassen' },
  { key: 'fraud', emoji: '💸', label: 'Betrug / Täuschung', hint: 'z. B. Vorkasse ohne Gegenleistung, falsche Angaben' },
  { key: 'threat', emoji: '🚨', label: 'Bedrohung / Gefahr', hint: 'Drohungen oder Gefahr für Leib und Leben', emergency: true },
  { key: 'minors', emoji: '🧒', label: 'Gefährdung von Minderjährigen', hint: 'Kinder oder Jugendliche in Gefahr', emergency: true },
  { key: 'spam', emoji: '🎣', label: 'Spam / Phishing', hint: 'Werbung, Links zu fremden Bezahl- oder Login-Seiten' },
  { key: 'hate', emoji: '🚫', label: 'Hass / Hetze', hint: 'Diskriminierung, Hetze gegen Gruppen' },
  { key: 'inappropriate_behavior', emoji: '😬', label: 'Unangemessen', hint: 'passt nicht hierher, verletzt die Regeln' },
  { key: 'other', emoji: '❓', label: 'Sonstiges', hint: 'etwas anderes – bitte kurz beschreiben' },
];

const WHAT_IS_SENT = {
  direct: 'diese Nachricht und je 5 Nachrichten davor und danach – nur, was du ohnehin siehst.',
  team_chat: 'diese Nachricht und je 5 Nachrichten davor und danach aus diesem Kanal – nur, was du ohnehin siehst.',
  comment: 'dieser Kommentar.',
};

export default function ReportContentModal({ kind, itemId, authorName, onClose, onReported }) {
  const apiUrl = useContext(ApiUrlContext);
  const [category, setCategory] = useState(null);
  const [description, setDescription] = useState('');
  const [busy, setBusy] = useState(false);
  const chosen = CONTENT_CATEGORIES.find(c => c.key === category);

  const submit = async () => {
    if (!category) return;
    if (category === 'other' && !description.trim()) { toast.warn('Bitte beschreib kurz, worum es geht'); return; }
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, 'report/content', 'POST', { kind, item_id: itemId, category, description: description.trim() });
    setBusy(false);
    if (!ok) { toast.error(errorText(data, 'Meldung konnte nicht gesendet werden')); return; }
    toast.success(data.newly_hidden
      ? 'Danke! Mehrere Personen haben das gemeldet – der Beitrag ist bis zur Prüfung ausgeblendet.'
      : 'Danke! Deine Meldung ist eingegangen. Den Stand siehst du unter „Meine Meldungen“.');
    onReported?.(data);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-label="Inhalt melden" onClick={onClose}>
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-xl border border-fp-magenta/30 bg-fp-dark-50 p-5" onClick={e => e.stopPropagation()}>
        <div className="mb-3 flex items-start justify-between gap-2">
          <h3 className="flex items-center gap-2 text-lg font-semibold text-fp-silver">
            <Flag className="h-5 w-5 text-fp-magenta-50" /> {authorName ? `Beitrag von ${authorName} melden` : 'Beitrag melden'}
          </h3>
          <button type="button" onClick={onClose} title="Schließen" className="rounded p-1 text-fp-silver/60 hover:text-fp-silver"><X className="h-5 w-5" /></button>
        </div>

        <p className="mb-2 text-sm text-fp-silver/80">1. Worum geht es?</p>
        <div className="grid grid-cols-2 gap-2">
          {CONTENT_CATEGORIES.map(c => (
            <button key={c.key} type="button" onClick={() => setCategory(c.key)} aria-pressed={category === c.key}
              className={`rounded-lg border p-2.5 text-left transition-colors ${category === c.key
                ? (c.emergency ? 'border-red-500 bg-red-500/15' : 'border-fp-cyan bg-fp-cyan/10')
                : 'border-fp-silver/15 hover:border-fp-cyan/40'}`}>
              <span className="block text-sm font-medium text-fp-silver">{c.emoji} {c.label}</span>
              <span className="block text-xs text-fp-silver/60">{c.hint}</span>
            </button>
          ))}
        </div>

        {chosen?.emergency && (
          <div className="mt-3 flex gap-2 rounded-lg border border-red-500/50 bg-red-500/10 p-3 text-sm text-fp-silver">
            <Phone className="mt-0.5 h-4 w-4 flex-shrink-0 text-red-400" />
            <span><strong>Akute Gefahr?</strong> Ruf sofort die Polizei (110) oder den Notruf (112) an. Diese Meldung geht zwar sofort an unsere Moderation, ersetzt aber keinen Notruf.</span>
          </div>
        )}

        {category && (
          <>
            <p className="mb-2 mt-4 text-sm text-fp-silver/80">2. Magst du kurz beschreiben, was passiert ist? {category !== 'other' && <span className="text-fp-silver/55">(freiwillig)</span>}</p>
            <textarea aria-label="Was ist passiert?" value={description} onChange={e => setDescription(e.target.value)} maxLength={2000} rows={3}
              placeholder="Was ist passiert? Hilft der Moderation bei der Einordnung."
              className="w-full resize-none rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan" />

            <div className="mt-3 rounded-lg border border-fp-cyan/15 bg-fp-dark-100 p-3 text-xs text-fp-silver/70">
              <p className="mb-1 flex items-center gap-1 font-medium text-fp-silver"><ShieldCheck className="h-4 w-4 text-fp-cyan" /> Was mit deiner Meldung passiert</p>
              <ul className="list-disc space-y-0.5 pl-5">
                <li>Mitgeschickt wird {WHAT_IS_SENT[kind]}</li>
                <li>Die Moderation sieht nur diesen Ausschnitt – nie den ganzen Chat. Braucht sie mehr, fragt sie dich, und du entscheidest.</li>
                <li>Die gemeldete Person erfährt nicht, wer gemeldet hat.</li>
                <li>Melden 3 verschiedene Personen denselben Beitrag, wird er bis zur Prüfung ausgeblendet.</li>
                <li>Der Ausschnitt wird 90 Tage nach Abschluss automatisch gelöscht.</li>
              </ul>
            </div>
          </>
        )}

        <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
          <Link to="/meine-meldungen" onClick={onClose} className="text-xs text-fp-silver/60 hover:text-fp-cyan">Meine Meldungen</Link>
          <div className="flex gap-2">
            <button type="button" onClick={onClose} className="rounded-lg border border-fp-silver/20 px-4 py-2 text-sm text-fp-silver/70">Abbrechen</button>
            <button type="button" onClick={submit} disabled={!category || busy}
              className="inline-flex items-center gap-1 rounded-lg bg-fp-magenta-200 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">
              <Flag className="h-4 w-4" /> {busy ? 'Wird gesendet…' : 'Melden'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// Platzhalter fuer ausgeblendete/entfernte Beitraege (ueberall gleich formuliert)
export const MODERATION_TEXT = {
  hidden: 'Von mehreren Personen gemeldet – wird geprüft',
  removed: 'Von der Moderation entfernt',
};
