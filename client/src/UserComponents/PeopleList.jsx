import { useContext, useState, useEffect, useRef } from 'react';
import { SaveSearchButton } from '../components/SavedSearches';
import { useNavigate, Link } from 'react-router';
import { UserSessionContext } from './SessionContext';
import ApiUrlContext from '../Api';
import { User, MapPin, Briefcase, Search, Filter, X, Users, Camera, Building2, MapPinned } from 'lucide-react';
import GERMAN_PLZ_DATA from '../data/germanPlzData';
import { getSkillCategoryColors } from '../utils/skillColors';
import { SkeletonRows } from '../components/Skeleton';
import { availabilityText } from '../data/availability';
import Pagination from '../PaginationComponents/Pagination';
import { loginState } from '../utils/links'
import { imgProps, SIZES } from '../utils/images'
import { shortPersonName } from '../utils/names';
import InactiveNotice from '../components/InactiveNotice';
import PixelIcon, { PixelBild } from '../design/PixelIcon';

const PER_PAGE = 24;

function PeopleMembers() {
  // Handy: "Crew" steht in der Entdecken-Zeile ganz rechts -- einmalig seitlich ins Bild schieben
  const navigate = useNavigate();
  const { currentUser } = UserSessionContext();
  const apiUrl = useContext(ApiUrlContext);
  // Suche, Filter und Seiten auf dem Server (GET /people, 2026-10-29, GESAMTPRUEFUNG F35): vorher kamen bis zu 300 + 300
  // Personen auf einmal und der Browser filterte -- ab 300 fehlten Personen still.
  const [people, setPeople] = useState([]);
  const [total, setTotal] = useState(0);
  const [skillOptions, setSkillOptions] = useState([]);
  const [page, setPage] = useState(0);
  const [skillCategories, setSkillCategories] = useState([]);
  const [loading, setLoading] = useState(true);   // nur das erste Laden (danach bleibt die Liste stehen, bis die neue da ist)
  // Handy: "Crew" steht in der Entdecken-Zeile ganz rechts -- nach dem Laden einmalig seitlich ins Bild schieben
  // (nur die Zeile, nie die Seite)
  const crewChipRef = useRef(null);
  useEffect(() => {
    const el = crewChipRef.current;
    if (!loading && el && el.parentElement) el.parentElement.scrollLeft = el.parentElement.scrollWidth; // Crew ist der letzte Reiter
  }, [loading]);
  const [collaboratorIds, setCollaboratorIds] = useState({ user_ids: [], owner_ids: [] });

  // Filter States
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedSkill, setSelectedSkill] = useState('');
  const [selectedLocation, setSelectedLocation] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [showFilters, setShowFilters] = useState(false);
  // Mobilitaet -- Nutzerfeedback 2026-09-30. Der Server filtert nach der Schwaerzung fuer DICH: wer das Feld vor dir
  // verbirgt, faellt aus dem gefilterten Ergebnis heraus, statt es zu verraten (routes/users.user_list_items).
  const [driversLicenseOnly, setDriversLicenseOnly] = useState(false);
  // Verfügbar an einem Drehtag (2026-10-20): nur Personen, deren Angaben passen
  const [availableDay, setAvailableDay] = useState('');
  const [carOnly, setCarOnly] = useState(false);
  // Bringt Equipment mit (2026-11-07): Personen mit Anzeigen „Ich bringe es selbst mit“ (routes/people.py, Filter bringt=1)
  const [bringsOnly, setBringsOnly] = useState(false);

  // PLZ Autocomplete State
  const [plzInput, setPlzInput] = useState('');
  const [plzSuggestions, setPlzSuggestions] = useState([]);
  const [showPlzDropdown, setShowPlzDropdown] = useState(false);
  const plzInputRef = useRef(null);

  // Bereiche (Kategorien) einmal laden
  useEffect(() => {
    fetch(`${apiUrl}skill_categories`)
      .then(r => (r.ok ? r.json() : []))
      .then(data => setSkillCategories(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, [apiUrl]);

  // Fetch collaborators if logged in
  useEffect(() => {
    if (!currentUser?.id) return;
    fetch(`${apiUrl}my/collaborators`, { credentials: 'include' })
      .then(r => r.ok ? r.json() : null)
      .then(data => {
        if (data) {
          setCollaboratorIds({
            user_ids: data.collaborator_user_ids || [],
            owner_ids: data.collaborator_owner_ids || []
          });
        }
      })
      .catch(() => {});
  }, [apiUrl, currentUser]);

  // Privacy: Nur Vorname + erster Buchstabe Nachname
  const getPrivateName = (firstName, lastName) => shortPersonName(firstName, lastName);

  // Privacy: Nur Bundesland (aus state-Feld)
  const getLocation = (state, city) => {
    return state || city || 'Unbekannt';
  };

  // Skills auslesen (wenn vorhanden) — Owners haben owner_skills, Users haben user_skills
  const getSkills = (user) => {
    const skills = user.user_skills || user.owner_skills || [];
    if (skills.length === 0) return [];
    return skills.slice(0, 3)
      .map(us => ({ name: us.skill?.name || '', categoryName: us.skill?.skill_category?.name }))
      .filter(s => s.name);
  };

  // Prüfen ob Person ein Kollaborateur ist -- nach explizitem Typ, nicht nach stripe_id.
  // Seit 2026-10-01 = bestaetigte Verbindung (GET /my/collaborators, routes/collaborations.py).
  const isCollaborator = (person) => {
    if (person._type === 'owner') {
      return collaboratorIds.owner_ids.includes(person.id);
    }
    return collaboratorIds.user_ids.includes(person.id);
  };

  // Suchwort erst 300 ms nach dem letzten Tippen schicken
  const [query, setQuery] = useState('');
  useEffect(() => {
    const t = setTimeout(() => setQuery(searchTerm.trim()), 300);
    return () => clearTimeout(t);
  }, [searchTerm]);

  // Filter geändert -> zurück auf Seite 1
  useEffect(() => { setPage(0); }, [query, selectedSkill, selectedLocation, selectedCategory, driversLicenseOnly, carOnly, bringsOnly, availableDay]);

  // Liste vom Server: Shadow-Owner-Paare (dieselbe Person mit Nutzer- und Anbieter-Konto) kommen nur einmal, gefiltert wird auf
  // dem, was DU sehen darfst (Gäste: Nachname nur als Initial, keine Verfügbarkeit) -- routes/people.py
  useEffect(() => {
    const params = new URLSearchParams({ page: String(page + 1), per_page: String(PER_PAGE) });
    if (query) params.set('q', query);
    if (selectedSkill) params.set('skill', selectedSkill);
    if (selectedCategory) params.set('category', selectedCategory);
    if (selectedLocation) params.set('state', selectedLocation);
    if (driversLicenseOnly) params.set('has_drivers_license', 'true');
    if (carOnly) params.set('has_car', 'true');
    if (bringsOnly) params.set('bringt', '1');
    if (availableDay) params.set('day', availableDay);
    let cancelled = false;
    fetch(`${apiUrl}people?${params}`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(data => {
        if (cancelled || !data) return;
        setPeople(data.items || []);
        setTotal(data.total || 0);
        setSkillOptions(data.skills || []);
      })
      .catch(() => {})
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [apiUrl, page, query, selectedSkill, selectedCategory, selectedLocation, driversLicenseOnly, carOnly, bringsOnly, availableDay]);

  // Gewählter Skill passt nicht mehr zum Bereich -> zurücksetzen statt unsichtbar weiterfiltern
  useEffect(() => {
    if (selectedSkill && skillOptions.length && !skillOptions.includes(selectedSkill)) setSelectedSkill('');
  }, [skillOptions, selectedSkill]);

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
    }
  };

  const selectPlz = (item) => {
    setPlzInput(item.plz);
    // Bundesland setzen, nicht Stadt: getLocation() zeigt aus Privacy-Gruenden nur
    // grobe PLZ/Bundesland (state), nie die Stadt -- ein Filter auf item.city traf
    // deshalb nie einen Treffer (state war praktisch immer gesetzt und gewann in
    // `person.state || person.city`).
    setSelectedLocation(item.state);
    setShowPlzDropdown(false);
    setPlzSuggestions([]);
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
    setSelectedSkill('');
    setSelectedLocation('');
    setSelectedCategory('');
    setPlzInput('');
    setPlzSuggestions([]);
    setDriversLicenseOnly(false);
    setAvailableDay('');
    setCarOnly(false);
    setBringsOnly(false);
  };

  const hasActiveFilters = searchTerm || selectedSkill || selectedLocation || selectedCategory || driversLicenseOnly || carOnly || bringsOnly || availableDay;

  if (loading) {
    return (
      <div className="min-h-screen bg-fp-dark p-3 md:p-4">
        <SkeletonRows count={8} label="Personen werden geladen" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-fp-dark to-fp-dark-300 py-4 md:py-12 px-3 md:px-4">
      <div className="max-w-7xl mx-auto">
        {/* Handy (2026-10-19): gleiche "Entdecken"-Zeile wie bei den Anzeigen -- Crew ist ein Reiter davon */}
        <div className="md:hidden mb-3 flex gap-2 overflow-x-auto [&>*]:shrink-0 [&>*]:whitespace-nowrap">
          {[
            { to: '/equipment?art=all', label: 'Alle' },
            { to: '/equipment?art=equipment', label: 'Equipment', icon: Camera },
            { to: '/equipment?art=studio', label: 'Studios', icon: Building2 },
            { to: '/locations', label: 'Drehorte', icon: MapPinned },
          ].map(({ to, label, icon: Icon }) => (
            <Link key={label} to={to} className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg font-medium bg-fp-dark-50 text-fp-silver border border-fp-cyan/30">
              {Icon && <Icon className="w-4 h-4" />}{label}
            </Link>
          ))}
          <span ref={crewChipRef}
            className="flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg font-medium bg-fp-cyan text-fp-dark" aria-current="page">
            <Users className="w-4 h-4" />Crew
          </span>
        </div>
        <h1 className="ck-pixelschrift sr-only md:not-sr-only text-xl md:text-4xl font-bold text-fp-silver mb-0.5 md:mb-2">Personen</h1>
        <p className="hidden md:block text-xs md:text-base text-fp-silver/70 mb-3 md:mb-6">
          Finde Talent und Crew-Mitglieder für deine Projekte
        </p>

        {/* Bereich-Tabs -- ersetzen die "Bereich"-Auswahl im Filter-Panel, damit dieselbe
            Wahl nicht an zwei Stellen getroffen werden muss. Direkt aus den echten
            Skill-Kategorien abgeleitet, keine zweite, separat gepflegte Liste. */}
        {/* Handy (2026-10-17): eine wischbare Zeile */}
        <div className="mb-3 md:mb-4 flex gap-2 overflow-x-auto pb-1 md:flex-wrap md:overflow-visible md:pb-0 [&>button]:shrink-0 [&>button]:whitespace-nowrap">
          <button
            onClick={() => setSelectedCategory('')}
            className={`flex items-center gap-1 md:gap-2 px-2.5 py-1 md:px-4 md:py-2.5 text-xs md:text-base rounded-full md:rounded-lg font-medium transition-all ${
              selectedCategory === ''
                ? 'bg-fp-cyan text-fp-dark shadow-[0_0_15px_rgba(0,217,255,0.4)]'
                : 'bg-fp-dark-50 text-fp-silver border border-fp-cyan/30 hover:border-fp-cyan/50'
            }`}
          >
            <Users className="w-3.5 h-3.5 md:w-4 md:h-4" />
            Alle
          </button>
          {skillCategories.map(cat => (
            <button
              key={cat.id}
              onClick={() => setSelectedCategory(String(cat.id))}
              className={`px-2.5 py-1 md:px-4 md:py-2.5 text-xs md:text-base rounded-full md:rounded-lg font-medium transition-all ${
                selectedCategory === String(cat.id)
                  ? 'bg-fp-cyan text-fp-dark shadow-[0_0_15px_rgba(0,217,255,0.4)]'
                  : 'bg-fp-dark-50 text-fp-silver border border-fp-cyan/30 hover:border-fp-cyan/50'
              }`}
            >
              {cat.name}
            </button>
          ))}
        </div>

        {/* Suchleiste */}
        <div className="md:bg-fp-dark-50 md:rounded-lg md:p-4 mb-3 md:mb-6 md:border md:border-fp-cyan/20">
          {/* Handy (2026-10-17): Suchfeld, Glocke und Filter in EINER Zeile */}
          <div className="flex gap-2 md:gap-4">
            {/* Suchfeld */}
            <div className="flex-1 min-w-0 relative">
              <Search className="absolute left-2.5 md:left-3 top-2.5 md:top-3 w-4 h-4 md:w-5 md:h-5 text-fp-silver/60" />
              <input aria-label="Personen suchen"
                type="text"
                placeholder="Name, Beruf oder Skill …"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-8 md:pl-10 pr-3 md:pr-4 py-2 md:py-2.5 text-sm md:text-base bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none focus:shadow-[0_0_15px_rgba(0,217,255,0.3)] transition-all"
              />
            </div>

            {/* Suche speichern + benachrichtigen (2026-10-06) */}
            <SaveSearchButton kind="person" filters={{ search: searchTerm, skill: selectedSkill, location: selectedLocation,
              category: (skillCategories.find(c => String(c.id) === String(selectedCategory)) || {}).name }} />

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
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Standort (PLZ-Autocomplete) */}
                <div ref={plzInputRef} className="relative">
                  <label className="block text-fp-silver/70 text-sm mb-2">Standort (PLZ eingeben)</label>
                  <input aria-label="Standort (PLZ eingeben)"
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
                  {selectedLocation && (
                    <p className="mt-1 text-fp-cyan text-sm">{selectedLocation}</p>
                  )}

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

                {/* Skill */}
                <div>
                  <label className="block text-fp-silver/70 text-sm mb-2">Skill</label>
                  <select aria-label="Skill"
                    value={selectedSkill}
                    onChange={(e) => setSelectedSkill(e.target.value)}
                    className="w-full px-4 py-2.5 bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none"
                  >
                    <option value="">Alle Skills</option>
                    {skillOptions.map(skill => (
                      <option key={skill} value={skill}>{skill}</option>
                    ))}
                  </select>
                </div>

              </div>

              {/* Verfügbar am Drehtag */}
              {currentUser && (
                <label className="mt-4 flex flex-wrap items-center gap-2 text-sm text-fp-silver/70">
                  Frei am
                  <input type="date" value={availableDay} onChange={(e) => setAvailableDay(e.target.value)}
                    className="rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-1.5 text-fp-silver [color-scheme:dark]" />
                  {availableDay && <button type="button" onClick={() => setAvailableDay('')} className="text-fp-magenta-50">löschen</button>}
                  <span className="w-full text-xs text-fp-silver/60">Zeigt nur Personen, die ihre Verfügbarkeit angegeben haben und an dem Tag frei sind.</span>
                </label>
              )}

              {/* Mobilität */}
              <div className="flex flex-wrap gap-4 mt-4">
                <label className="flex items-center gap-2 text-fp-silver/70 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    checked={driversLicenseOnly}
                    onChange={(e) => setDriversLicenseOnly(e.target.checked)}
                    className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                  />
                  Nur mit Führerschein
                </label>
                <label className="flex items-center gap-2 text-fp-silver/70 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    checked={carOnly}
                    onChange={(e) => setCarOnly(e.target.checked)}
                    className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                  />
                  Nur mit Auto
                </label>
                <label className="flex items-center gap-2 text-fp-silver/70 text-sm cursor-pointer">
                  <input
                    type="checkbox"
                    checked={bringsOnly}
                    onChange={(e) => setBringsOnly(e.target.checked)}
                    className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                  />
                  Bringt Equipment mit
                </label>
              </div>

              {/* Filter zurücksetzen */}
              {hasActiveFilters && (
                <button
                  onClick={clearFilters}
                  className="mt-4 flex items-center gap-2 text-fp-magenta-50 hover:text-fp-magenta-50/90 transition-colors text-sm"
                >
                  <X className="w-4 h-4" />
                  Filter zurücksetzen
                </button>
              )}
            </div>
          )}
        </div>

        {/* Ergebnis-Zähler */}
        <div className="mb-2 md:mb-4 text-fp-silver/70 text-xs md:text-sm">
          {total} {total === 1 ? 'Person' : 'Personen'} gefunden
          {hasActiveFilters && ' (gefiltert)'}
        </div>

        {!currentUser && (
          <div className="mb-6 p-4 bg-fp-dark-50 border border-fp-cyan/30 rounded-lg">
            <p className="text-fp-silver/80">
              🔒 <span className="text-fp-cyan font-semibold">Melde dich an</span>, um vollständige Profile zu sehen
            </p>
          </div>
        )}

        {/* Handy: zwei Kacheln nebeneinander (vorher eine ~230-px-Karte pro Zeile) */}
        <h2 className="sr-only">Ergebnisse</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2 md:gap-4">
          {people.map((person) => (
            <div
              key={`${person._type}-${person.id}`}
              className={`flex items-center gap-3 md:block bg-fp-dark-50 rounded-lg px-3 py-2 md:p-4 border transition-all duration-300 cursor-pointer min-w-0 ${
                isCollaborator(person)
                  ? 'border-fp-amber/60 shadow-[0_0_12px_rgba(255,191,0,0.15)] hover:border-fp-amber hover:shadow-[0_0_20px_rgba(255,191,0,0.3)]'
                  : 'border-fp-cyan/20 hover:border-fp-cyan/50 hover:shadow-[0_0_15px_rgba(0,217,255,0.2)]'
              }`}
              onClick={() => {
                if (currentUser) {
                  // Nach explizitem Typ navigieren -- NICHT nach stripe_id raten,
                  // sonst landet ein Anbieter ohne Stripe-Onboarding auf dem Profil
                  // des Users mit derselben ID (anderer Mensch).
                  if (person._type === 'owner') {
                    navigate(`/equipment_owner/${person.id}`);
                  } else {
                    navigate(`/user/profile/${person.id}`);
                  }
                } else {
                  navigate('/login', { state: loginState() });
                }
              }}
            >
              {/* Profilbild */}
              {/* Handy (2026-10-19): Zeile mit Bild links statt Kachel -- Personen haben Name, Ort, Skills (Liste statt Raster) */}
              <div className="shrink-0 md:flex md:justify-center md:mb-4">
                <div className="relative">
                  <div className={`w-11 h-11 md:w-24 md:h-24 rounded-full bg-fp-dark-100 border-2 border-fp-cyan/30 overflow-hidden flex items-center justify-center${!currentUser ? ' blur-md' : ''}`}>
                    {person.profileImage ? (
                      <img
                        {...imgProps(person.profileImage, SIZES.avatar, { onError: (e) => { e.target.style.display = 'none'; } })}
                        alt={person.firstName}
                        className="w-full h-full object-cover"
                      />
                    ) : null}
                    {!person.profileImage && <PixelIcon name="crew" scale={2} className="md:w-16 md:h-16" klassik={<User className="w-5 h-5 md:w-12 md:h-12 text-fp-cyan/50" />} />}
                  </div>
                  {/* Inaktiv-Marke am Bild — Angabe vom Server (nur Eingeloggte, je Person, > 120 Tage); der Text darunter nennt die Stufe */}
                  {person.is_inactive && (
                    <div className="absolute inset-0 rounded-full bg-black/50 flex items-center justify-center">
                      <span className="text-white text-[10px] font-semibold bg-fp-dark/70 px-1.5 py-0.5 rounded-full">Inaktiv</span>
                    </div>
                  )}
                </div>
              </div>

              <div className="min-w-0 flex-1 md:contents">
              {/* Name (Privacy: Vorname + Initial) */}
              <h3 className="text-sm md:text-lg font-semibold text-fp-silver md:text-center md:mb-1 truncate">
                {/* Link für Tastatur und Screenreader (28.11.2026, WCAG 2.1.1); die Karte bleibt für die Maus klickbar */}
                <Link to={currentUser ? (person._type === 'owner' ? `/equipment_owner/${person.id}` : `/user/profile/${person.id}`) : '/login'}
                  state={currentUser ? undefined : loginState()} onClick={(e) => e.stopPropagation()} className="focus-visible:underline">
                  {getPrivateName(person.firstName, person.lastName)}
                </Link>
              </h3>
              {person.inactive_months && (
                <div className="flex md:justify-center my-0.5 md:mb-1"><InactiveNotice months={person.inactive_months} /></div>
              )}
              {isCollaborator(person) && (
                <div className="flex md:justify-center my-0.5 md:mb-2 md:mt-0">
                  <span className="bg-fp-amber/20 text-fp-amber text-xs px-2 py-0.5 rounded-full border border-fp-amber/30">
                    🤝 Kollaborateur:in
                  </span>
                </div>
              )}

              {/* Standort (nur Bundesland) */}
              <div className="flex items-center md:justify-center gap-1 md:gap-2 text-fp-silver/70 text-xs md:text-sm mb-1 md:mb-3 min-w-0">
                <MapPin className="w-3.5 h-3.5 md:w-4 md:h-4 text-fp-amber shrink-0" />
                <span className="truncate">{getLocation(person.state, person.city)}</span>
                {/* Handy: Beruf in derselben Zeile wie der Ort (spart eine Zeile) */}
                {person.profession && <span className="md:hidden truncate text-fp-silver/60">· {person.profession}</span>}
                </div>

              {/* Skills (bis zu 3; Handy: 2, eine Zeile) */}
              {getSkills(person).length > 0 && (
                <div className="flex flex-nowrap md:flex-wrap overflow-hidden gap-1 md:gap-2 md:justify-center">
                  {getSkills(person).map((skill, idx) => (
                    <span
                      key={idx}
                      className={`${idx >= 2 ? 'hidden md:inline-block' : 'inline-block'} min-w-0 max-w-full truncate md:whitespace-normal px-1.5 py-0.5 text-[11px] md:px-2 md:py-1 md:text-xs rounded-md md:rounded-lg border ${getSkillCategoryColors(skill.categoryName).chip}`}
                    >
                      {skill.name}
                    </span>
                  ))}
                </div>
              )}

              {/* Bringt mit (2026-11-07): Kategorien der Anzeigen „Ich bringe es selbst mit“ */}
              {person.brings?.length > 0 && (
                <div className="mt-1 md:mt-2 flex md:justify-center">
                  <span className="max-w-full truncate rounded-md border border-fp-amber/30 bg-fp-amber/10 px-1.5 py-0.5 text-[11px] text-fp-amber md:px-2 md:py-1 md:text-xs"
                    title="Bringt dieses Equipment selbst zum Dreh mit (wird nicht verliehen)">
                    🎬 Bringt mit: {person.brings.join(', ')}
                  </span>
                </div>
              )}

              {/* Profession (optional) */}
              {person.profession && (
                <div className="hidden md:flex items-center justify-center gap-2 text-fp-silver/60 text-xs mt-3 min-w-0">
                  <Briefcase className="w-3 h-3 shrink-0" />
                  <span className="truncate">{person.profession}</span>
                </div>
              )}
              {availabilityText(person) && (
                <p className="mt-1 truncate text-xs text-fp-silver/60 md:mt-2 md:text-center">📅 {availabilityText(person)}</p>
              )}
              </div>
            </div>
          ))}
        </div>

        <Pagination paginate={({ selected }) => { setPage(selected); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
          pageCount={Math.ceil(total / PER_PAGE)} forcePage={page} />

        {people.length === 0 && (
          <div className="text-center py-12">
            <PixelBild name="crew" scale={5} className="mb-4" />
            <p className="text-fp-silver/70 text-lg">
              {hasActiveFilters
                ? 'Keine Personen für diese Filter gefunden'
                : 'Noch keine Personen registriert'}
            </p>
            {hasActiveFilters && (
              <button
                onClick={clearFilters}
                className="mt-4 text-fp-cyan hover:text-fp-amber transition-colors"
              >
                Filter zurücksetzen
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// Crew-Liste nur fuer Angemeldete (Entscheidung Gruender 29.10.2026, Audit F132): Gaeste sehen diesen Hinweis, der Server liefert ihnen
// GET /people gar nicht (401). currentUser: undefined = laedt, null = Gast.
function CrewGate() {
  const navigate = useNavigate();
  return (
    <section aria-labelledby="crew-gate-title" className="mx-auto max-w-2xl px-4 py-12 text-center">
      <Users aria-hidden="true" className="mx-auto h-10 w-10 text-fp-cyan" />
      <h1 id="crew-gate-title" className="mt-4 text-3xl font-bold text-fp-silver">Crew finden</h1>
      <p className="mt-4 text-fp-silver/80">
        Die Crew-Liste sehen nur angemeldete Mitglieder. So bleiben Namen, Berufe und Fähigkeiten unter Leuten, die selbst mitmachen.
        Die Anmeldung ist kostenlos.
      </p>
      <div className="mt-7 flex flex-col items-center justify-center gap-3 sm:flex-row">
        <button type="button" onClick={() => navigate('/signup')}
          className="w-full rounded-lg bg-gradient-to-r from-fp-amber to-fp-amber-200 px-7 py-3 font-semibold text-fp-dark transition-all hover:shadow-lg sm:w-auto">
          Kostenlos mitmachen
        </button>
        <button type="button" onClick={() => navigate('/login', { state: loginState() })}
          className="w-full rounded-lg border border-fp-cyan px-7 py-3 font-semibold text-fp-cyan transition-all hover:bg-fp-cyan hover:text-fp-dark sm:w-auto">
          Anmelden
        </button>
      </div>
      <p className="mt-6 text-sm text-fp-silver/60">
        Technik und Drehorte kannst du auch ohne Konto ansehen:{' '}
        <Link to="/equipment" className="text-fp-cyan underline underline-offset-2">Angebote entdecken</Link>
      </p>
    </section>
  );
}

function PeopleList() {
  const { currentUser } = UserSessionContext();
  if (currentUser === undefined) return <SkeletonRows />;
  if (currentUser === null) return <CrewGate />;
  return <PeopleMembers />;
}

export default PeopleList;
