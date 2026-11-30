import React from "react";
import { Link } from 'react-router';
import { Film } from 'lucide-react';
import { UserSessionContext } from '../UserComponents/SessionContext';
import { loginState } from '../utils/links'


function Footer() {
    const { currentUser } = UserSessionContext();
    return (
    <footer className="text-fp-silver/70 bg-fp-dark border-t border-fp-cyan/20">
    {/* Handy (2026-10-19, CREWKIT_PROJEKTAUFBAU.md 22): kompakter Fuss -- Entdecken/Crew/Anmelden stehen in der
        Tab-Leiste; hier nur Rechtliches (Impressum/Datenschutz muessen immer erreichbar sein). Vorher ~300 px Liste. */}
    <div className="md:hidden px-4 py-4 text-center">
        <span className="inline-flex items-center gap-2">
            <Film className="h-5 w-5 text-fp-amber" />
            <span className="text-sm bg-gradient-to-r from-fp-amber to-fp-cyan bg-clip-text text-transparent font-bold">CrewKit</span>
        </span>
        <nav aria-label="Rechtliches" className="mt-2 flex flex-wrap justify-center gap-x-1 text-xs text-fp-silver/70">
            {[['/about/us', 'Über uns'], ['/terms/and/conditions', 'AGB'], ['/datenschutz', 'Datenschutz'], ['/contact/us', 'Kontakt'], ['/gedreht', 'Gedreht mit CrewKit'], ['/institutionen', 'Für Institutionen'], ['/impressum', 'Impressum'],
              ...(!currentUser ? [['/signup', 'Registrieren']] : [])].map(([to, label], i) => (
                <span key={to} className="inline-flex items-center gap-x-1">
                    {i > 0 && <span aria-hidden="true" className="text-fp-silver/30">·</span>}
                    <Link to={to} className="inline-block py-1.5 hover:text-fp-amber">{label}</Link>
                </span>
            ))}
            {/* Seiten vom Server (2026-10-28): normale Links, React kennt /ratgeber und /leihen nicht */}
            {[['/ratgeber', 'Ratgeber'], ['/leihen', 'Equipment nach Stadt']].map(([href, label]) => (
                <span key={href} className="inline-flex items-center gap-x-1">
                    <span aria-hidden="true" className="text-fp-silver/30">·</span>
                    <a href={href} className="inline-block py-1.5 hover:text-fp-amber">{label}</a>
                </span>
            ))}
        </nav>
        <p className="mt-1 text-[11px] text-fp-silver/55">© 2026 CrewKit</p>
    </div>
    <div className="hidden md:block">
    <div className="container px-5 py-6 mx-auto flex md:items-center lg:items-start md:flex-row md:flex-nowrap flex-wrap flex-col">
        <div className="w-64 flex-shrink-0 md:mx-0 mx-auto text-center md:text-left">
        <span className="flex title-font font-medium items-center md:justify-start justify-center text-fp-silver">
        <Film className="h-10 w-10 text-fp-amber" />
            <span className="ml-3 text-xl bg-gradient-to-r from-fp-amber to-fp-cyan bg-clip-text text-transparent font-bold">CrewKit</span>
        </span>
        <p className="mt-2 text-sm text-fp-silver/70">Equipment & Talent für deine Film-Projekte</p>
        </div>
        {/* justify can adjust where the text is located */}
        <div className="flex-grow flex flex-wrap md:pl-20 -mb-10 md:mt-0 mt-10 md:text-left text-center justify-center">
        <div className="lg:w-1/4 md:w-1/2 w-full px-4">
            <h2 className="ck-pixelschrift title-font font-medium text-fp-silver tracking-widest text-sm mb-3">CREWKIT</h2>
            {/* B15 (2026-10-28): echte Liste (vorher <a><li>, Vorleseprogramme fanden keine Liste) */}
            <nav aria-label="CrewKit" className="mb-10">
            <ul>
            {[['/about/us', 'Über uns'], ['/terms/and/conditions', 'AGB'], ['/datenschutz', 'Datenschutz'], ['/contact/us', 'Kontakt'], ['/impressum', 'Impressum']].map(([to, label]) => (
                <li key={to}><Link to={to} className="text-fp-silver/80 hover:text-fp-amber transition-colors">{label}</Link></li>
            ))}
            </ul>
            </nav>
        </div>
        <div className="lg:w-1/4 md:w-1/2 w-full px-4">
            <h2 className="ck-pixelschrift title-font font-medium text-fp-silver tracking-widest text-sm mb-3">ENTDECKEN</h2>
            <nav aria-label="Entdecken" className="mb-10">
            <ul>
            {/* Gedreht = fertige Filme aus CrewKit-Projekten (2026-10-20); Institutionen bewerben sich hier (2026-10-19);
                eingeloggt kein "Registrieren/Anmelden" (2026-10-19) */}
            {[['/equipment', 'Equipment finden'], ['/people', 'Personen'], ['/gedreht', 'Gedreht mit CrewKit'], ['/institutionen', 'Für Institutionen'],
              ...(!currentUser ? [['/signup', 'Registrieren'], ['/login', 'Anmelden']] : [])].map(([to, label]) => (
                <li key={to}><Link to={to} state={to === '/login' ? loginState() : undefined} className="text-fp-silver/80 hover:text-fp-cyan transition-colors">{label}</Link></li>
            ))}
            {/* Seiten vom Server (2026-10-28): normale Links, React kennt /ratgeber und /leihen nicht */}
            {[['/ratgeber', 'Ratgeber'], ['/leihen', 'Film-Equipment nach Stadt']].map(([href, label]) => (
                <li key={href}><a href={href} className="text-fp-silver/80 hover:text-fp-cyan transition-colors">{label}</a></li>
            ))}
            </ul>
            </nav>
        </div>

        

        </div>
    </div>
    <div className="bg-fp-dark-300 border-t border-fp-cyan/10">
        <div className="container mx-auto py-4 px-5">
        <p className="text-fp-silver/60 text-sm text-center">© 2026 CrewKit – Equipment, Crew und Projekte für Filmschaffende</p>
        </div>
    </div>
    </div>
    </footer>
    )
}

export default Footer;