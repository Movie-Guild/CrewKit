import React, { useContext, useState, useEffect } from 'react';
import Logo from '../design/Logo';
import { istPixel } from '../design/design';
import { TravelingAwards } from '../components/CommunityEdits'
import { Link, useNavigate } from 'react-router';
import { UserSessionContext } from '../UserComponents/SessionContext';
import ApiUrlContext from '../Api';
import { EQUIPMENT_TAXONOMY } from '../data/equipmentTaxonomy';
import { Search, MapPin, Film, User, Users, Plus } from 'lucide-react';
import { getSkillCategoryColors } from '../utils/skillColors';
import { imgProps, SIZES } from '../utils/images';
import { shortPersonName } from '../utils/names';
import { SkeletonRows } from '../components/Skeleton';
import GuestLanding from './GuestLanding'
import PixelIcon, { PixelBild } from '../design/PixelIcon';
import { symbolFuer } from '../design/kategorie';

function HomePage() {
  const navigate = useNavigate();
  const { currentUser } = UserSessionContext();
  const apiUrl = useContext(ApiUrlContext);

  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [locationFilter, setLocationFilter] = useState('');
  const [people, setPeople] = useState([]);
  const [loadingPeople, setLoadingPeople] = useState(true);
  const [equipmentArray, setEquipmentArray] = useState([]);

  // Fetch Equipment für Homepage-Preview (nur angemeldet -- Gaeste sehen GuestLanding)
  useEffect(() => {
    if (!currentUser) return;
    fetch(`${apiUrl}equipment`)
      .then(r => r.ok ? r.json() : [])
      .then(setEquipmentArray)
      .catch(() => {})
  }, [apiUrl, currentUser])

  // Fetch Users + Owners für Crew-Section
  useEffect(() => {
    if (!currentUser) return;
    // GET /people (2026-10-29): eine Person nur einmal (vorher Nutzer- UND Anbieter-Konto derselben Person als zwei Karten)
    const fetchPeople = async () => {
      try {
        const res = await fetch(`${apiUrl}people?per_page=8`, { credentials: 'include' });
        const data = res.ok ? await res.json() : null;
        setPeople(data?.items || []);
      } catch (err) {
        console.error('Fehler beim Laden der Personen:', err);
      } finally {
        setLoadingPeople(false);
      }
    };
    fetchPeople();
  }, [apiUrl, currentUser]);

  // Privacy: Nur Vorname + Initial
  const getPrivateName = (firstName, lastName) => shortPersonName(firstName, lastName, 'Anonym');

  // Skills auslesen (max 3)
  const getSkills = (person) => {
    if (!person.user_skills || person.user_skills.length === 0) return [];
    return person.user_skills.slice(0, 3)
      .map(us => ({ name: us.skill?.name || '', categoryName: us.skill?.skill_category?.name }))
      .filter(s => s.name);
  };

  // Gleiche Taxonomie wie CategoryFilter.jsx (Anzeigen-Erstellung + Equipment-Filter),
  // damit die Werte hier exakt den gespeicherten `type`-Werten entsprechen.
  const categories = [
    { value: 'all', label: 'Alle Kategorien', icon: '🎬' },
    ...EQUIPMENT_TAXONOMY.equipment.map(cat => ({ value: cat.name, label: cat.name, icon: cat.icon })),
  ];

  const handleSearch = () => {
    navigate('/equipment', {
      state: { category: selectedCategory !== 'all' ? selectedCategory : null },
    });
  };


  const displayedEquipment = equipmentArray?.slice(0, 12) || [];

  // Gaeste: eigene Startseite ohne Nutzer-Inhalte (2026-10-28, darf in den Google-Index).
  // undefined = Sitzung wird noch geprueft -> leere Flaeche statt kurz die falsche Seite.
  if (currentUser === undefined) return <div className="min-h-screen bg-fp-dark" />;
  if (!currentUser) return <GuestLanding />;

  return (
    <div className="min-h-screen bg-fp-dark text-fp-silver">
      {/* Hero Section mit Suchleiste */}
      <div className={`bg-gradient-to-b from-fp-dark-100 to-fp-dark py-3 md:py-16 px-4`}>
        <div className="max-w-6xl mx-auto">
          {/* Logo & Tagline */}
          {/* Handy eingeloggt (2026-10-19): Logo steht schon in der Kopfleiste -> Suche ganz oben */}
          <div className="text-center mb-5 md:mb-8 sr-only md:not-sr-only">
            <h1 className="text-3xl md:text-5xl font-bold mb-2 md:mb-3 flex items-center justify-center gap-3">
              <Logo gross />
            </h1>
            <p className="text-base md:text-xl text-fp-silver/70">
              Equipment & Talent für deine Film-Projekte
            </p>
          </div>

          {/* Suchleiste mit integrierten Filtern */}
          <div className="bg-fp-dark-50 rounded-lg p-3 md:p-6 shadow-2xl">
            <div className="grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-4">
              {/* Kategorie Dropdown */}
              <div className="md:col-span-3">
                <select aria-label="Kategorie"
                  value={selectedCategory}
                  onChange={(e) => setSelectedCategory(e.target.value)}
                  className="w-full px-3 md:px-4 py-2 md:py-3 text-sm md:text-base bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-amber focus:outline-none"
                >
                  {categories.map((cat) => (
                    <option key={cat.value} value={cat.value}>
                      {istPixel() || !cat.icon ? cat.label : `${cat.icon} ${cat.label}`}
                    </option>
                  ))}
                </select>
              </div>

              {/* Suchfeld */}
              <div className="md:col-span-6">
                <div className="relative">
                  <Search className="absolute left-3 top-2.5 md:top-3.5 w-4 h-4 md:w-5 md:h-5 text-fp-silver/60" />
                  <input aria-label="Suche"
                    type="text"
                    placeholder="Suche Equipment, Skills oder Projekte..."
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    className="w-full pl-9 md:pl-10 pr-3 md:pr-4 py-2 md:py-3 text-sm md:text-base bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-amber focus:outline-none"
                  />
                </div>
              </div>

              {/* Ort Filter */}
              <div className="md:col-span-3">
                <div className="relative">
                  <MapPin className="absolute left-3 top-2.5 md:top-3.5 w-4 h-4 md:w-5 md:h-5 text-fp-silver/60" />
                  <input aria-label="Ort"
                    type="text"
                    placeholder="Ort"
                    value={locationFilter}
                    onChange={(e) => setLocationFilter(e.target.value)}
                    className="w-full pl-9 md:pl-10 pr-3 md:pr-4 py-2 md:py-3 text-sm md:text-base bg-fp-dark text-fp-silver rounded-lg border border-fp-cyan/30 focus:border-fp-cyan focus:outline-none"
                  />
                </div>
              </div>
            </div>

            {/* Such-Button */}
            <button
              onClick={handleSearch}
              className="w-full mt-3 md:mt-4 py-2 md:py-3 text-sm md:text-base bg-gradient-to-r from-fp-amber to-fp-amber-200 text-fp-dark font-semibold rounded-lg hover:shadow-lg transition-all duration-200"
            >
              Suchen
            </button>
          </div>

          {/* Anzeige aufgeben CTA - Kleinanzeigen Style */}
          <div className={`mt-4 md:mt-6 hidden md:flex flex-col sm:flex-row items-center justify-center gap-2 md:gap-4 text-center`}>
            <span className="text-sm md:text-base text-fp-silver/70">Du hast Equipment? Verleih es oder bring es selbst mit zum Dreh.</span>
            <button
              onClick={() => navigate('/list_equipment')}
              className="px-4 py-2 md:px-6 md:py-3 text-sm md:text-base bg-fp-magenta-200 text-white font-semibold rounded-lg hover:bg-fp-magenta/80 hover:shadow-[0_0_20px_rgba(255,0,110,0.4)] transition-all duration-300 flex items-center gap-2"
            >
              <Plus className="w-5 h-5" />
              Anzeige aufgeben
            </button>
          </div>
        </div>
      </div>

      {/* Equipment Grid */}
      <div className="max-w-7xl mx-auto px-4 py-5 md:py-12">
        <h2 className="ck-pixelschrift text-xl md:text-2xl font-semibold mb-3 md:mb-6 text-fp-silver">
          Verfügbares Equipment
        </h2>

        {/* Handy (2026-10-17): zwei Kacheln nebeneinander mit kleinerem Bild -- vorher eine 300-px-Karte pro Zeile */}
        <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3 md:gap-4">
          {displayedEquipment.map((item, idx) => (
            // Echter Link statt div+onClick (28.11.2026, WCAG 2.1.1): vorher mit der Tastatur nicht erreichbar
            <Link
              key={item.id}
              to={`/equipment/${item.id}`}
              className={`${idx >= 6 ? 'hidden md:block ' : 'block '}bg-fp-dark-50 rounded-lg overflow-hidden cursor-pointer hover:shadow-xl hover:scale-105 transition-all duration-200 border border-fp-cyan/20 hover:border-fp-amber`}
            >
              {/* Equipment Bild */}
              <div className="h-28 md:h-48 bg-fp-dark-100 flex items-center justify-center relative">
                {item.equipment_image ? (
                  <img
                    alt={item.name}
                    className="w-full h-full object-cover"
                    {...imgProps(item.equipment_image, SIZES.card)}
                  />
                ) : (
                  <><PixelBild name={symbolFuer(item.listing_type, item.type)} scale={3} className="md:hidden" klassik={<Film className="w-10 h-10 md:w-16 md:h-16 text-fp-silver/55" />} /><PixelBild name={symbolFuer(item.listing_type, item.type)} scale={5} className="hidden md:inline-grid" /></>
                )}
              </div>

              {/* Equipment Info */}
              <div className="p-3 md:p-4">
                <h3 className="text-sm md:text-base font-semibold text-fp-silver truncate">
                  {item.name}
                </h3>
                <p className="text-sm text-fp-silver/70 truncate mt-1">
                  {item.type}
                </p>
                <div className="mt-1 md:mt-3 flex items-center justify-end">
                  <span className="text-xs text-fp-silver/60 truncate">
                    {item.city || 'Standort'}
                  </span>
                </div>
              </div>
            </Link>
          ))}
        </div>

        {/* Mehr Equipment Button */}
        <div className="text-center mt-5 md:mt-8">
          <button
            onClick={() => navigate('/equipment')}
            className="px-8 py-3 bg-fp-dark-50 text-fp-amber border border-fp-amber rounded-lg hover:bg-fp-amber hover:text-fp-dark transition-all duration-200"
          >
            Alle Anzeigen ansehen
          </button>
        </div>
      </div>

      {/* Aktive Crew-Mitglieder Section */}
      <div className="bg-fp-dark-100 py-5 md:py-12 px-4">
        <div className="max-w-7xl mx-auto">
          <div className="flex items-center justify-between mb-3 md:mb-6">
            <div className="flex items-center gap-3">
              <Users className="w-6 h-6 md:w-7 md:h-7 text-fp-cyan" />
              <h2 className="ck-pixelschrift text-xl md:text-2xl font-semibold text-fp-silver">
                Aktive Crew-Mitglieder
              </h2>
            </div>
            <button
              onClick={() => navigate('/people')}
              className="text-fp-cyan hover:text-fp-amber transition-colors text-sm"
            >
              Alle anzeigen →
            </button>
          </div>

          {loadingPeople ? (
            <SkeletonRows count={4} label="Crew wird geladen" />
          ) : (
            <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3 md:gap-4">
              {people.slice(0, 8).map((person, idx) => (
                <div
                  key={`${person._type}-${person.id}`}
                  className={`${idx >= 4 ? 'hidden md:block ' : ''}bg-fp-dark-50 rounded-lg p-3 md:p-4 border border-fp-cyan/20 hover:border-fp-cyan/50 transition-all duration-300 cursor-pointer hover:shadow-[0_0_15px_rgba(0,217,255,0.2)]`}
                  // Nach explizitem Typ, nicht nach stripe_id raten (siehe oben)
                  onClick={() => navigate(person._type === 'owner' ? `/equipment_owner/${person.id}` : `/user/profile/${person.id}`)}
                >
                  {/* Profilbild */}
                  <div className="flex justify-center mb-2 md:mb-4">
                    <div className={`w-14 h-14 md:w-20 md:h-20 rounded-full bg-fp-dark border-2 border-fp-cyan/30 overflow-hidden flex items-center justify-center`}>
                      {person.profileImage ? (
                        <img
                          alt={person.firstName}
                          className="w-full h-full object-cover"
                          {...imgProps(person.profileImage, SIZES.avatar, { onError: (e) => { e.target.style.display = 'none'; } })}
                        />
                      ) : null}
                      {!person.profileImage && <PixelIcon name="crew" scale={2} className="md:w-12 md:h-12" klassik={<User className="w-10 h-10 text-fp-cyan/50" />} />}
                    </div>
                  </div>

                  {/* Name */}
                  <h3 className="text-sm md:text-lg font-semibold text-fp-silver text-center mb-1 md:mb-2 truncate">
                    {getPrivateName(person.firstName, person.lastName)}
                  </h3>

                  {/* Standort */}
                  <div className="flex items-center justify-center gap-1 md:gap-2 text-fp-silver/70 text-xs md:text-sm mb-2 md:mb-3">
                    <MapPin className="w-4 h-4 text-fp-amber" />
                    <span>{person.state || person.city || 'Deutschland'}</span>
                  </div>

                  {/* Skills */}
                  {getSkills(person).length > 0 && (
                    <div className="flex flex-wrap gap-1 justify-center">
                      {getSkills(person).map((skill, idx) => (
                        <span
                          key={idx}
                          className={`${idx >= 2 ? 'hidden md:inline-block' : 'inline-block'} max-w-full truncate md:whitespace-normal px-2 py-0.5 text-xs rounded border ${getSkillCategoryColors(skill.categoryName).chip}`}
                        >
                          {skill.name}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Alle Personen Button */}
          <div className="text-center mt-5 md:mt-8">
            <button
              onClick={() => navigate('/people')}
              className="px-8 py-3 bg-fp-dark-50 text-fp-cyan border border-fp-cyan rounded-lg hover:bg-fp-cyan hover:text-fp-dark transition-all duration-200"
            >
              Alle Crew-Mitglieder ansehen
            </button>
          </div>
        </div>
      </div>

      {/* Our Story Section */}
      <div className="bg-fp-dark-100 py-6 md:py-16 px-4">
        <div className="max-w-4xl mx-auto">
          <h2 className="ck-pixelschrift text-2xl md:text-3xl font-bold text-center mb-5 md:mb-8 text-fp-silver">
            Über CrewKit
          </h2>
          <div className="text-fp-silver/80 space-y-4 text-base md:text-lg leading-relaxed">
            <p>
              Filmleute aus Schule, Uni und Hobby leihen sich Technik, finden Crew und drehen zusammen.
            </p>
            {/* Wanderpokale (2026-10-06): aktuelle Spitzenreiter der Community */}
            <div className="flex justify-center"><TravelingAwards /></div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default HomePage;
