import React, { useContext, useState, useEffect, useRef } from "react";
import { Link } from "react-router";
import { MapPin, Building2, MapPinned, Camera, UserCheck, Package, Users, ChevronLeft, ChevronRight } from 'lucide-react';
import { UserSessionContext } from "../UserComponents/SessionContext";
import ApiUrlContext from "../Api";
import { imgProps, SIZES } from '../utils/images';
import InactiveNotice from '../components/InactiveNotice';
import PixelIcon, { PixelBild } from '../design/PixelIcon';
import { symbolFuer } from '../design/kategorie';
import { GRADE_LABELS } from './condition';

// Zustand als Wort statt nur Buchstabe (2026-10-19): "B" allein versteht niemand; Woerter wie im Anzeigen-Formular.
// Alte Testdaten haben teils englische Werte ("good") -- auch die auf Deutsch zeigen.

const TIER_LABELS = { 1: 'Einsteiger', 2: 'Mittelklasse', 3: 'Profi', 4: 'Kino' };
const TIER_COLORS = {
    1: 'bg-fp-silver/10 text-fp-silver/60 border-fp-silver/20',
    2: 'bg-fp-cyan/10 text-fp-cyan border-fp-cyan/20',
    3: 'bg-fp-amber/10 text-fp-amber border-fp-amber/20',
    4: 'bg-fp-magenta/10 text-fp-magenta-50 border-fp-magenta/20',
};

// Bild-Karussell (2026-10-19, Vorbild Airbnb): ab 768 px wischen/Pfeile, Punkte zeigen die Stelle. Auf dem Handy
// ist das Bild nur 96 px breit (Listen-Zeile) -- dort nur ein Hinweis "+3", gewischt wird auf der Detailseite.
function CardImages({ main, gallery, name }) {
    const images = [main, ...(gallery || [])].filter((u, i, all) => u && all.indexOf(u) === i).slice(0, 5)
    const [index, setIndex] = useState(0)
    const track = useRef(null)
    const go = (event, step) => {
        event.stopPropagation()
        event.preventDefault()
        const el = track.current
        if (el) el.scrollBy({ left: step * el.clientWidth, behavior: 'smooth' })
    }
    if (images.length < 2) {
        return <img className="h-full min-h-[5.5rem] w-full md:h-48 object-cover" alt={name} {...imgProps(main, SIZES.card)} />
    }
    return (
        <div className="group/img relative h-full">
            <div ref={track} onScroll={(e) => setIndex(Math.round(e.currentTarget.scrollLeft / Math.max(1, e.currentTarget.clientWidth)))}
                className="no-scrollbar flex h-full md:snap-x md:snap-mandatory md:overflow-x-auto">
                {images.map((url, i) => (
                    <img key={url} alt={i === 0 ? name : `${name} – Bild ${i + 1}`}
                        className={`h-full min-h-[5.5rem] w-full shrink-0 object-cover md:h-48 md:snap-center ${i > 0 ? 'hidden md:block' : ''}`}
                        {...imgProps(url, SIZES.card)} />
                ))}
            </div>
            <span className="md:hidden absolute bottom-1 left-1 rounded bg-black/60 px-1 text-[10px] text-white">+{images.length - 1}</span>
            {index > 0 && (
                <button type="button" aria-label="Vorheriges Bild" onClick={(e) => go(e, -1)}
                    className="absolute left-2 top-1/2 z-10 hidden h-7 w-7 -translate-y-1/2 items-center justify-center rounded-full bg-black/60 text-white md:group-hover/img:flex">
                    <ChevronLeft className="h-4 w-4" />
                </button>
            )}
            {index < images.length - 1 && (
                <button type="button" aria-label="Nächstes Bild" onClick={(e) => go(e, 1)}
                    className="absolute right-2 top-1/2 z-10 hidden h-7 w-7 -translate-y-1/2 items-center justify-center rounded-full bg-black/60 text-white md:group-hover/img:flex">
                    <ChevronRight className="h-4 w-4" />
                </button>
            )}
            <div className="pointer-events-none absolute bottom-2 left-1/2 hidden -translate-x-1/2 gap-1 md:flex">
                {images.map((url, i) => <span key={url} className={`h-1.5 w-1.5 rounded-full ${i === index ? 'bg-white' : 'bg-white/50'}`} />)}
            </div>
        </div>
    )
}

function ProductCard({ id, name, model, make, equipment_image, address, address_line_2, city, state, postal_code, listing_type = 'equipment', type, availability_type = 'freely_rentable', is_community_owned = false, value_tier, condition_grade, value_status, intent = 'offer', ownerOnVacation = false, item, distanceKm = null, showPinned = false }) {

    const { currentUser, role } = UserSessionContext();
    const apiUrl = useContext(ApiUrlContext);
    const [availabilityStatus, setAvailabilityStatus] = useState(null);
    const isGesuch = intent === 'request';
    const isPlace = ['location', 'studio'].includes(listing_type);

    // "Das ist deine Anzeige" -- Nutzerfeedback 2026-09-29: sollte ueberall erkennbar
    // sein, nicht nur auf der Detailseite (ProductDisplay.jsx hat dieselbe Pruefung).
    // role ist beim Login IMMER 'user', nie 'owner', wenn nur ein verknuepfter
    // Shadow-Owner-Account existiert -- daher beide Faelle noetig.
    const isOwn = item && currentUser && (
        (role === 'owner' && currentUser.id === item.owner_id) ||
        (role === 'user' && currentUser.id === item.owner?.linked_user_id)
    );

    // Fetch 7-day availability summary -- bei einem Gesuch nicht sinnvoll (kein Bestand).
    // Entdecken liefert die Ampel schon mit (item.availability_7d, 2026-10-27) -- dann kein eigener Abruf je Karte.
    const preloaded = item?.availability_7d
    useEffect(() => {
        if (preloaded) { setAvailabilityStatus(preloaded); return; }
        if (id && !isGesuch) {
            fetch(`${apiUrl}equipment/${id}/availability`, { credentials: 'include' })
                .then(r => r.ok ? r.json() : null)
                .then(data => {
                    if (data && data.availability) {
                        const statuses = data.availability.map(d => d.status);
                        if (statuses.every(s => s === 'green')) setAvailabilityStatus('green');
                        else if (statuses.every(s => s === 'red')) setAvailabilityStatus('red');
                        else setAvailabilityStatus('yellow');
                    }
                })
                .catch(() => {});
        }
    }, [id, apiUrl, isGesuch, preloaded]);

    // Privacy: Nur Stadt + PLZ wenn nicht eingeloggt
    const getLocation = () => {
        if (currentUser) {
            // nur vorhandene Teile (bei privaten Drehorten fehlt die Adresse bewusst)
            return [[address, address_line_2].filter(Boolean).join(', '), city, [state, postal_code].filter(Boolean).join(' ')].filter(Boolean).join(', ');
        }
        return `${city || state || 'Deutschland'}`;
    };

    // Nutzerfeedback 2026-09-30: eine unveroeffentlichte ("versteckte") eigene Anzeige
    // soll im eigenen Dashboard weiter sichtbar (nur ausgegraut) UND anklickbar bleiben
    // (man muss ja rankommen, um sie wieder zu veroeffentlichen). Taucht sie dagegen bei
    // JEMAND ANDEREM auf (z.B. weiterhin in dessen Favoriten gespeichert), soll sie zwar
    // sichtbar aber NICHT mehr anklickbar sein -- ist ja bewusst zurueckgezogen worden.
    const isHidden = item?.is_active === false
    const isBlocked = isHidden && !isOwn


    // Visual styling based on listing_type
    const getCardStyles = () => {
        switch(listing_type) {
            case 'studio':
                return {
                    border: 'border-blue-500/30 hover:border-blue-500/70',
                    shadow: 'hover:shadow-[0_0_15px_rgba(59,130,246,0.3)]',
                    badge: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
                    icon: <Building2 className="w-4 h-4" />,
                    pixel: 'studio'
                };
            case 'location':
                return {
                    border: 'border-fp-magenta/30 hover:border-fp-magenta/70',
                    shadow: 'hover:shadow-[0_0_15px_rgba(255,0,110,0.3)]',
                    badge: 'bg-fp-magenta/20 text-fp-magenta-50 border-fp-magenta/30',
                    icon: <MapPinned className="w-4 h-4" />,
                    pixel: 'drehort'
                };
            default: // equipment
                return {
                    border: 'border-fp-cyan/20 hover:border-fp-cyan/50',
                    shadow: 'hover:shadow-[0_0_15px_rgba(0,217,255,0.2)]',
                    badge: 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/30',
                    icon: <Camera className="w-4 h-4" />,
                    pixel: 'kamera'
                };
        }
    };

    const cardStyles = getCardStyles();

    // Get label for listing type
    const getTypeLabel = () => {
        switch(listing_type) {
            case 'studio': return 'Studio';
            case 'location': return 'Drehort';
            default: return 'Equipment';
        }
    };

    return (
        // Ganze Karte klickbar über einen echten Link im Titel (B6): vorher ein klickbares div -- per Tastatur nicht
        // erreichbar, "In neuem Tab öffnen" ging nicht. Bild-Pfeile liegen darüber (z-10).
        <div
            className={`ck-pixelrahmen relative flex md:block bg-fp-dark-50 rounded-lg border ${cardStyles.border} ${cardStyles.shadow} transition-all duration-300 overflow-hidden focus-within:ring-2 focus-within:ring-fp-cyan ${isHidden ? 'opacity-50 grayscale' : ''} ${isBlocked ? 'cursor-not-allowed' : 'cursor-pointer'}`}
        >
            {/* Image -- Handy (2026-10-17, CREWKIT_PROJEKTAUFBAU.md 21): kleines Bild links, Text rechts; vorher war
                jede Karte ~320 px hoch (eine pro Bildschirmzeile). Ab md wie vorher: Bild oben, volle Breite. */}
            <div className="relative w-24 shrink-0 md:w-auto">
                {equipment_image ? (
                    <CardImages main={equipment_image} gallery={item?.gallery} name={name} />
                ) : (
                    <div className="h-full min-h-[5.5rem] md:h-48 w-full bg-fp-dark-100 flex items-center justify-center">
                        {/* Ohne Foto: grobes Pixel-Fuellbild der Kategorie (Fotos selbst bleiben scharf, 27.11.2026) */}
                        <PixelBild name={symbolFuer(listing_type, type)} scale={3} className="md:hidden"
                            klassik={<span className="text-2xl md:text-4xl text-fp-silver/20">📷</span>} />
                        <PixelBild name={symbolFuer(listing_type, type)} scale={6} className="hidden md:inline-grid" />
                    </div>
                )}

                {/* Type Badge */}
                <div className={`absolute top-3 right-3 px-3 py-1 rounded-full border ${cardStyles.badge} backdrop-blur-sm hidden md:flex items-center gap-1.5`}>
                    <PixelIcon name={cardStyles.pixel} scale={1} klassik={cardStyles.icon} />
                    <span className="text-xs font-medium">{getTypeLabel()}</span>
                </div>

                {/* Gesuch-Badge -- ersetzt die Verfuegbarkeits-Anzeige, die bei einem
                    Gesuch (kein eigener Bestand) keine Bedeutung hat. Gleiche Position
                    wie der "Unveroeffentlicht"-Hinweis unten -- der hat bei gleichzeitigem
                    isHidden Vorrang (wichtiger als "was fuer ein Anzeigetyp"). */}
                {isGesuch && !isHidden && (
                    <div className="absolute top-3 left-3 px-2.5 py-1 rounded-full border border-fp-amber bg-fp-amber/90 backdrop-blur-sm hidden md:block">
                        <span className="text-xs font-semibold text-fp-dark">Gesucht</span>
                    </div>
                )}

                {/* Unveroeffentlicht/versteckt -- siehe isHidden/isBlocked oben */}
                {isHidden && (
                    <div className="absolute top-3 left-3 px-2.5 py-1 rounded-full border border-fp-silver/40 bg-fp-dark/90 backdrop-blur-sm hidden md:block">
                        <span className="text-xs font-semibold text-fp-silver">
                            {isOwn ? 'Unveröffentlicht' : 'Nicht mehr verfügbar'}
                        </span>
                    </div>
                )}

                {/* Eigene Anzeige */}
                {isOwn && (
                    <div className="absolute bottom-3 right-3 px-2.5 py-1 rounded-full border border-fp-cyan bg-fp-cyan/90 backdrop-blur-sm hidden md:flex items-center gap-1">
                        <UserCheck className="w-3 h-3 text-fp-dark" />
                        <span className="text-xs font-semibold text-fp-dark">Deine Anzeige</span>
                    </div>
                )}

                {/* Community Badge — für Community-Drehorte */}
                {is_community_owned && listing_type === 'location' && (
                  <div className="absolute bottom-3 left-3 hidden md:block">
                    <span className="flex items-center gap-1 px-2 py-0.5 bg-fp-magenta text-fp-dark text-[11px] font-semibold rounded-full border border-fp-magenta">
                      <Users className="w-3 h-3" />
                      Community
                    </span>
                  </div>
                )}

                {/* Availability Dot -- gleiche Position (top-3 left-3) wie Gesuch-Badge und
                    "Unveroeffentlicht"-Hinweis, daher hier ebenfalls ausgeblendet bei beiden
                    (sonst ueberlappen sich die Badges optisch) */}
                {availabilityStatus && !isGesuch && !isHidden && (
                    <div className="absolute top-2 left-2 md:top-3 md:left-3" title={
                        availabilityStatus === 'green' ? 'Nächste 7 Tage verfügbar' :
                        availabilityStatus === 'yellow' ? 'Teilweise verfügbar' :
                        'Ausgebucht'
                    }>
                        <span className={`block w-3 h-3 rounded-full border border-white/30 ${
                            availabilityStatus === 'green' ? 'bg-green-500 shadow-[0_0_6px_rgba(34,197,94,0.6)]' :
                            availabilityStatus === 'yellow' ? 'bg-yellow-500 shadow-[0_0_6px_rgba(234,179,8,0.6)]' :
                            'bg-red-500 shadow-[0_0_6px_rgba(239,68,68,0.6)]'
                        }`} />
                    </div>
                )}
            </div>

            {/* Content */}
            <div className="px-3 py-2 md:p-4 min-w-0 flex-1">
                {/* Handy: Hinweise aus dem Bild (zu klein dafuer) hier als kleine Marken */}
                {showPinned && item?.pinned_at && !isHidden && (
                    <span className="mb-1 inline-flex items-center gap-1 rounded-full border border-fp-amber/50 bg-fp-amber/10 px-2 py-0.5 text-[11px] font-semibold text-fp-amber">📌 Angeheftet</span>
                )}
                {(isGesuch || isHidden || isOwn || (is_community_owned && listing_type === 'location')) && (
                    <div className="md:hidden flex flex-wrap gap-1 mb-1 text-[11px] font-semibold">
                        {isHidden ? <span className="px-2 py-0.5 rounded-full border border-fp-silver/40 text-fp-silver">{isOwn ? 'Unveröffentlicht' : 'Nicht mehr verfügbar'}</span>
                            : isGesuch ? <span className="px-2 py-0.5 rounded-full bg-fp-amber/90 text-fp-dark">Gesucht</span> : null}
                        {isOwn && <span className="px-2 py-0.5 rounded-full bg-fp-cyan/90 text-fp-dark">Deine Anzeige</span>}
                        {is_community_owned && listing_type === 'location' && <span className="px-2 py-0.5 rounded-full bg-fp-magenta text-fp-dark">Community</span>}
                    </div>
                )}
                {/* Orte: Name + Art statt Modell/Hersteller (2026-10-06) */}
                <h3 className="text-sm md:text-lg font-semibold text-fp-silver md:mb-1 truncate md:whitespace-normal">
                    {isBlocked ? (['location', 'studio'].includes(listing_type) ? name : (model || name)) : (
                        <Link to={`/equipment/${id}`} onClick={() => window.scrollTo(0, 0)} className="outline-none after:absolute after:inset-0 after:content-['']">
                            {['location', 'studio'].includes(listing_type) ? name : (model || name)}
                        </Link>
                    )}
                </h3>
                <p className="text-fp-silver/60 text-xs md:text-sm mb-1 md:mb-2 truncate md:whitespace-normal">
                  {['location', 'studio'].includes(listing_type) ? (item?.sub_type || type || '') : <>{name} {make && `· ${make}`}</>}
                </p>

                {/* Standort */}
                <div className="flex items-center gap-1.5 md:gap-2 text-fp-silver/60 text-[11px] md:text-xs mb-1 md:mb-2 min-w-0">
                    <MapPin className="w-3 h-3 text-fp-amber shrink-0" />
                    <span className="truncate">{getLocation()}</span>
                    {distanceKm != null && <span className="shrink-0 text-fp-cyan/80">· ≈ {distanceKm < 1 ? '< 1' : Math.round(distanceKm)} km</span>}
                </div>

                {/* Verfügbarkeitstyp + Tier -- bei einem Gesuch nicht sinnvoll; Urlaubsmodus
                    des Anbieters geht vor (siehe Etappe F, on_vacation) */}
                <div className="flex items-center gap-1 md:gap-1.5 text-[11px] md:text-xs flex-wrap [&>div]:px-1.5 [&>div]:py-0.5 md:[&>div]:px-2 md:[&>div]:py-1">
                    {ownerOnVacation && !isGesuch && (
                        <div className="flex items-center gap-1.5 px-2 py-1 bg-fp-magenta/10 border border-fp-magenta/30 rounded-md text-fp-magenta-50">
                            🌴 <span>Anbieter im Urlaub</span>
                        </div>
                    )}
                    {/* Anbieter:in laenger nicht angemeldet (nur Eingeloggte, grobe Stufe vom Server) -- nicht bei der eigenen Anzeige, im Urlaub oder bei Community-Orten */}
                    {!ownerOnVacation && !is_community_owned && !isOwn && <InactiveNotice months={item?.owner?.inactive_months} />}
                    {isGesuch || ownerOnVacation ? null : is_community_owned ? (
                        <div className="flex items-center gap-1.5 px-2 py-1 bg-fp-cyan/10 border border-fp-cyan/30 rounded-md text-fp-cyan">
                            🌍 <span>Öffentlich · ohne Buchung</span>
                        </div>
                    ) : availability_type === 'with_owner' ? (
                        <div className="flex items-center gap-1.5 px-2 py-1 bg-fp-amber/10 border border-fp-amber/30 rounded-md text-fp-amber">
                            <UserCheck className="w-3 h-3" />
                            <span>{isPlace ? 'Ist vor Ort' : 'Kommt mit Besitzer:in'}</span>
                        </div>
                    ) : (
                        <div className="flex items-center gap-1.5 px-2 py-1 bg-fp-cyan/10 border border-fp-cyan/30 rounded-md text-fp-cyan">
                            <Package className="w-3 h-3" />
                            <span>{isPlace ? 'Schlüsselübergabe' : 'Zum Ausleihen'}</span>
                        </div>
                    )}
                    {/* Wer darf anfragen (2026-11-07): nur bei Verleih von Equipment */}
                    {!isGesuch && !ownerOnVacation && !is_community_owned && !isPlace && availability_type !== 'with_owner' && item?.who_may_request === 'verified' && (
                        <div className="flex items-center gap-1 px-2 py-1 bg-fp-cyan/10 border border-fp-cyan/30 rounded-md text-fp-cyan" title="Nur Mitglieder mit geprüftem Ausweis können anfragen">🪪 <span>Ausweis nötig</span></div>
                    )}
                    {!isGesuch && !ownerOnVacation && !is_community_owned && !isPlace && availability_type !== 'with_owner' && item?.who_may_request === 'known' && (
                        <div className="flex items-center gap-1 px-2 py-1 bg-fp-cyan/10 border border-fp-cyan/30 rounded-md text-fp-cyan" title="Nur Bekannte können anfragen">🤝 <span>Nur Bekannte</span></div>
                    )}
                    {item?.instant_booking && !isGesuch && (
                        <div className="flex items-center gap-1 px-2 py-1 bg-fp-amber/10 border border-fp-amber/30 rounded-md text-fp-amber">⚡ <span>Sofort buchen</span></div>
                    )}
                    {item?.known_damages > 0 && (
                        <div className="flex items-center gap-1 px-2 py-1 bg-fp-amber/10 border border-fp-amber/30 rounded-md text-fp-amber" title="Dokumentierte Vorschäden – Details in der Anzeige">
                            ⚠ <span>{item.known_damages} {item.known_damages === 1 ? 'bekannter Schaden' : 'bekannte Schäden'}</span>
                        </div>
                    )}
                    {value_tier && value_status === 'auto_approved' && (
                        <div className={`px-2 py-1 rounded-md border text-xs font-medium ${TIER_COLORS[value_tier]}`}>
                            T{value_tier} {TIER_LABELS[value_tier]}
                        </div>
                    )}
                    {condition_grade && !isPlace && intent !== 'request' && (
                        <div className="px-2 py-1 rounded-md border border-fp-silver/15 bg-fp-silver/5 text-fp-silver/60 text-xs" title={`Zustand ${condition_grade}`}>
                            Zustand: {GRADE_LABELS[condition_grade] || condition_grade}
                        </div>
                    )}
                </div>
            </div>
        </div>
    )
}

export default ProductCard;


// The link should take you to a display page,
//Was suggested to use NavLink
