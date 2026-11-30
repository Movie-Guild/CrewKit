import React from 'react'
import { Film } from 'lucide-react'
import { OPERATOR } from './operator'

function ImpressumPage() {
  return (
    <div className="min-h-screen bg-fp-dark py-12 px-4">
      <div className="max-w-2xl mx-auto">
        <div className="flex items-center gap-3 mb-8">
          <Film className="w-6 h-6 text-fp-amber" />
          <h1 className="text-2xl font-bold text-fp-silver">Impressum</h1>
        </div>

        <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-8 space-y-6 text-fp-silver/80 leading-relaxed">

          <section>
            <h2 className="text-fp-silver font-semibold text-lg mb-3">Angaben gemäß § 5 DDG</h2>
            <p className="text-fp-silver/70 text-sm">
              CrewKit ist ein privates Projekt in der Closed-Beta-Phase.<br />
              Betreiber und verantwortlich für den Inhalt:
            </p>
            <div className="mt-3 p-4 bg-fp-dark rounded-lg border border-fp-cyan/10 text-sm">
              <p className="text-fp-silver font-medium">{OPERATOR.name}</p>
              <p className="text-fp-silver/70 mt-1">{OPERATOR.street}</p>
              <p className="text-fp-silver/70">{OPERATOR.city}</p>
            </div>
          </section>

          <section>
            <h2 className="text-fp-silver font-semibold text-lg mb-3">Kontakt</h2>
            <p className="text-sm">
              E-Mail: <a href={`mailto:${OPERATOR.email}`} className="text-fp-cyan hover:text-fp-amber transition-colors underline">{OPERATOR.email}</a>
              <br />
              Oder über das{' '}
              <a href="/contact/us" className="text-fp-cyan hover:text-fp-amber transition-colors underline">
                Kontaktformular
              </a>
              .
            </p>
          </section>

          <section>
            <h2 className="text-fp-silver font-semibold text-lg mb-3">Haftung für Inhalte</h2>
            <p className="text-sm text-fp-silver/60">
              Als Diensteanbieter sind wir für eigene Inhalte auf diesen Seiten nach
              den allgemeinen Gesetzen verantwortlich. Nach Art. 4 bis 8 des Digital Services Act (DSA) sind wir als Diensteanbieter
              jedoch nicht verpflichtet, übermittelte oder gespeicherte fremde Informationen zu überwachen
              oder nach Umständen zu forschen, die auf eine rechtswidrige Tätigkeit hinweisen.
              Verpflichtungen zur Entfernung oder Sperrung der Nutzung von Informationen nach den
              allgemeinen Gesetzen bleiben hiervon unberührt.
            </p>
          </section>

          <section>
            <h2 className="text-fp-silver font-semibold text-lg mb-3">Haftung für Links</h2>
            <p className="text-sm text-fp-silver/60">
              Unser Angebot enthält Links zu externen Websites Dritter, auf deren Inhalte wir keinen
              Einfluss haben. Deshalb können wir für diese fremden Inhalte auch keine Gewähr übernehmen.
              Für die Inhalte der verlinkten Seiten ist stets der jeweilige Anbieter oder Betreiber der
              Seiten verantwortlich.
            </p>
          </section>

          <section>
            <h2 className="text-fp-silver font-semibold text-lg mb-3">Urheberrecht</h2>
            <p className="text-sm text-fp-silver/60">
              Die durch die Seitenbetreiber erstellten Inhalte und Werke auf diesen Seiten unterliegen
              dem deutschen Urheberrecht. Beiträge Dritter sind als solche gekennzeichnet. Die
              Vervielfältigung, Bearbeitung, Verbreitung und jede Art der Verwertung außerhalb der
              Grenzen des Urheberrechtes bedürfen der schriftlichen Zustimmung des jeweiligen Autors
              bzw. Erstellers.
            </p>
          </section>

          <section>
            <h2 className="text-fp-silver font-semibold text-lg mb-3">Kein KI-Training (Nutzungsvorbehalt)</h2>
            <p className="text-sm text-fp-silver/60">
              Wir behalten uns die Nutzung aller Inhalte dieser Website für Text und Data Mining nach
              § 44b UrhG ausdrücklich vor – insbesondere für das Training von KI-Systemen.
              Das gilt auch für die Inhalte unserer Nutzer:innen, soweit wir dazu berechtigt sind.
              KI-Suchassistenten (z. B. ChatGPT-Suche, Claude, Perplexity) dürfen nur die öffentlichen Seiten lesen
              und zitieren, die auch Suchmaschinen sehen (Startseite, Stadt-Seiten, Ratgeber, freigegebene Seiten von
              Institutionen und Filmen); Inhalte von Nutzer:innen sind für sie gesperrt. Der Vorbehalt ist zusätzlich maschinenlesbar hinterlegt: in der robots.txt, unter
              /.well-known/tdmrep.json und im HTTP-Header „tdm-reservation“.
            </p>
          </section>

          <div className="pt-4 border-t border-fp-cyan/10 text-xs text-fp-silver/55">
            Stand: 2026
          </div>
        </div>
      </div>
    </div>
  )
}

export default ImpressumPage
