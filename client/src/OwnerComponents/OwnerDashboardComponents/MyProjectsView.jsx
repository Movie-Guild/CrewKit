import React, { useState, useEffect, useContext, useCallback } from 'react';
import { STATUS_FILTERS } from '../../data/projectStatus';
import { Link, useNavigate } from 'react-router';
import { FolderOpen, Plus, Mail, Check, X } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../../Api';
import { UserSessionContext } from '../../UserComponents/SessionContext';
import ProjectCard from '../../ProjectComponents/ProjectCard';
import LoadingPage from '../../ExtraPageComponents/LoadingPage';
import { apiRequest, errorText } from '../../utils/apiRequest';
import { departmentLabel, PERMISSION_LABELS } from '../../data/departments';


const PROJECT_TABS = [
    { key: 'mine', label: 'Von mir erstellt' },
    { key: 'member', label: 'Ich bin dabei' },
];

function MyProjectsView() {
    const apiUrl = useContext(ApiUrlContext);
    const { currentUser } = UserSessionContext();
    const navigate = useNavigate();

    const [allProjects, setAllProjects] = useState([]);
    const [invitations, setInvitations] = useState([]);
    const [answering, setAnswering] = useState(null);
    const [loading, setLoading] = useState(true);
    const [projectTab, setProjectTab] = useState('mine');
    const [statusFilter, setStatusFilter] = useState('all');

    // Seit 2026-10-04 ohne user_id/owner_id in der Adresse: der Server nimmt die
    // eingeloggte Person (beide Konten) -- vorher konnte jede:r fremde Projekte abfragen.
    const load = useCallback(async () => {
        const [projects, invites] = await Promise.all([
            apiRequest(apiUrl, 'my/projects'),
            apiRequest(apiUrl, 'my/project-invitations'),
        ]);
        setAllProjects(projects.ok && Array.isArray(projects.data) ? projects.data : []);
        setInvitations(invites.ok && Array.isArray(invites.data) ? invites.data : []);
        setLoading(false);
    }, [apiUrl]);

    useEffect(() => {
        if (!currentUser) return;
        setLoading(true);
        load();
    }, [currentUser, load]);

    const respond = async (invitation, action) => {
        if (action === 'decline' && !window.confirm(`Einladung zu „${invitation.project_title}“ ablehnen?`)) return;
        setAnswering(invitation.member_id);
        const { ok, data } = await apiRequest(apiUrl, `project/${invitation.project_id}/invitation`, 'POST', { action });
        setAnswering(null);
        if (!ok) { toast.error(errorText(data, 'Antwort konnte nicht gespeichert werden')); return; }
        toast.success(action === 'accept' ? `Du bist jetzt im Team von „${invitation.project_title}“ 🎬` : 'Einladung abgelehnt');
        if (action === 'accept') setProjectTab('member');
        load();
    };

    // is_creator rechnet der Server aus (beide Konten einer Person)
    const myCreatedProjects = allProjects.filter(p => p.is_creator);
    const memberProjects = allProjects.filter(p => !p.is_creator);

    const sourceProjects = projectTab === 'mine' ? myCreatedProjects : memberProjects;

    const filteredProjects = statusFilter === 'all'
        ? sourceProjects
        : sourceProjects.filter(p => p.status === statusFilter);

    if (loading) return <LoadingPage loadDetails="Projekte" variant="rows" />;

    return (
        <div className="px-3 py-3 md:p-6">
            {/* Header -- Handy (2026-10-19): Titel steht schon in der Kopfzeile ("‹ Ich · Projekte"),
                "Neues Projekt" sitzt dort neben den Reitern (und im "+" der Tab-Leiste) */}
            <div className="hidden md:flex items-center justify-between mb-6">
                <div className="flex items-center gap-3">
                    <FolderOpen className="w-6 h-6 text-fp-cyan" />
                    <h2 className="ck-pixelschrift text-xl font-bold text-fp-silver">Meine Projekte</h2>
                    <span className="text-fp-silver/60 text-sm">({filteredProjects.length})</span>
                </div>
                <button
                    onClick={() => navigate('/project/new')}
                    className="px-4 py-2 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white transition-all flex items-center gap-2 text-sm"
                >
                    <Plus className="w-4 h-4" />
                    Neues Projekt
                </button>
            </div>

            {/* Offene Einladungen -- erst nach Zusage ist man im Team */}
            {invitations.length > 0 && (
                <div className="mb-4 md:mb-6 rounded-xl border border-fp-amber/40 bg-fp-amber/10 p-3 md:p-4">
                    <h3 className="mb-2 md:mb-3 flex items-center gap-2 text-sm md:text-base font-semibold text-fp-amber">
                        <Mail className="h-5 w-5" /> Einladungen ({invitations.length})
                    </h3>
                    <div className="space-y-2">
                        {invitations.map(inv => (
                            <div key={inv.member_id} className="flex flex-wrap items-center gap-2 md:gap-3 rounded-lg bg-fp-dark-50 px-3 py-2.5 md:px-4 md:py-3">
                                {/* Handy: Text volle Breite, Knoepfe darunter (vorher Text in schmaler Spalte gequetscht) */}
                                <div className="min-w-0 basis-full sm:basis-0 flex-1">
                                    <Link to={`/project/${inv.project_id}`} className="font-medium text-fp-silver hover:text-fp-cyan">{inv.project_title}</Link>
                                    <p className="text-xs text-fp-silver/60">
                                        {inv.role_display ? `als ${inv.role_display}` : 'ins Team'}
                                        {inv.department && departmentLabel(inv.department) !== inv.role_display && ` · ${departmentLabel(inv.department)}`}
                                        {' · '}{(PERMISSION_LABELS[inv.permission_level] || PERMISSION_LABELS.collaborator).label}
                                    </p>
                                </div>
                                <button type="button" disabled={answering === inv.member_id} onClick={() => respond(inv, 'accept')}
                                    className="inline-flex items-center gap-1 rounded-lg bg-fp-amber px-3 py-1.5 text-sm font-semibold text-fp-dark hover:bg-fp-magenta-200 hover:text-white disabled:opacity-50">
                                    <Check className="h-4 w-4" /> Annehmen
                                </button>
                                <button type="button" disabled={answering === inv.member_id} onClick={() => respond(inv, 'decline')}
                                    className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/30 px-3 py-1.5 text-sm text-fp-silver/70 hover:border-fp-magenta hover:text-fp-magenta-50 disabled:opacity-50">
                                    <X className="h-4 w-4" /> Ablehnen
                                </button>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* Project Tab (mine / member) */}
            <div className="flex items-center gap-2 mb-2 md:mb-4">
                {PROJECT_TABS.map(({ key, label }) => (
                    <button
                        key={key}
                        onClick={() => setProjectTab(key)}
                        className={`px-3 py-1.5 md:px-4 md:py-2 rounded-lg text-xs md:text-sm font-medium border whitespace-nowrap transition-all ${
                            projectTab === key
                                ? 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/50'
                                : 'bg-fp-dark-50 text-fp-silver/70 border-fp-cyan/20 hover:border-fp-cyan/40'
                        }`}
                    >
                        {label}
                        <span className="ml-1 md:ml-2 text-xs opacity-80">
                            ({key === 'mine' ? myCreatedProjects.length : memberProjects.length})
                        </span>
                    </button>
                ))}
                <button type="button" onClick={() => navigate('/project/new')} aria-label="Neues Projekt"
                    className="md:hidden ml-auto inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-fp-amber text-fp-dark text-xs font-semibold whitespace-nowrap">
                    <Plus className="w-3.5 h-3.5" /> Neu
                </button>
            </div>

            {/* Status Tabs */}
            <div className="flex gap-1.5 md:gap-2 mb-3 md:mb-6 overflow-x-auto md:flex-wrap md:overflow-visible [&>*]:shrink-0">
                {STATUS_FILTERS.map(({ key, label }) => (
                    <button
                        key={key}
                        onClick={() => setStatusFilter(key)}
                        className={`px-2.5 py-1 text-xs md:px-3 md:py-1.5 md:text-sm rounded-full md:rounded-lg font-medium border whitespace-nowrap transition-all ${
                            statusFilter === key
                                ? 'bg-fp-amber/20 text-fp-amber border-fp-amber/40'
                                : 'bg-fp-dark-50 text-fp-silver/70 border-fp-cyan/20 hover:border-fp-cyan/40'
                        }`}
                    >
                        {label}
                    </button>
                ))}
            </div>

            {/* Project Grid */}
            {filteredProjects.length === 0 ? (
                <div className="text-center py-6 md:py-12 bg-fp-dark-50 rounded-xl border border-fp-cyan/20">
                    <FolderOpen className="w-8 h-8 md:w-12 md:h-12 text-fp-silver/20 mx-auto mb-2 md:mb-3" />
                    <p className="text-sm md:text-base text-fp-silver/60 mb-3 md:mb-4">
                        {projectTab === 'mine'
                            ? statusFilter === 'completed'
                                ? 'Noch keine fertigen Projekte'
                                : 'Du hast noch keine Projekte erstellt'
                            : 'Du bist noch in keinen Projekten als Mitglied'}
                    </p>
                    {projectTab === 'mine' && (
                        <button
                            onClick={() => navigate('/project/new')}
                            className="inline-flex items-center gap-2 px-4 py-2 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white transition-all text-sm"
                        >
                            <Plus className="w-4 h-4" />
                            Projekt erstellen
                        </button>
                    )}
                </div>
            ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2 md:gap-4">
                    {filteredProjects.map(project => (
                        <ProjectCard key={project.id} project={project} />
                    ))}
                </div>
            )}

            {/* Completed projects hint */}
            {statusFilter !== 'completed' && sourceProjects.some(p => p.status === 'completed') && (
                <div className="mt-4 text-center">
                    <button
                        onClick={() => setStatusFilter('completed')}
                        className="text-fp-cyan/80 text-sm hover:text-fp-cyan transition-colors"
                    >
                        ✓ {sourceProjects.filter(p => p.status === 'completed').length} fertige Projekt(e) ansehen
                    </button>
                </div>
            )}
        </div>
    );
}

export default MyProjectsView;
