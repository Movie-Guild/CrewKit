import { getPrivacyLevel } from '../data/privacyLevels';

// Nur auf dem EIGENEN Profil: kleines Etikett neben einem Kontaktfeld, das sagt, wer
// dieses Feld AUSSER DIR sehen kann (Entscheidung 2026-09-30: das eigene Profil zeigt
// alles ungeschwaerzt, dafuer muss klar sein, was davon nach aussen geht).
// Fehlt die Einstellung, gilt wie im Backend (redact_contact_fields) 'collaborators'.
const AUDIENCE = {
  private: 'nur du',
  collaborators: 'Kollaborateure',
  members: 'alle eingeloggten Mitglieder',
  public: 'alle, auch ohne Konto',
};

// Volle Klassennamen statt `text-${color}` -- Tailwind erkennt nur ausgeschriebene Klassen.
const STYLE = {
  private: 'text-fp-silver/60 border-fp-silver/20 bg-fp-silver/5',
  collaborators: 'text-fp-amber border-fp-amber/30 bg-fp-amber/10',
  members: 'text-fp-cyan border-fp-cyan/30 bg-fp-cyan/10',
  public: 'text-fp-magenta-50 border-fp-magenta/30 bg-fp-magenta/10',
};

export default function VisibilityHint({ level }) {
  const info = getPrivacyLevel(level);
  const Icon = info.icon;
  return (
    <span
      title={`Sichtbar für: ${info.personDescription || info.description}`}
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-xs whitespace-nowrap ${STYLE[info.value]}`}
    >
      <Icon className="w-3 h-3" />
      {AUDIENCE[info.value]}
    </span>
  );
}
