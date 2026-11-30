import { useNavigate } from 'react-router';
import { MapPin, Home, Mail, Phone, Car, Settings, Eye } from 'lucide-react';
import VisibilityHint from './VisibilityHint';

// Kontaktdaten auf dem EIGENEN Profil (UserProfile.jsx / OwnerDisplay.jsx): zeigt alles
// ungeschwaerzt und daneben, wer das jeweilige Feld ausser dir sehen kann. Die Stufen
// setzt das Backend in core/privacy.py (redact_contact_fields) tatsaechlich durch --
// dieses Etikett beschreibt also genau das, was andere wirklich bekommen:
//   - Stadt/Bundesland: immer sichtbar (grober Standort, wird nie geschwaerzt)
//   - Strasse + PLZ:    address_visibility
//   - E-Mail / Telefon: email_visibility / phone_visibility
//   - Auto/Fuehrerschein: mobility_visibility
// canEdit=false z.B. wenn man als verknuepfter Anbieter-Account das Nutzer-Profil
// ansieht -- "Mein Profil" im Dashboard wuerde dann das ANDERE Konto bearbeiten.
// Zweizeilig (oben Feld + Etikett, darunter der Wert) -- passt auf dem Handy und in die
// schmale Seitenspalte von OwnerDisplay.jsx, ohne dass Werte zeichenweise umbrechen.
function Row({ icon: Icon, label, value, level }) {
  return (
    <div className="py-2 border-b border-fp-cyan/10 last:border-b-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-2 text-fp-silver/60">
          <Icon className="w-4 h-4" /> {label}
        </span>
        <VisibilityHint level={level} />
      </div>
      <div className={`mt-0.5 pl-6 break-words ${value ? 'text-fp-silver' : 'text-fp-silver/55 italic'}`}>
        {value || 'nicht angegeben'}
      </div>
    </div>
  );
}

const yesNo = (v) => (v ? 'ja' : 'nein');

export default function OwnContactOverview({ person, canEdit = true }) {
  const navigate = useNavigate();
  if (!person) return null;
  const region = [person.city, person.state].filter(Boolean).join(', ');
  const street = [person.address, person.address_line_2, person.postal_code].filter(Boolean).join(', ');
  const mobility = `Auto: ${yesNo(person.has_car)} · Führerschein: ${yesNo(person.has_drivers_license)}`;

  return (
    <div className="mt-4 p-4 bg-fp-dark rounded-lg border border-fp-cyan/20 text-sm text-left">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
        <h2 className="text-fp-silver font-semibold flex items-center gap-2">
          <Eye className="w-4 h-4 text-fp-cyan" /> Deine Kontaktdaten – wer sieht was?
        </h2>
        {canEdit && (
          <button
            onClick={() => navigate('/dashboard', { state: { view: 'Account Settings' } })}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-fp-dark-50 border border-fp-cyan/20 text-fp-silver rounded-lg hover:border-fp-cyan/40 transition-colors"
          >
            <Settings className="w-3.5 h-3.5" /> Sichtbarkeit ändern
          </button>
        )}
      </div>
      <p className="text-fp-silver/60 text-xs mb-2">
        Diese Übersicht siehst nur du. Rechts steht jeweils, wer das Feld außer dir sehen kann.
      </p>
      <Row icon={MapPin} label="Stadt" value={region} level="public" />
      <Row icon={Home} label="Straße & PLZ" value={street} level={person.address_visibility} />
      <Row icon={Mail} label="E-Mail" value={person.email} level={person.email_visibility} />
      <Row icon={Phone} label="Telefon" value={person.phone} level={person.phone_visibility} />
      <Row icon={Car} label="Mobilität" value={mobility} level={person.mobility_visibility} />
    </div>
  );
}
