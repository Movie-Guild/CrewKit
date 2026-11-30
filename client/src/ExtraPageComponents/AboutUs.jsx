import React from 'react';

function AboutUsPage() {
    return (
        <div className="bg-fp-dark min-h-screen py-12 sm:py-16 lg:py-20">
            <div className="container mx-auto px-6 max-w-4xl">
                {/* Hero Section */}
                <div className="text-center mb-16">
                    <h1 className="text-5xl font-bold text-fp-silver mb-4 md:text-6xl">
                        Über <span className="text-fp-cyan">CrewKit</span>
                    </h1>
                    <p className="text-fp-silver/70 text-xl md:text-2xl font-light">
                        Filme machen für alle – nicht nur für Profis
                    </p>
                </div>

                <div className="space-y-8">
                    {/* Die Idee */}
                    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg p-8 hover:border-fp-cyan/40 transition-all">
                        <h2 className="ck-pixelschrift text-3xl font-bold text-fp-cyan mb-6">Die Idee</h2>
                        <div className="space-y-4 text-fp-silver/80 leading-relaxed">
                            <p>
                                <strong className="text-fp-silver">CrewKit</strong> hilft Anfängern und Nicht-Profis dabei, ihre Film-Ideen umzusetzen.
                            </p>
                            <p>
                                Du brauchst eine Kamera für ein Wochenende? Jemanden, der beim Schnitt hilft? Oder ein Licht-Setup für dein YouTube-Video?
                            </p>
                            <p>
                                Genau dafür ist CrewKit da: <span className="text-fp-amber">Equipment teilen</span> und <span className="text-fp-amber">Crew-Mitglieder finden</span> – einfach, günstig, lokal.
                            </p>
                        </div>
                    </div>

                    {/* Für wen? */}
                    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg p-8 hover:border-fp-cyan/40 transition-all">
                        <h2 className="ck-pixelschrift text-3xl font-bold text-fp-cyan mb-6">Für wen?</h2>
                        <ul className="space-y-3 text-fp-silver/80">
                            <li className="flex items-start">
                                <span className="text-fp-amber mr-3 text-xl">•</span>
                                <span><strong className="text-fp-silver">Schüler & Studenten</strong>, die ihren ersten Kurzfilm drehen</span>
                            </li>
                            <li className="flex items-start">
                                <span className="text-fp-amber mr-3 text-xl">•</span>
                                <span><strong className="text-fp-silver">YouTuber & Content Creator</strong>, die Equipment testen wollen</span>
                            </li>
                            <li className="flex items-start">
                                <span className="text-fp-amber mr-3 text-xl">•</span>
                                <span><strong className="text-fp-silver">Amateur-Filmemacher</strong>, die Crew-Mitglieder suchen</span>
                            </li>
                            <li className="flex items-start">
                                <span className="text-fp-amber mr-3 text-xl">•</span>
                                <span><strong className="text-fp-silver">Hobbyfotografen</strong>, die in Video einsteigen wollen</span>
                            </li>
                        </ul>
                    </div>

                    {/* Testphase */}
                    <div className="bg-fp-magenta/10 border border-fp-magenta/30 rounded-lg p-8">
                        <h2 className="ck-pixelschrift text-3xl font-bold text-fp-magenta-50 mb-6">⚠️ Testphase</h2>
                        <div className="space-y-4 text-fp-silver/80 leading-relaxed">
                            <p>
                                CrewKit befindet sich aktuell in der <strong className="text-fp-silver">Early-Access-Phase</strong>.
                            </p>
                            <p>
                                Das bedeutet: Die Plattform wird aktiv weiterentwickelt, Features können sich ändern, und es kann mal ruckeln.
                            </p>
                            <p className="text-fp-cyan">
                                Schreib uns, was funktioniert und was nicht.
                            </p>
                        </div>
                    </div>

                    {/* Mission */}
                    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg p-8 hover:border-fp-cyan/40 transition-all">
                        <h2 className="ck-pixelschrift text-3xl font-bold text-fp-cyan mb-6">Unsere Mission</h2>
                        <p className="text-fp-silver/80 leading-relaxed text-lg">
                            Filmproduktion soll <strong className="text-fp-silver">zugänglich</strong> sein – nicht nur für Studios und Profis.
                            Jeder mit einer Idee sollte die Chance haben, sie umzusetzen.
                            CrewKit verbindet Menschen, die Equipment haben, mit Menschen, die es brauchen.
                            <span className="text-fp-amber block mt-4">Einfach. Lokal. Community-driven.</span>
                        </p>
                    </div>

                    {/* Footer Note */}
                    <div className="text-center pt-8">
                        <p className="text-fp-silver/60 text-sm">
                            Entwickelt mit 🎬 für die Film-Community
                        </p>
                    </div>
                </div>
            </div>
        </div>
    );
}

export default AboutUsPage;
