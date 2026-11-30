import React from 'react';
import { Link } from 'react-router';
import GuestPreview from './GuestPreview';
import { Camera, MapPin, Users, Clapperboard, ShieldCheck, Building2, ArrowRight, Film, BookOpen, UserCheck } from 'lucide-react';

// Startseite fuer Gaeste (2026-10-28, Vorschlag A, CREWKIT_PROJEKTAUFBAU.md 28.25): ohne Inhalte der Nutzer:innen,
// damit Google sie lesen darf (robots.txt "Allow: /$", nginx X-Robots-Tag). Angemeldete sehen weiter HomePage.
// Links auf /leihen und /ratgeber sind normale <a>: diese Seiten liefert der Server, nicht React.

const OFFERS = [
  { icon: Camera, title: 'Technik leihen', to: '/equipment',
    text: 'Kamera, Objektive, Licht, Ton, Gimbal, Kostüme und Requisiten – von Leuten in deiner Nähe, für deine Drehtage.' },
  { icon: MapPin, title: 'Drehorte und Studios', to: '/locations',
    text: 'Private Orte, Studios und frei zugängliche Community-Drehorte. Die genaue Adresse privater Orte siehst du erst nach einer Zusage.' },
  { icon: Users, title: 'Crew finden', to: '/people',
    text: 'Leute für Kamera, Ton, Licht, Schnitt oder Schauspiel. Im Profil steht, wer was kann und schon gemacht hat. Die Crew-Liste sehen angemeldete Mitglieder.' },
  { icon: Clapperboard, title: 'Projekte planen', to: '/projects',
    text: 'Drehtage, Drehorte, Crew, Technik, Kosten und Dispo an einem Ort – mit Team-Chat und Aufgaben.' },
];

const STEPS = [
  ['Anfrage', 'Du suchst dir ein Angebot und fragst für deine Drehtage an. Die verleihende Person entscheidet.'],
  ['Übergabe', 'Nach der Zusage klärt ihr Ort und Uhrzeit im Chat. Bei der Übergabe haltet ihr den Zustand mit Fotos fest.'],
  ['Rückgabe', 'Wieder Fotos, dann bestätigt ihr beide. Danach bewertet ihr euch gegenseitig.'],
];

const SAFETY = [
  'Fotos bei Übergabe und Rückgabe – gibt es später einen Schaden, sind sie der Nachweis.',
  'Bewertungen nach jeder Ausleihe. Kurzfristige Absagen zählen in die Zuverlässigkeit.',
  'Genaue Adressen erst nach einer Zusage. Telefonnummer und E-Mail nur, wenn du sie freigibst.',
  'Kaution: Wir schlagen eine Höhe vor, ihr klärt sie direkt miteinander.',
  'Unter 18 nur mit Zustimmung der Eltern.',
  'Eine Versicherung für Ausleihen gibt es noch nicht. Sprecht den Wert vorher ab.',
];

const CITIES = [['Düsseldorf', '/leihen/duesseldorf'], ['Köln', '/leihen/koeln']];

// Ratgeber (server/content/ratgeber, nur freigegebene): feste Links, damit Google sie von der Startseite aus findet
// (die API darf Google nicht lesen). Neuer freigegebener Ratgeber -> hier ergaenzen; tools/seo_check.py prueft die Pfade.
// Vorschaubild = eine Zeichnung aus dem Ratgeber (server/content/ratgeber/bilder, Kopf "bild:")
const GUIDES = [
  ['/ratgeber/ton-zuerst', 'Ton zuerst', 'Welches Mikro, welcher Stecker, welcher Pegel.', 'ton-abstand.svg'],
  ['/ratgeber/erster-dreh-mit-dem-handy', 'Erster Dreh mit dem Handy', 'Vier Werte festhalten, Fenster-Licht, ruhige Kamera.', 'handy-feste-werte.svg'],
  ['/ratgeber/licht-mit-wenig-mitteln', 'Licht mit wenig Mitteln', 'Fenster, Reflektor, eine Lampe – Richtung, Größe, Farbe.', 'licht-dreipunkt.svg'],
  ['/ratgeber/drehplan-wie-lange-dauert-was', 'Drehplan: Wie lange dauert was?', 'Einstellungen zählen, Zeitfresser erkennen, Puffer planen.', 'drehtag-ablauf.svg'],
  ['/ratgeber/leihen-ohne-aerger', 'Leihen ohne Ärger', 'Übergabe, Rückgabe und was bei einem Schaden passiert.', 'ausleihe-ablauf.svg'],
  ['/ratgeber/apps-kamera-gimbal-ton-licht', 'Welche App steuert was?', 'Kamera, Gimbal, Funk und Licht vom Handy aus.', 'app-landkarte.svg'],
];

function GuestLanding() {
  return (
    <div className="min-h-screen bg-fp-dark text-fp-silver">
      {/* Kopf */}
      <section className="bg-gradient-to-b from-fp-dark-100 to-fp-dark px-4 pt-8 pb-10 md:pt-16 md:pb-16">
        <div className="max-w-4xl mx-auto text-center">
          <p className="ck-pixelschrift text-sm font-semibold tracking-wide text-fp-amber mb-3">CrewKit · Beta</p>
          <h1 className="ck-pixelschrift text-3xl md:text-5xl font-bold leading-tight text-fp-silver">
            Film-Equipment leihen, Crew finden, gemeinsam drehen
          </h1>
          <p className="mt-4 text-base md:text-xl text-fp-silver/80 max-w-2xl mx-auto">
            Für alle, die Filme machen – in der Schule, an der Uni oder einfach so. Leute aus der Community verleihen
            sich Technik und Drehorte und finden die Crew für das nächste Projekt.
          </p>
          <div className="mt-7 flex flex-col sm:flex-row items-center justify-center gap-3">
            <Link to="/equipment"
              className="w-full sm:w-auto px-7 py-3 rounded-lg bg-gradient-to-r from-fp-amber to-fp-amber-200 text-fp-dark font-semibold hover:shadow-lg transition-all">
              Angebote entdecken
            </Link>
            <Link to="/signup"
              className="w-full sm:w-auto px-7 py-3 rounded-lg border border-fp-cyan text-fp-cyan font-semibold hover:bg-fp-cyan hover:text-fp-dark transition-all">
              Kostenlos mitmachen
            </Link>
          </div>
          <p className="mt-4 text-sm text-fp-silver/60">Kostenlos in der Beta · ohne Werbe-Tracking · Server in Deutschland</p>
        </div>
      </section>

      {/* Wer ist schon dabei? (nur freiwillig Eingeschaltete, erscheint nur mit Eintraegen) */}
      <GuestPreview />

      {/* Was du hier findest */}
      <section className="px-4 py-8 md:py-14">
        <div className="max-w-6xl mx-auto">
          <h2 className="ck-pixelschrift text-2xl md:text-3xl font-bold text-fp-silver mb-5 md:mb-8">Was du hier findest</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 md:gap-4">
            {OFFERS.map(({ icon: Icon, title, text, to }) => (
              <Link key={title} to={to}
                className="group block rounded-lg bg-fp-dark-50 border border-fp-cyan/20 p-4 md:p-5 hover:border-fp-amber transition-colors">
                <Icon className="w-7 h-7 text-fp-cyan mb-3" aria-hidden="true" />
                <h3 className="text-lg font-semibold text-fp-silver flex items-center gap-1">
                  {title}
                  <ArrowRight className="w-4 h-4 opacity-0 group-hover:opacity-100 transition-opacity" aria-hidden="true" />
                </h3>
                <p className="mt-1 text-sm text-fp-silver/75 leading-relaxed">{text}</p>
              </Link>
            ))}
          </div>
          {/* Nicht jeder will an Fremde verleihen (2026-11-07): Equipment zeigen und selbst mitbringen ist ein eigener Weg */}
          <div className="mt-4 md:mt-6 flex items-start gap-3 rounded-lg border border-fp-amber/30 bg-fp-amber/10 p-4 md:p-5">
            <UserCheck className="w-6 h-6 flex-shrink-0 text-fp-amber" aria-hidden="true" />
            <div>
              <h3 className="text-lg font-semibold text-fp-silver">Du musst nichts verleihen</h3>
              <p className="mt-1 text-sm text-fp-silver/80 leading-relaxed">
                Bring deine Technik selbst mit zum Dreh. Projekte finden dich samt Kamera, Ton oder Licht – du gibst nichts aus der Hand.
                Verleihen kannst du später immer noch.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Ablauf */}
      <section className="bg-fp-dark-100 px-4 py-8 md:py-14">
        <div className="max-w-6xl mx-auto">
          <h2 className="ck-pixelschrift text-2xl md:text-3xl font-bold text-fp-silver mb-5 md:mb-8">So läuft eine Ausleihe</h2>
          <ol className="grid grid-cols-1 md:grid-cols-3 gap-3 md:gap-4">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="rounded-lg bg-fp-dark-50 border border-fp-cyan/20 p-4 md:p-5">
                <span className="inline-flex w-8 h-8 items-center justify-center rounded-full bg-fp-cyan text-fp-dark font-bold mb-3" aria-hidden="true">{i + 1}</span>
                <h3 className="text-lg font-semibold text-fp-silver">{title}</h3>
                <p className="mt-1 text-sm text-fp-silver/75 leading-relaxed">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Schutz */}
      <section className="px-4 py-8 md:py-14">
        <div className="max-w-4xl mx-auto">
          <h2 className="ck-pixelschrift text-2xl md:text-3xl font-bold text-fp-silver mb-5 flex items-center gap-2">
            <ShieldCheck className="w-7 h-7 text-fp-amber" aria-hidden="true" /> Was dich schützt
          </h2>
          <ul className="space-y-2">
            {SAFETY.map(line => (
              <li key={line} className="flex gap-2 text-fp-silver/85 leading-relaxed">
                <span className="text-fp-cyan" aria-hidden="true">•</span><span>{line}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* Ratgeber */}
      <section className="bg-fp-dark-100 px-4 py-8 md:py-14">
        <div className="max-w-6xl mx-auto">
          <h2 className="ck-pixelschrift text-2xl md:text-3xl font-bold text-fp-silver mb-2 flex items-center gap-2">
            <BookOpen className="w-7 h-7 text-fp-amber" aria-hidden="true" /> Ratgeber
          </h2>
          <p className="text-fp-silver/75 mb-5 md:mb-8">Was du am Set brauchst – mit Zeichnungen und einem Schalter für dein Niveau.</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 md:gap-4">
            {GUIDES.map(([href, title, text, image]) => (
              <a key={href} href={href}
                className="block overflow-hidden rounded-lg bg-fp-dark-50 border border-fp-cyan/20 hover:border-fp-amber transition-colors">
                <img src={`/ratgeber/bilder/${image}`} alt="" loading="lazy" className="block w-full aspect-video object-cover object-top bg-fp-dark-100" />
                <div className="p-4">
                  <h3 className="text-lg font-semibold text-fp-silver">{title}</h3>
                  <p className="mt-1 text-sm text-fp-silver/75 leading-relaxed">{text}</p>
                </div>
              </a>
            ))}
          </div>
          <a href="/ratgeber" className="mt-4 inline-block text-sm text-fp-cyan underline underline-offset-2">Alle Ratgeber</a>
        </div>
      </section>

      {/* Institutionen, Staedte, Filme */}
      <section className="px-4 py-8 md:py-14">
        <div className="max-w-6xl mx-auto grid grid-cols-1 md:grid-cols-3 gap-3 md:gap-4">
          <div className="rounded-lg bg-fp-dark-50 border border-fp-cyan/20 p-4 md:p-5">
            <h2 className="ck-pixelschrift text-lg font-semibold text-fp-silver flex items-center gap-2">
              <Building2 className="w-5 h-5 text-fp-cyan" aria-hidden="true" /> Für Schulen, Hochschulen und Vereine
            </h2>
            <p className="mt-2 text-sm text-fp-silver/75 leading-relaxed">
              Verwaltet euren Technik-Verleih über CrewKit: nur für eure Mitglieder, mit eigenen Regeln, Anfragen und
              Übergabe-Fotos.
            </p>
            <Link to="/institutionen" className="mt-3 inline-block text-sm text-fp-cyan underline underline-offset-2">Institutionen ansehen</Link>
          </div>
          <div className="rounded-lg bg-fp-dark-50 border border-fp-cyan/20 p-4 md:p-5">
            <h2 className="ck-pixelschrift text-lg font-semibold text-fp-silver flex items-center gap-2">
              <MapPin className="w-5 h-5 text-fp-cyan" aria-hidden="true" /> In deiner Stadt
            </h2>
            <p className="mt-2 text-sm text-fp-silver/75 leading-relaxed">
              CrewKit startet in NRW. Weitere Städte kommen dazu, sobald dort Leute mitmachen.
            </p>
            <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {CITIES.map(([name, href]) => (
                <a key={href} href={href} className="text-fp-cyan underline underline-offset-2">Film-Equipment in {name}</a>
              ))}
              <a href="/leihen" className="text-fp-cyan underline underline-offset-2">Alle Städte</a>
            </p>
          </div>
          <div className="rounded-lg bg-fp-dark-50 border border-fp-cyan/20 p-4 md:p-5">
            <h2 className="ck-pixelschrift text-lg font-semibold text-fp-silver flex items-center gap-2">
              <Film className="w-5 h-5 text-fp-cyan" aria-hidden="true" /> Gedreht mit CrewKit
            </h2>
            <p className="mt-2 text-sm text-fp-silver/75 leading-relaxed">
              Kurzfilme, Musikvideos und Dokus aus Projekten, die ihr Team oder ihre Technik hier gefunden haben.
            </p>
            <Link to="/gedreht" className="mt-3 inline-block text-sm text-fp-cyan underline underline-offset-2">Filme ansehen</Link>
          </div>
        </div>
      </section>

      {/* Daten */}
      <section className="bg-fp-dark-100 px-4 py-8 md:py-12">
        <div className="max-w-3xl mx-auto text-center">
          <p className="text-fp-silver/80 leading-relaxed">
            Anzeigen, Profile und Projekte sehen nur angemeldete Leute. Inhalte von Nutzer:innen geben wir nicht an
            Suchmaschinen oder KI-Firmen weiter.
          </p>
          <Link to="/signup"
            className="mt-6 inline-block px-8 py-3 rounded-lg bg-gradient-to-r from-fp-amber to-fp-amber-200 text-fp-dark font-semibold hover:shadow-lg transition-all">
            Kostenlos mitmachen
          </Link>
        </div>
      </section>
    </div>
  );
}

export default GuestLanding;
