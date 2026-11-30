import React from 'react'
import { Link } from 'react-router'
import { Shield, Database, Users, Globe, Lock, Mail, Eye, Trash2, Download, Server, CreditCard, MapPin, UserCheck } from 'lucide-react'
import PageToc from '../components/PageToc'
import { OPERATOR } from './operator'

function Datenschutz() {
    const lastUpdated = "6. November 2026"

    return (
        <div className="bg-fp-dark min-h-screen py-12">
            <div className="max-w-4xl mx-auto px-4">
                {/* Header */}
                <div className="text-center mb-12">
                    <div className="flex justify-center mb-4">
                        <Shield className="w-16 h-16 text-fp-cyan" />
                    </div>
                    <h1 className="text-3xl md:text-4xl font-bold text-fp-silver mb-4">Datenschutzerklärung</h1>
                    <p className="text-fp-silver/70">Zuletzt aktualisiert: {lastUpdated}</p>
                </div>

                {/* Content */}
                <div className="space-y-8">

                    {/* 1. Einleitung */}
                    {/* Handy: Inhaltsverzeichnis mit Sprunglinks (components/PageToc.jsx) */}
                    <PageToc />
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Database className="w-5 h-5 text-fp-cyan" />
                            1. Einleitung
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>
                                Willkommen bei <strong className="text-fp-cyan">CrewKit</strong>. Der Schutz deiner persönlichen Daten ist uns sehr wichtig.
                                Diese Datenschutzerklärung informiert dich darüber, welche Daten wir erheben, wie wir sie verwenden
                                und welche Rechte du hast.
                            </p>
                            <p>
                                CrewKit ist eine Community-Plattform für Amateur-Filmschaffende zum Verleihen von Equipment
                                und zur Vernetzung von Crew-Mitgliedern. Wir verarbeiten deine Daten gemäß der
                                <strong> Datenschutz-Grundverordnung (DSGVO)</strong> der Europäischen Union.
                            </p>
                        </div>
                    </section>

                    {/* 2. Verantwortlicher */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Users className="w-5 h-5 text-fp-cyan" />
                            2. Verantwortlicher
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>Verantwortlich für die Datenverarbeitung ist:</p>
                            <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                <p><strong>{OPERATOR.name}</strong></p>
                                <p className="text-fp-silver/70">{OPERATOR.street}, {OPERATOR.city}</p>
                                <p className="text-fp-silver/70">E-Mail: {OPERATOR.email}</p>
                            </div>
                        </div>
                    </section>

                    {/* 3. Welche Daten wir erheben */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Eye className="w-5 h-5 text-fp-cyan" />
                            3. Welche Daten wir erheben
                        </h2>
                        <div className="text-fp-silver/90 space-y-4">

                            <div>
                                <h3 className="font-semibold text-fp-amber mb-2">3.1 Registrierungsdaten</h3>
                                <ul className="list-disc list-inside space-y-1 text-fp-silver/80">
                                    <li>Vor- und Nachname</li>
                                    <li>E-Mail-Adresse</li>
                                    <li>Passwort (nur als Hash gespeichert – wir können es nicht lesen)</li>
                                    <li>Geburtsdatum</li>
                                    <li>Telefonnummer (optional)</li>
                                    <li>Profilbild (optional)</li>
                                </ul>
                            </div>

                            <div>
                                <h3 className="font-semibold text-fp-amber mb-2">3.2 Profildaten</h3>
                                <ul className="list-disc list-inside space-y-1 text-fp-silver/80">
                                    <li>Beruf / Rolle in der Filmbranche</li>
                                    <li>Biografie / Über mich</li>
                                    <li>Fähigkeiten und Skills</li>
                                    <li>Standort (Stadt, Bundesland, PLZ)</li>
                                    <li>Adresse (mit individueller Sichtbarkeitseinstellung)</li>
                                    <li>Website (optional)</li>
                                </ul>
                            </div>

                            <div>
                                <h3 className="font-semibold text-fp-amber mb-2">3.3 Equipment-Daten</h3>
                                <ul className="list-disc list-inside space-y-1 text-fp-silver/80">
                                    <li>Bezeichnung, Hersteller, Modell</li>
                                    <li>Beschreibung und Zustand</li>
                                    <li>Bilder des Equipments</li>
                                    <li>Standort des Equipments</li>
                                    <li>Verfügbarkeit und Konditionen</li>
                                </ul>
                            </div>

                            <div>
                                <h3 className="font-semibold text-fp-amber mb-2">3.4 Nutzungsdaten</h3>
                                <ul className="list-disc list-inside space-y-1 text-fp-silver/80">
                                    <li>Nachrichten zwischen Nutzern</li>
                                    <li>Nachrichten in Team-Chats von Projekten</li>
                                    <li>Meldungen (inkl. des mitgeschickten Ausschnitts) und Blockierungen – siehe Abschnitt 8</li>
                                    <li>Leihvereinbarungen und deren Status</li>
                                    <li>Bewertungen und Rezensionen</li>
                                    <li>Favoriten und gespeicherte Suchen (für Benachrichtigungen bei neuen Treffern)</li>
                                    <li>
                                        Projekte: Drehtage, Orte, Rollen, Aufgaben, Dispo (inkl. Notfallkontakt, verschlüsselt) und
                                        geteilte Kosten (Betrag, wer gezahlt hat) – sichtbar nur für das Team
                                    </li>
                                </ul>
                            </div>

                            <div>
                                <h3 className="font-semibold text-fp-amber mb-2">3.5 Technische Daten</h3>
                                <ul className="list-disc list-inside space-y-1 text-fp-silver/80">
                                    <li>Session-Cookies für Anmeldung</li>
                                    <li>Server-Logs (IP-Adresse, Zeitstempel)</li>
                                    <li>
                                        Zwei-Faktor-Anmeldung (wenn eingeschaltet, für Admins Pflicht): geheimer Schlüssel
                                        verschlüsselt, Wiederherstellungs-Codes nur als Prüfwert
                                    </li>
                                </ul>
                            </div>

                            <div>
                                <h3 className="font-semibold text-fp-amber mb-2">3.6 Institutionen (Hochschulen, Schulen, Vereine)</h3>
                                <ul className="list-disc list-inside space-y-1 text-fp-silver/80">
                                    <li>Bewerbung: Name, Art, Adresse und Website der Institution, deine Funktion und deine dienstliche E-Mail-Adresse (verschlüsselt gespeichert). Zweck: Prüfung und Einrichtung durch CrewKit-Admins. Bei Ablehnung die Begründung.</li>
                                    <li>Mitgliedschaft: Rolle und Status in der Institution; Admins der Institution sehen die Mitgliederliste mit Namen.</li>
                                    <li>Beitritt per E-Mail-Domain: deine bestätigte Adresse der Domain (verschlüsselt); die Institution sieht nur die Domain, nicht die Adresse. Bestätigung jährlich neu.</li>
                                </ul>
                            </div>
                        </div>
                    </section>

                    {/* 4. Zweck der Datenverarbeitung */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Server className="w-5 h-5 text-fp-cyan" />
                            4. Zweck der Datenverarbeitung
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>Wir verarbeiten deine Daten für folgende Zwecke:</p>
                            <ul className="space-y-2">
                                <li className="flex items-start gap-2">
                                    <span className="text-fp-cyan mt-1">•</span>
                                    <span><strong>Bereitstellung der Plattform:</strong> Registrierung, Anmeldung, Profilverwaltung</span>
                                </li>
                                <li className="flex items-start gap-2">
                                    <span className="text-fp-cyan mt-1">•</span>
                                    <span><strong>Equipment-Verleih:</strong> Erstellung und Anzeige von Equipment-Inseraten</span>
                                </li>
                                <li className="flex items-start gap-2">
                                    <span className="text-fp-cyan mt-1">•</span>
                                    <span><strong>Kommunikation:</strong> Nachrichtenaustausch zwischen Nutzern</span>
                                </li>
                                <li className="flex items-start gap-2">
                                    <span className="text-fp-cyan mt-1">•</span>
                                    <span><strong>Crew-Matching:</strong> Auffinden von passenden Crew-Mitgliedern basierend auf Skills und Standort</span>
                                </li>
                                <li className="flex items-start gap-2">
                                    <span className="text-fp-cyan mt-1">•</span>
                                    <span><strong>Vertrauensbildung:</strong> Bewertungssystem und Nutzerrezensionen</span>
                                </li>
                                <li className="flex items-start gap-2">
                                    <span className="text-fp-cyan mt-1">•</span>
                                    <span><strong>Sicherheit:</strong> Schutz vor Missbrauch und Betrug</span>
                                </li>
                            </ul>
                        </div>
                    </section>

                    {/* 5. Rechtsgrundlagen */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Lock className="w-5 h-5 text-fp-cyan" />
                            5. Rechtsgrundlagen (Art. 6 DSGVO)
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <ul className="space-y-3">
                                <li>
                                    <strong className="text-fp-amber">Art. 6 Abs. 1 lit. b DSGVO (Vertragserfüllung):</strong>
                                    <p className="text-fp-silver/70 mt-1">Verarbeitung zur Erfüllung des Nutzungsvertrags (Registrierung, Equipment-Verleih, Messaging)</p>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Art. 6 Abs. 1 lit. a DSGVO (Einwilligung):</strong>
                                    <p className="text-fp-silver/70 mt-1">Für optionale Angaben wie Profilbild, Bio und öffentlich sichtbare Informationen</p>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Art. 6 Abs. 1 lit. f DSGVO (Berechtigtes Interesse):</strong>
                                    <p className="text-fp-silver/70 mt-1">Für technisch notwendige Verarbeitung wie Server-Logs und Session-Management</p>
                                </li>
                            </ul>
                        </div>
                    </section>

                    {/* 6. Drittanbieter */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Globe className="w-5 h-5 text-fp-cyan" />
                            6. Drittanbieter und Datenübermittlung
                        </h2>
                        <div className="text-fp-silver/90 space-y-4">
                            <p>Wir nutzen folgende Drittanbieter-Dienste:</p>

                            <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                    <CreditCard className="w-4 h-4" />
                                    Stripe (Zahlungsabwicklung)
                                </h3>
                                <p className="text-fp-silver/70 text-sm">
                                    Für zukünftige Zahlungsfunktionen nutzen wir Stripe, Inc. Stripe verarbeitet Zahlungsdaten
                                    gemäß ihrer eigenen Datenschutzerklärung. Stripe ist nach dem EU-US Data Privacy Framework zertifiziert.
                                </p>
                                <a href="https://stripe.com/de/privacy" target="_blank" rel="noopener noreferrer"
                                   className="text-fp-cyan text-sm hover:underline">→ Stripe Datenschutzerklärung</a>
                            </div>

                            <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                    <Database className="w-4 h-4" />
                                    Bildspeicherung (auf unserem eigenen Server)
                                </h3>
                                <p className="text-fp-silver/70 text-sm">
                                    Hochgeladene Bilder (Profil, Equipment, Projekte) werden ausschließlich auf
                                    unserem eigenen Server gespeichert und von dort ausgeliefert. Es sind keine
                                    externen Cloud-Anbieter (z.&nbsp;B. Google, Firebase, AWS) beteiligt und es
                                    findet kein Tracking statt.
                                </p>
                            </div>

                            <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                    <Database className="w-4 h-4" />
                                    Hosting (dein Anbieter)
                                </h3>
                                <p className="text-fp-silver/70 text-sm">
                                    Dieser "eigene Server" ist ein bei einem Hosting-Anbieter (Name und Anschrift) gemieteter Server (Auftragsverarbeitung gemäß
                                    Art.&nbsp;28 DSGVO). Der Anbieter hat dabei technisch Zugriff auf die Serverinfrastruktur,
                                    verarbeitet die dort gespeicherten Daten aber ausschließlich in unserem Auftrag
                                    und nach unseren Weisungen, nicht für eigene Zwecke. Mit dem Anbieter besteht ein
                                    Auftragsverarbeitungsvertrag (AVV).
                                </p>
                                <a href="https://example.org/datenschutz" target="_blank" rel="noopener noreferrer"
                                   className="text-fp-cyan text-sm hover:underline">→ Datenschutzerklärung des Anbieters</a>
                            </div>

                            <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                    <Shield className="w-4 h-4" />
                                    Angriffsabwehr (CrowdSec)
                                </h3>
                                <p className="text-fp-silver/70 text-sm">
                                    Zum Schutz vor Angriffen (z.&nbsp;B. automatisiertes Passwort-Raten,
                                    Schwachstellen-Scans oder Überlastungsversuche) wertet die Open-Source-Software
                                    CrowdSec auf unserem eigenen Server die Server-Logs automatisiert aus. Erkennt sie
                                    ein Angriffsmuster, wird die betreffende IP-Adresse vorübergehend gesperrt.
                                    Nur in diesem Fall werden IP-Adresse, Zeitpunkt und Art des erkannten Angriffs an
                                    die CrowdSec SAS (Paris, Frankreich) übermittelt, die daraus eine gemeinsame
                                    Sperrliste bekannter Angreifer-Adressen erstellt; diese Liste nutzen wir
                                    umgekehrt ebenfalls. Für normale Besucher findet keine Übermittlung statt.
                                    Rechtsgrundlage ist unser berechtigtes Interesse an der Sicherheit der Plattform
                                    (Art.&nbsp;6 Abs.&nbsp;1 lit.&nbsp;f DSGVO).
                                </p>
                                <a href="https://www.crowdsec.net/privacy-policy" target="_blank" rel="noopener noreferrer"
                                   className="text-fp-cyan text-sm hover:underline">→ CrowdSec Datenschutzerklärung</a>
                            </div>

                            <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                    <MapPin className="w-4 h-4" />
                                    Karte, Ortssuche und Postleitzahlen
                                </h3>
                                <p className="text-fp-silver/70 text-sm">
                                    Wenn du eine Karte siehst, lädt dein Browser die Kartenbilder (Kacheln) von <strong>unserem Server</strong>.
                                    Der holt sie bei tile.openstreetmap.de (FOSSGIS e.V., Server in Deutschland) und merkt sie sich bis zu
                                    14 Tage. Dorthin gehen nur der Kartenausschnitt (Zoomstufe und Kachel-Nummer) – nicht deine
                                    IP-Adresse, kein Cookie, keine Angabe zu dir. Für die Ortssuche (Straßen-Vorschläge, Adresse → Punkt auf
                                    der Karte, „Postleitzahl → Ort“) fragt <strong>unser Server</strong> bei Nominatim der
                                    OpenStreetMap Foundation bzw. der OpenPLZ API der STÜBER SYSTEMS GmbH nach. Dorthin gehen nur
                                    der Suchtext bzw. die Postleitzahl – nicht deine IP-Adresse, kein Konto, kein Cookie. Treffer
                                    merkt sich unser Server bis zu 30 Tage im Arbeitsspeicher, ohne Bezug zu dir. Straßen-Vorschläge
                                    gibt es nur für angemeldete Personen und erst, wenn du auf „Suchen“ tippst. Die Dienste setzen
                                    keine Tracking-Cookies. Rechtsgrundlage: Art. 6 Abs. 1 lit. f DSGVO (Karte und Ortssuche sind für
                                    Anzeigen mit Standort nötig).
                                </p>
                                <a href="https://openstreetmap.de/impressum/datenschutz/" target="_blank" rel="noopener noreferrer"
                                   className="text-fp-cyan text-sm hover:underline">→ Datenschutz openstreetmap.de (FOSSGIS)</a>{' '}
                                <a href="https://wiki.osmfoundation.org/wiki/Privacy_Policy" target="_blank" rel="noopener noreferrer"
                                   className="text-fp-cyan text-sm hover:underline">→ OpenStreetMap Foundation</a>{' '}
                                <a href="https://legal.stueber.de/privacy.php" target="_blank" rel="noopener noreferrer"
                                   className="text-fp-cyan text-sm hover:underline">→ OpenPLZ API</a>
                            </div>

                            <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                    <Lock className="w-4 h-4" />
                                    KI-Unterstützung bei Entwicklung &amp; Betrieb
                                </h3>
                                <p className="text-fp-silver/70 text-sm">
                                    Diese Plattform wird mit Unterstützung von Claude (einem KI-Assistenten von
                                    Anthropic) entwickelt und gewartet — u.&nbsp;a. für Programmierung, Fehlerbehebung
                                    und technische Infrastruktur-Aufgaben. Bis September 2026 hatte Claude dafür
                                    technischen Zugriff auf den Server, danach ein eingeschränktes Lesekonto.
                                </p>
                                <p className="text-fp-silver/70 text-sm mt-2">
                                    Seit dem 27. Oktober 2026 hat Claude <strong>keinen</strong> Zugang mehr zum Server und
                                    keinen zu euren Daten: Claude arbeitet nur am Quellcode und mit erfundenen Testdaten auf
                                    dem Rechner des Betreibers. Änderungen gehen erst nach Freigabe durch den Betreiber über
                                    eine automatisierte, protokollierte Deploy-Pipeline auf den Server.
                                    Telefonnummer, Geburtsdatum, genaue Adresse, E-Mail-Adresse, private
                                    Nachrichten und Team-Chats sind zusätzlich direkt in der Datenbank verschlüsselt gespeichert:
                                    selbst bei technischem Zugriff auf die Datenbank-Datei sind diese Felder ohne
                                    den separat verwahrten Schlüssel nicht lesbar.
                                </p>
                                <a href="https://www.anthropic.com/legal/privacy" target="_blank" rel="noopener noreferrer"
                                   className="text-fp-cyan text-sm hover:underline">→ Datenschutzerklärung von Anthropic</a>
                            </div>

                            <div className="p-4 bg-fp-dark rounded-lg border border-fp-cyan/30">
                                <p className="text-fp-cyan font-semibold mb-2">Bewusster Verzicht auf Tracking:</p>
                                <p className="text-fp-silver/70 text-sm">
                                    Wir verzichten bewusst auf Google Analytics, Facebook Pixel und ähnliche Tracking-Dienste.
                                    Wir verwenden keine Drittanbieter-Cookies außer für die oben genannten technisch notwendigen Dienste.
                                </p>
                            </div>
                        </div>
                    </section>

                    {/* 7. Datenschutz-Einstellungen */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Eye className="w-5 h-5 text-fp-cyan" />
                            7. Deine Datenschutz-Einstellungen
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>
                                Du hast die volle Kontrolle über die Sichtbarkeit deiner sensiblen Daten.
                                In deinem Profil kannst du für folgende Felder einstellen, wer sie sehen darf:
                            </p>
                            <ul className="space-y-2">
                                <li className="flex items-center gap-2">
                                    <Globe className="w-4 h-4 text-fp-cyan" />
                                    <strong>Alle:</strong> Öffentlich für alle Besucher sichtbar
                                </li>
                                <li className="flex items-center gap-2">
                                    <UserCheck className="w-4 h-4 text-fp-cyan" />
                                    <strong>Mitglieder:</strong> Für alle eingeloggten CrewKit-Nutzer:innen
                                </li>
                                <li className="flex items-start gap-2">
                                    <Users className="w-4 h-4 text-fp-amber mt-1 flex-shrink-0" />
                                    <span>
                                        <strong>Kollaborateure:</strong> Für Personen, mit denen du dich gegenseitig
                                        als Kollaborateur:in bestätigt hast (Anfrage und Annahme, jederzeit von beiden
                                        Seiten beendbar) – und automatisch, nur solange ein gemeinsames Projekt läuft,
                                        für dessen Ersteller:in, Admins und Mitglieder mit Bearbeitungsrecht. Endet das
                                        Projekt oder trittst du aus, entfällt diese automatische Freigabe sofort.
                                    </span>
                                </li>
                                <li className="flex items-center gap-2">
                                    <Lock className="w-4 h-4 text-fp-silver/60" />
                                    <strong>Niemand:</strong> Nur für dich selbst sichtbar
                                </li>
                            </ul>
                            <p className="text-fp-silver/70 text-sm mt-4">
                                Diese Einstellungen gelten für: Telefonnummer, E-Mail-Adresse, genaue Adresse
                                (Straße und Postleitzahl) sowie Auto/Führerschein. Deine Stadt ist für alle sichtbar.
                            </p>
                            <p className="text-fp-silver/70 text-sm">
                                Auf deinem Profil zeigen wir außerdem eingeloggten Mitgliedern, an wie vielen Projekten
                                und Drehtagen du auf CrewKit mitgewirkt hast und mit wie vielen Personen (nur Zahlen,
                                keine Projekt-Inhalte). Wer mit dir in einem Projekt ist, sieht auf deinem Profil den
                                Hinweis „Ihr habt bereits zusammengearbeitet“ mit den gemeinsamen Projekten
                                (Art. 6 Abs. 1 lit. b DSGVO – Vernetzung ist Kern der Plattform).
                            </p>
                            <p className="text-fp-silver/70 text-sm">
                                <strong>Hinweis „länger nicht angemeldet“:</strong> Eingeloggte Mitglieder sehen bei Profilen, Anzeigen, in der
                                Personen-Suche fürs Team und im Anfrage-Fenster einen Hinweis, wenn sich eine Person seit über 4, 6, 12 oder 24 Monaten
                                nicht angemeldet hat (wer sich noch nie angemeldet hat, zählt ab dem Tag, an dem die E-Mail-Adresse bestätigt
                                wurde). Gezeigt wird nur diese grobe Stufe, nie das Datum, und nur Eingeloggten, nicht Gästen. Der
                                Hinweis zählt für die ganze Person (Nutzer- und Anbieter-Konto zusammen). So lässt sich besser einschätzen, ob eine
                                Anfrage oder Einladung beantwortet wird (Art. 6 Abs. 1 lit. f DSGVO – berechtigtes Interesse an funktionierenden
                                Anfragen; du kannst nach Art. 21 DSGVO widersprechen, schreib uns dazu).
                            </p>
                            <p>
                                <strong>Vorschau für Gäste (freiwillig):</strong> Wenn du es im Profil einschaltest („In der Vorschau für Gäste
                                auf der Startseite zeigen“), sehen Besucher ohne Konto eine Karte mit deinem Vornamen, dem ersten Buchstaben deines
                                Nachnamens, Beruf, Stadt, bis zu drei Fähigkeiten und deinem Profilfoto. Nur Erwachsene. Standard: aus. Wir speichern, seit
                                wann du eingewilligt hast. Du kannst jederzeit widerrufen (Schalter ausschalten, wirkt nach spätestens einer Minute).
                                Suchmaschinen und KI-Dienste bekommen diese Angaben nicht. Rechtsgrundlage: Einwilligung, Art. 6 Abs. 1 lit. a DSGVO.
                            </p>
                            <p>
                                <strong>Kalender-Link „Meine Drehtage“ (freiwillig):</strong> Wenn du im Profil einen Kalender-Link erstellst, enthält
                                er die Drehtage der Projekte, in denen du im Team bist: Projekt, Tag, Uhrzeit, Treffpunkt bzw. Drehort mit Stadt und
                                einen Link zur Dispo (die nur mit Anmeldung aufgeht) – keine Namen, keine Notfallkontakte, keine Notizen. Wir speichern nur
                                einen Prüfwert des Links (nicht den Link selbst) sowie, wann er erstellt und zuletzt abgerufen wurde. Wer den Link kennt,
                                sieht diese Termine; gib ihn nicht weiter. Kalender-Dienste (z.&nbsp;B. Google, Apple) rufen den Link auf ihren eigenen
                                Servern ab und speichern die Termine dort – das entscheidest du mit der Wahl deiner Kalender-App. Du kannst den Link jederzeit
                                neu erstellen (der alte hört sofort auf) oder abschalten; er endet auch, wenn du dein Passwort änderst oder dich auf allen
                                Geräten abmeldest, und beim Löschen deines Kontos wird er entfernt. Rechtsgrundlage:
                                Einwilligung, Art. 6 Abs. 1 lit. a DSGVO.
                            </p>
                            <p>
                                <strong>Hinweise aufs Gerät (Web-Push, freiwillig):</strong> Wenn du im Profil „Hinweise einschalten“ tippst, fragt dein
                                Browser nach der Erlaubnis. Danach schicken wir dir bei Neuigkeiten (z.&nbsp;B. einer neuen Anfrage, einer Zusage oder
                                einer Erinnerung) einen Hinweis auf dieses Gerät, auch wenn CrewKit nicht offen ist. Im Hinweis stehen nur die Überschrift
                                und ein Link, nie Namen oder Texte. Wir speichern je Gerät die Adresse des Hinweis-Dienstes deines Browsers samt zwei
                                Schlüsseln (verschlüsselt), eine grobe Bezeichnung (z.&nbsp;B. „Chrome · Android“), wann du es eingeschaltet hast und wann
                                sich das Gerät zuletzt gemeldet hat. Der Hinweis geht verschlüsselt an den Dienst deines Browsers (Google, Apple, Mozilla
                                oder Microsoft); der Dienst reicht ihn nur weiter, kennt Zeitpunkt, Größe und die IP-Adressen unseres Servers und deines
                                Geräts, kann den Inhalt aber nicht lesen. Du kannst jederzeit ausschalten; beim Abmelden wird das Gerät entfernt. Geräte, die
                                sich 6 Monate nicht melden, und ungültige Adressen löscht der Nachtjob; beim Löschen deines Kontos werden alle Geräte entfernt.
                                Auf geteilten Geräten lass die Hinweise ausgeschaltet. Rechtsgrundlage: Einwilligung, Art. 6 Abs. 1 lit. a DSGVO.
                            </p>
                            <p>
                                <strong>Suchmaschinen und KI-Assistenten:</strong> Nur wenige Seiten sind für Suchmaschinen und KI-Suchassistenten
                                (z.&nbsp;B. ChatGPT-Suche, Claude, Perplexity) lesbar: die Startseite für Gäste, die Stadt-Seiten, die Ratgeber und
                                Seiten von Institutionen oder Filmen, die ihre Verantwortlichen freiwillig freigegeben haben – ohne Namen und
                                Adressen von Personen. Anzeigen, Profile, Projekte, Nachrichten und Bilder sind für sie gesperrt (robots.txt und
                                Sperre auf dem Server), auch wenn du einzelne Angaben auf „Alle“ gestellt hast; „Alle“ gilt für Besucher
                                der Plattform, nicht für Suchmaschinen und KI-Dienste. Das Training von KI-Systemen mit Inhalten dieser Plattform ist
                                nicht erlaubt (Nutzungsvorbehalt nach § 44b UrhG, siehe Impressum).
                            </p>
                            </div>
                    </section>

                    {/* 8. Melden, Moderation, Blockieren (2026-10-05, server/core/moderation.py) */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Shield className="w-5 h-5 text-fp-cyan" />
                            8. Melden, Moderation und Blockieren
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>
                                <strong>Wir lesen private Nachrichten und Team-Chats nicht mit</strong> – auch unsere
                                Administrator:innen haben keinen Zugang zu Gesprächsinhalten. Team-Chats eines Projekts
                                sehen nur Personen, die dem Projekt zugesagt haben.
                            </p>
                            <p>
                                <strong>Wenn du etwas meldest</strong> (eine private Nachricht, eine Team-Chat-Nachricht oder
                                einen Kommentar), gibst du uns einen Ausschnitt weiter: den gemeldeten Beitrag und – bei
                                Nachrichten – bis zu fünf Nachrichten davor und danach, die du selbst sehen kannst. Mehr
                                Zusammenhang (bis zu zehn davor und danach) erhalten wir nur, wenn wir dich darum bitten und
                                du zustimmst. Der Ausschnitt wird beim Melden eingefroren, verschlüsselt gespeichert, und
                                jeder Abruf durch die Moderation wird protokolliert. Wer gemeldet hat, teilen wir der
                                gemeldeten Person nicht mit.
                            </p>
                            <p>
                                Melden drei verschiedene Personen denselben Beitrag, wird er bis zur Prüfung vorläufig
                                ausgeblendet. Über Maßnahmen entscheidet immer ein Mensch; betroffene Personen erhalten eine
                                Begründung und können widersprechen. Bei Hinweisen auf eine Straftat mit Gefahr für Leib oder
                                Leben sind wir verpflichtet, die zuständigen Behörden zu informieren (Art. 18 Digital Services
                                Act; in Deutschland das Bundeskriminalamt).
                            </p>
                            <p>
                                <strong>Blockieren und Nachrichtenanfragen:</strong> Wenn du jemanden blockierst, speichern wir,
                                wer wen blockiert hat, bis du die Blockierung aufhebst. Direktnachrichten von Personen, mit
                                denen du weder ein Projekt teilst noch als Kollaborateur:in verbunden bist, zeigen wir dir als
                                Anfrage an; dafür prüfen wir, ob eine solche Verbindung besteht.
                            </p>
                            <p className="text-fp-silver/70 text-sm">
                                Rechtsgrundlagen: Schutz der Nutzer:innen vor Betrug, Belästigung und Gefahren und die
                                Durchsetzung unserer Nutzungsbedingungen (Art. 6 Abs. 1 lit. b und f DSGVO) sowie unsere
                                gesetzlichen Pflichten als Plattform nach dem Digital Services Act (Art. 6 Abs. 1 lit. c DSGVO).
                                Speicherdauer siehe Abschnitt 12.
                            </p>
                            <p>
                                <strong>Zuverlässigkeit als Ausleih-Partner:in:</strong> Aus deinen Ausleihen der letzten zwei
                                Jahre berechnen wir drei Angaben: wie oft du kurzfristig absagst oder nicht erscheinst, ob
                                Rückgaben bzw. Übergaben pünktlich klappen (das bewertet die andere Seite bei der Rückgabe) und
                                ob es von der Moderation bestätigte Schäden gab. Die Angaben sehen nur angemeldete Mitglieder,
                                als Stufen (z.&nbsp;B. „sagt selten kurzfristig ab“), erst ab drei Ausleihen. <strong>Kontext-Prinzip:</strong> Im
                                Profil zeigen wir allen nur positive Angaben. Kritische Angaben (z.&nbsp;B. kurzfristige Absagen, mit
                                Datum) sehen nur du selbst, die Moderation und Personen, mit denen du gerade eine Anfrage oder
                                Ausleihe hast (bzw. in den letzten 30 Tagen hattest). Zu jedem kritischen Eintrag kannst du eine
                                Stellungnahme schreiben und widersprechen; bei höherer Gewalt kann die andere Seite ihn „nicht
                                werten“. Wir speichern dafür nur diese Stellungnahmen und Vermerke zusätzlich – die Angaben selbst
                                werden jedes Mal aus den Ausleihen berechnet. Rechtzeitige Absagen zählen nicht.
                                Rechtsgrundlage: unser berechtigtes Interesse und das der Mitglieder an sicheren Ausleihen
                                (Art. 6 Abs. 1 lit. f DSGVO).
                            </p>
                            <p>
                                <strong>Vertrauens-Zeile bei Anfragen:</strong> Wenn jemand bei dir anfragt (oder du bei jemandem),
                                zeigen wir der anderen Seite eine kurze Zeile: ob das Abzeichen „Ausweis geprüft“ vorliegt und seit
                                wann die Person dabei ist. Nur bei einer Anfrage oder Ausleihe miteinander kommen dazu: wie viele
                                Ausleihen sie schon abgeschlossen hat, wie viele gemeinsame Projekte ihr habt und woher ihr euch
                                kennt (Verbindung, gemeinsames Projekt, gleiche Institution, frühere Ausleihe). Verleihende können
                                außerdem einstellen, dass nur Mitglieder mit geprüftem Ausweis oder nur Bekannte anfragen dürfen;
                                dafür prüft der Server dieselben Angaben. Wir speichern dafür nichts zusätzlich, die Angaben werden
                                jedes Mal aus vorhandenen Daten berechnet. Rechtsgrundlage: unser berechtigtes Interesse und das der
                                Mitglieder an sicheren Ausleihen (Art. 6 Abs. 1 lit. f DSGVO).
                            </p>
                            <p>
                                <strong>Vertrauensstufe, Seriennummer, Übergabe-Code:</strong> Neue Konten dürfen anfangs nur
                                Geräte bis zu einem bestimmten Wert anfragen. Die Stufe („Neu“, „Dabei“, „Bewährt“) berechnen wir
                                jedes Mal aus deinen abgeschlossenen Ausleihen, bestätigten Schäden und dem Abzeichen „Ausweis
                                geprüft“; wir speichern sie nicht. Die Seriennummer eines Geräts ist freiwillig und wird
                                verschlüsselt gespeichert; sehen können sie nur die besitzende Person und Mieter:innen, deren
                                Anfrage zugesagt ist. Beim Zusagen halten die Beteiligten Wert und Kaution fest (die Kaution ist ein
                                Vorschlag von CrewKit; Änderungen danach gehen nur mit Zustimmung beider Seiten); beide Beträge und jeder
                                Änderungsvorschlag mit Antwort bleiben bei der Ausleihe gespeichert (Dauer wie die Ausleihe selbst, siehe
                                Abschnitt 12). Der
                                Übergabe-Code wird nicht gespeichert, sondern bei Bedarf berechnet; wir speichern nur, ob die
                                Übergabe mit Code bestätigt wurde, und die Zahl der Fehlversuche. Meldet die Verleih-Seite eine
                                Rückgabe als überfällig, speichern wir den Zeitpunkt, und die Moderation bekommt einen Fall.
                                Rechtsgrundlage: Durchführung der Ausleihe (Art. 6 Abs. 1 lit. b DSGVO) und unser berechtigtes
                                Interesse und das der Mitglieder an sicheren Ausleihen (Art. 6 Abs. 1 lit. f DSGVO).
                            </p>
                            <p>
                                <strong>Bewertungen nach einer Ausleihe:</strong> Ihr bewertet euch gegenseitig mit einem Smiley (gut,
                                okay, nicht gut). Öffentlich ist nur die Gesamt-Zufriedenheit (z.&nbsp;B. „TOP“) und positive
                                Eigenschaften. Die Begründung bei „nicht gut“ und Kritik-Punkte sehen nur die bewertete Person und
                                die Moderation. Bewertungen werden erst sichtbar, wenn beide bewertet haben oder 14 Tage vergangen
                                sind (doppelt blind).
                            </p>
                            <p>
                                <strong>Minderjährige:</strong> Für die Altersregeln speichern wir bei möglichen Minderjährigen das
                                genaue Geburtsdatum und die E-Mail-Adresse eines Elternteils (verschlüsselt). An diese Adresse senden
                                wir nur die Bitte um Zustimmung (Konto bzw. einzelne Ausleihe). Gespeichert werden Zeitpunkt und
                                Ergebnis der Zustimmung. Rechtsgrundlage: Art. 6 Abs. 1 lit. c und f, Art. 8 DSGVO.
                            </p>
                            <p>
                                <strong>Wanderpokale:</strong> Die Person mit den meisten „Gefällt mir“
                                bekommt den Pokal „Publikumsliebling“; er steht mit ihrem Namen öffentlich auf der Startseite und in
                                Entdecken (für Gäste nur Vorname und Initial). Rechtsgrundlage: Art. 6 Abs. 1 lit. f DSGVO
                                (Anerkennung in der Community).
                            </p>
                            <p>
                                <strong>Ranglisten:</strong> Für bestätigte Ausleihen und Bewertungen gibt es Punkte. Jede Nacht
                                berechnen wir daraus Ranglisten je Stadt und Bundesland (aus deinem Profil-Ort), eine Zeile je Person
                                (Nutzer- und Anbieter-Konto zusammen). Sichtbar sind Name, Profilbild, Platz und Punkte – nur für
                                angemeldete Mitglieder, nicht für Gäste oder Suchmaschinen. Admin-Konten nehmen nicht teil.
                                Rechtsgrundlage: Art. 6 Abs. 1 lit. f DSGVO (Anreiz zum Teilen).
                                <strong> Widerspruch per Schalter:</strong> Im Profil unter „Benachrichtigungen &amp; Teilnahme“ –
                                „Nicht an öffentlichen Auszeichnungen und Ranglisten teilnehmen“. Dann erscheinst du (und deine
                                Anzeigen) sofort weder bei den Wanderpokalen noch in den Ranglisten.
                            </p>
                            <p className="text-fp-silver/70 text-sm mt-3">
                                <strong>Dokumentierte Schäden:</strong> Fotos und Beschreibungen von Schäden an einer Anzeige sind
                                öffentlich bei der Anzeige sichtbar (ohne Namen, nur „von der Anbieter:in“ bzw. „von der Mieter:in
                                gemeldet“). Sie dienen dazu, Streit über Vorschäden zu vermeiden (Art. 6 Abs. 1 lit. b und f DSGVO).
                                Bitte fotografiere keine Personen oder privaten Dokumente mit.
                            </p>
                        </div>
                    </section>

                    {/* 9. Deine Rechte */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Shield className="w-5 h-5 text-fp-cyan" />
                            9. Deine Rechte nach DSGVO
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>Du hast folgende Rechte bezüglich deiner personenbezogenen Daten:</p>

                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                    <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                        <Eye className="w-4 h-4" />
                                        Auskunftsrecht (Art. 15)
                                    </h3>
                                    <p className="text-fp-silver/70 text-sm">Du kannst jederzeit Auskunft über deine gespeicherten Daten verlangen – am schnellsten selbst: „Profil bearbeiten“ → ganz unten „Meine Daten herunterladen“ (Datei mit allen Daten zu deinem Konto, Bestätigung mit Passwort).</p>
                                </div>

                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                    <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                        <Lock className="w-4 h-4" />
                                        Berichtigungsrecht (Art. 16)
                                    </h3>
                                    <p className="text-fp-silver/70 text-sm">Du kannst unrichtige Daten korrigieren lassen (oder selbst in deinem Profil ändern).</p>
                                </div>

                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                    <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                        <Trash2 className="w-4 h-4" />
                                        Löschungsrecht (Art. 17)
                                    </h3>
                                    <p className="text-fp-silver/70 text-sm">
                                        Du kannst dein Konto jederzeit in deinen Profileinstellungen löschen. Sind keine
                                        Vorgänge offen, werden alle persönlichen Daten sofort unwiderruflich gelöscht.
                                        Laufen noch Ausleihen oder ist eine Meldung/Beschwerde offen, bleibt dein Konto
                                        bis zur Klärung nur „versteckt" (nur für dich, Admins und direkt betroffene
                                        Gegenparteien sichtbar) und wird danach automatisch endgültig gelöscht.
                                    </p>
                                </div>

                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                    <h3 className="flex items-center gap-2 font-semibold text-fp-amber mb-2">
                                        <Download className="w-4 h-4" />
                                        Datenübertragbarkeit (Art. 20)
                                    </h3>
                                    <p className="text-fp-silver/70 text-sm">Du kannst deine Daten in einem gängigen Format erhalten.</p>
                                </div>
                            </div>

                            <p className="text-fp-silver/70 text-sm mt-4">
                                Zur Ausübung deiner Rechte kontaktiere uns unter: <strong className="text-fp-cyan">support@example.org</strong>
                            </p>
                        </div>
                    </section>

                    {/* 10. Cookies */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Database className="w-5 h-5 text-fp-cyan" />
                            10. Cookies
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>Wir verwenden ausschließlich <strong>technisch notwendige Cookies</strong>:</p>
                            <ul className="space-y-2 mt-4">
                                <li className="bg-fp-dark rounded-lg p-3 border border-fp-cyan/10">
                                    <strong className="text-fp-amber">Session-Cookie:</strong>
                                    <span className="text-fp-silver/70 ml-2">Für die Anmeldung und Authentifizierung (JWT-Token)</span>
                                </li>
                                <li className="bg-fp-dark rounded-lg p-3 border border-fp-cyan/10">
                                    <strong className="text-fp-amber">CSRF-Token:</strong>
                                    <span className="text-fp-silver/70 ml-2">Zum Schutz vor Cross-Site-Request-Forgery-Angriffen</span>
                                </li>
                            </ul>
                            <p className="text-fp-cyan mt-4">
                                Wir verwenden <strong>keine</strong> Tracking-Cookies, Marketing-Cookies oder Analyse-Cookies.
                            </p>
                            <p className="text-fp-silver/70 text-sm mt-2">
                                Laufzeiten und was dein Browser sonst lokal speichert (z.&nbsp;B. geschlossene Hinweise,
                                Nachrichten-Entwürfe, ein Fehler-Protokoll nur für dich): <Link to="/cookies" className="text-fp-cyan underline">Cookies und Speicher im Browser</Link>.
                            </p>
                        </div>
                    </section>

                    {/* 11. Datensicherheit */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Lock className="w-5 h-5 text-fp-cyan" />
                            11. Datensicherheit
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>Wir setzen folgende Sicherheitsmaßnahmen ein:</p>
                            <ul className="list-disc list-inside space-y-1 text-fp-silver/80">
                                <li>Verschlüsselte Übertragung (HTTPS/TLS)</li>
                                <li>Passwörter werden gehasht gespeichert (bcrypt)</li>
                                <li>
                                    Telefonnummer, Geburtsdatum, genaue Adresse (auch von Anzeigen und Drehorten), Lieferadresse,
                                    E-Mail-Adresse, private Nachrichten (auch Bewerbungen auf Projekt-Stellen), Team-Chats,
                                    Absender-Angaben von Rückmeldungen und Kontaktanfragen, geheime Links (Kalender-Link, Einladungs-Link)
                                    und Ausschnitte aus Meldungen sind zusätzlich direkt in der Datenbank verschlüsselt (nicht nur
                                    bei der Übertragung) — auch bei technischem Zugriff auf die Datenbank-Datei
                                    selbst sind diese Felder ohne den separat verwahrten Schlüssel nicht lesbar
                                </li>
                                <li>
                                    Links in E-Mails (Adresse bestätigen, Passwort zurücksetzen, E-Mail-Adresse ändern) liegen in der
                                    Datenbank nur als Prüfsumme (SHA-256), nicht lesbar; die Adresse dazu ist verschlüsselt
                                </li>
                                <li>CSRF-Schutz für alle Formulare</li>
                                <li>Regelmäßige Sicherheitsupdates</li>
                                <li>Zugriffskontrolle für sensible Daten</li>
                                <li>
                                    Begrenzung der Anfragen pro IP-Adresse bzw. Konto (Zähler nur im Arbeitsspeicher, höchstens
                                    24 Stunden) sowie automatische Erkennung und vorübergehende Sperrung von Angreifern
                                    (siehe Abschnitt 6, CrowdSec)
                                </li>
                                <li>
                                    Tägliche Datensicherung (Datenbank und Bilder), verschlüsselt; zusätzlich eine
                                    verschlüsselte Kopie beim Betreiber für den Notfall
                                </li>
                            </ul>
                        </div>
                    </section>

                    {/* 12. Speicherdauer */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Database className="w-5 h-5 text-fp-cyan" />
                            12. Speicherdauer
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <ul className="space-y-2">
                                <li>
                                    <strong className="text-fp-amber">Account-Daten:</strong>
                                    <span className="text-fp-silver/70 ml-2">Bis zur Löschung deines Accounts</span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Nachrichten und Team-Chats:</strong>
                                    <span className="text-fp-silver/70 ml-2">Bis zur manuellen Löschung, Löschung des Projekts oder Account-Löschung (danach erscheinen eigene Nachrichten in Gesprächen anderer als „Gelöschter Nutzer“)</span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Ausschnitte aus Meldungen:</strong>
                                    <span className="text-fp-silver/70 ml-2">90 Tage nach Abschluss der Meldung automatisch gelöscht; der Vorgang selbst (Kategorie, Zeitpunkt, Entscheidung) bleibt ohne Inhalt zur Nachvollziehbarkeit erhalten</span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Blockierungen:</strong>
                                    <span className="text-fp-silver/70 ml-2">Bis du sie aufhebst oder ein Konto gelöscht wird</span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Leihvereinbarungen:</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Inhalte (Kommentare, Zustandsberichte und Fotos, Lieferadresse, Absage-Grund, Texte von
                                        abgeschlossenen Schadensfällen, Eltern-Zustimmung zur Ausleihe) 6 Monate nach dem Ende
                                        automatisch gelöscht. Der Kern (wer, was, wann, Status, Absage-Art, Pünktlichkeit) wird für die
                                        Zuverlässigkeits-Angaben gebraucht und 2 Jahre nach dem Ende ganz gelöscht. Ausleihen mit
                                        Zahlung: Kern 8 Jahre nach Ende des Jahres (steuerliche Aufbewahrung, § 147 AO). Läuft ein Fall
                                        (z.&nbsp;B. Schadensfall, Meldung), löschen wir erst nach dessen Abschluss. Bewertungen bleiben
                                        bis zur Konto-Löschung.
                                    </span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Eltern-Zustimmung zum Konto:</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Offene oder abgelehnte Anfragen (mit der E-Mail-Adresse der Eltern) löschen wir sofort, wenn das
                                        Konto gelöscht wird. Eine bestätigte Zustimmung bleibt danach 6 Monate als Nachweis und wird
                                        dann automatisch gelöscht (wie die Zustimmung zu einer Ausleihe)
                                    </span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Konten ohne Anmeldung:</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Nach einem Jahr ohne Anmeldung nehmen wir das Profil aus den Listen und der Suche und
                                        deaktivieren deine Anzeigen; mit der nächsten Anmeldung ist dein Profil wieder sichtbar. Hast du dich nie
                                        angemeldet, zählt das Jahr ab dem Tag, an dem du deine E-Mail-Adresse bestätigt hast. Nach 3 Jahren ohne
                                        Anmeldung wird das Konto wie bei einer Löschung durch dich anonymisiert. Etwa 30 Tage vorher schreiben wir dir
                                        eine E-Mail, die Löschung folgt frühestens 30 Tage danach; laufende Ausleihen oder offene Meldungen
                                        schieben sie auf, bis sie abgeschlossen sind
                                    </span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Konten ohne bestätigte E-Mail-Adresse:</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Ohne Bestätigung der E-Mail-Adresse kannst du dich nicht anmelden, und andere sehen dein Konto nicht. Hast du
                                        die Adresse 30 Tage nach der Registrierung noch nicht bestätigt (warst du früher schon einmal angemeldet: 30 Tage
                                        nach deiner letzten Anmeldung), schreiben wir dir eine Erinnerung mit einem neuen Link. Bestätigst du sie auch
                                        dann nicht innerhalb von 7 Tagen, löschen wir das Konto mit allen Angaben aus der Registrierung, ein
                                        Anbieter-Konto derselben Person samt Anzeigen ebenfalls. Du kannst dich danach neu registrieren
                                    </span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Links in E-Mails:</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Benutzte oder abgelaufene Links (Bestätigung, Passwort, E-Mail-Änderung, Institution) löschen wir
                                        nach 7 Tagen automatisch, bei einer Konto-Löschung sofort
                                    </span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Nicht mehr verwendete Bilder:</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Bilder, die zu keinem Profil, keiner Anzeige und keinem Vorgang mehr gehören (z.&nbsp;B.
                                        ausgetauscht oder nie gespeichert), kommen nach 7 Tagen in einen internen Papierkorb
                                        und werden dort nach weiteren 30 Tagen automatisch gelöscht
                                    </span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Server-Logs (IP-Adressen, technische Zugriffsdaten):</strong>
                                    <span className="text-fp-silver/70 ml-2">14 Tage, danach automatisch gelöscht</span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Angriffsabwehr (CrowdSec):</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Sperren enden automatisch nach 4 Stunden; die Aufzeichnungen erkannter
                                        Angriffe (IP-Adresse, Zeitpunkt, Art des Angriffs) werden nach spätestens
                                        7 Tagen automatisch gelöscht
                                    </span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Datensicherungen:</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Auf dem Server 14 Tage, danach automatisch gelöscht. Eine verschlüsselte Kopie auf dem
                                        Rechner des Betreibers wird ebenfalls automatisch gelöscht, spätestens nach 30 Tagen.
                                        Gelöschte Daten verschwinden damit spätestens nach 30 Tagen auch aus den Sicherungen.
                                    </span>
                                </li>
                                <li>
                                    <strong className="text-fp-amber">Anonyme Nutzungsstatistiken:</strong>
                                    <span className="text-fp-silver/70 ml-2">
                                        Einzelne anonyme Ereignisse (ohne IP-Adresse, ohne Nutzer-Zuordnung) werden nach
                                        90 Tagen gelöscht. Vorher werden sie täglich zu rein zahlenmäßigen Trends
                                        zusammengefasst (z.&nbsp;B. „X Registrierungen an diesem Tag") — diese
                                        aggregierten, nicht mehr personenbezogenen Zahlen behalten wir langfristig,
                                        um die Plattform zu verbessern.
                                    </span>
                                </li>
                            </ul>
                        </div>
                    </section>

                    {/* 13. Änderungen */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Mail className="w-5 h-5 text-fp-cyan" />
                            13. Änderungen dieser Datenschutzerklärung
                        </h2>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>
                                Wir behalten uns vor, diese Datenschutzerklärung anzupassen, um sie an geänderte
                                Rechtslagen oder Änderungen unseres Dienstes anzupassen. Die aktuelle Version
                                findest du immer auf dieser Seite.
                            </p>
                            <p>
                                Bei wesentlichen Änderungen werden wir dich per E-Mail informieren.
                            </p>
                        </div>
                    </section>

                    {/* 14. Kontakt */}
                    <section className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        <h2 className="flex items-center gap-2 text-xl font-bold text-fp-silver mb-4">
                            <Mail className="w-5 h-5 text-fp-cyan" />
                            14. Kontakt & Beschwerderecht
                        </h2>
                        <div className="text-fp-silver/90 space-y-4">
                            <p>Bei Fragen zum Datenschutz erreichst du uns unter:</p>
                            <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                <p><strong className="text-fp-cyan">E-Mail:</strong> support@example.org</p>
                            </div>
                            <p className="text-fp-silver/70 text-sm">
                                Du hast das Recht, dich bei einer Datenschutz-Aufsichtsbehörde zu beschweren,
                                wenn du der Ansicht bist, dass die Verarbeitung deiner Daten gegen die DSGVO verstößt.
                            </p>
                        </div>
                    </section>

                </div>

                {/* Back Link */}
                <div className="mt-12 text-center">
                    <Link
                        to="/"
                        className="inline-flex items-center gap-2 text-fp-cyan hover:text-fp-amber transition"
                    >
                        ← Zurück zur Startseite
                    </Link>
                </div>
            </div>
        </div>
    )
}

export default Datenschutz
