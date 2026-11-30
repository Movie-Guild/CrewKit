import React from 'react';
import { Link } from 'react-router';
import { Cookie } from 'lucide-react';

// Cookie-Richtlinie (2026-10-27, B13 Gesamtprüfung). Vorher stand hier eine zweite, veraltete Datenschutzerklärung
// („Stand: Januar 2026“) mit falschen Angaben (u. a. „IP-Adresse anonymisiert“, „ab 13 Jahren“, „Cookies werden beim
// Schließen des Browsers gelöscht“, Verantwortlicher ohne Namen). Jetzt: nur die tatsächlich gesetzten Cookies und
// Browser-Speicher -- alles andere steht EINMAL in der Datenschutzerklärung (/datenschutz).
// Pflege: Neuer Eintrag in localStorage/sessionStorage oder neues Cookie -> hier ergänzen (KI_REFERENZ § 5).
const COOKIES = [
  ['access_token_cookie', 'Anmeldung (verschlüsselt signiertes Token, für Skripte nicht lesbar)', 'bis 24 Stunden, wird bei Nutzung verlängert – höchstens 14 Tage ab dem Login (Admin-Konten: 1 Tag)'],
  ['csrf_access_token', 'Schutz vor gefälschten Anfragen fremder Seiten (CSRF)', 'wie das Anmelde-Cookie'],
];

const STORAGE = [
  ['cookie_consent', 'Speicher (dauerhaft)', 'Du hast diesen Hinweis geschlossen.'],
  ['crewkit_disclaimer_accepted', 'Speicher (dauerhaft)', 'Du hast den Beta-Hinweis bestätigt.'],
  ['ck_hidden_announcements', 'Speicher (dauerhaft)', 'Welche Ankündigungen du ausgeblendet hast.'],
  ['ck_install_prompt', 'Speicher (dauerhaft)', 'Wann der Hinweis „Als App installieren“ zuletzt kam.'],
  ['Entwürfe im Kontaktfenster', 'Speicher (dauerhaft)', 'Angefangene Nachricht je Empfänger:in, bis du sie sendest oder löschst.'],
  ['crewkit_session_log', 'Speicher (dauerhaft, letzte 3 Besuche)', 'Fehler-Protokoll (Seiten ohne persönliche Teile, Fehlermeldungen, Browser-Typ). Bleibt in deinem Browser – nur du kannst es im Profil herunterladen und uns bei Problemen schicken.'],
  ['ck_sid', 'Sitzung (endet mit dem Tab)', 'Zufällige Nummer für die anonyme Nutzungsstatistik, damit ein Besuch als einer zählt. Nicht mit deinem Konto verknüpft.'],
  ['crewkit:loginFrom', 'Sitzung (endet mit dem Tab)', 'Seite, auf die du nach dem Anmelden zurückkommst, wenn deine Sitzung abgelaufen war.'],
  ['ck_chunk_reload', 'Sitzung (endet mit dem Tab)', 'Technischer Merker: lädt die Seite nach einem Update einmal neu.'],
  ['App-Dateien (Service Worker)', 'Zwischenspeicher', 'Programm-Dateien der Seite und die Offline-Seite, damit CrewKit schneller lädt. Keine persönlichen Daten.'],
];

function Table({ head, rows, label }) {
  return (
    // tabIndex: breite Tabelle auf dem Handy auch per Tastatur seitlich scrollbar (B15)
    <div tabIndex={0} role="region" aria-label={label} className="overflow-x-auto rounded-lg border border-fp-cyan/20">
      <table className="w-full text-sm">
        <thead className="bg-fp-dark-100 text-left text-fp-silver/70">
          <tr>{head.map(h => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map(([name, ...rest]) => (
            <tr key={name} className="border-t border-fp-cyan/10 align-top">
              <td className="px-3 py-2 font-mono text-xs text-fp-cyan break-all">{name}</td>
              {rest.map((cell, i) => <td key={i} className="px-3 py-2 text-fp-silver/80">{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CookiesPolicyPage() {
  return (
    <div className="min-h-screen bg-fp-dark py-10 px-4">
      <div className="max-w-4xl mx-auto space-y-6 text-fp-silver">
        <div className="text-center">
          <Cookie className="mx-auto mb-3 w-12 h-12 text-fp-cyan" />
          <h1 className="text-3xl font-bold">Cookies und Speicher im Browser</h1>
          <p className="mt-2 text-sm text-fp-silver/60">Stand: 27. Oktober 2026</p>
        </div>

        <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-5 space-y-3">
          <p className="text-sm text-fp-silver/80">
            CrewKit setzt <strong>nur technisch notwendige Cookies</strong> für die Anmeldung. Es gibt keine Werbe-, Tracking- oder
            Analyse-Cookies und keine Cookies von Drittanbietern. Deshalb fragen wir nicht nach einer Einwilligung
            (§ 25 Abs. 2 TDDDG); der Hinweis unten auf der Seite informiert nur.
          </p>
          <Table label="Tabelle Cookies" head={['Cookie', 'Wofür', 'Wie lange']} rows={COOKIES} />
        </section>

        <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-5 space-y-3">
          <h2 className="text-xl font-semibold">Speicher in deinem Browser</h2>
          <p className="text-sm text-fp-silver/80">
            Einige Einstellungen merkt sich dein Browser selbst (localStorage/sessionStorage). Diese Daten bleiben auf deinem
            Gerät und gehen nicht an uns – Ausnahme: die zufällige Statistik-Nummer <code className="text-fp-cyan">ck_sid</code>.
            Du kannst alles jederzeit in den Browser-Einstellungen löschen; CrewKit funktioniert auch ohne.
          </p>
          <Table label="Tabelle Speicher im Browser" head={['Name', 'Art', 'Wofür']} rows={STORAGE} />
        </section>

        <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-5 text-sm text-fp-silver/80">
          Welche Daten wir sonst verarbeiten, wie lange und mit welchen Diensten (z. B. Kartenkacheln, Hosting), steht in der{' '}
          <Link to="/datenschutz" className="text-fp-cyan underline">Datenschutzerklärung</Link>.
        </section>
      </div>
    </div>
  );
}

export default CookiesPolicyPage;
export { CookiesPolicyPage as PrivacyPolicyPage };
