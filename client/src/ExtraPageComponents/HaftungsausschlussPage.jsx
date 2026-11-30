import React from 'react';
import { AlertTriangle, Shield, Scale, Server, Users, FileText, Mail } from 'lucide-react';
import PageToc from '../components/PageToc'

function HaftungsausschlussPage() {
    return (
        <div className="min-h-screen bg-fp-dark py-12 px-4">
            <div className="max-w-4xl mx-auto">
                {/* Header */}
                <div className="text-center mb-12">
                    <div className="flex justify-center mb-4">
                        <AlertTriangle className="w-16 h-16 text-fp-amber" />
                    </div>
                    <h1 className="text-4xl font-bold text-fp-silver mb-2">
                        Haftungsausschluss
                    </h1>
                    <p className="text-fp-silver/70 text-lg">
                        Haftungsbeschränkungen der Plattform CrewKit
                    </p>
                    <p className="text-fp-silver/60 text-sm mt-2">
                        Stand: Oktober 2026 | Rechtsgrundlage: BGB, DDG, Digital Services Act (DSA)
                    </p>
                </div>

                <div className="space-y-8">
                    {/* Wichtiger Hinweis */}
                    {/* Handy: Inhaltsverzeichnis mit Sprunglinks (components/PageToc.jsx) */}
                    <PageToc />
                    <section className="bg-fp-amber/10 rounded-lg border border-fp-amber/30 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <AlertTriangle className="w-6 h-6 text-fp-amber" />
                            <h2 className="text-2xl font-semibold text-fp-amber">Wichtiger Hinweis</h2>
                        </div>
                        <div className="text-fp-silver/90 space-y-3">
                            <p>
                                CrewKit ist eine <strong className="text-fp-amber">reine Vermittlungsplattform</strong> im Sinne des
                                Digital Services Act (DSA) und des Digitale-Dienste-Gesetzes (DDG). CrewKit stellt lediglich die technische Infrastruktur bereit,
                                über die Nutzer eigenständig in Kontakt treten, Equipment verleihen und Crew-Mitglieder
                                finden können.
                            </p>
                            <p>
                                <strong className="text-fp-amber">CrewKit ist kein Vertragspartner</strong> der zwischen Nutzern
                                geschlossenen Vereinbarungen. Sämtliche Rechtsgeschäfte (Verleih, Miete, Zusammenarbeit)
                                kommen ausschließlich zwischen den handelnden Nutzern zustande.
                            </p>
                        </div>
                    </section>

                    {/* 1. Haftung für Inhalte */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <FileText className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">1. Haftung für Inhalte</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                <strong className="text-fp-silver">1.1</strong> Die auf CrewKit von Nutzern eingestellten
                                Inhalte (Anzeigen, Profilangaben, Nachrichten, Bewertungen) sind fremde Inhalte im Sinne
                                von <strong className="text-fp-cyan">Art. 6 DSA</strong>. CrewKit macht sich diese Inhalte
                                nicht zu eigen und übernimmt keine Gewähr für deren Richtigkeit, Vollständigkeit oder Aktualität.
                            </p>
                            <p>
                                <strong className="text-fp-silver">1.2</strong> Gemäß <strong className="text-fp-cyan">Art. 4 bis 8 DSA</strong> ist
                                CrewKit als Diensteanbieter nicht verpflichtet, übermittelte oder gespeicherte fremde
                                Informationen zu überwachen oder nach Umständen zu forschen, die auf eine rechtswidrige
                                Tätigkeit hinweisen.
                            </p>
                            <p>
                                <strong className="text-fp-silver">1.3</strong> Bei Kenntnis konkreter Rechtsverletzungen werden
                                betroffene Inhalte umgehend entfernt. Eine Haftung ist erst ab dem Zeitpunkt der
                                Kenntniserlangung möglich.
                            </p>
                        </div>
                    </section>

                    {/* 2. Haftungsausschluss Equipment-Verleih */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-amber/30 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Shield className="w-6 h-6 text-fp-amber" />
                            <h2 className="text-2xl font-semibold text-fp-silver">2. Equipment-Verleih zwischen Nutzern</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                <strong className="text-fp-silver">2.1</strong> CrewKit übernimmt <strong className="text-fp-amber">keinerlei Haftung</strong> für
                                Schäden, die im Zusammenhang mit dem Verleih von Equipment zwischen Nutzern entstehen.
                                Dies umfasst insbesondere:
                            </p>
                            <ul className="list-disc list-inside ml-4 space-y-2">
                                <li>Beschädigung, Verlust oder Diebstahl von verliehenen Gegenständen</li>
                                <li>Personen- oder Sachschäden, die durch die Nutzung geliehenen Equipments entstehen</li>
                                <li>Mangelhafte, fehlerhafte oder unsichere Ausrüstung</li>
                                <li>Nichterfüllung oder Schlechterfüllung von Vereinbarungen zwischen Nutzern</li>
                                <li>Verspätete Rückgabe oder Nichtrückgabe von Equipment</li>
                                <li>Folgeschäden (z.B. entgangene Drehtage, Produktionsausfälle)</li>
                            </ul>
                            <p>
                                <strong className="text-fp-silver">2.2</strong> Die Nutzer sind selbst dafür verantwortlich,
                                den Zustand des Equipments vor und nach der Übergabe zu prüfen und zu dokumentieren.
                            </p>
                            <p>
                                <strong className="text-fp-silver">2.3</strong> CrewKit empfiehlt dringend den Abschluss einer
                                privaten Haftpflichtversicherung, die Schäden an fremdem Eigentum abdeckt. Die Nutzung
                                der Plattform ohne entsprechenden Versicherungsschutz erfolgt auf eigenes Risiko.
                            </p>
                        </div>
                    </section>

                    {/* 3. Crew-Zusammenarbeit */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Users className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">3. Crew-Zusammenarbeit & Projekte</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                <strong className="text-fp-silver">3.1</strong> CrewKit haftet nicht für die Qualität,
                                Zuverlässigkeit oder Eignung von Crew-Mitgliedern, die über die Plattform gefunden werden.
                            </p>
                            <p>
                                <strong className="text-fp-silver">3.2</strong> Vereinbarungen über Vergütung, Arbeitszeiten,
                                Versicherung und sonstige Bedingungen der Zusammenarbeit sind ausschließlich Sache
                                der beteiligten Nutzer.
                            </p>
                            <p>
                                <strong className="text-fp-silver">3.3</strong> CrewKit übernimmt keine Verantwortung für die
                                Einhaltung arbeitsrechtlicher, versicherungsrechtlicher oder steuerrechtlicher Vorschriften
                                bei Zusammenarbeit zwischen Nutzern.
                            </p>
                        </div>
                    </section>

                    {/* 4. Technische Verfügbarkeit */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Server className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">4. Technische Verfügbarkeit & Datenverlust</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                <strong className="text-fp-silver">4.1</strong> CrewKit gewährleistet <strong className="text-fp-amber">keine ununterbrochene
                                Verfügbarkeit</strong> der Plattform. Wartungsarbeiten, technische Störungen,
                                Serverausfälle oder höhere Gewalt können zu vorübergehenden oder dauerhaften
                                Ausfällen führen.
                            </p>
                            <p>
                                <strong className="text-fp-silver">4.2</strong> CrewKit haftet nicht für den <strong className="text-fp-amber">Verlust von Nutzerdaten</strong>,
                                Nachrichten, Anzeigen, Profildaten oder sonstigen auf der Plattform gespeicherten
                                Informationen, unabhängig von der Ursache (technischer Defekt, Cyberangriff,
                                menschliches Versagen, Migration, Update).
                            </p>
                            <p>
                                <strong className="text-fp-silver">4.3</strong> Nutzer sind selbst für die Sicherung ihrer
                                wichtigen Daten verantwortlich. CrewKit stellt hierfür eine Debug-Log-Export-Funktion
                                bereit, übernimmt aber keine Garantie für die Vollständigkeit exportierter Daten.
                            </p>
                            <p>
                                <strong className="text-fp-silver">4.4</strong> Ansprüche auf Schadensersatz wegen
                                Plattformausfällen, verzögerter Zustellung von Nachrichten oder technischer Fehler
                                sind ausgeschlossen, soweit gesetzlich zulässig.
                            </p>
                        </div>
                    </section>

                    {/* 5. Haftungsbeschränkung */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-amber/30 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Scale className="w-6 h-6 text-fp-amber" />
                            <h2 className="text-2xl font-semibold text-fp-silver">5. Allgemeine Haftungsbeschränkung</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                <strong className="text-fp-silver">5.1</strong> Die Haftung von CrewKit ist auf Fälle von
                                Vorsatz und grober Fahrlässigkeit beschränkt, soweit nicht zwingende gesetzliche
                                Bestimmungen (insbesondere das Produkthaftungsgesetz) entgegenstehen. Dies gilt
                                gemäß <strong className="text-fp-cyan">§ 276 BGB</strong>.
                            </p>
                            <p>
                                <strong className="text-fp-silver">5.2</strong> Eine Haftung für mittelbare Schäden,
                                Folgeschäden, entgangenen Gewinn oder Datenverlust wird ausgeschlossen, soweit
                                dies gesetzlich zulässig ist.
                            </p>
                            <p>
                                <strong className="text-fp-silver">5.3</strong> Schadensersatzansprüche gegen CrewKit sind
                                der Höhe nach auf den typischerweise vorhersehbaren Schaden begrenzt.
                            </p>
                            <p>
                                <strong className="text-fp-silver">5.4</strong> Dieser Haftungsausschluss gilt nicht bei
                                Verletzung von Leben, Körper oder Gesundheit sowie bei Verletzung wesentlicher
                                Vertragspflichten (Kardinalpflichten).
                            </p>
                        </div>
                    </section>

                    {/* 6. Identität & Verifizierung */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Shield className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">6. Identität & Verifizierung</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                <strong className="text-fp-silver">6.1</strong> CrewKit führt <strong className="text-fp-amber">keine
                                Identitätsprüfung</strong> der registrierten Nutzer durch. Die Angaben bei der
                                Registrierung (Name, Alter, E-Mail) werden nicht unabhängig verifiziert.
                            </p>
                            <p>
                                <strong className="text-fp-silver">6.2</strong> CrewKit übernimmt keine Garantie dafür, dass
                                Nutzerprofile authentisch sind oder die angegebenen Informationen der Wahrheit
                                entsprechen.
                            </p>
                            <p>
                                <strong className="text-fp-silver">6.3</strong> Nutzer sollten bei persönlichen Treffen
                                (Equipment-Übergabe, Dreharbeiten) angemessene Vorsichtsmaßnahmen treffen und
                                sich an öffentlichen Orten verabreden.
                            </p>
                        </div>
                    </section>

                    {/* 7. Löschung & Kündigung */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <h2 className="text-2xl font-semibold text-fp-silver mb-4">7. Löschung von Daten & Konten</h2>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                <strong className="text-fp-silver">7.1</strong> CrewKit behält sich das Recht vor, Nutzerkonten,
                                Anzeigen, Nachrichten oder sonstige Inhalte jederzeit und ohne Angabe von Gründen
                                zu löschen, insbesondere bei Verstoß gegen die AGB oder diesen Haftungsausschluss.
                            </p>
                            <p>
                                <strong className="text-fp-silver">7.2</strong> Im Falle einer Löschung besteht kein Anspruch
                                auf Wiederherstellung der gelöschten Daten oder Inhalte.
                            </p>
                            <p>
                                <strong className="text-fp-silver">7.3</strong> CrewKit kann den Betrieb der Plattform jederzeit
                                ganz oder teilweise einstellen. Ein Anspruch auf fortgesetzten Betrieb besteht nicht.
                            </p>
                        </div>
                    </section>

                    {/* 8. Anwendbares Recht */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Scale className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">8. Anwendbares Recht</h2>
                        </div>
                        <div className="text-fp-silver/80 space-y-3">
                            <p>
                                <strong className="text-fp-silver">8.1</strong> Es gilt das Recht der Bundesrepublik Deutschland
                                unter Ausschluss des UN-Kaufrechts (CISG).
                            </p>
                            <p>
                                <strong className="text-fp-silver">8.2</strong> Für Verbraucher innerhalb der EU gelten zusätzlich
                                die zwingenden Verbraucherschutzbestimmungen des jeweiligen Wohnsitzstaates, soweit
                                diese günstiger sind (Art. 6 Abs. 2 Rom-I-VO).
                            </p>
                            <p>
                                <strong className="text-fp-silver">8.3</strong> Sollten einzelne Bestimmungen dieses
                                Haftungsausschlusses unwirksam sein, berührt dies nicht die Wirksamkeit der
                                übrigen Bestimmungen (Salvatorische Klausel).
                            </p>
                        </div>
                    </section>

                    {/* Kontakt */}
                    <section className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                        <div className="flex items-center gap-3 mb-4">
                            <Mail className="w-6 h-6 text-fp-cyan" />
                            <h2 className="text-2xl font-semibold text-fp-silver">9. Kontakt</h2>
                        </div>
                        <div className="text-fp-silver/80">
                            <p>Bei Fragen zu diesem Haftungsausschluss erreichst du uns unter:</p>
                            <p className="mt-2">
                                <a href="mailto:support@example.org" className="text-fp-cyan hover:text-fp-amber transition-colors underline underline-offset-2">
                                    support@example.org
                                </a>
                            </p>
                        </div>
                    </section>

                    {/* Closing */}
                    <div className="text-center text-fp-silver/60 text-sm py-4">
                        <p>Dieser Haftungsausschluss wurde zuletzt im Oktober 2026 aktualisiert.</p>
                        <p>CrewKit - Von Filmschaffenden, für Filmschaffende.</p>
                    </div>
                </div>
            </div>
        </div>
    );
}

export default HaftungsausschlussPage;
