import React, { useState, useContext, useEffect } from "react";
import { PROJECT_STATUSES } from '../data/projectStatus';
import { useParams, useNavigate, Link } from "react-router";
import { useFormik } from "formik";
import { object, string } from 'yup';
import { FolderOpen, ArrowLeft, Bell, Save } from 'lucide-react';
import ApiUrlContext from "../Api";
import { UserSessionContext } from "../UserComponents/SessionContext";
import { toast } from 'react-toastify';
import LoadingPage from "../ExtraPageComponents/LoadingPage";
import PrivacyCardSelect from "../components/PrivacyCardSelect";
import { apiRequest, errorText } from "../utils/apiRequest";
import CoverImageField from "./edit/CoverImageField";
import AccentPicker from "./edit/AccentPicker";
import DatesEditor from "./edit/DatesEditor";
import LocationsEditor from "./edit/LocationsEditor";
import LinksEditor from "./edit/LinksEditor";

// Projekt bearbeiten -- neu gebaut im Umbau Projekte (2026-10-04, CREWKIT_PROJEKTAUFBAU.md
// Abschnitt 8). Vorher: nur Titel/Beschreibung/Status/Sichtbarkeit + Drehtage/-orte, die erst
// beim Speichern am Ende verschickt wurden (Fehler wurden verschluckt); Titelbild, Aufmacher,
// Farbe, Genre, Tags, eigene Rolle liessen sich gar nicht aendern.
// Jetzt: Grunddaten speichern per Knopf; Drehtage, Drehorte und Links speichern SOFORT
// pro Eintrag (mit Rueckmeldung).
export const GENRES = ['Kurzfilm', 'Spielfilm', 'Dokumentarfilm', 'Musikvideo', 'Werbung/Commercial', 'Imagefilm', 'Webvideo', 'Serie/Webserie', 'Sonstiges'];
const BASE_FIELDS = ['title', 'tagline', 'description', 'genre', 'creator_role', 'tags', 'status', 'privacy', 'is_published', 'accent_color', 'cover_image'];
const FIELD_DEFAULTS = { cover_image: null, accent_color: 'cyan', status: 'planning', privacy: 'public', is_published: true };

// Was Aussenstehende sehen (Plakat-Ansicht) -- gleiche Regeln wie core/project_access.py
const PUBLIC_PARTS = [
  ['🌍', 'Titel, Aufmacher, Titelbild, Beschreibung, Genre, Status'],
  ['🌍', 'Offene Rollen, Bedarf und das Team (Funktion; Namen nur für Eingeloggte)'],
  ['🌍', 'Grober Zeitraum (Monat) und Städte der Drehorte'],
  ['🌍', 'Bilder und Links, die ihr als „öffentlich“ markiert, Fragen & Kommentare'],
  ['🔒', 'Genaue Drehtage, Uhrzeiten, Drehorte und Adressen'],
  ['🔒', 'Aufgaben, Team-Chat, interne Bilder/Links (Drehbuch, Dispo), Kontaktdaten'],
];
const inputClass = "w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-2.5 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan";
const labelClass = "block mb-1.5 text-sm text-fp-silver";
const SECTIONS = [
    { id: 'grunddaten', label: 'Grunddaten' },
    { id: 'look', label: 'Titelbild & Farbe' },
    { id: 'status', label: 'Status & Sichtbarkeit' },
    { id: 'drehtage', label: 'Drehtage' },
    { id: 'drehorte', label: 'Drehorte' },
    { id: 'links', label: 'Links' },
];

function Section({ id, title, hint, children }) {
    return (
        <section id={id} className="scroll-mt-24 rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-5 sm:p-6">
            <h2 className="text-lg font-semibold text-fp-cyan">{title}</h2>
            {hint && <p className="mb-4 mt-1 text-xs text-fp-silver/60">{hint}</p>}
            <div className={hint ? '' : 'mt-4'}>{children}</div>
        </section>
    );
}

function ProjectEditForm() {
    const { id } = useParams();
    const apiUrl = useContext(ApiUrlContext);
    const { currentUser, role } = UserSessionContext();
    const navigate = useNavigate();

    const [project, setProject] = useState(null);
    const [loadError, setLoadError] = useState(null);
    const [dates, setDates] = useState([]);
    const [locations, setLocations] = useState([]);
    const [links, setLinks] = useState([]);
    const [extension, setExtension] = useState(null);   // { newEnd } wenn ein Drehtag ein aktives Projekt verlaengert
    const [extensionNotify, setExtensionNotify] = useState('all');

    const formik = useFormik({
        initialValues: {
            title: '', tagline: '', description: '', genre: '', creator_role: '', tags: '',
            status: 'planning', privacy: 'public', is_published: true, accent_color: 'cyan', cover_image: null,
        },
        // KEIN enableReinitialize: resetForm() unten setzt die geladenen Werte als Ausgangsstand;
        // mit enableReinitialize wuerde Formik danach wieder auf die leeren Startwerte zurueckspringen.
        validationSchema: object({ title: string().trim().required('Bitte gib einen Titel ein') }),
        onSubmit: async (values) => {
            // Nur geaenderte Felder schicken -- leere Texte als null
            const changed = {};
            for (const key of BASE_FIELDS) {
                if (values[key] !== formik.initialValues[key]) {
                    const v = values[key];
                    changed[key] = typeof v === 'string' && key !== 'title' ? (v.trim() || null) : v;
                }
            }
            if (Object.keys(changed).length === 0) { toast.info('Keine Änderungen'); return; }
            const { ok, data } = await apiRequest(apiUrl, `project/${id}`, 'PATCH', changed);
            if (!ok) { toast.error(errorText(data, 'Speichern fehlgeschlagen')); return; }
            applyProject(data);
            toast.success('Projekt gespeichert');
        },
    });

    const applyProject = (data) => {
        setProject(data);
        formik.resetForm({ values: Object.fromEntries(BASE_FIELDS.map(k => [k, data[k] ?? (k in FIELD_DEFAULTS ? FIELD_DEFAULTS[k] : '')])) });
    };

    useEffect(() => {
        let cancelled = false;
        apiRequest(apiUrl, `project/${id}`).then(({ ok, data }) => {
            if (cancelled) return;
            if (!ok) { setLoadError(errorText(data, 'Projekt konnte nicht geladen werden')); return; }
            applyProject(data);
            setDates(data.dates || []);
            setLocations(data.locations || []);
        });
        apiRequest(apiUrl, `project/${id}/links`).then(({ ok, data }) => { if (!cancelled && ok && Array.isArray(data)) setLinks(data); });
        return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur beim Laden; applyProject/formik aendern sich bei jeder Eingabe
    }, [apiUrl, id]);

    // Sprungziel aus der Projektseite (z. B. /project/7/edit#drehorte): erst nach dem Laden scrollen
    const hasProject = Boolean(project);
    useEffect(() => {
        if (!hasProject || !window.location.hash) return;
        const el = document.getElementById(window.location.hash.slice(1));
        if (el) setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
    }, [hasProject]);

    // Ungespeicherte Grunddaten: Warnung beim Verlassen/Neuladen der Seite
    useEffect(() => {
        if (!formik.dirty) return undefined;
        const warn = (e) => { e.preventDefault(); e.returnValue = ''; };
        window.addEventListener('beforeunload', warn);
        return () => window.removeEventListener('beforeunload', warn);
    }, [formik.dirty]);

    if (loadError) {
        return (
            <div className="min-h-screen bg-fp-dark px-4 py-16 text-center">
                <p className="text-fp-silver/70">{loadError}</p>
                <Link to="/projects" className="mt-4 inline-block text-fp-cyan">Zu den Projekten</Link>
            </div>
        );
    }
    if (!project) return <LoadingPage loadDetails="Projekt" />;

    // Rechte rechnet der Server aus (project.viewer, beide Konten einer Person; Eingeladene
    // ohne Zusage haben noch keine). Gleiche Regel wie in ProjectDisplay.jsx.
    const canEdit = ['creator', 'admin', 'editor'].includes(project.viewer?.permission);
    // Wer das Projekt sieht, entscheiden nur Ersteller:in/Admins (Server prueft das ebenso)
    const isAdmin = ['creator', 'admin'].includes(project.viewer?.permission);
    if (!canEdit) {
        return (
            <div className="min-h-screen bg-fp-dark px-4 py-16 text-center">
                <p className="text-fp-silver/70">Nur Ersteller:in, Admins und Mitglieder mit „Bearbeiten“ können dieses Projekt ändern.</p>
                <Link to={`/project/${id}`} className="mt-4 inline-block text-fp-cyan">Zurück zum Projekt</Link>
            </div>
        );
    }

    const lastDate = (list) => list.map(d => d.date).filter(Boolean).sort().pop() || null;
    const handleDateAdded = (added) => {
        // Verlaengert ein neuer Drehtag ein laufendes Projekt? Dann fragen, wer Bescheid bekommen soll.
        const before = lastDate(dates);
        if (['active', 'post'].includes(project.status) && before && added.date > before) setExtension({ newEnd: added.date });
    };
    const sendExtensionNotice = async () => {
        const notify = extensionNotify;
        setExtension(null);
        if (notify === 'none') return;
        const { ok, data } = await apiRequest(apiUrl, `project/${id}/notify-extension`, 'POST', {
            notify, new_end_date: extension.newEnd,
            user_id: role === 'user' ? currentUser?.id : null,
            owner_id: role === 'owner' ? currentUser?.id : null,
        });
        if (ok) toast.success('Beteiligte benachrichtigt'); else toast.error(errorText(data, 'Benachrichtigung fehlgeschlagen'));
    };

    const err = (name) => formik.touched[name] && formik.errors[name] && <p className="mt-1 text-sm text-fp-magenta-50">{formik.errors[name]}</p>;

    return (
        <div className="min-h-screen bg-fp-dark">
            <div className="mx-auto max-w-3xl px-4 py-8">
                <button onClick={() => navigate(`/project/${id}`)} className="mb-6 flex items-center gap-2 text-fp-silver/60 transition-colors hover:text-fp-cyan">
                    <ArrowLeft className="h-4 w-4" /> Zurück zum Projekt
                </button>
                <div className="mb-4 flex items-center gap-3">
                    <FolderOpen className="h-7 w-7 text-fp-cyan" />
                    <h1 className="ck-pixelschrift text-2xl font-bold text-fp-silver">Projekt bearbeiten</h1>
                </div>
                <nav className="mb-6 flex flex-wrap gap-2 text-sm">
                    {SECTIONS.map(s => (
                        <a key={s.id} href={`#${s.id}`} className="rounded-full border border-fp-cyan/20 px-3 py-1 text-fp-silver/70 hover:border-fp-cyan hover:text-fp-cyan">{s.label}</a>
                    ))}
                </nav>

                <form onSubmit={formik.handleSubmit} className="space-y-6">
                    <Section id="grunddaten" title="Grunddaten">
                        <div className="space-y-4">
                            <div>
                                <label htmlFor="title" className={labelClass}>Titel *</label>
                                <input id="title" name="title" value={formik.values.title} onChange={formik.handleChange} onBlur={formik.handleBlur} className={inputClass} />
                                {err('title')}
                            </div>
                            <div>
                                <label htmlFor="tagline" className={labelClass}>Aufmacher <span className="text-fp-silver/55">(ein Satz, steht auf dem Titelbild)</span></label>
                                <input id="tagline" name="tagline" maxLength={160} value={formik.values.tagline} onChange={formik.handleChange} placeholder="z. B. Ein Sommer, ein Fluss, drei Freunde." className={inputClass} />
                            </div>
                            <div>
                                <label htmlFor="description" className={labelClass}>Beschreibung / Synopsis</label>
                                <textarea id="description" name="description" rows={5} value={formik.values.description} onChange={formik.handleChange} className={inputClass} />
                            </div>
                            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                                <div>
                                    <label htmlFor="genre" className={labelClass}>Genre</label>
                                    <select id="genre" name="genre" value={formik.values.genre} onChange={formik.handleChange} className={inputClass}>
                                        <option value="">– bitte wählen –</option>
                                        {GENRES.map(g => <option key={g} value={g}>{g}</option>)}
                                        {formik.values.genre && !GENRES.includes(formik.values.genre) && <option value={formik.values.genre}>{formik.values.genre}</option>}
                                    </select>
                                </div>
                                <div>
                                    <label htmlFor="creator_role" className={labelClass}>Deine Rolle im Projekt</label>
                                    <input id="creator_role" name="creator_role" value={formik.values.creator_role} onChange={formik.handleChange} placeholder="z. B. Regie" className={inputClass} />
                                </div>
                            </div>
                            <div>
                                <label htmlFor="tags" className={labelClass}>Stichworte <span className="text-fp-silver/55">(mit Komma trennen, helfen bei der Suche)</span></label>
                                <input id="tags" name="tags" value={formik.values.tags} onChange={formik.handleChange} placeholder="z. B. Coming of Age, Nacht, Düsseldorf" className={inputClass} />
                            </div>
                        </div>
                    </Section>

                    <Section id="look" title="Titelbild & Farbe">
                        <CoverImageField value={formik.values.cover_image} onChange={(url) => formik.setFieldValue('cover_image', url)} />
                        <p className="mb-2 mt-5 text-sm text-fp-silver">Akzentfarbe</p>
                        <AccentPicker value={formik.values.accent_color} onChange={(v) => formik.setFieldValue('accent_color', v)} />
                    </Section>

                    <Section id="status" title="Status & Sichtbarkeit">
                        <label htmlFor="status" className={labelClass}>Status</label>
                        <select id="status" name="status" value={formik.values.status} onChange={formik.handleChange} className={`${inputClass} mb-5`}>
                            {PROJECT_STATUSES.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
                        </select>
                        <p className="mb-2 text-sm text-fp-silver">Veröffentlicht oder versteckt?</p>
                        <div className="mb-5 grid grid-cols-1 gap-2 sm:grid-cols-2" role="radiogroup" aria-label="Veröffentlicht oder versteckt">
                            {[[true, '🌍 Veröffentlicht', 'Sichtbar für die Zielgruppe unten'], [false, '🙈 Versteckt', 'Nur das Team sieht es – z. B. Entwurf oder pausiert']].map(([value, title, hint]) => (
                                <button key={String(value)} type="button" role="radio" aria-checked={formik.values.is_published === value}
                                    disabled={!isAdmin} onClick={() => formik.setFieldValue('is_published', value)}
                                    className={`rounded-lg border p-3 text-left disabled:cursor-not-allowed disabled:opacity-60 ${formik.values.is_published === value ? 'border-fp-cyan bg-fp-cyan/10' : 'border-fp-cyan/20 hover:border-fp-cyan/50'}`}>
                                    <span className="block text-sm font-medium text-fp-silver">{title}</span>
                                    <span className="block text-xs text-fp-silver/60">{hint}</span>
                                </button>
                            ))}
                        </div>
                        <p className="mb-2 text-sm text-fp-silver">Zielgruppe: wer sieht das Projekt?</p>
                        <fieldset disabled={!isAdmin} className="disabled:opacity-60">
                            <PrivacyCardSelect name="privacy" value={formik.values.privacy} onChange={formik.handleChange} />
                        </fieldset>
                        {!isAdmin && <p className="mt-2 text-xs text-fp-amber">Sichtbarkeit und Veröffentlichen können nur Ersteller:in und Admins des Projekts ändern.</p>}
                        <div className="mt-5 rounded-lg border border-fp-cyan/10 bg-fp-dark-100 p-4">
                            <p className="mb-2 text-sm font-medium text-fp-silver">Was sehen Außenstehende?</p>
                            <ul className="space-y-1">
                                {PUBLIC_PARTS.map(([icon, text]) => <li key={text} className="flex gap-2 text-xs text-fp-silver/70"><span>{icon}</span><span>{text}</span></li>)}
                            </ul>
                            <p className="mt-2 text-xs text-fp-silver/60">Tipp: Auf der Projektseite zeigt „Als Gast ansehen“ genau diese Ansicht.</p>
                        </div>
                    </Section>

                    <div className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-fp-cyan/30 bg-fp-dark-50/95 px-4 py-3 shadow-xl backdrop-blur">
                        <span className="text-xs text-fp-silver/60">
                            {formik.dirty ? 'Ungespeicherte Änderungen bei Grunddaten, Bild, Status oder Sichtbarkeit.' : 'Drehtage, Drehorte und Links speichern sich sofort.'}
                        </span>
                        <button type="submit" disabled={formik.isSubmitting || !formik.dirty}
                            className="inline-flex items-center gap-2 rounded-lg bg-fp-amber px-4 py-2 font-semibold text-fp-dark transition-colors hover:bg-fp-cyan disabled:opacity-40">
                            <Save className="h-4 w-4" /> Änderungen speichern
                        </button>
                    </div>
                </form>

                <div className="mt-6 space-y-6">
                    <Section id="drehtage" title="Drehtage" hint="Jede Änderung wird sofort gespeichert.">
                        <DatesEditor projectId={id} dates={dates} setDates={setDates} onDateAdded={handleDateAdded} />
                    </Section>
                    <Section id="drehorte" title="Drehorte" hint="Jede Änderung wird sofort gespeichert.">
                        <LocationsEditor projectId={id} locations={locations} setLocations={setLocations} />
                    </Section>
                    <Section id="links" title="Links" hint="Teaser, Moodboard, Drehbuch-Ordner … nur Adressen mit https://">
                        <LinksEditor projectId={id} links={links} setLinks={setLinks} />
                    </Section>
                </div>

                {extension && (
                    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
                        <div className="mx-4 w-full max-w-md rounded-xl border border-fp-cyan/30 bg-fp-dark-50 p-6 shadow-2xl">
                            <div className="mb-4 flex items-center gap-3">
                                <Bell className="h-6 w-6 text-fp-amber" />
                                <h3 className="text-lg font-bold text-fp-silver">Projekt verlängert</h3>
                            </div>
                            <p className="mb-4 text-sm text-fp-silver/80">
                                Das laufende Projekt dauert jetzt bis zum <span className="font-medium text-fp-cyan">{new Date(`${extension.newEnd}T00:00:00`).toLocaleDateString('de-DE')}</span>. Wen sollen wir informieren?
                            </p>
                            <div className="mb-6 space-y-2">
                                {[
                                    { key: 'all', label: 'Alle Beteiligten', desc: 'Equipment-Anbieter & Crew' },
                                    { key: 'equipment', label: 'Nur Equipment-Anbieter', desc: 'Wichtig wegen Rückgabe' },
                                    { key: 'crew', label: 'Nur Crew', desc: 'Crew-Mitglieder informieren' },
                                    { key: 'none', label: 'Niemanden', desc: 'Ohne Benachrichtigung' },
                                ].map(opt => (
                                    <label key={opt.key} className={`flex cursor-pointer items-center gap-3 rounded-lg border p-3 transition-colors ${extensionNotify === opt.key ? 'border-fp-cyan bg-fp-cyan/10' : 'border-fp-cyan/20 hover:bg-fp-dark-100'}`}>
                                        <input type="radio" name="extensionNotify" value={opt.key} checked={extensionNotify === opt.key} onChange={(e) => setExtensionNotify(e.target.value)} className="accent-fp-cyan" />
                                        <div>
                                            <span className="text-sm font-medium text-fp-silver">{opt.label}</span>
                                            <p className="text-xs text-fp-silver/60">{opt.desc}</p>
                                        </div>
                                    </label>
                                ))}
                            </div>
                            <button onClick={sendExtensionNotice} className="w-full rounded-lg bg-fp-amber py-2.5 text-sm font-semibold text-fp-dark transition-all hover:bg-fp-magenta-200 hover:text-white">Weiter</button>
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}

export default ProjectEditForm;
