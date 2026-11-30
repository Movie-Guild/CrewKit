import React, { useState, useEffect, useContext, useCallback } from "react";
import { STATUS_FILTERS } from '../data/projectStatus';
import { SaveSearchButton } from '../components/SavedSearches';
import { Link } from "react-router";
import { Plus, FolderOpen, Search, X, Filter, ChevronDown } from 'lucide-react';
import ProjectCard from "./ProjectCard";
import ApiUrlContext from "../Api";
import { UserSessionContext } from "../UserComponents/SessionContext";
import LoadingPage from "../ExtraPageComponents/LoadingPage";
import Pagination from "../PaginationComponents/Pagination";
import { PixelBild } from '../design/PixelIcon';

const PER_PAGE = 24;
const GENRES = ['Kurzfilm', 'Spielfilm', 'Dokumentarfilm', 'Musikvideo', 'Werbung/Commercial', 'Imagefilm', 'Webvideo', 'Sonstiges'];

function ProjectCollection() {
    const apiUrl = useContext(ApiUrlContext);
    const { currentUser } = UserSessionContext();

    // Seiten auf dem Server (2026-10-29, GESAMTPRUEFUNG F84): vorher kam jedes Projekt auf einmal
    const [projects, setProjects] = useState([]);
    const [total, setTotal] = useState(0);
    const [page, setPage] = useState(0);
    const [loading, setLoading] = useState(true);
    const [statusFilter, setStatusFilter] = useState('all');
    const [genreFilter, setGenreFilter] = useState('');
    const [searchTerm, setSearchTerm] = useState('');
    const [openOnly, setOpenOnly] = useState(false);
    const [showGenreDropdown, setShowGenreDropdown] = useState(false);

    const fetchProjects = useCallback(() => {
        setLoading(true);
        const params = new URLSearchParams({ page: String(page + 1), per_page: String(PER_PAGE) });
        if (statusFilter !== 'all') params.set('status', statusFilter);
        if (genreFilter) params.set('genre', genreFilter);
        if (searchTerm.trim()) params.set('search', searchTerm.trim());
        if (openOnly) params.set('open_only', '1');

        fetch(`${apiUrl}projects?${params.toString()}`, { credentials: 'include' })
            .then(r => r.json())
            .then(data => { setProjects(data?.items || []); setTotal(data?.total || 0); setLoading(false); })
            .catch(() => setLoading(false));
    }, [apiUrl, page, statusFilter, genreFilter, searchTerm, openOnly]);

    // Filter geändert -> zurück auf Seite 1
    useEffect(() => { setPage(0); }, [statusFilter, genreFilter, searchTerm, openOnly]);

    useEffect(() => {
        const timer = setTimeout(fetchProjects, searchTerm ? 300 : 0);
        return () => clearTimeout(timer);
    }, [fetchProjects, searchTerm]);

    const clearFilters = () => {
        setStatusFilter('all');
        setGenreFilter('');
        setSearchTerm('');
        setOpenOnly(false);
    };

    const hasActiveFilters = statusFilter !== 'all' || genreFilter || searchTerm || openOnly;

    return (
        <div className="bg-fp-dark min-h-screen">
            <div className="max-w-7xl mx-auto px-3 md:px-4 py-4 md:py-8">
                {/* Header */}
                <div className="flex items-center justify-between mb-3 md:mb-6">
                    <div className="flex items-center gap-2 md:gap-3">
                        <FolderOpen className="w-5 h-5 md:w-7 md:h-7 text-fp-cyan" />
                        <h1 className="ck-pixelschrift text-xl md:text-2xl font-bold text-fp-silver">Projekte</h1>
                        {!loading && (
                            <span className="text-fp-silver/60 text-sm">({total})</span>
                        )}
                    </div>
                    <div className="flex items-center gap-2">
                    {/* Fertige Filme (2026-10-20) */}
                    <Link to="/gedreht" className="px-3 py-1.5 md:px-4 md:py-2 text-sm rounded-lg border border-fp-amber/40 text-fp-amber hover:bg-fp-amber/10">Gedreht</Link>
                    {currentUser && (
                        <Link
                            to="/project/new"
                            className="px-3 py-1.5 md:px-4 md:py-2 text-sm md:text-base bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white hover:shadow-[0_0_15px_rgba(255,0,110,0.5)] transition-all duration-300 flex items-center gap-1.5 md:gap-2"
                        >
                            <Plus className="w-4 h-4" />
                            Neues Projekt
                        </Link>
                    )}
                    </div>
                </div>

                {/* Such- und Filterleiste */}
                <div className="mb-3 md:mb-5 space-y-2 md:space-y-3">
                    {/* Suchfeld */}
                    <div className="relative">
                        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-fp-silver/55" />
                        <input aria-label="Projekte suchen"
                            type="text"
                            value={searchTerm}
                            onChange={e => setSearchTerm(e.target.value)}
                            placeholder="Projekt suchen (Titel, Genre, Tags…)"
                            className="w-full pl-9 md:pl-10 pr-10 py-2 md:py-2.5 rounded-lg border border-fp-cyan/30 bg-fp-dark-50 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan text-sm"
                        />
                        {searchTerm && (
                            <button aria-label="Suche leeren" onClick={() => setSearchTerm('')} className="absolute right-3 top-1/2 -translate-y-1/2 text-fp-silver/55 hover:text-fp-silver">
                                <X className="w-4 h-4" />
                            </button>
                        )}
                    </div>

                    {/* Filter-Zeile */}
                    <div className="flex flex-wrap items-center gap-1.5 md:gap-2">
                        {/* Status-Tabs -- Handy (2026-10-19): kleine Pillen, 2 statt 3 Zeilen */}
                        {STATUS_FILTERS.map(({ key, label }) => (
                            <button
                                key={key}
                                onClick={() => setStatusFilter(key)}
                                className={`px-2.5 py-1 text-xs md:px-3 md:py-1.5 md:text-sm rounded-full md:rounded-lg font-medium transition-all border ${
                                    statusFilter === key
                                        ? 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/50'
                                        : 'bg-fp-dark-50 text-fp-silver/70 border-fp-cyan/20 hover:border-fp-cyan/40'
                                }`}
                            >
                                {label}
                            </button>
                        ))}

                        {/* Genre-Dropdown */}
                        <div className="relative">
                            <button
                                onClick={() => setShowGenreDropdown(v => !v)}
                                className={`flex items-center gap-1.5 px-2.5 py-1 text-xs md:px-3 md:py-1.5 md:text-sm rounded-full md:rounded-lg font-medium transition-all border ${
                                    genreFilter
                                        ? 'bg-fp-magenta/20 text-fp-magenta-50 border-fp-magenta/40'
                                        : 'bg-fp-dark-50 text-fp-silver/70 border-fp-cyan/20 hover:border-fp-cyan/40'
                                }`}
                            >
                                <Filter className="w-3.5 h-3.5" />
                                {genreFilter || 'Genre'}
                                <ChevronDown className="w-3.5 h-3.5" />
                            </button>
                            {showGenreDropdown && (
                                <div className="absolute top-full left-0 mt-1 bg-fp-dark-50 border border-fp-cyan/30 rounded-lg shadow-lg z-20 min-w-44">
                                    <button
                                        onClick={() => { setGenreFilter(''); setShowGenreDropdown(false); }}
                                        className="w-full text-left px-4 py-2 text-sm text-fp-silver/60 hover:bg-fp-cyan/10"
                                    >
                                        Alle Genres
                                    </button>
                                    {GENRES.map(g => (
                                        <button
                                            key={g}
                                            onClick={() => { setGenreFilter(g); setShowGenreDropdown(false); }}
                                            className={`w-full text-left px-4 py-2 text-sm hover:bg-fp-cyan/10 ${genreFilter === g ? 'text-fp-magenta-50 font-medium' : 'text-fp-silver'}`}
                                        >
                                            {g}
                                        </button>
                                    ))}
                                </div>
                            )}
                        </div>

                        {/* Offene Stellen Toggle */}
                        <button
                            onClick={() => setOpenOnly(v => !v)}
                            className={`flex items-center gap-1.5 px-2.5 py-1 text-xs md:px-3 md:py-1.5 md:text-sm rounded-full md:rounded-lg font-medium transition-all border ${
                                openOnly
                                    ? 'bg-fp-amber/20 text-fp-amber border-fp-amber/40'
                                    : 'bg-fp-dark-50 text-fp-silver/70 border-fp-cyan/20 hover:border-fp-cyan/40'
                            }`}
                        >
                            Offene Stellen
                        </button>

                        {/* Suche speichern + benachrichtigen (2026-10-06) */}
                        <SaveSearchButton kind="project" filters={{ search: searchTerm, genre: genreFilter, open_only: openOnly }} className="py-1.5" />

                        {/* Filter zurücksetzen */}
                        {hasActiveFilters && (
                            <button
                                onClick={clearFilters}
                                className="flex items-center gap-1 px-2.5 py-1 text-xs md:px-3 md:py-1.5 md:text-sm rounded-full md:rounded-lg text-fp-silver/60 hover:text-fp-silver border border-fp-silver/20 hover:border-fp-silver/40 transition-all"
                            >
                                <X className="w-3.5 h-3.5" />
                                Zurücksetzen
                            </button>
                        )}
                    </div>
                </div>

                {/* Projekte Grid */}
                {loading ? (
                    <LoadingPage loadDetails="Projekte" variant="cards" />
                ) : projects.length === 0 ? (
                    <div className="text-center py-16 bg-fp-dark-50 rounded-lg border border-fp-cyan/20">
                        <PixelBild name="klappe" scale={5} className="mb-4" klassik={<FolderOpen className="w-16 h-16 text-fp-silver/20 mx-auto mb-4" />} />
                        <h2 className="text-xl font-semibold text-fp-silver/70 mb-2">
                            {hasActiveFilters ? 'Keine Projekte gefunden' : 'Noch keine Projekte'}
                        </h2>
                        <p className="text-fp-silver/60 mb-4">
                            {hasActiveFilters
                                ? 'Versuche andere Filter oder Suchbegriffe.'
                                : 'Leg ein Projekt an: Drehtage, Crew, Technik und Dispo an einem Ort.'}
                        </p>
                        {!hasActiveFilters && currentUser && (
                            <Link
                                to="/project/new"
                                className="inline-flex items-center gap-2 px-6 py-3 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white transition-all"
                            >
                                <Plus className="w-5 h-5" />
                                Projekt erstellen
                            </Link>
                        )}
                    </div>
                ) : (<>
                    <h2 className="sr-only">Ergebnisse</h2>
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 md:gap-4">
                        {projects.map(project => (
                            <ProjectCard key={project.id} project={project} />
                        ))}
                    </div>
                    <Pagination paginate={({ selected }) => { setPage(selected); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
                        pageCount={Math.ceil(total / PER_PAGE)} forcePage={page} />
                </>)}
            </div>

            {/* Close genre dropdown on outside click */}
            {showGenreDropdown && (
                <div className="fixed inset-0 z-10" onClick={() => setShowGenreDropdown(false)} />
            )}
        </div>
    );
}

export default ProjectCollection;
