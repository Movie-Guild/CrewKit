import React from 'react';
import { FileText, Shield, Users, AlertTriangle, Scale, Mail } from 'lucide-react';
import PageToc from '../components/PageToc'

function TermsAndConditionsPage() {
    return (
        <div className="min-h-screen bg-fp-dark py-12 px-4">
            <div className="max-w-4xl mx-auto">
                {/* Header */}
                <div className="text-center mb-12">
                    <div className="flex justify-center mb-4">
                        <FileText className="w-16 h-16 text-fp-cyan" />
                    </div>
                    <h1 className="text-4xl font-bold text-fp-silver mb-2">
                        Allgemeine Geschäftsbedingungen
                    </h1>
                    <p className="text-fp-silver/70 text-lg">
                        Nutzungsbedingungen für CrewKit
                    </p>
                    <p className="text-fp-silver/60 text-sm mt-2">
                        Stand: Oktober 2026 | Closed Beta Version
                    </p>
                </div>

                <div className="space-y-8">
                    {/* Section 1 */}
                    {/* Handy: Inhaltsverzeichnis mit Sprunglinks (components/PageToc.jsx) */}
                    <PageToc />
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Users className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">1. Geltungsbereich</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                Diese Allgemeinen Geschäftsbedingungen (AGB) gelten für die Nutzung der Plattform <span className="text-fp-cyan font-medium">CrewKit</span>, einer Community-Plattform für Schüler, Studenten und Amateur-Filmschaffende zum Austausch von Equipment, Skills und Projekten.
                            </p>
                            <p>
                                CrewKit befindet sich derzeit in der <span className="text-fp-amber">Closed Beta Phase</span>. Funktionen können sich ändern und die Plattform wird kontinuierlich weiterentwickelt.
                            </p>
                        </div>
                    </section>

                    {/* Section 2 */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Shield className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">2. Registrierung & Nutzerkonto</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p><strong className="text-fp-silver">2.1 Mindestalter und Minderjährige:</strong> Ein eigenes Konto ist ab 14 Jahren möglich. Unter 18 Jahren wird das Konto erst nutzbar, wenn ein Elternteil per E-Mail-Link zustimmt. Bis 15 Jahre schließen die Eltern Ausleihen ab. Mit 16 und 17 Jahren sind nur kostenlose Ausleihen bis 500 € Zeitwert möglich; jede Ausleihe bestätigt ein Elternteil vorher per E-Mail und übernimmt damit die Verantwortung gegenüber der verleihenden Person. Verleih-Anzeigen und Anbieter-Konten sind ab 18 Jahren möglich, Gesuche vorher.</p>
                            <p><strong className="text-fp-silver">2.2 Registrierungsdaten:</strong> Du verpflichtest dich, wahrheitsgemäße Angaben bei der Registrierung zu machen. Die E-Mail-Adresse muss gültig und erreichbar sein.</p>
                            <p><strong className="text-fp-silver">2.3 Kontosicherheit:</strong> Du bist für die Geheimhaltung deiner Zugangsdaten verantwortlich. Bei Verdacht auf Missbrauch informiere uns umgehend.</p>
                            <p><strong className="text-fp-silver">2.4 Ein Konto pro Person:</strong> Mehrfachkonten sind nicht gestattet.</p>
                        </div>
                    </section>

                    {/* Section 3 */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Scale className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">3. Nutzung der Plattform</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p><strong className="text-fp-silver">3.1 Zweck:</strong> CrewKit dient ausschließlich der nicht-kommerziellen Nutzung durch Hobbyfilmer, Schüler und Studenten. Kommerzielle Nutzung ist nicht gestattet.</p>
                            <p><strong className="text-fp-silver">3.2 Equipment-Verleih:</strong> Beim Verleihen von Equipment handelst du auf eigene Verantwortung. CrewKit vermittelt lediglich Kontakte zwischen Nutzern.</p>
                            <p><strong className="text-fp-silver">3.2a Verbindliche Ausleihen, Änderungen, Absagen:</strong> Eine Ausleihe ist verbindlich, sobald die Mieter:in sie nach der Zusage der Verleiher:in in der Übersicht bestätigt. Zeitraum und Anzahl lassen sich danach nur ändern, wenn beide Seiten zustimmen; jede Änderung wird in der Ausleihe vermerkt. Wert und Kaution legt die Verleiher:in beim Zusagen fest; die Kaution ist ein Vorschlag von CrewKit (10 % vom Zeitwert), von dem sie abweichen oder den sie weglassen kann. Nach der Zusage lassen sich Wert und Kaution nur ändern oder weglassen, wenn beide Seiten zustimmen. CrewKit zieht keine Kaution ein; solange es keine Online-Zahlung gibt, klären die Beteiligten Miete und Kaution direkt. Kostenlos absagen lässt sich bis zu einer Frist vor dem ersten Tag: 24 Stunden bei kleinen, 72 Stunden bei mittleren und 7 Tage bei großen Ausleihen (nach Wert, Anzahl der Teile und Mietpreis; Drehorte von Privatpersonen mindestens 72 Stunden) sowie immer in den ersten 30 Minuten nach dem Bestätigen. Die genaue Frist steht vor dem Bestätigen und in der Ausleihe. Spätere Absagen und Nichterscheinen kommen als negativer Eintrag in die Zuverlässigkeits-Angaben (Nichterscheinen und Absagen nach Beginn doppelt); kritische Einträge sehen nur Personen, mit denen eine Anfrage besteht, und es gibt ein Recht auf Stellungnahme und Widerspruch. Vor dem Bestätigen gezeigte, dokumentierte Vorschäden gelten als bekannt; weitere Vorschäden kann die Mieter:in bis 60 Minuten nach der Übergabe mit Fotos melden. Gebühren für kurzfristige Absagen kann es erst mit der Online-Zahlung geben; wir kündigen sie vorher an.</p>
                            <p><strong className="text-fp-silver">3.3 Bewertungen:</strong> Bewertungen müssen ehrlich, sachlich und fair sein. Beleidigungen oder Falschaussagen können zur Sperrung führen.</p>
                            <p><strong className="text-fp-silver">3.4 Verbotene Inhalte:</strong> Folgendes ist untersagt:</p>
                            <ul className="list-disc list-inside ml-4 space-y-1">
                                <li>Illegale, beleidigende oder diskriminierende Inhalte</li>
                                <li>Urheberrechtlich geschützte Inhalte ohne Erlaubnis</li>
                                <li>Spam, Werbung oder kommerzielle Angebote</li>
                                <li>Falsche Angaben zu Equipment oder Person</li>
                                <li>Automatisches Auslesen (Scraping) von Inhalten anderer Nutzer:innen und deren Nutzung zum Training von KI-Systemen</li>
                            </ul>
                        </div>
                    </section>

                    {/* Section 4 - Versicherung */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-amber/30 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <AlertTriangle className="w-6 h-6 text-fp-amber" />
                            <h2 className="text-2xl font-semibold text-fp-silver">4. Haftung & Versicherung</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p><strong className="text-fp-silver">4.1 Eigenverantwortung:</strong> CrewKit ist eine Vermittlungsplattform. Die Verantwortung für Equipment-Zustände, Absprachen und Schäden liegt bei den handelnden Nutzern.</p>
                            <p><strong className="text-fp-silver">4.2 Empfehlung:</strong> Wir empfehlen dringend den Abschluss einer privaten Haftpflichtversicherung, die Schäden an geliehenem Equipment abdeckt.</p>
                            <p><strong className="text-fp-silver">4.3 Identitätsprüfung:</strong> Für den Verleih von hochwertigem Equipment (über 4.500 € Gesamtwert) kann eine Identitätsprüfung erforderlich sein.</p>
                            <p><strong className="text-fp-silver">4.4 Dokumentation:</strong> Wir empfehlen, den Zustand des Equipments vor und nach dem Verleih zu dokumentieren (Fotos/Videos).</p>
                            <p><strong className="text-fp-silver">4.5 Haftungsausschluss:</strong> CrewKit haftet nicht für Schäden, die durch die Nutzung der Plattform oder durch Transaktionen zwischen Nutzern entstehen.</p>
                        </div>
                    </section>

                    {/* Section 5 */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <h2 className="text-2xl font-semibold text-fp-silver mb-4">5. Rechte & Pflichten</h2>
                        <div className="text-fp-silver/80 space-y-3">
                            <p><strong className="text-fp-silver">5.1 Inhalte:</strong> Du behältst alle Rechte an deinen hochgeladenen Inhalten. Mit dem Hochladen gewährst du CrewKit eine Lizenz zur Darstellung auf der Plattform.</p>
                            <p><strong className="text-fp-silver">5.2 Löschung:</strong> Wir behalten uns vor, Inhalte zu löschen, die gegen diese AGB oder geltendes Recht verstoßen. Du erhältst dazu eine Begründung (siehe 5.4).</p>
                            <p><strong className="text-fp-silver">5.3 Sperrung:</strong> Bei schwerwiegenden oder wiederholten Verstößen kann dein Konto vorübergehend oder dauerhaft gesperrt werden. Wer wiederholt offensichtlich unbegründete Meldungen einreicht, kann vom Melden ausgeschlossen werden.</p>
                            <p><strong className="text-fp-silver">5.4 Melden &amp; Moderation:</strong> Private Nachrichten und Team-Chats lesen wir nicht mit. Du kannst Beiträge (Nachrichten, Team-Chat-Nachrichten, Kommentare) über „Melden“ an uns weitergeben. Dabei übermittelst du den gemeldeten Beitrag und bei Nachrichten bis zu fünf Nachrichten davor und danach, die du selbst sehen kannst; mehr Zusammenhang (bis zu zehn davor und danach) nur, wenn wir dich darum bitten und du zustimmst. Melden drei verschiedene Personen denselben Beitrag, wird er bis zur Prüfung vorläufig ausgeblendet. Über Maßnahmen entscheidet immer ein Mensch. Wird ein Beitrag von dir entfernt oder erhältst du eine Verwarnung, teilen wir dir die Gründe mit; du kannst innerhalb von sechs Monaten über das Kontaktformular widersprechen, dann prüfen wir erneut. Die meldende Person nennen wir nicht. Bei Hinweisen auf eine Straftat mit Gefahr für Leib oder Leben informieren wir die zuständigen Behörden (Art. 18 Digital Services Act).</p>
                            <p><strong className="text-fp-silver">5.5 Blockieren &amp; Nachrichtenanfragen:</strong> Du kannst andere Personen blockieren; ihr könnt euch dann gegenseitig keine Nachrichten mehr schicken, bis du die Blockierung aufhebst. Direktnachrichten von Personen, mit denen du weder ein Projekt teilst noch als Kollaborateur:in verbunden bist, erscheinen als Nachrichtenanfrage, die du annehmen, löschen oder blockieren kannst. Nachrichten zu Anzeigen und Ausleihen kommen immer direkt an.</p>
                        </div>
                    </section>

                    {/* Section 6 */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <h2 className="text-2xl font-semibold text-fp-silver mb-4">6. Änderungen</h2>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                CrewKit behält sich vor, diese AGB jederzeit zu ändern. Wesentliche Änderungen werden dir per E-Mail oder bei der nächsten Anmeldung mitgeteilt. Die Weiternutzung nach Änderungen gilt als Zustimmung.
                            </p>
                        </div>
                    </section>

                    {/* Section 7 - Contact */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Mail className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">7. Kontakt</h2>
                        </div>
                        <div className="text-fp-silver/80">
                            <p>Bei Fragen zu diesen AGB erreichst du uns unter:</p>
                            <p className="mt-2">
                                <a href="mailto:support@example.org" className="text-fp-cyan hover:text-fp-amber transition-colors underline underline-offset-2">
                                    support@example.org
                                </a>
                            </p>
                        </div>
                    </section>

                    {/* Closing note */}
                    <div className="text-center text-fp-silver/60 text-sm py-4">
                        <p>Diese AGB wurden zuletzt im Oktober 2026 aktualisiert (Melden &amp; Moderation, Blockieren, Nachrichtenanfragen, verbindliche Ausleihen &amp; Absagen).</p>
                        <p>CrewKit - Von Filmschaffenden, für Filmschaffende.</p>
                    </div>
                </div>
            </div>
        </div>
    );
}

export default TermsAndConditionsPage;
