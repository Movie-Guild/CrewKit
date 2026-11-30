import React, { useState } from "react";
import { statusColor, statusLabel } from '../data/projectStatus';
import { Link, useNavigate } from "react-router";
import { Calendar, MapPin, Camera, Tag, Film, Lock, EyeOff } from 'lucide-react';
import Avatar from '../components/Avatar';
import { imgProps, SIZES } from '../utils/images';

// Akzentfarben: bewusst eine kuratierte Auswahl aus dem fp-Theme statt freier
// Farbwahl -- so bleibt jedes Projekt individuell, ohne dass das Gesamtbild
// zerfaellt oder Texte unlesbar werden.
export const ACCENTS = {
    cyan:    { from: 'from-fp-cyan/40',    text: 'text-fp-cyan',    border: 'border-fp-cyan/30',    glow: 'hover:shadow-[0_0_20px_rgba(0,217,255,0.25)]', ring: 'hover:border-fp-cyan/60' },
    amber:   { from: 'from-fp-amber/40',   text: 'text-fp-amber',   border: 'border-fp-amber/30',   glow: 'hover:shadow-[0_0_20px_rgba(244,164,96,0.25)]', ring: 'hover:border-fp-amber/60' },
    magenta: { from: 'from-fp-magenta/40', text: 'text-fp-magenta-50', border: 'border-fp-magenta/30', glow: 'hover:shadow-[0_0_20px_rgba(255,0,110,0.25)]', ring: 'hover:border-fp-magenta/60' },
};

function ProjectCard({ project }) {
    const navigate = useNavigate();
    const [coverFailed, setCoverFailed] = useState(false);

    const accent = ACCENTS[project.accent_color] || ACCENTS.cyan;

    // Genaue Drehtage bekommt nur das Team; Aussenstehende nur Monat + Anzahl (date_summary,
    // core/project_access.py). Die Karte nutzt deshalb fuer alle die grobe Angabe.
    const summary = project.date_summary || { count: 0 };
    const month = (ym) => new Date(`${ym}-01T00:00:00`).toLocaleDateString('de-DE', { month: 'short', year: '2-digit' });
    const dateRange = summary.count > 0
        ? `${summary.first_month === summary.last_month ? month(summary.first_month) : `${month(summary.first_month)} – ${month(summary.last_month)}`} · ${summary.count} ${summary.count === 1 ? 'Drehtag' : 'Drehtage'}`
        : 'Termine offen';

    // Nur zugesagte Mitglieder -- Eingeladene stehen noch nicht im Team
    const members = (project.members || []).filter(m => (m.status || 'active') === 'active');
    const creator = project.user || project.owner;
    const creatorName = creator ? `${creator.firstName || ''} ${creator.lastName || ''}`.trim() : null;

    // Offene Rollen sind der eigentliche Handlungsaufruf ("hier kann ich mitmachen")
    const openCrew = (project.crew_needs || []).filter(c => c.status === 'needed' && !c.user_id && !c.owner_id);
    const openCrewRoles = openCrew.slice(0, 2).map(c => c.role_name);
    const openEquipmentCount = (project.equipment_needs || []).filter(e => e.status === 'needed').length;

    const progress = project.task_progress;
    const hasProgress = progress && progress.total > 0;

    const showCover = project.cover_image && !coverFailed;

    return (
        <div
            className={`bg-fp-dark-50 rounded-xl border ${accent.border} ${accent.ring} ${accent.glow} transition-all duration-300 cursor-pointer overflow-hidden group flex flex-col`}
            onClick={() => navigate(`/project/${project.id}`)}
        >
            {/* ---------- Schaufenster: Titelbild oder erzeugter Verlauf ----------
                Bewusst KEIN externer Platzhalterdienst: ohne eigenes Bild entsteht
                ein Verlauf aus der Akzentfarbe mit Film-Motiv. Sieht immer gewollt
                aus und laedt nichts von fremden Servern (Privacy-Philosophie). */}
            <div className="relative aspect-[5/2] md:aspect-video overflow-hidden bg-fp-dark-100">
                {showCover ? (
                    <img
                        alt=""
                        {...imgProps(project.cover_image, SIZES.card, { onError: () => setCoverFailed(true) })}
                        className="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                    />
                ) : (
                    <div className={`w-full h-full bg-gradient-to-br ${accent.from} via-fp-dark-100 to-fp-dark flex items-center justify-center`}>
                        <Film className={`w-12 h-12 ${accent.text} opacity-25 transition-transform duration-500 group-hover:scale-110`} />
                    </div>
                )}

                {/* Abdunklung nach unten, damit Text darauf immer lesbar bleibt */}
                <div className="absolute inset-0 bg-gradient-to-t from-fp-dark via-fp-dark/30 to-transparent" />

                {/* Ungelesene Team-Chat-Nachrichten (nur "Meine Projekte" liefert chat_unread) */}
                {project.chat_unread > 0 && (
                    <button type="button" onClick={(e) => { e.stopPropagation(); navigate(`/project/${project.id}#chat`); }}
                        className="absolute top-12 right-3 z-10 rounded-full bg-fp-magenta-200 px-2 py-1 text-xs font-semibold text-white shadow"
                        title="Ungelesene Nachrichten im Team-Chat – direkt zum Chat">
                        💬 {project.chat_unread} neu
                    </button>
                )}

                {/* Status oben rechts */}
                <span className={`absolute top-3 right-3 px-2 py-1 rounded-full text-xs font-medium border backdrop-blur-sm ${statusColor(project.status)}`}>
                    {statusLabel(project.status)}
                </span>

                {/* Versteckt (nur das eigene Team sieht die Karte) bzw. eingeschraenkte Zielgruppe */}
                {project.is_published === false ? (
                    <span className="absolute top-3 left-3 flex items-center gap-1 px-2 py-1 rounded-full text-xs bg-fp-amber/90 text-fp-dark font-medium backdrop-blur-sm">
                        <EyeOff className="w-3 h-3" /> Versteckt
                    </span>
                ) : project.privacy !== 'public' && (
                    <span className="absolute top-3 left-3 flex items-center gap-1 px-2 py-1 rounded-full text-xs bg-fp-dark/70 text-fp-silver/70 backdrop-blur-sm">
                        <Lock className="w-3 h-3" />
                        {project.privacy === 'private' ? 'Privat'
                            : project.privacy === 'collaborators' ? 'Nur Projektmitglieder' : 'Mitglieder'}
                    </span>
                )}

                {/* Titel + Aufmacher auf dem Bild */}
                <div className="absolute bottom-0 left-0 right-0 p-3 md:p-4">
                    {project.genre && (
                        <span className={`inline-flex items-center gap-1 mb-1.5 px-2 py-0.5 bg-fp-dark/60 backdrop-blur-sm ${accent.text} border ${accent.border} rounded-full text-xs font-medium`}>
                            <Tag className="w-3 h-3" />
                            {project.genre}
                        </span>
                    )}
                    <h3 className="text-base md:text-lg font-bold text-white leading-tight drop-shadow-lg line-clamp-2">
                        {/* Link für Tastatur und Screenreader (28.11.2026, WCAG 2.1.1); die Karte selbst bleibt für die Maus klickbar */}
                        <Link to={`/project/${project.id}`} onClick={(e) => e.stopPropagation()} className="focus-visible:underline">{project.title}</Link>
                    </h3>
                    {project.tagline && (
                        <p className="text-sm text-white/75 italic mt-1 line-clamp-1 drop-shadow">
                            {project.tagline}
                        </p>
                    )}
                </div>
            </div>

            {/* ---------- Inhalt ---------- */}
            <div className="p-3 md:p-4 flex flex-col flex-1">
                {/* Wer ist dabei? Gesichter schaffen mehr Vertrauen als Zahlen. */}
                {members.length > 0 && (
                    <div className="flex items-center gap-2 mb-3">
                        <div className="flex -space-x-2">
                            {members.slice(0, 4).map((m) => {
                                const person = m.user || m.owner;
                                return (
                                    <Avatar
                                        key={m.id}
                                        src={person?.profileImage}
                                        size="w-7 h-7"
                                        iconSize="w-3.5 h-3.5"
                                        className="ring-2 ring-fp-dark-50"
                                    />
                                );
                            })}
                        </div>
                        <span className="text-xs text-fp-silver/60">
                            {members.length} {members.length === 1 ? 'Mitglied' : 'Mitglieder'}
                            {creatorName && ` · von ${creatorName}`}
                        </span>
                    </div>
                )}

                {/* Fortschritt: nur die Zahl, nie die Inhalte (Produktions-Interna) */}
                {hasProgress && (
                    <div className="mb-3">
                        <div className="flex items-center justify-between text-xs text-fp-silver/60 mb-1">
                            <span>Fortschritt</span>
                            <span>{progress.done}/{progress.total} erledigt</span>
                        </div>
                        <div className="h-1.5 bg-fp-dark-100 rounded-full overflow-hidden">
                            <div
                                className={`h-full bg-gradient-to-r ${accent.from} to-white/60 rounded-full transition-all duration-500`}
                                style={{ width: `${progress.percent}%` }}
                            />
                        </div>
                    </div>
                )}

                {/* Kompakte Eckdaten */}
                <div className="space-y-1 text-xs text-fp-silver/60">
                    <div className="flex items-center gap-2">
                        <Calendar className="w-3.5 h-3.5 text-fp-amber flex-shrink-0" />
                        <span>{dateRange}</span>
                    </div>
                    {/* Nur Staedte -- Drehort-Namen/Adressen sind Team-intern */}
                    {(project.location_summary?.cities?.length || 0) > 0 && (
                        <div className="flex items-center gap-2">
                            <MapPin className="w-3.5 h-3.5 text-fp-magenta-50 flex-shrink-0" />
                            <span className="truncate">{project.location_summary.cities.join(', ')}</span>
                        </div>
                    )}
                </div>

                {/* Handlungsaufruf: offene Rollen/Equipment -- ganz unten, immer sichtbar */}
                {(openCrewRoles.length > 0 || openEquipmentCount > 0) && (
                    <div className="mt-auto pt-3 flex flex-wrap gap-1.5">
                        {openCrewRoles.map((role, i) => (
                            <span key={i} className="px-2 py-0.5 bg-fp-amber/15 border border-fp-amber/30 text-fp-amber text-xs rounded-full">
                                {role} gesucht
                            </span>
                        ))}
                        {openCrew.length > 2 && (
                            <span className="px-2 py-0.5 bg-fp-amber/10 border border-fp-amber/20 text-fp-amber text-xs rounded-full">
                                +{openCrew.length - 2} weitere
                            </span>
                        )}
                        {openEquipmentCount > 0 && (
                            <span className="px-2 py-0.5 bg-fp-cyan/15 border border-fp-cyan/30 text-fp-cyan text-xs rounded-full">
                                <Camera className="w-3 h-3 inline mr-1" />
                                {openEquipmentCount} Equipment
                            </span>
                        )}
                    </div>
                )}
            </div>
        </div>
    );
}

export default ProjectCard;
