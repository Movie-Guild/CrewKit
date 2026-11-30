import React, { useState, useContext, useRef, useEffect } from "react";
import { useNavigate } from "react-router";
import { useFormik } from "formik";
import { object, string } from 'yup';
import { FolderOpen, Plus, X, Calendar, MapPin } from 'lucide-react';
import ApiUrlContext from "../Api";
import { UserSessionContext } from "../UserComponents/SessionContext";
import { toast } from 'react-toastify';
import GERMAN_PLZ_DATA from "../data/germanPlzData";
import PrivacyCardSelect from "../components/PrivacyCardSelect";
import CoverImageField from "./edit/CoverImageField";
import AccentPicker from "./edit/AccentPicker";
import { apiRequest, errorText } from "../utils/apiRequest";
import { GENRES } from "./ProjectEditForm";
import { getCookie } from '../utils/apiRequest';
import { fold } from '../utils/search';

function ProjectForm() {
    const apiUrl = useContext(ApiUrlContext);
    const { currentUser, role } = UserSessionContext();
    const navigate = useNavigate();

    const [dates, setDates] = useState([]);
    const [newDate, setNewDate] = useState('');
    const [newDateLabel, setNewDateLabel] = useState('');
    const [locations, setLocations] = useState([]);
    const [newLocationName, setNewLocationName] = useState('');
    const [newLocationCity, setNewLocationCity] = useState('');

    // City autocomplete state
    const [citySuggestions, setCitySuggestions] = useState([]);
    const [showCityDropdown, setShowCityDropdown] = useState(false);
    const cityInputRef = useRef(null);

    const formSchema = object({
        title: string().required('Bitte gib einen Titel ein'),
    });


    const formik = useFormik({
        initialValues: {
            title: '',
            tagline: '',
            description: '',
            genre: '',
            creator_role: '',
            privacy: 'public',
            is_published: true,
            accent_color: 'cyan',
            cover_image: null,
        },
        validationSchema: formSchema,
        onSubmit: async (values) => {
            try {
                const response = await fetch(`${apiUrl}projects`, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRF-TOKEN": getCookie('csrf_access_token')
                    },
                    credentials: 'include',
                    body: JSON.stringify({
                        ...values,
                        owner_id: role === 'owner' ? currentUser.id : null,
                        user_id: role === 'user' ? currentUser.id : null,
                    })
                });

                if (!response.ok) {
                    const err = await response.json().catch(() => ({}));
                    toast.error(errorText(err, 'Projekt konnte nicht erstellt werden'));
                    return;
                }
                const project = await response.json();

                // Drehtage/-orte nachreichen -- Fehler werden gemeldet (vorher still verschluckt)
                let failed = 0;
                for (const date of dates) {
                    const r = await apiRequest(apiUrl, `project/${project.id}/dates`, 'POST', date);
                    if (!r.ok) failed += 1;
                }
                for (const loc of locations) {
                    const r = await apiRequest(apiUrl, `project/${project.id}/locations`, 'POST', loc);
                    if (!r.ok) failed += 1;
                }
                if (failed) toast.warn(`${failed} Drehtag(e)/Drehort(e) konnten nicht gespeichert werden – bitte unter „Bearbeiten“ prüfen.`);

                toast.success('Projekt erfolgreich erstellt!');
                navigate(`/project/${project.id}`);
            } catch (error) {
                toast.error('Fehler beim Erstellen des Projekts');
            }
        }
    });

    const addDate = () => {
        if (!newDate) return;
        setDates([...dates, { date: newDate, label: newDateLabel || `Drehtag ${dates.length + 1}` }]);
        setNewDate('');
        setNewDateLabel('');
    };

    const removeDate = (index) => {
        setDates(dates.filter((_, i) => i !== index));
    };

    const addLocation = () => {
        if (!newLocationName) return;
        setLocations([...locations, { name: newLocationName, city: newLocationCity }]);
        setNewLocationName('');
        setNewLocationCity('');
    };

    const removeLocation = (index) => {
        setLocations(locations.filter((_, i) => i !== index));
    };

    // City autocomplete handler
    const handleCityChange = (e) => {
        const value = e.target.value;
        setNewLocationCity(value);

        if (value.length >= 2) {
            const lowerVal = fold(value);
            // Deduplicate cities (many PLZs share the same city)
            const seen = new Set();
            const matches = [];
            for (const item of GERMAN_PLZ_DATA) {
                if (fold(item.city).startsWith(lowerVal) && !seen.has(item.city)) {
                    seen.add(item.city);
                    matches.push(item);
                    if (matches.length >= 6) break;
                }
            }
            setCitySuggestions(matches);
            setShowCityDropdown(matches.length > 0);
        } else {
            setCitySuggestions([]);
            setShowCityDropdown(false);
        }
    };

    const selectCity = (item) => {
        setNewLocationCity(`${item.city}, ${item.state}`);
        setShowCityDropdown(false);
        setCitySuggestions([]);
    };

    // Close city dropdown on outside click
    useEffect(() => {
        const handleClickOutside = (e) => {
            if (cityInputRef.current && !cityInputRef.current.contains(e.target)) {
                setShowCityDropdown(false);
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, []);

    return (
        <div className="bg-fp-dark min-h-screen">
            <div className="max-w-3xl mx-auto px-4 py-8">
                <div className="flex items-center gap-3 mb-8">
                    <FolderOpen className="w-7 h-7 text-fp-cyan" />
                    <h1 className="ck-pixelschrift text-2xl font-bold text-fp-silver">Neues Projekt erstellen</h1>
                </div>

                <form onSubmit={formik.handleSubmit} className="space-y-6">
                    {/* Basis-Infos */}
                    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-6 space-y-4">
                        <h2 className="ck-pixelschrift text-lg font-semibold text-fp-cyan mb-4">Projektdetails</h2>

                        <div>
                            <label className="block mb-2 text-sm text-fp-silver">Titel *</label>
                            <input aria-label="Titel"
                                name="title"
                                value={formik.values.title}
                                onChange={formik.handleChange}
                                placeholder="z.B. Kurzfilm 'Licht und Schatten'"
                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan"
                            />
                            {formik.errors.title && <p className="text-fp-magenta-50 text-sm mt-1">{formik.errors.title}</p>}
                        </div>

                        <div>
                            <label className="block mb-2 text-sm text-fp-silver">Beschreibung / Synopsis</label>
                            <textarea aria-label="Beschreibung / Synopsis"
                                name="description"
                                value={formik.values.description}
                                onChange={formik.handleChange}
                                rows={4}
                                placeholder="Worum geht es in deinem Projekt? Was planst du?"
                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan"
                            />
                        </div>

                        {/* Genre + Meine Rolle */}
                        <div className="grid grid-cols-2 gap-4">
                            <div>
                                <label className="block mb-2 text-sm text-fp-silver">Genre</label>
                                <select aria-label="Genre"
                                    name="genre"
                                    value={formik.values.genre}
                                    onChange={formik.handleChange}
                                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3 text-fp-silver outline-none focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan"
                                >
                                    <option value="">Kein Genre</option>
                                    {GENRES.map(g => <option key={g} value={g}>{g}</option>)}
                                </select>
                            </div>
                            <div>
                                <label className="block mb-2 text-sm text-fp-silver">Meine Rolle im Projekt</label>
                                <input aria-label="Meine Rolle im Projekt"
                                    name="creator_role"
                                    value={formik.values.creator_role}
                                    onChange={formik.handleChange}
                                    placeholder="z.B. Regie, Produktion…"
                                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan"
                                />
                            </div>
                        </div>

                        {/* Aufmacher + Titelbild + Farbe (2026-10-04: vorher nirgends eingebbar) */}
                        <div>
                            <label className="block mb-2 text-sm text-fp-silver">Aufmacher <span className="text-fp-silver/55">(ein Satz, steht auf dem Titelbild)</span></label>
                            <input aria-label="Aufmacher (ein Satz, steht auf dem Titelbild)" name="tagline" maxLength={160} value={formik.values.tagline} onChange={formik.handleChange}
                                placeholder="z. B. Ein Sommer, ein Fluss, drei Freunde."
                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan" />
                        </div>
                        <div>
                            <label className="block mb-2 text-sm text-fp-silver">Titelbild <span className="text-fp-silver/55">(optional)</span></label>
                            <CoverImageField value={formik.values.cover_image} onChange={(url) => formik.setFieldValue('cover_image', url)} />
                        </div>
                        <div>
                            <label className="block mb-2 text-sm text-fp-silver">Akzentfarbe</label>
                            <AccentPicker value={formik.values.accent_color} onChange={(v) => formik.setFieldValue('accent_color', v)} />
                        </div>

                        {/* Sichtbarkeit */}
                        <div>
                            <label className="block mb-3 text-sm text-fp-silver font-medium">Sichtbarkeit</label>
                            <PrivacyCardSelect name="privacy" value={formik.values.privacy} onChange={formik.handleChange} />
                            <label className="mt-3 flex items-start gap-2 text-sm text-fp-silver/80">
                                <input type="checkbox" checked={!formik.values.is_published}
                                    onChange={e => formik.setFieldValue('is_published', !e.target.checked)} className="mt-1 accent-fp-cyan" />
                                <span>Erst einmal verstecken (Entwurf) – nur dein Team sieht das Projekt, bis du es veröffentlichst.
                                    <span className="block text-xs text-fp-silver/60">Genaue Drehtage und Drehorte sieht ohnehin nur das Team; Außenstehende sehen nur Monat und Stadt.</span>
                                </span>
                            </label>
                        </div>
                    </div>

                    {/* Drehtage */}
                    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-6">
                        <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2 mb-4">
                            <Calendar className="w-5 h-5" />
                            Drehtage
                        </h2>

                        {dates.length > 0 && (
                            <div className="space-y-2 mb-4">
                                {dates.map((date, i) => (
                                    <div key={i} className="flex items-center justify-between bg-fp-dark-100 rounded-lg px-4 py-2 border border-fp-cyan/10">
                                        <div className="flex items-center gap-3">
                                            <span className="text-fp-cyan font-mono text-sm">{new Date(date.date).toLocaleDateString('de-DE')}</span>
                                            <span className="text-fp-silver/70 text-sm">{date.label}</span>
                                        </div>
                                        <button aria-label="Drehtag entfernen" type="button" onClick={() => removeDate(i)} className="text-fp-silver/55 hover:text-fp-magenta-50">
                                            <X className="w-4 h-4" />
                                        </button>
                                    </div>
                                ))}
                            </div>
                        )}

                        <p className="mb-1 text-xs text-fp-silver/70">Neuer Drehtag: Datum und Bezeichnung</p>
                        <div className="flex gap-2">
                            <input aria-label="Datum"
                                type="date"
                                value={newDate}
                                onChange={(e) => setNewDate(e.target.value)}
                                className="rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm outline-none focus:border-fp-cyan"
                                style={{ colorScheme: 'dark' }}
                            />
                            <input aria-label="Bezeichnung"
                                type="text"
                                value={newDateLabel}
                                onChange={(e) => setNewDateLabel(e.target.value)}
                                placeholder="z. B. Drehtag 1"
                                className="flex-1 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm placeholder-fp-silver/55 outline-none focus:border-fp-cyan"
                            />
                            <button aria-label="Drehtag hinzufügen"
                                type="button"
                                onClick={addDate}
                                className="px-3 py-2 bg-fp-cyan/20 text-fp-cyan rounded-lg hover:bg-fp-cyan/30 transition-colors text-sm"
                            >
                                <Plus className="w-4 h-4" />
                            </button>
                        </div>
                    </div>

                    {/* Drehorte */}
                    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-6">
                        <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2 mb-4">
                            <MapPin className="w-5 h-5" />
                            Drehorte
                        </h2>

                        {locations.length > 0 && (
                            <div className="space-y-2 mb-4">
                                {locations.map((loc, i) => (
                                    <div key={i} className="flex items-center justify-between bg-fp-dark-100 rounded-lg px-4 py-2 border border-fp-cyan/10">
                                        <div className="flex items-center gap-3">
                                            <span className="text-fp-silver text-sm font-medium">{loc.name}</span>
                                            {loc.city && <span className="text-fp-silver/60 text-sm">{loc.city}</span>}
                                        </div>
                                        <button aria-label="Drehort entfernen" type="button" onClick={() => removeLocation(i)} className="text-fp-silver/55 hover:text-fp-magenta-50">
                                            <X className="w-4 h-4" />
                                        </button>
                                    </div>
                                ))}
                            </div>
                        )}

                        <p className="mb-1 text-xs text-fp-silver/70">Neuer Drehort: Name und Stadt</p>
                        <div className="flex gap-2">
                            <input
                                aria-label="Name"
                                type="text"
                                value={newLocationName}
                                onChange={(e) => setNewLocationName(e.target.value)}
                                placeholder="z. B. Stadtpark"
                                className="flex-1 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm placeholder-fp-silver/55 outline-none focus:border-fp-cyan"
                            />
                            <div ref={cityInputRef} className="relative w-28 sm:w-48">
                                <input
                                    aria-label="Stadt"
                                    type="text"
                                    value={newLocationCity}
                                    onChange={handleCityChange}
                                    onFocus={() => {
                                        if (citySuggestions.length > 0) setShowCityDropdown(true);
                                    }}
                                    placeholder="Stadt"
                                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm placeholder-fp-silver/55 outline-none focus:border-fp-cyan"
                                />
                                {showCityDropdown && citySuggestions.length > 0 && (
                                    <div className="absolute z-50 w-64 mt-1 bg-fp-dark-50 border border-fp-cyan/30 rounded-lg shadow-lg max-h-48 overflow-y-auto">
                                        {citySuggestions.map((item, idx) => (
                                            <button
                                                key={`${item.city}-${idx}`}
                                                type="button"
                                                onClick={() => selectCity(item)}
                                                className="w-full px-4 py-2 text-left text-fp-silver hover:bg-fp-cyan/20 transition-colors flex justify-between items-center"
                                            >
                                                <span className="font-medium text-sm">{item.city}</span>
                                                <span className="text-fp-silver/60 text-xs">{item.state}</span>
                                            </button>
                                        ))}
                                    </div>
                                )}
                            </div>
                            <button aria-label="Drehort hinzufügen"
                                type="button"
                                onClick={addLocation}
                                className="px-3 py-2 bg-fp-cyan/20 text-fp-cyan rounded-lg hover:bg-fp-cyan/30 transition-colors text-sm"
                            >
                                <Plus className="w-4 h-4" />
                            </button>
                        </div>
                    </div>

                    {/* Submit */}
                    <button
                        type="submit"
                        className="w-full py-4 bg-fp-amber text-fp-dark font-bold text-lg rounded-xl hover:bg-fp-magenta-200 hover:text-white hover:shadow-[0_0_20px_rgba(255,0,110,0.4)] transition-all duration-300"
                    >
                        Projekt erstellen
                    </button>
                </form>
            </div>
        </div>
    );
}

export default ProjectForm;
