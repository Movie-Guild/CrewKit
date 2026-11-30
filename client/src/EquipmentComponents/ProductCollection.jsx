import React, { useState, useRef, useEffect, useContext, useCallback } from "react";
import { SkeletonCards } from '../components/Skeleton'
import PullToRefresh from '../components/PullToRefresh'
import ListingMap from './ListingMap'
import { SaveSearchButton } from '../components/SavedSearches'
import { TravelingAwards } from '../components/CommunityEdits'
import TipsOfWeek from '../components/TipsOfWeek'
import { useLocation, Link } from 'react-router';
import ProductCard from "./ProductCard"
import Pagination from '../PaginationComponents/Pagination'
import CategoryFilter from './CategoryFilter'
import { Search, MapPin, Filter, X, Camera, Building2, MapPinned, Users, CalendarDays, List, Map as MapIcon } from 'lucide-react';
import GERMAN_PLZ_DATA from '../data/germanPlzData';
import ApiUrlContext from '../Api';
import { fold, foldHas } from '../utils/search';
import { PixelBild } from '../design/PixelIcon';

// Umkreis (B6 2026-10-21, Vorbild Kleinanzeigen): vorher filterte "Standort (PLZ)" nach dem ganzen Bundesland.
// Entfernung zwischen PLZ-Mittelpunkten (Server: /geo/plz, Anzeigen: map_lat/map_lon) -- also ungefähr, nie die Adresse.
const RADII = [10, 25, 50, 100]
const CARDS_PER_PAGE = 8
function distanceKm(a, b) {
    const rad = (d) => d * Math.PI / 180
    const dLat = rad(b.lat - a.lat), dLon = rad(b.lon - a.lon)
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLon / 2) ** 2
    return 6371 * 2 * Math.asin(Math.sqrt(h))
}

function ProductCollection({ equipmentArray: propEquipmentArray, initialListingType = 'all', showPinned = false }) {
    const apiUrl = useContext(ApiUrlContext)
    const location = useLocation()
    const [selfFetchedEquipment, setSelfFetchedEquipment] = useState(null)

    // Self-fetch only when no data provided via props
    // per_page=300: ohne das liefert der Server nur die ersten 50 -- Anzeigen
    // jenseits davon verschwinden lautlos aus Suche/Filter (Backend-Cap s. app.py).
    // Ab der 301. Anzeige (F133, 30.10.2026) holt die Schleife weitere Seiten nach: der Server nennt die Gesamtzahl in X-Total-Count;
    // fehlt die Kopfzeile (Entwicklung ohne CORS-Freigabe), bleibt es bei der ersten Seite. Doppelte (neue Anzeige schiebt alles um eins)
    // werden ueber die Nummer entfernt; hoechstens 10 Seiten.
    const loadEquipment = useCallback(async () => {
        const rows = []
        try {
            for (let page = 1; page <= 10; page++) {
                const r = await fetch(`${apiUrl}equipment?per_page=300&page=${page}`, { credentials: 'include' })   // wie alle anderen Abrufe: Eingeloggte bekommen ihre Sicht (Hinweis „länger nicht angemeldet“); live ohnehin gleiche Herkunft
                if (!r.ok) break
                const chunk = await r.json()
                rows.push(...chunk)
                const total = Number(r.headers.get('X-Total-Count'))
                if (!chunk.length || !total || rows.length >= total) break
            }
        } catch { /* Netzfehler: nimm, was schon da ist */ }
        setSelfFetchedEquipment([...new Map(rows.map(e => [e.id, e])).values()])
    }, [apiUrl])
    useEffect(() => {
        if (propEquipmentArray === undefined) loadEquipment()
    }, [loadEquipment, propEquipmentArray])
    // Vorher zeigte die Seite beim Laden kurz "Noch kein Equipment vorhanden" (2026-10-20)
    const isLoadingList = propEquipmentArray === undefined && selfFetchedEquipment === null

    const equipmentArray = propEquipmentArray !== undefined ? propEquipmentArray : (selfFetchedEquipment || [])

    const [cardPage, setCardPage] = useState(0)   // Seite der Trefferliste, 0 = erste
    // Kategorie kann von der Startseiten-Suche über navigate(..., { state }) vorbelegt sein --
    // oder über die Adresse (Stadt-Seiten /leihen/..., 2026-10-14): ?kategorie=Licht&ort=Köln&art=studio
    const urlParams = new URLSearchParams(location.search)
    const urlListingType = ['equipment', 'studio', 'location', 'all'].includes(urlParams.get('art')) ? urlParams.get('art') : null
    const [selectedCategory, setSelectedCategory] = useState(location.state?.category || urlParams.get('kategorie') || null)
    const [selectedSubType, setSelectedSubType] = useState(null)

    // Neue Filter States
    const [searchTerm, setSearchTerm] = useState(urlParams.get('ort') || '');
    const [selectedLocation, setSelectedLocation] = useState('');
    const [selectedIntent, setSelectedIntent] = useState(''); // '' = alle, 'offer', 'request' (Gesuch)
    // Nutzung (2026-11-07): '' = alle, 'lend' = zum Ausleihen, 'bring' = kommt mit Besitzer:in ("Ich bringe es selbst mit")
    const [selectedUsage, setSelectedUsage] = useState(['lend', 'bring'].includes(urlParams.get('nutzung')) ? urlParams.get('nutzung') : '');
    const [showFilters, setShowFilters] = useState(false);
    const [selectedListingType, setSelectedListingType] = useState(urlListingType || initialListingType); // 'all', 'equipment', 'studio', 'location'

    // Datums-Suche (2026-10-19, Vorbild Airbnb/Fat Llama): "frei vom … bis …" blendet belegte Anzeigen aus.
    // Der Server nennt nur die belegten IDs (GET /equipment/busy), gefiltert wird hier wie bei allen anderen Filtern.
    const todayIso = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
    const validDay = (v) => (/^\d{4}-\d{2}-\d{2}$/.test(v || '') && v >= todayIso ? v : '')
    const [dateFrom, setDateFrom] = useState(validDay(urlParams.get('von')))
    // Liste oder Karte (2026-10-20); Link mit ?ansicht=karte öffnet die Karte
    const [view, setView] = useState(urlParams.get('ansicht') === 'karte' ? 'map' : 'list')
    const [dateTo, setDateTo] = useState(validDay(urlParams.get('bis')))
    const [busyIds, setBusyIds] = useState(null)
    const [dateError, setDateError] = useState('')
    useEffect(() => {
        if (!dateFrom) { setBusyIds(null); setDateError(''); return }
        const to = dateTo && dateTo >= dateFrom ? dateTo : dateFrom
        let alive = true
        fetch(`${apiUrl}equipment/busy?from=${dateFrom}&to=${to}`)
            .then(r => r.json().then(d => ({ ok: r.ok, d })))
            .then(({ ok, d }) => {
                if (!alive) return
                if (ok) { setBusyIds(new Set(d.busy || [])); setDateError('') }
                else { setBusyIds(null); setDateError(d.error || 'Zeitraum ungültig') }
            })
            .catch(() => alive && setDateError('Verfügbarkeit konnte nicht geladen werden'))
        return () => { alive = false }
    }, [apiUrl, dateFrom, dateTo])
    const shortDay = (v) => (v ? `${v.slice(8, 10)}.${v.slice(5, 7)}.` : '')
    const dateLabel = dateFrom ? (dateTo && dateTo !== dateFrom ? `${shortDay(dateFrom)}–${shortDay(dateTo)}` : shortDay(dateFrom)) : ''

    // Kategorie-Filter gehört zu genau einer Anzeigenart -- beim Wechsel des Tabs
    // zurücksetzen, sonst bleibt z.B. "Kamera" aktiv beim Wechsel zu Drehorte und
    // liefert grundlos 0 Treffer. Beim ersten Render überspringen, sonst würde die
    // von der Startseite mitgegebene Kategorie sofort wieder verworfen.
    const isFirstListingTypeRender = useRef(true);
    useEffect(() => {
        if (isFirstListingTypeRender.current) {
            isFirstListingTypeRender.current = false;
            return;
        }
        setSelectedCategory(null);
        setSelectedSubType(null);
    }, [selectedListingType]);

    // Sub-Kategorie hängt von der Hauptkategorie ab -- beim Wechsel zurücksetzen.
    useEffect(() => {
        setSelectedSubType(null);
    }, [selectedCategory]);

    // PLZ Autocomplete State
    const [plzInput, setPlzInput] = useState('');
    const [plzSuggestions, setPlzSuggestions] = useState([]);
    const [showPlzDropdown, setShowPlzDropdown] = useState(false);
    const plzInputRef = useRef(null);
    const [plzCenter, setPlzCenter] = useState(null)   // { lat, lon, plz, city }
    const [radius, setRadius] = useState(25)
    const [plzNote, setPlzNote] = useState('')
    const choosePlz = useCallback(async (plz, city, state) => {
        setPlzNote('')
        const r = await fetch(`${apiUrl}geo/plz/${plz}`).catch(() => null)
        const d = r && r.ok ? await r.json().catch(() => null) : null
        if (d && d.lat != null) {
            setPlzCenter({ lat: d.lat, lon: d.lon, plz, city })
            setSelectedLocation('')
        } else {
            // Mittelpunkt unbekannt: ehrlich sagen und wie bisher nach Bundesland filtern
            setPlzCenter(null)
            setSelectedLocation(state || '')
            setPlzNote(state ? `Für ${plz} kennen wir keinen Mittelpunkt – gefiltert wird nach ${state}.` : `Für ${plz} kennen wir keinen Mittelpunkt.`)
        }
    }, [apiUrl])

    // Listing-Type + Kategorie-Filter (Basis für die Sub-Kategorie-Verfeinerung unten)
    const matchesListingAndCategory = (item) => {
        if (selectedListingType !== 'all') {
            const itemListingType = item.listing_type || 'equipment';
            if (itemListingType !== selectedListingType) return false;
        }
        if (selectedCategory && item.type !== selectedCategory) return false;
        return true;
    };

    // Verfügbare Sub-Kategorien innerhalb der aktuellen Auswahl -- datengetrieben
    // aus den tatsächlich vorhandenen `sub_type`-Werten, nicht aus einer separat
    // gepflegten Liste. Erscheint nur, wenn eine Hauptkategorie gewählt ist.
    const availableSubTypes = selectedCategory
        ? [...new Set(
            (equipmentArray || [])
                .filter(matchesListingAndCategory)
                .map(item => item.sub_type)
                .filter(Boolean)
          )].sort()
        : [];

    // Filter equipment by all criteria
    const filteredEquipment = equipmentArray?.filter(item => {
        if (!matchesListingAndCategory(item)) return false;

        // Sub-Kategorie-Filter
        if (selectedSubType && item.sub_type !== selectedSubType) return false;

        // Angebot vs. Gesuch
        if (selectedIntent && (item.intent || 'offer') !== selectedIntent) return false;

        // Nutzung: Equipment, das nicht verliehen wird, sondern mit der Person kommt
        const bringsAlong = (item.listing_type || 'equipment') === 'equipment' && item.availability_type === 'with_owner';
        if (selectedUsage === 'bring' && !bringsAlong) return false;
        if (selectedUsage === 'lend' && bringsAlong) return false;

        // Zeitraum: nur freie Angebote (ein Gesuch hat keinen Bestand)
        if (dateFrom && ((item.intent || 'offer') === 'request' || busyIds?.has(item.id))) return false;

        // Suchbegriff (Name, Marke, Modell)
        if (searchTerm) {
            const searchLower = fold(searchTerm);   // Umlaute egal: "Koeln" findet "Köln" (utils/search.js)
            const nameMatch = foldHas(item.name, searchLower);
            const makeMatch = foldHas(item.make, searchLower);
            const modelMatch = foldHas(item.model, searchLower);
            // 2026-10-06: auch Ort und Art (für Drehorte/Studios, passt zum Suchfeld-Text)
            const placeMatch = [item.city, item.type, item.sub_type].some(v => foldHas(v, searchLower));
            if (!nameMatch && !makeMatch && !modelMatch && !placeMatch) return false;
        }

        // Standort: Umkreis um den PLZ-Mittelpunkt, sonst (Rückfall) Bundesland
        if (plzCenter) {
            if (item.map_lat == null || item.map_lon == null) return false
            if (distanceKm(plzCenter, { lat: item.map_lat, lon: item.map_lon }) > radius) return false
        } else if (selectedLocation) {
            const location = item.state || item.city || '';
            if (location !== selectedLocation) return false;
        }

        return true;
    }) || [];
    // Mit Umkreis: nächste zuerst (sonst Server-Reihenfolge = neueste zuerst)
    if (plzCenter) {
        filteredEquipment.forEach(item => { item._km = distanceKm(plzCenter, { lat: item.map_lat, lon: item.map_lon }) })
        filteredEquipment.sort((a, b) => a._km - b._km)
    }
    const withoutPlace = plzCenter ? (equipmentArray || []).filter(i => matchesListingAndCategory(i) && (i.map_lat == null || i.map_lon == null)).length : 0

    // PLZ-Autocomplete Handler
    const handlePlzChange = (e) => {
        const value = e.target.value.replace(/\D/g, '').slice(0, 5); // Nur Zahlen, max 5
        setPlzInput(value);

        if (value.length >= 1) {
            const matches = GERMAN_PLZ_DATA.filter(item =>
                item.plz.startsWith(value)
            ).slice(0, 5); // Max 5 Vorschläge
            setPlzSuggestions(matches);
            setShowPlzDropdown(matches.length > 0);
        } else {
            setPlzSuggestions([]);
            setShowPlzDropdown(false);
            setSelectedLocation(''); // Filter zurücksetzen wenn leer
            setPlzCenter(null); setPlzNote('')
        }
        // Volle PLZ getippt (auch ohne Vorschlag, die Liste kennt nur eine Auswahl je Stadt)
        if (value.length === 5) {
            const known = GERMAN_PLZ_DATA.find(item => item.plz === value)
            choosePlz(value, known?.city, known?.state)
            setShowPlzDropdown(false)
            setCardPage(0)
        }
    };

    const selectPlz = (item) => {
        setPlzInput(item.plz);
        choosePlz(item.plz, item.city, item.state)
        setShowPlzDropdown(false);
        setPlzSuggestions([]);
        setCardPage(0);
    };

    // Close PLZ dropdown when clicking outside
    useEffect(() => {
        const handleClickOutside = (e) => {
            if (plzInputRef.current && !plzInputRef.current.contains(e.target)) {
                setShowPlzDropdown(false);
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, []);

    // Filter zurücksetzen
    const clearFilters = () => {
        setSearchTerm('');
        setSelectedLocation('');
        setSelectedCategory(null);
        setSelectedSubType(null);
        setSelectedIntent('');
        setSelectedUsage('');
        setDateFrom('');
        setDateTo('');
        setSelectedListingType(initialListingType);
        setCardPage(0);
        setPlzInput('');
        setPlzSuggestions([]);
        setPlzCenter(null); setPlzNote('')
    };

    const hasActiveFilters = searchTerm || selectedLocation || plzCenter || selectedCategory || selectedSubType || selectedIntent || selectedUsage || dateFrom || selectedListingType !== initialListingType;

    // Jeder Filterwechsel -> Seite 1 (vorher blieb man z. B. nach "Gesuche" auf Seite 3 und sah "nichts gefunden")
    useEffect(() => { setCardPage(0) }, [selectedIntent, selectedUsage, selectedSubType, plzCenter, radius, busyIds])

    //changed the key to item.id which is unique
    const equipmentCards = filteredEquipment?.map((item) => {
        return <ProductCard key={item.id} showPinned={showPinned} distanceKm={plzCenter ? item._km : null} id={item.id} name={item.name} model={item.model} make={item.make} address_line_2={item.address_line_2} address={item.address} city={item.city} state={item.state} postal_code={item.postal_code} item={item} equipment_image={item.equipment_image} listing_type={item.listing_type} type={item.type} availability_type={item.availability_type} is_community_owned={item.is_community_owned} value_tier={item.value_tier} condition_grade={item.condition_grade} value_status={item.value_status} intent={item.intent} ownerOnVacation={item.owner?.on_vacation}/>
    })
    const currCards = equipmentCards?.slice(cardPage * CARDS_PER_PAGE, (cardPage + 1) * CARDS_PER_PAGE);
    const pageCount = Math.ceil((filteredEquipment?.length || 0) / CARDS_PER_PAGE);

    return (
        <PullToRefresh onRefresh={loadEquipment}>
        <div className="min-h-screen bg-fp-dark p-3 md:p-4">
            {/* B15: Seitentitel fuer Vorleseprogramme (sichtbar sind nur die Reiter) */}
            <h1 className="sr-only">{({ all: 'Alle Anzeigen', equipment: 'Equipment', studio: 'Studios', location: 'Drehorte' })[selectedListingType] || 'Anzeigen'}</h1>
            {/* Listing Type Tabs -- Handy: eine wischbare Zeile statt zwei (2026-10-17) */}
            <div className="mb-3 md:mb-4 flex gap-2 overflow-x-auto md:flex-wrap md:overflow-visible [&>*]:shrink-0 [&>*]:whitespace-nowrap">
                <button
                    onClick={() => { setSelectedListingType('all'); setCardPage(0); }}
                    className={`flex items-center gap-1.5 md:gap-2 px-3 py-1.5 md:px-4 md:py-2.5 text-sm md:text-base rounded-lg font-medium transition-all ${
                        selectedListingType === 'all'
                            ? 'bg-fp-cyan text-fp-dark shadow-[0_0_15px_rgba(0,217,255,0.4)]'
                            : 'bg-fp-dark-50 text-fp-silver border border-fp-cyan/30 hover:border-fp-cyan/50'
                    }`}
                >
                    Alle
                </button>
                <button
                    onClick={() => { setSelectedListingType('equipment'); setCardPage(0); }}
                    className={`flex items-center gap-1.5 md:gap-2 px-3 py-1.5 md:px-4 md:py-2.5 text-sm md:text-base rounded-lg font-medium transition-all ${
                        selectedListingType === 'equipment'
                            ? 'bg-fp-cyan text-fp-dark shadow-[0_0_15px_rgba(0,217,255,0.4)]'
                            : 'bg-fp-dark-50 text-fp-silver border border-fp-cyan/30 hover:border-fp-cyan/50'
                    }`}
                >
                    <Camera className="w-4 h-4" />
                    Equipment
                </button>
                <button
                    onClick={() => { setSelectedListingType('studio'); setCardPage(0); }}
                    className={`flex items-center gap-1.5 md:gap-2 px-3 py-1.5 md:px-4 md:py-2.5 text-sm md:text-base rounded-lg font-medium transition-all ${
                        selectedListingType === 'studio'
                            ? 'bg-blue-500 text-white shadow-[0_0_15px_rgba(59,130,246,0.4)]'
                            : 'bg-fp-dark-50 text-fp-silver border border-blue-500/30 hover:border-blue-500/50'
                    }`}
                >
                    <Building2 className="w-4 h-4" />
                    Studios
                </button>
                <button
                    onClick={() => { setSelectedListingType('location'); setCardPage(0); }}
                    className={`flex items-center gap-1.5 md:gap-2 px-3 py-1.5 md:px-4 md:py-2.5 text-sm md:text-base rounded-lg font-medium transition-all ${
                        selectedListingType === 'location'
                            ? 'bg-fp-magenta-200 text-white shadow-[0_0_15px_rgba(255,0,110,0.4)]'
                            : 'bg-fp-dark-50 text-fp-silver border border-fp-magenta/30 hover:border-fp-magenta/50'
                    }`}
                >
                    <MapPinned className="w-4 h-4" />
                    Drehorte
                </button>
                {/* Handy (2026-10-19): "Entdecken" umfasst auch die Crew -- gleiche Zeile, eigene Seite (/people) */}
                {!propEquipmentArray && (
                    <Link to="/people"
                        className="md:hidden flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg font-medium bg-fp-dark-50 text-fp-silver border border-fp-cyan/30">
                        <Users className="w-4 h-4" />
                        Crew
                    </Link>
                )}
            </div>

            {/* Suchleiste */}
            <div className="md:bg-fp-dark-50 md:rounded-lg md:p-4 mb-3 md:mb-6 md:border md:border-fp-cyan/20">
                {/* Handy (2026-10-17): Suchfeld, Glocke und Filter in EINER Zeile */}
                <div className="flex gap-2 md:gap-4">
                    {/* Suchfeld */}
                    <div className="flex-1 min-w-0 relative">
                        <Search className="absolute left-2.5 md:left-3 top-2.5 md:top-3 w-4 h-4 md:w-5 md:h-5 text-fp-silver/60" />
                        <input aria-label="Anzeigen durchsuchen"
                            type="text"
                            placeholder={selectedListingType === 'location' ? 'Drehorte suchen (Name, Ort, Art) …' : selectedListingType === 'studio' ? 'Studios suchen (Name, Ort) …' : 'Equipment suchen (Name, Marke, Modell) …'}
                            value={searchTerm}
                            onChange={(e) => { setSearchTerm(e.target.value); setCardPage(0); }}
                            className="w-full pl-8 md:pl-10 pr-3 md:pr-4 py-2 md:py-2.5 text-sm md:text-base bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none focus:shadow-[0_0_15px_rgba(0,217,255,0.3)] transition-all"
                        />
                    </div>

                    {/* Suche speichern + benachrichtigen (2026-10-06) */}
                    <SaveSearchButton kind={selectedListingType || 'all'}
                        filters={{ search: searchTerm, location: plzCenter?.city || selectedLocation, category: selectedCategory, sub_type: selectedSubType, intent: selectedIntent }} />

                    {/* Wann? -- Datums-Suche, auf dem Handy nur als Symbol */}
                    <button
                        type="button"
                        onClick={() => setShowFilters(true)}
                        aria-label={dateLabel ? `Zeitraum ${dateLabel} ändern` : 'Wann? Zeitraum wählen'}   // Name enthält den sichtbaren Text (axe 4.14)
                        className={`flex shrink-0 items-center gap-1.5 px-2.5 py-2 md:px-4 md:py-2.5 rounded-lg border text-sm transition-all ${
                            dateFrom ? 'bg-fp-amber/15 border-fp-amber text-fp-amber' : 'bg-fp-dark border-fp-cyan/30 text-fp-silver hover:border-fp-cyan/50'
                        }`}
                    >
                        <CalendarDays className="w-4 h-4 md:w-5 md:h-5" />
                        {dateLabel ? <span className="font-medium">{dateLabel}</span> : <span className="hidden md:inline">Wann?</span>}
                    </button>

                    {/* Filter-Toggle Button */}
                    <button
                        onClick={() => setShowFilters(!showFilters)}
                        className={`relative flex shrink-0 items-center gap-2 px-2.5 py-2 md:px-4 md:py-2.5 rounded-lg border transition-all ${
                            showFilters || hasActiveFilters
                                ? 'bg-fp-cyan/20 border-fp-cyan text-fp-cyan'
                                : 'bg-fp-dark border-fp-cyan/30 text-fp-silver hover:border-fp-cyan/50'
                        }`}
                    >
                        <Filter className="w-4 h-4 md:w-5 md:h-5" />
                        <span className="sr-only md:not-sr-only">Filter</span>
                        {hasActiveFilters && (<>
                            <span className="max-md:sr-only bg-fp-cyan text-fp-dark text-xs px-2 py-0.5 rounded-full">
                                aktiv
                            </span>
                            <span className="md:hidden absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-fp-cyan" aria-hidden="true" />
                        </>)}
                    </button>
                </div>

                {/* Erweiterte Filter */}
                {showFilters && (
                    <div className="mt-4 pt-4 border-t border-fp-cyan/20">
                        {/* Zeitraum */}
                        <div className="mb-4">
                            <label className="block text-fp-silver/70 text-sm mb-2">
                                <CalendarDays className="w-4 h-4 inline mr-1" />
                                Frei im Zeitraum
                            </label>
                            <div className="flex flex-wrap items-center gap-2">
                                <input type="date" aria-label="Von" value={dateFrom} min={todayIso}
                                    onChange={(e) => { const v = e.target.value; setDateFrom(v); if (dateTo && v && dateTo < v) setDateTo(v); setCardPage(0) }}
                                    className="px-3 py-2 bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none [color-scheme:dark]" />
                                <span className="text-fp-silver/60 text-sm">bis</span>
                                <input type="date" aria-label="Bis" value={dateTo} min={dateFrom || todayIso} disabled={!dateFrom}
                                    onChange={(e) => { setDateTo(e.target.value); setCardPage(0) }}
                                    className="px-3 py-2 bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none disabled:opacity-40 [color-scheme:dark]" />
                                {dateFrom && (
                                    <button type="button" onClick={() => { setDateFrom(''); setDateTo(''); setCardPage(0) }}
                                        className="text-sm text-fp-magenta-50 hover:text-fp-magenta-50/90">Zeitraum löschen</button>
                                )}
                            </div>
                            <p className="mt-1 text-xs text-fp-silver/60">
                                {dateError || (dateFrom ? 'Zeigt nur Angebote ohne Buchung, Sperrtag oder Urlaub in diesem Zeitraum.' : 'Optional: nur Angebote zeigen, die dann frei sind.')}
                            </p>
                        </div>

                        {/* Angebot vs. Gesuch */}
                        <div className="mb-4">
                            <label className="block text-fp-silver/70 text-sm mb-2">Art</label>
                            <div className="flex gap-2">
                                {[
                                    { value: '', label: 'Alle' },
                                    { value: 'offer', label: 'Angebote' },
                                    { value: 'request', label: 'Gesuche' },
                                ].map(opt => (
                                    <button
                                        key={opt.value}
                                        type="button"
                                        onClick={() => setSelectedIntent(opt.value)}
                                        className={`px-4 py-2 rounded-lg border text-sm font-medium transition-colors ${
                                            selectedIntent === opt.value
                                                ? 'bg-fp-amber text-fp-dark border-fp-amber'
                                                : 'bg-fp-dark text-fp-silver border-fp-cyan/30 hover:border-fp-cyan/50'
                                        }`}
                                    >
                                        {opt.label}
                                    </button>
                                ))}
                            </div>
                        </div>

                        {/* Nutzung: ausleihen oder Person samt Geraet einladen (2026-11-07) */}
                        <div className="mb-4">
                            <label className="block text-fp-silver/70 text-sm mb-2">Nutzung</label>
                            <div className="flex flex-wrap gap-2">
                                {[
                                    { value: '', label: 'Alle' },
                                    { value: 'lend', label: 'Zum Ausleihen' },
                                    { value: 'bring', label: 'Kommt mit Besitzer:in' },
                                ].map(opt => (
                                    <button
                                        key={opt.value}
                                        type="button"
                                        aria-pressed={selectedUsage === opt.value}
                                        onClick={() => setSelectedUsage(opt.value)}
                                        className={`px-4 py-2 rounded-lg border text-sm font-medium transition-colors ${
                                            selectedUsage === opt.value
                                                ? 'bg-fp-amber text-fp-dark border-fp-amber'
                                                : 'bg-fp-dark text-fp-silver border-fp-cyan/30 hover:border-fp-cyan/50'
                                        }`}
                                    >
                                        {opt.label}
                                    </button>
                                ))}
                            </div>
                            {selectedUsage === 'bring' && (
                                <p className="mt-1 text-xs text-fp-silver/60">Diese Geräte werden nicht verliehen. Du lädst die Person samt Gerät in dein Projekt ein.</p>
                            )}
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            {/* Standort (PLZ-Autocomplete) */}
                            <div ref={plzInputRef} className="relative">
                                <label className="block text-fp-silver/70 text-sm mb-2">
                                    <MapPin className="w-4 h-4 inline mr-1" />
                                    Umkreis um PLZ
                                </label>
                                <input aria-label="Umkreis um PLZ"
                                    type="text"
                                    value={plzInput}
                                    onChange={handlePlzChange}
                                    onFocus={() => {
                                        if (plzSuggestions.length > 0) setShowPlzDropdown(true);
                                    }}
                                    placeholder="z.B. 40213"
                                    autoComplete="off"
                                    className="w-full px-4 py-2.5 bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none focus:shadow-[0_0_15px_rgba(0,217,255,0.3)] transition-all"
                                />
                                {plzCenter && (
                                    <div className="mt-2 flex flex-wrap items-center gap-1.5" role="group" aria-label="Umkreis">
                                        {RADII.map(km => (
                                            <button key={km} type="button" aria-pressed={radius === km} onClick={() => setRadius(km)}
                                                className={`rounded-full border px-3 py-1 text-xs ${radius === km ? 'border-fp-cyan bg-fp-cyan/20 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>
                                                {km} km
                                            </button>
                                        ))}
                                        <span className="text-xs text-fp-silver/60">um {plzCenter.plz}{plzCenter.city ? ` ${plzCenter.city}` : ''}</span>
                                    </div>
                                )}
                                {selectedLocation && !plzCenter && (
                                    <p className="mt-1 text-fp-cyan text-sm">{selectedLocation}</p>
                                )}
                                {plzNote && <p className="mt-1 text-xs text-fp-amber">{plzNote}</p>}

                                {/* PLZ Dropdown */}
                                {showPlzDropdown && plzSuggestions.length > 0 && (
                                    <div className="absolute z-50 w-full mt-1 bg-fp-dark-50 border border-fp-cyan/30 rounded-lg shadow-lg max-h-48 overflow-y-auto">
                                        {plzSuggestions.map((item, idx) => (
                                            <button
                                                key={`${item.plz}-${idx}`}
                                                type="button"
                                                onClick={() => selectPlz(item)}
                                                className="w-full px-4 py-2 text-left text-fp-silver hover:bg-fp-cyan/20 transition-colors flex justify-between items-center"
                                            >
                                                <span className="font-medium">{item.plz}</span>
                                                <span className="text-fp-silver/60 text-sm">{item.city}</span>
                                            </button>
                                        ))}
                                    </div>
                                )}
                            </div>
                        </div>

                        {/* Filter zurücksetzen */}
                        {hasActiveFilters && (
                            <button
                                onClick={clearFilters}
                                className="mt-4 flex items-center gap-2 text-fp-magenta-50 hover:text-fp-magenta-50/90 transition-colors text-sm"
                            >
                                <X className="w-4 h-4" />
                                Alle Filter zurücksetzen
                            </button>
                        )}
                    </div>
                )}
            </div>

            {/* Kategorie-Filter -- nur sinnvoll innerhalb einer Anzeigenart */}
            {selectedListingType !== 'all' ? (
                <>
                    <CategoryFilter
                        listingType={selectedListingType}
                        selectedCategory={selectedCategory}
                        onCategoryChange={(cat) => { setSelectedCategory(cat); setCardPage(0); }}
                    />

                    {/* Sub-Kategorie-Verfeinerung -- datengetrieben aus den vorhandenen Anzeigen */}
                    {selectedCategory && availableSubTypes.length > 1 && (
                        <div className="mb-6 -mt-2">
                            <p className="text-fp-silver/60 text-xs mb-2">Verfeinern:</p>
                            <div className="flex flex-wrap gap-2">
                                <button
                                    onClick={() => { setSelectedSubType(null); setCardPage(0); }}
                                    className={`px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
                                        selectedSubType === null
                                            ? 'bg-fp-cyan/20 text-fp-cyan border border-fp-cyan/40'
                                            : 'bg-fp-dark-50 text-fp-silver/60 border border-fp-cyan/10 hover:border-fp-cyan/30'
                                    }`}
                                >
                                    Alle
                                </button>
                                {availableSubTypes.map(sub => (
                                    <button
                                        key={sub}
                                        onClick={() => { setSelectedSubType(sub); setCardPage(0); }}
                                        className={`px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
                                            selectedSubType === sub
                                                ? 'bg-fp-cyan/20 text-fp-cyan border border-fp-cyan/40'
                                                : 'bg-fp-dark-50 text-fp-silver/60 border border-fp-cyan/10 hover:border-fp-cyan/30'
                                        }`}
                                    >
                                        {sub}
                                    </button>
                                ))}
                            </div>
                        </div>
                    )}
                </>
            ) : (
                <p className="hidden md:block text-fp-silver/55 text-sm mb-6">Wähle oben eine Anzeigenart, um nach Kategorie zu filtern.</p>
            )}

            {/* Tipp der Woche (Moderation) + Wanderpokale (beliebt in den letzten 30 Tagen) */}
            <TipsOfWeek listingType={selectedListingType} />
            <div className="mb-3"><TravelingAwards /></div>

            {isLoadingList ? <SkeletonCards /> : <>
            {/* Liste | Karte */}
            <div className="mb-2 flex justify-end">
                <div className="inline-flex rounded-lg border border-fp-cyan/30 p-0.5" role="group" aria-label="Ansicht">
                    {[['list', 'Liste', List], ['map', 'Karte', MapIcon]].map(([key, label, Icon]) => (
                        <button key={key} type="button" aria-pressed={view === key} onClick={() => setView(key)}
                            className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm ${view === key ? 'bg-fp-cyan text-fp-dark font-semibold' : 'text-fp-silver/70'}`}>
                            <Icon className="h-4 w-4" /> {label}
                        </button>
                    ))}
                </div>
            </div>
            {/* Ergebnis-Zähler */}
            <div className="mb-2 md:mb-4 text-fp-silver/70 text-xs md:text-sm">
                {filteredEquipment.length} {(() => {
                    if (selectedListingType === 'studio') {
                        return filteredEquipment.length === 1 ? 'Studio' : 'Studios';
                    } else if (selectedListingType === 'location') {
                        return filteredEquipment.length === 1 ? 'Drehort' : 'Drehorte';
                    } else if (selectedListingType === 'equipment') {
                        return filteredEquipment.length === 1 ? 'Gerät' : 'Geräte';
                    } else {
                        return filteredEquipment.length === 1 ? 'Eintrag' : 'Einträge';
                    }
                })()} gefunden
                {dateLabel && !dateError && ` · frei ${dateLabel}`}
                {plzCenter && ` · bis ${radius} km um ${plzCenter.plz}`}
                {withoutPlace > 0 && ` · ${withoutPlace} ohne Ortsangabe ausgeblendet`}
                {hasActiveFilters && ' (gefiltert)'}
            </div>

            {view === 'map' ? <ListingMap items={filteredEquipment} /> : currCards.length > 0 ? (
                <>
                    <h2 className="sr-only">Ergebnisse</h2>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3 md:gap-4">
                        {currCards}
                    </div>
                    <Pagination paginate={({ selected }) => setCardPage(selected)} pageCount={pageCount} forcePage={cardPage} />
                </>
            ) : (
                <div className="flex flex-col items-center justify-center p-12 bg-fp-dark-50 border border-fp-cyan/20 rounded-lg">
                    <div className="text-6xl mb-6"><PixelBild name={selectedListingType === 'location' ? 'drehort' : selectedListingType === 'studio' ? 'studio' : 'kamera'} scale={6}
                        klassik={<>{selectedListingType === 'location' ? '📍' : selectedListingType === 'studio' ? '🏢' : '🎬'}</>} /></div>
                    <p className="text-lg md:text-xl text-center text-fp-silver/70 font-medium">
                        {hasActiveFilters
                            ? `Kein${selectedListingType === 'studio' ? 'e Studios' : selectedListingType === 'location' ? 'e Drehorte' : 'e Geräte'} für diese Filter gefunden`
                            : selectedListingType === 'location'
                                ? 'Noch keine Drehorte vorhanden'
                                : selectedListingType === 'studio'
                                    ? 'Noch keine Studios vorhanden'
                                    : 'Noch kein Film-Equipment vorhanden'}
                    </p>
                    <p className="text-fp-silver/60 text-sm mt-2">
                        {hasActiveFilters ? (
                            <button onClick={clearFilters} className="text-fp-cyan hover:text-fp-amber transition-colors">
                                Filter zurücksetzen
                            </button>
                        ) : selectedListingType === 'location' ? (
                            "Hast du einen Drehort? Über „Anzeige aufgeben“ stellst du ihn ein."
                        ) : selectedListingType === 'studio' ? (
                            "Hast du ein Studio? Über „Anzeige aufgeben“ stellst du es ein."
                        ) : (
                            "Hast du Technik? Über „Anzeige aufgeben“ verleihst du sie oder bringst sie selbst mit."
                        )}
                    </p>
                </div>
            )}
            </>}
        </div>
        </PullToRefresh>
    )
}

export default ProductCollection;