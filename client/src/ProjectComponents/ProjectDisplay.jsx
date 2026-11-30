import React, { useState, useEffect, useContext, useCallback } from "react";
import ProjectResponsibility from './ProjectResponsibility';
import { useParams, useNavigate, useLocation, Link } from "react-router";
import { FolderOpen, Calendar, MapPin, Camera, Users, Plus, Trash2, ArrowLeft, Search, Pencil, ExternalLink, X, Send, UserPlus, RefreshCw, ListChecks, Lock, Globe, Eye, EyeOff, Copy, MessageCircle, Flag, Wallet } from 'lucide-react';
import ApiUrlContext from "../Api";
import MobileSection from '../components/MobileSection';
import { UserSessionContext } from "../UserComponents/SessionContext";
import { getPrivacyLevel } from "../data/privacyLevels";
import Avatar from "../components/Avatar";
import { ACCENTS } from "./ProjectCard";
import { toast } from 'react-toastify';
import ShareButton from '../components/ShareButton'
import { announceRentalsChanged } from '../RentalComponents/useRentalSummary';
import LoadingPage from "../ExtraPageComponents/LoadingPage";
import TaskRow from "./TaskRow";
import InlineEditText from "./InlineEditText";
import ProjectTeam, { InvitationBanner } from "./ProjectTeam";
import ProjectRoles from "./ProjectRoles";
import ProjectGallery from "./ProjectGallery";
import ProjectChat from "./ProjectChat";
import ProjectCosts from "./ProjectCosts";
import FilmSearchToggle from "./FilmSearchToggle";
import ProjectStage from "./ProjectStage";
import { statusColor, statusLabel } from "../data/projectStatus";
import ReportLink from "../ReportComponents/ReportLink";
import ReportContentModal, { MODERATION_TEXT } from "../ReportComponents/ReportContentModal";
import { apiRequest, errorText } from "../utils/apiRequest";
import { EQUIPMENT_TAXONOMY } from "../data/equipmentTaxonomy";
import { getCookie } from '../utils/apiRequest'
import { fold, foldHas } from '../utils/search';
import { safeHref, loginState, listingTitle } from '../utils/links';
import { imgProps, SIZES } from '../utils/images';
import { istPixel } from '../design/design';
import { PixelBild } from '../design/PixelIcon';

function ProjectDisplay() {
    const { id } = useParams();
    const apiUrl = useContext(ApiUrlContext);
    const { currentUser, role } = UserSessionContext();
    const navigate = useNavigate();
    const location = useLocation();

    const [project, setProject] = useState(null);
    const [loading, setLoading] = useState(true);

    // Equipment-Suche
    const [showEquipmentSearch, setShowEquipmentSearch] = useState(false);
    const [equipmentSearchTerm, setEquipmentSearchTerm] = useState('');
    const [equipmentSearchCategory, setEquipmentSearchCategory] = useState('');
    const [equipmentResults, setEquipmentResults] = useState([]);
    const [equipmentForDates, setEquipmentForDates] = useState('all');

    // Re-Request modal
    const [showReRequestModal, setShowReRequestModal] = useState(false);
    const [selectedEquipmentIds, setSelectedEquipmentIds] = useState([]);
    const [collectionName, setCollectionName] = useState('');
    const [selectedCrewIds, setSelectedCrewIds] = useState([]);
    const [reRequesting, setReRequesting] = useState(false);

    // "Als Gast ansehen": das Team sieht die Plakat-Ansicht, die Aussenstehende bekommen
    const [preview, setPreview] = useState(false);
    const [reportingComment, setReportingComment] = useState(null);

    // Ergebnis (abgeschlossene Projekte)
    const [showResultForm, setShowResultForm] = useState(false);
    const [resultDescription, setResultDescription] = useState('');
    const [resultVideoUrl, setResultVideoUrl] = useState('');

    // Aufgaben ("Werkstatt") -- bewusst getrennt vom Projekt-Objekt geladen:
    // Aufgaben sind Produktions-Interna und kommen NUR ueber den geschuetzten
    // Endpoint, nie ueber das oeffentliche Projekt-JSON (siehe serialize_rules).
    const [coverFailed, setCoverFailed] = useState(false);

    // Beteiligung von außen
    const [reactions, setReactions] = useState({ counts: {}, mine: null, allowed: [] });
    const [comments, setComments] = useState([]);
    const [newComment, setNewComment] = useState('');
    const [applications, setApplications] = useState([]);
    const [applyingTo, setApplyingTo] = useState(null);   // {type:'crew'|'equipment', id, label}
    const [applyMessage, setApplyMessage] = useState('');

    const [tasks, setTasks] = useState([]);
    const [tasksLoaded, setTasksLoaded] = useState(false);
    const [newTaskTitle, setNewTaskTitle] = useState('');
    const [newTaskDue, setNewTaskDue] = useState('');
    const [showDoneTasks, setShowDoneTasks] = useState(false);

    const loadProject = useCallback(() => (
        fetch(`${apiUrl}project/${id}${preview ? '?view=public' : ''}`, { credentials: 'include' })
            .then(r => (r.ok ? r.json() : null))
            .then(data => {
                if (data && data.id && preview) {
                    // Vorschau: wie eine eingeloggte Person ausserhalb des Teams -- ohne Rechte
                    data.viewer = { ...data.viewer, permission: null, is_creator: false, membership_id: null, membership_status: null, view: 'public' };
                }
                setProject(data && data.id ? data : null);
                setLoading(false);
            })
            .catch(() => setLoading(false))
    ), [apiUrl, id, preview]);

    // Aufgaben nachladen. 403 ist hier KEIN Fehler, sondern der Normalfall fuer
    // Aussenstehende -- die sehen nur den Fortschrittsbalken, nicht die Inhalte.
    const loadTasks = useCallback(() => (
        fetch(`${apiUrl}project/${id}/tasks`, { credentials: 'include' })
            .then(r => (r.ok ? r.json() : null))
            .then(data => {
                setTasks(Array.isArray(data) ? data : []);
                setTasksLoaded(true);
            })
            .catch(() => setTasksLoaded(true))
    ), [apiUrl, id]);

    const loadApplications = useCallback(() => (
        fetch(`${apiUrl}project/${id}/applications`, { credentials: 'include' })
            .then(r => (r.ok ? r.json() : null))
            .then(d => setApplications(Array.isArray(d) ? d : []))
            .catch(() => {})
    ), [apiUrl, id]);

    useEffect(() => { loadProject(); loadTasks(); }, [loadProject, loadTasks]);

    // Nach Zusage/Absage/Austritt oder Rollen-Aenderung aendert sich, was man sehen darf
    // (Aufgaben, Meldungen, Team) -- dann alles frisch vom Server holen.
    const reloadAll = useCallback(() => {
        loadProject(); loadTasks(); loadApplications();
    }, [loadProject, loadTasks, loadApplications]);

    // Sprungmarken wie /project/5#team (Benachrichtigungen) erst NACH dem Laden anspringen
    useEffect(() => {
        if (loading || !location.hash) return;
        const el = document.getElementById(location.hash.slice(1));
        if (el) setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
    }, [loading, location.hash]);

    // Beteiligung laden (Reaktionen + Kommentare sind auch ohne Login sichtbar,
    // Bewerbungen nur eingeloggt -- 403 ist dort der Normalfall, kein Fehler)
    useEffect(() => {
        fetch(`${apiUrl}project/${id}/reactions`, { credentials: 'include' })
            .then(r => (r.ok ? r.json() : null))
            .then(d => d && setReactions(d))
            .catch(() => {});
        fetch(`${apiUrl}project/${id}/comments`, { credentials: 'include' })
            .then(r => (r.ok ? r.json() : null))
            .then(d => Array.isArray(d) && setComments(d))
            .catch(() => {});
        loadApplications();
    }, [apiUrl, id, loadApplications]);

    const react = async (emoji) => {
        if (!currentUser?.id) return toast.info('Bitte melde dich an, um zu reagieren');
        const res = await fetch(`${apiUrl}project/${id}/reactions`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
            credentials: 'include',
            body: JSON.stringify({ emoji }),
        });
        if (res.ok) {
            const data = await res.json();
            setReactions(prev => ({ ...prev, ...data }));
        }
    };

    const postComment = async () => {
        const content = newComment.trim();
        if (!content) return;
        const res = await fetch(`${apiUrl}project/${id}/comments`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
            credentials: 'include',
            body: JSON.stringify({ content }),
        });
        if (res.ok) {
            const created = await res.json();
            setComments(prev => [created, ...prev]);
            setNewComment('');
        } else {
            const e = await res.json().catch(() => ({}));
            toast.error(e.error || 'Kommentar konnte nicht gespeichert werden');
        }
    };

    const deleteComment = async (commentId) => {
        const res = await fetch(`${apiUrl}project/${id}/comment/${commentId}`, {
            method: 'DELETE',
            headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
            credentials: 'include',
        });
        if (res.ok) setComments(prev => prev.filter(c => c.id !== commentId));
    };

    const submitApplication = async () => {
        if (!applyingTo) return;
        const body = applyingTo.type === 'crew'
            ? { project_crew_id: applyingTo.id, message: applyMessage.trim() || null }
            : { project_equipment_id: applyingTo.id, message: applyMessage.trim() || null };
        const res = await fetch(`${apiUrl}project/${id}/applications`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
            credentials: 'include',
            body: JSON.stringify(body),
        });
        if (res.ok) {
            const created = await res.json();
            setApplications(prev => [created, ...prev]);
            setApplyingTo(null);
            setApplyMessage('');
            toast.success('Deine Meldung ist raus — die Projektleitung wurde benachrichtigt!');
        } else {
            const e = await res.json().catch(() => ({}));
            toast.error(e.error || 'Meldung fehlgeschlagen');
        }
    };

    const decideApplication = async (applicationId, status) => {
        const res = await fetch(`${apiUrl}project/${id}/application/${applicationId}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
            credentials: 'include',
            body: JSON.stringify({ status }),
        });
        if (res.ok) {
            const updated = await res.json();
            setApplications(prev => prev.map(a => (a.id === updated.id ? updated : a)));
            if (status === 'accepted') {
                toast.success('Zusage verschickt!');
                // Projekt neu laden: die Rolle ist jetzt besetzt
                fetch(`${apiUrl}project/${id}`, { credentials: 'include' })
                    .then(r => r.json()).then(setProject).catch(() => {});
            }
        } else {
            // vorher still: z. B. „schon entschieden“ oder „Rolle inzwischen besetzt“ (409) kam nie an
            const e = await res.json().catch(() => ({}));
            toast.error(e.error || 'Entscheidung fehlgeschlagen');
        }
    };

    const addTask = async () => {
        const title = newTaskTitle.trim();
        if (!title) return;
        const res = await fetch(`${apiUrl}project/${id}/tasks`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-TOKEN': getCookie('csrf_access_token'),
            },
            credentials: 'include',
            body: JSON.stringify({ title, due_date: newTaskDue || null }),
        });
        if (res.ok) {
            const created = await res.json();
            setTasks(prev => [...prev, created]);
            setNewTaskTitle('');
            setNewTaskDue('');
        } else {
            const err = await res.json().catch(() => ({}));
            toast.error(err.error || 'Aufgabe konnte nicht angelegt werden');
        }
    };

    const toggleTask = async (task) => {
        // Optimistisch umschalten, damit sich das Abhaken sofort anfuehlt;
        // bei Fehler wird zurueckgesetzt.
        const previous = tasks;
        setTasks(prev => prev.map(t => (t.id === task.id ? { ...t, is_done: !t.is_done } : t)));
        const res = await fetch(`${apiUrl}project/${id}/task/${task.id}`, {
            method: 'PATCH',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-TOKEN': getCookie('csrf_access_token'),
            },
            credentials: 'include',
            body: JSON.stringify({ is_done: !task.is_done }),
        });
        if (!res.ok) {
            setTasks(previous);
            toast.error('Änderung konnte nicht gespeichert werden');
        }
    };

    const deleteTask = async (taskId) => {
        const res = await fetch(`${apiUrl}project/${id}/task/${taskId}`, {
            method: 'DELETE',
            headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
            credentials: 'include',
        });
        if (res.ok) {
            setTasks(prev => prev.filter(t => t.id !== taskId));
        } else {
            toast.error('Aufgabe konnte nicht gelöscht werden');
        }
    };

    // Was ICH hier darf, rechnet seit 2026-10-04 der Server aus (project.viewer) -- inkl.
    // verknuepftem Zweitkonto und Einladungs-Status. Vorher verglich die Oberflaeche selbst
    // IDs und hielt z.B. Eingeladene schon fuer Mitglieder.
    //   permission: 'creator' | 'admin' | 'editor' | 'collaborator' (= Nur lesen) | null
    // Plattform-Admins bekommen serverseitig 'creator'.
    const viewer = project?.viewer || {};
    const isOwner = Boolean(viewer.is_creator);
    const isAdmin = ['creator', 'admin'].includes(viewer.permission);
    const canEdit = ['creator', 'admin', 'editor'].includes(viewer.permission);
    // Team-Ansicht (alles) oder Plakat-Ansicht (fuer Aussenstehende), siehe core/project_access.py
    const isTeamView = viewer.view === 'team';
    // Mitglied = darf die Werkstatt SEHEN (auch "Nur lesen"). Bewusst getrennt von canEdit.
    const isProjectMember = Boolean(viewer.permission);
    const myKey = currentUser?.id ? `${role}-${currentUser.id}` : null;
    // Nur zugesagte Mitglieder bekommen Aufgaben und stehen als Ansprechpartner:in da
    const activeMembers = (project?.members || []).filter(m => (m.status || 'active') === 'active');

    // Akzentfarbe des Projekts -- gleiche Auswahl wie in der Vorschaukarte,
    // damit Karte und Detailseite als dasselbe Projekt erkennbar sind.
    const accent = ACCENTS[project?.accent_color] || ACCENTS.cyan;

    // --- Drehtage ---------------------------------------------------------
    // Drehtage/Drehorte anlegen, aendern, loeschen: seit 2026-10-04 nur noch auf der
    // Bearbeiten-Seite (ProjectEditForm.jsx) -- vorher gab es hier eine zweite Variante.

    // Stand des Projekts direkt auf der Seite (ProjectStage.jsx, 2026-10-28)
    const [statusBusy, setStatusBusy] = useState(false);
    const changeStatus = async (status) => {
        if (status === 'completed' && !window.confirm('Projekt auf „Fertig“ stellen? Das Team bekommt eine Nachricht, und du kannst das Ergebnis eintragen.')) return;
        setStatusBusy(true);
        const { ok, data } = await apiRequest(apiUrl, `project/${id}`, 'PATCH', { status });
        setStatusBusy(false);
        if (!ok) { toast.error(errorText(data)); return; }
        setProject(data);
        toast.success(status === 'completed' ? 'Fertig! Trag unten das Ergebnis und den Link zum Film ein.' : `Stand: ${statusLabel(status)}`);
    };

    const saveResult = async () => {
        const res = await fetch(`${apiUrl}project/${id}`, {
            method: "PATCH",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-TOKEN": getCookie('csrf_access_token')
            },
            credentials: 'include',
            body: JSON.stringify({ result_description: resultDescription, result_video_url: resultVideoUrl })
        });
        if (res.ok) {
            const updated = await res.json();
            setProject(updated);
            setShowResultForm(false);
            toast.success('Ergebnis gespeichert!');
        }
    };

    // Equipment suchen -- nach Kategorie BROWSEN und/oder nach Text suchen, damit
    // man nicht den exakten Namen kennen muss (wie auf der Equipment-Hauptseite).
    useEffect(() => {
        const term = fold(equipmentSearchTerm);
        // Nichts anzeigen, solange weder eine Kategorie gewaehlt noch (>=2 Zeichen) getippt ist.
        if (!equipmentSearchCategory && term.length < 2) { setEquipmentResults([]); return; }
        const timeout = setTimeout(async () => {
            try {
                const res = await fetch(`${apiUrl}equipment`);
                const data = await res.json();
                const filtered = data.filter(item => {
                    const matchesCat = !equipmentSearchCategory || item.type === equipmentSearchCategory;
                    const matchesTerm = term.length < 2 ||
                        foldHas(item.name, term) ||
                        foldHas(item.make, term) ||
                        foldHas(item.model, term);
                    return matchesCat && matchesTerm;
                }).slice(0, 12);
                setEquipmentResults(filtered);
            } catch (e) { console.error(e); }
        }, 300);
        return () => clearTimeout(timeout);
    }, [equipmentSearchTerm, equipmentSearchCategory, apiUrl]);

    const addEquipmentNeed = async (equipment) => {
        const res = await fetch(`${apiUrl}project/${id}/equipment`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-TOKEN": getCookie('csrf_access_token')
            },
            credentials: 'include',
            body: JSON.stringify({
                equipment_id: equipment.id,
                description: `${equipment.name} ${equipment.make || ''} ${equipment.model || ''}`.trim(),
                for_dates: equipmentForDates,
            })
        });
        if (res.ok) {
            const newPe = await res.json();
            setProject(prev => ({ ...prev, equipment_needs: [...(prev.equipment_needs || []), newPe] }));
            setEquipmentSearchTerm('');
            setEquipmentResults([]);
            toast.success('Equipment hinzugefügt!');
        }
    };

    // 2026-10-04: alle Loesch-Funktionen pruefen die Server-Antwort -- vorher verschwand
    // der Eintrag auch dann aus der Anzeige, wenn der Server abgelehnt hatte
    // (nach dem Neuladen war er wieder da: "Aenderungen speichern nicht richtig").
    const removeEquipmentNeed = async (peId) => {
        if (!window.confirm('Equipment-Bedarf löschen?')) return;
        const { ok, data } = await apiRequest(apiUrl, `project/${id}/equipment/${peId}`, 'DELETE');
        if (!ok) { toast.error(errorText(data, 'Bedarf konnte nicht gelöscht werden')); return; }
        setProject(prev => ({ ...prev, equipment_needs: prev.equipment_needs.filter(e => e.id !== peId) }));
    };

    // Bedarf/Rolle umbenennen (vorher nur loeschen + neu anlegen moeglich)
    const renameNeed = async (kind, itemId, value) => {
        const field = kind === 'crew' ? 'role_name' : 'description';
        const listKey = kind === 'crew' ? 'crew_needs' : 'equipment_needs';
        const { ok, data } = await apiRequest(apiUrl, `project/${id}/${kind}/${itemId}`, 'PATCH', { [field]: value });
        if (!ok) { toast.error(errorText(data, 'Änderung konnte nicht gespeichert werden')); return false; }
        setProject(prev => ({ ...prev, [listKey]: prev[listKey].map(x => (x.id === itemId ? { ...x, [field]: data[field] } : x)) }));
        toast.success('Gespeichert');
        return true;
    };

    const deleteProject = async () => {
        if (!window.confirm('Projekt endgültig löschen? Termine, Team, Chat, Aufgaben und Kosten werden gelöscht. Das lässt sich nicht rückgängig machen.')) return;
        const { ok, data } = await apiRequest(apiUrl, `project/${id}`, 'DELETE');
        if (!ok) { toast.error(errorText(data, 'Projekt konnte nicht gelöscht werden')); return; }
        toast.success('Projekt gelöscht');
        navigate('/projects');
    };

    // Veroeffentlichen/Verstecken (wie bei Anzeigen) -- nur Ersteller:in/Admins
    const togglePublished = async () => {
        const next = !project.is_published;
        if (!next && !window.confirm('Projekt verstecken? Dann sehen es nur noch Teammitglieder – auch in der Projektliste taucht es nicht mehr auf.')) return;
        const { ok, data } = await apiRequest(apiUrl, `project/${id}`, 'PATCH', { is_published: next });
        if (!ok) { toast.error(errorText(data, 'Sichtbarkeit konnte nicht geändert werden')); return; }
        setProject(data);
        toast.success(next ? 'Projekt ist veröffentlicht' : 'Projekt ist versteckt – nur das Team sieht es');
    };

    // Als Vorlage kopieren (core: ProjectCopy) -- die Kopie startet versteckt
    const copyProject = async () => {
        if (!window.confirm('Projekt als Vorlage kopieren?\n\nÜbernommen werden Texte, Titelbild, Drehorte, Rollen, Bedarf, Links und Aufgaben (wieder offen). Nicht übernommen: Personen, Drehtage, Bilder, Kommentare.\n\nDie Kopie ist zuerst versteckt.')) return;
        const { ok, data } = await apiRequest(apiUrl, `project/${id}/copy`, 'POST');
        if (!ok) { toast.error(errorText(data, 'Kopieren hat nicht geklappt')); return; }
        toast.success('Kopie angelegt – sie ist noch versteckt');
        navigate(`/project/${data.id}`);
    };

    const monthLabel = (ym) => (ym ? new Date(`${ym}-01T00:00:00`).toLocaleDateString('de-DE', { month: 'long', year: 'numeric' }) : '');
    const dateSummary = project?.date_summary || { count: 0 };
    const dateRangeText = dateSummary.count > 0
        ? (dateSummary.first_month === dateSummary.last_month ? monthLabel(dateSummary.first_month)
            : `${monthLabel(dateSummary.first_month)} – ${monthLabel(dateSummary.last_month)}`)
        : '';
    const cities = project?.location_summary?.cities || [];
    // Markierung fuer Bereiche, die Aussenstehende NICHT sehen (Team-Ansicht)
    const teamOnly = (hint) => isTeamView && (
        <span title={hint || 'Außenstehende sehen diesen Bereich nicht'}
            className="inline-flex items-center gap-1 rounded-full border border-fp-silver/20 px-2 py-0.5 text-xs font-normal text-fp-silver/60">
            <Lock className="h-3 w-3" /> Nur Team
        </span>
    );

    // Links anlegen/aendern/loeschen: Bearbeiten-Seite (ProjectEditForm.jsx #links).

    // Request equipment through project
    const requestEquipment = async (peId) => {
        try {
            const res = await fetch(`${apiUrl}project/${id}/equipment/${peId}/request`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-TOKEN": getCookie('csrf_access_token')
                },
                credentials: 'include',
                // Wer anfragt, bestimmt der Server aus dem Login (Body nur noch fuer Altversionen)
                body: JSON.stringify({})
            });
            if (res.ok) {
                const data = await res.json().catch(() => ({}));
                setProject(prev => ({
                    ...prev,
                    equipment_needs: prev.equipment_needs.map(e =>
                        e.id === peId ? { ...e, status: data.pe_status || 'requested' } : e
                    )
                }));
                // Eigenes Equipment: direkt gesichert (keine Anfrage an sich selbst)
                toast.success(data.own
                    ? data.message
                    : 'Anfrage gesendet! Du findest sie oben unter „Anfragen“ und bekommst Bescheid, sobald geantwortet wird.',
                    { autoClose: 6000 });
                announceRentalsChanged();
            } else {
                const err = await res.json();
                toast.error(err.error || 'Fehler beim Anfragen');
            }
        } catch (e) {
            toast.error('Fehler beim Anfragen');
        }
    };

    // Re-Request
    const handleReRequest = async (mode) => {
        setReRequesting(true);
        try {
            const body = {
                mode,
                user_id: role === 'user' ? currentUser.id : null,
                owner_id: role === 'owner' ? currentUser.id : null,
                collection_name: collectionName.trim() || `${project.title} – ${new Date().toLocaleDateString('de-DE')}`,
            };
            if (mode === 'cherry-pick') {
                body.equipment_pe_ids = selectedEquipmentIds;
                body.crew_pc_ids = selectedCrewIds;
            }
            const res = await fetch(`${apiUrl}project/${id}/re-request`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-TOKEN": getCookie('csrf_access_token')
                },
                credentials: 'include',
                body: JSON.stringify(body)
            });
            if (res.ok) {
                const data = await res.json();
                // Echten Stand neu laden (eigenes Equipment wird "gesichert", bereits
                // angefragte/belegte werden uebersprungen -- raten waere hier falsch)
                loadProject();
                toast.success(data.message);
                (data.equipment_skipped || []).forEach(skip =>
                    toast.info(`${skip.name || 'Equipment'}: ${skip.reason}`, { autoClose: 6000 }));
                announceRentalsChanged();
                setShowReRequestModal(false);
                setSelectedEquipmentIds([]);
                setSelectedCrewIds([]);
            } else {
                try {
                    const errData = await res.json();
                    toast.error(errData.error || 'Fehler beim Erneut-Anfragen');
                } catch {
                    toast.error('Fehler beim Erneut-Anfragen');
                }
            }
        } catch (e) {
            toast.error('Fehler beim Erneut-Anfragen');
        }
        setReRequesting(false);
    };

    const toggleEquipmentSelection = (peId) => {
        setSelectedEquipmentIds(prev =>
            prev.includes(peId) ? prev.filter(x => x !== peId) : [...prev, peId]
        );
    };

    const toggleCrewSelection = (pcId) => {
        setSelectedCrewIds(prev =>
            prev.includes(pcId) ? prev.filter(x => x !== pcId) : [...prev, pcId]
        );
    };

    if (loading) return <LoadingPage loadDetails="Projekt" />;
    if (!project) return <div className="text-center py-16 text-fp-silver/70">Projekt nicht gefunden</div>;

    const getLinkIcon = (type) => {
        switch (type) {
            case 'vimeo': return '▶';
            case 'youtube': return '▶';
            case 'drive': return '📁';
            case 'script': return '📄';
            default: return '🔗';
        }
    };

    return (
        <div className="bg-fp-dark min-h-screen">
        <div className="max-w-4xl mx-auto px-4 py-8">
            {/* Zurück-Link */}
            <div className="mb-6 flex items-center gap-3">
            <button onClick={() => navigate('/projects')} className="flex items-center gap-2 text-fp-silver/60 hover:text-fp-cyan transition-colors">
                <ArrowLeft className="w-4 h-4" /> Zurück zu Projekte
            </button>
            {/* Projekt melden (2026-10-20) -- nur Außenstehende; das Team hat andere Wege */}
            {!isTeamView && <ReportLink reportType="project" targetId={project.id} targetName={project.title} label="Projekt melden" className="ml-auto" />}
            </div>
            {project.moderation_hidden_at && isTeamView && (
                <p className="mb-4 rounded-lg border border-fp-magenta/40 bg-fp-magenta/10 p-3 text-sm text-fp-silver">
                    Die Moderation hat dieses Projekt verborgen: {project.moderation_reason} Fragen? Schreib uns über das Kontaktformular.
                </p>
            )}

            <InvitationBanner project={project} onChanged={reloadAll} />

            {preview && (
                <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-fp-cyan/40 bg-fp-cyan/10 px-5 py-3">
                    <p className="flex items-start gap-2 text-sm text-fp-silver">
                        <Eye className="mt-0.5 h-4 w-4 flex-shrink-0 text-fp-cyan" />
                        <span><strong>Vorschau:</strong> So sieht eine eingeloggte Person außerhalb des Teams dieses Projekt. Gäste ohne Login sehen statt Namen nur Initialen.</span>
                    </p>
                    <button type="button" onClick={() => setPreview(false)} className="rounded-lg bg-fp-cyan px-3 py-1.5 text-sm font-medium text-fp-dark">Vorschau beenden</button>
                </div>
            )}
            {!preview && project.is_published === false && (
                <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-fp-amber/40 bg-fp-amber/10 px-5 py-3">
                    <p className="flex items-start gap-2 text-sm text-fp-silver">
                        <EyeOff className="mt-0.5 h-4 w-4 flex-shrink-0 text-fp-amber" />
                        <span><strong>Versteckt</strong> – nur das Team sieht dieses Projekt, auch in der Projektliste taucht es nicht auf.</span>
                    </p>
                    {isAdmin && (
                        <button type="button" onClick={togglePublished} className="inline-flex items-center gap-1 rounded-lg bg-fp-amber px-3 py-1.5 text-sm font-semibold text-fp-dark hover:bg-fp-magenta-200 hover:text-white">
                            <Globe className="h-4 w-4" /> Veröffentlichen
                        </button>
                    )}
                </div>
            )}

            {/* ---------- Kopfbereich: gleiche Bildsprache wie die Vorschaukarte ----------
                Wiedererkennung ist wichtig: wer auf eine Karte klickt, soll dasselbe
                Projekt "wiedererkennen" statt auf einer nüchternen Datenseite zu landen. */}
            <div className={`bg-fp-dark-50 border ${accent.border} rounded-xl mb-6 overflow-hidden`}>
                {/* Bildbereich: Titelbild oder Verlauf aus der Akzentfarbe */}
                <div className="relative h-48 md:h-64 overflow-hidden bg-fp-dark-100">
                    {project.cover_image && !coverFailed ? (
                        <img
                            {...imgProps(project.cover_image, SIZES.detail, { lazy: false, onError: () => setCoverFailed(true) })}
                            alt=""
                            className="w-full h-full object-cover"
                        />
                    ) : (
                        <div className={`w-full h-full bg-gradient-to-br ${accent.from} via-fp-dark-100 to-fp-dark flex items-center justify-center`}>
                            <PixelBild name="klappe" scale={6} klassik={<FolderOpen className={`w-16 h-16 ${accent.text} opacity-20`} />} />
                        </div>
                    )}
                    <div className="absolute inset-0 bg-gradient-to-t from-fp-dark via-fp-dark/40 to-transparent" />

                    <div className="absolute bottom-0 left-0 right-0 p-5">
                        <div className="flex items-center gap-2 mb-2 flex-wrap">
                            <span className={`px-2 py-0.5 rounded-full text-xs font-medium border ${statusColor(project.status)}`}>
                                {statusLabel(project.status)}
                            </span>
                            {project.is_published === false ? (
                                <span className="flex items-center gap-1 text-xs font-medium text-fp-dark bg-fp-amber/90 px-2 py-0.5 rounded-full">
                                    <EyeOff className="w-3 h-3" /> Versteckt
                                </span>
                            ) : (() => {
                                const level = getPrivacyLevel(project.privacy);
                                const Icon = level.icon;
                                return (
                                    <span className="flex items-center gap-1 text-xs text-fp-silver/70 bg-fp-dark/60 backdrop-blur-sm px-2 py-0.5 rounded-full">
                                        <Icon className="w-3 h-3" /> {level.projectLabel || level.label}
                                    </span>
                                );
                            })()}
                            {project.genre && (
                                <span className={`px-2 py-0.5 bg-fp-dark/60 backdrop-blur-sm ${accent.text} border ${accent.border} rounded-full text-xs font-medium`}>
                                    {project.genre}
                                </span>
                            )}
                        </div>
                        <h1 className="text-2xl md:text-3xl font-bold text-white drop-shadow-lg">{project.title}</h1>
                        {project.tagline && (
                            <p className="text-white/80 italic mt-1 drop-shadow">{project.tagline}</p>
                        )}
                    </div>
                </div>

                <div className="p-6">
                <div className="flex items-start justify-between mb-4">
                    <ShareButton title={project.title} text="Projekt auf CrewKit" />
                    {canEdit && (
                        <div className="flex flex-wrap items-center justify-start gap-2 sm:justify-end">
                            {(project.equipment_needs?.some(e => e.equipment_id) || project.crew_needs?.some(c => c.user_id || c.owner_id)) && (
                                <button
                                    onClick={() => setShowReRequestModal(true)}
                                    className="px-3 py-1.5 bg-fp-cyan/20 text-fp-cyan rounded-lg hover:bg-fp-cyan/30 transition-colors text-xs font-medium flex items-center gap-1"
                                    title="Erneut anfragen"
                                >
                                    <RefreshCw className="w-3.5 h-3.5" /> Erneut anfragen
                                </button>
                            )}
                            <button type="button" onClick={() => setPreview(true)} title="So sehen Außenstehende dieses Projekt"
                                className="px-3 py-1.5 border border-fp-cyan/30 text-fp-silver rounded-lg hover:border-fp-cyan hover:text-fp-cyan transition-colors text-xs font-medium flex items-center gap-1">
                                <Eye className="w-3.5 h-3.5" /> Als Gast ansehen
                            </button>
                            {isAdmin && (
                                <button type="button" onClick={togglePublished}
                                    title={project.is_published ? 'Nur noch fürs Team sichtbar machen' : 'Für die gewählte Zielgruppe sichtbar machen'}
                                    className="px-3 py-1.5 border border-fp-cyan/30 text-fp-silver rounded-lg hover:border-fp-cyan hover:text-fp-cyan transition-colors text-xs font-medium flex items-center gap-1">
                                    {project.is_published ? <><EyeOff className="w-3.5 h-3.5" /> Verstecken</> : <><Globe className="w-3.5 h-3.5" /> Veröffentlichen</>}
                                </button>
                            )}
                            <button type="button" onClick={copyProject} title="Als Vorlage für ein neues Projekt kopieren"
                                className="px-3 py-1.5 border border-fp-cyan/30 text-fp-silver rounded-lg hover:border-fp-cyan hover:text-fp-cyan transition-colors text-xs font-medium flex items-center gap-1">
                                <Copy className="w-3.5 h-3.5" /> Kopieren
                            </button>
                            <button onClick={() => navigate(`/project/${id}/edit`)} className="px-3 py-1.5 border border-fp-cyan/30 text-fp-silver rounded-lg hover:border-fp-cyan hover:text-fp-cyan transition-colors text-xs font-medium flex items-center gap-1" title="Projekt bearbeiten">
                                <Pencil className="w-3.5 h-3.5" /> Bearbeiten
                            </button>
                            {isOwner && (
                                <button onClick={deleteProject} className="text-fp-silver/55 hover:text-fp-magenta-50 transition-colors" title="Löschen">
                                    <Trash2 className="w-5 h-5" />
                                </button>
                            )}
                        </div>
                    )}
                </div>
                <ProjectStage status={project.status} canEdit={canEdit} busy={statusBusy} onChange={changeStatus} />
                {/* Ersteller -- KLICKBAR. Wichtige Personen müssen erreichbar sein:
                    wer ein Projekt spannend findet, will sehen, WER dahintersteht. */}
                {(project.user || project.owner) && (() => {
                    const creator = project.user || project.owner;
                    const creatorType = project.user ? 'user' : 'owner';
                    // Shadow-Owner-Vereinheitlichung (siehe attach_linked_account_ids in
                    // app.py): verlinkt auf das EINE oeffentliche Profil dieser Person.
                    const path = creatorType === 'user'
                        ? `/user/profile/${creator.id}`
                        : (creator.linked_user_id ? `/user/profile/${creator.linked_user_id}` : `/equipment_owner/${creator.id}`);
                    return (
                        <button
                            onClick={() => navigate(path)}
                            className="flex items-center gap-3 mb-4 group text-left"
                        >
                            <Avatar src={creator.profileImage} size="w-10 h-10" iconSize="w-5 h-5" />
                            <span>
                                <span className="block text-fp-silver group-hover:text-fp-cyan transition-colors font-medium">
                                    {creator.firstName} {creator.lastName}
                                </span>
                                <span className="block text-xs text-fp-silver/60">
                                    Projekt-Erstellung{project.creator_role ? ` · ${project.creator_role}` : ''}
                                </span>
                            </span>
                        </button>
                    );
                })()}

                {project.description && (
                    <p className="text-fp-silver/80 leading-relaxed mb-4">{project.description}</p>
                )}

                {/* Ansprechpartner:innen -- prominent, auch fuer BESUCHER sichtbar:
                    wer ein Projekt spannend findet, sieht sofort, an wen man sich wendet.
                    Klick fuehrt aufs Profil, wo die Kontaktaufnahme (und die Telefon-
                    Sichtbarkeit) die Privatsphaere-Einstellungen respektiert. */}
                {activeMembers.some(m => m.is_contact_person) && (
                    <div className="mb-4 p-4 bg-fp-cyan/5 border border-fp-cyan/25 rounded-xl">
                        <h2 className="text-fp-cyan font-semibold text-sm flex items-center gap-2 mb-3">
                            <Users className="w-4 h-4" /> Ansprechpartner:innen
                        </h2>
                        <div className="flex flex-wrap gap-3">
                            {activeMembers.filter(m => m.is_contact_person).map(m => {
                                const person = m.user || m.owner;
                                if (!person) return null;
                                const pType = m.user ? 'user' : 'owner';
                                const pPath = pType === 'user'
                                    ? `/user/profile/${person.id}`
                                    : (person.linked_user_id ? `/user/profile/${person.linked_user_id}` : `/equipment_owner/${person.id}`);
                                return (
                                    <button
                                        key={m.id}
                                        onClick={() => navigate(pPath)}
                                        className="flex items-center gap-2 bg-fp-dark-100 border border-fp-cyan/20 rounded-lg px-3 py-2 hover:border-fp-cyan/50 transition-colors group"
                                    >
                                        <Avatar src={person.profileImage} size="w-9 h-9" iconSize="w-4 h-4" />
                                        <span className="text-left">
                                            <span className="block text-sm text-fp-silver group-hover:text-fp-cyan transition-colors">
                                                {person.firstName} {person.lastName}
                                            </span>
                                            <span className="block text-xs text-fp-silver/60">
                                                {m.role_display || 'Ansprechpartner:in'} · Profil öffnen →
                                            </span>
                                        </span>
                                    </button>
                                );
                            })}
                        </div>
                    </div>
                )}

                {/* Abgeschlossenes Projekt: Ergebnis */}
                {project.status === 'completed' && (
                    <div className="mt-2 p-4 bg-fp-cyan/5 border border-fp-cyan/20 rounded-lg">
                        <div className="flex items-center justify-between mb-2">
                            <h2 className="ck-pixelschrift text-fp-cyan font-semibold text-sm flex items-center gap-2">✓ Ergebnis</h2>
                            {canEdit && (
                                <button
                                    onClick={() => {
                                        setResultDescription(project.result_description || '');
                                        setResultVideoUrl(project.result_video_url || '');
                                        setShowResultForm(v => !v);
                                    }}
                                    className="text-xs text-fp-cyan/80 hover:text-fp-cyan"
                                >
                                    {showResultForm ? 'Abbrechen' : project.result_description ? 'Bearbeiten' : '+ Ergebnis hinzufügen'}
                                </button>
                            )}
                        </div>
                        {showResultForm ? (
                            <div className="space-y-2">
                                <label htmlFor="result-description" className="block text-xs text-fp-silver/70">Was ist entstanden?</label>
                                <textarea
                                    id="result-description"
                                    value={resultDescription}
                                    onChange={e => setResultDescription(e.target.value)}
                                    rows={3}
                                    placeholder="z. B. Kurzfilm, 12 Minuten, läuft beim Uni-Filmfest"
                                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm placeholder-fp-silver/55 outline-none focus:border-fp-cyan"
                                />
                                <label htmlFor="result-video" className="block text-xs text-fp-silver/70">Link zum fertigen Film (Vimeo, YouTube …)</label>
                                <input
                                    id="result-video"
                                    type="url"
                                    value={resultVideoUrl}
                                    onChange={e => setResultVideoUrl(e.target.value)}
                                    placeholder="https://…"
                                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver text-sm placeholder-fp-silver/55 outline-none focus:border-fp-cyan"
                                />
                                <button onClick={saveResult} className="px-4 py-1.5 bg-fp-cyan text-fp-dark rounded-lg text-sm font-medium hover:bg-fp-cyan/80 transition-colors">
                                    Speichern
                                </button>
                            </div>
                        ) : (
                            <>
                                {project.result_description ? (
                                    <p className="text-fp-silver/80 text-sm">{project.result_description}</p>
                                ) : (
                                    <p className="text-fp-silver/55 text-sm italic">Noch kein Ergebnis eingetragen.</p>
                                )}
                                {project.result_video_url && (
                                    <a href={safeHref(project.result_video_url)} target="_blank" rel="noopener noreferrer"
                                        className="mt-2 inline-flex items-center gap-2 text-fp-cyan text-sm hover:underline">
                                        <ExternalLink className="w-4 h-4" /> Fertiger Film ansehen
                                    </a>
                                )}
                            </>
                        )}
                        {isAdmin && <FilmSearchToggle projectId={project.id} version={`${project.result_video_url}|${project.privacy}|${project.is_published}`} />}
                    </div>
                )}
                </div>{/* Ende Inhaltsbereich (p-6) des Kopfblocks */}
            </div>

            {/* ---------- Reaktionen: der niedrigschwelligste Weg mitzumachen ----------
                Ein Klick, kein Formular. Wichtig für Erstellende: ein Projekt, auf das
                niemand reagiert, fühlt sich tot an -- selbst wenn es gut ist. */}
            <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl px-6 py-4 mb-6 flex items-center gap-3 flex-wrap">
                <span className="text-sm text-fp-silver/60 mr-1">Was sagst du dazu?</span>
                {(reactions.allowed?.length ? reactions.allowed : ['🎬', '🔥', '❤️', '👏', '💡']).map(emoji => {
                    const count = reactions.counts?.[emoji] || 0;
                    const isMine = reactions.mine === emoji;
                    return (
                        <button
                            key={emoji}
                            onClick={() => react(emoji)}
                            title={isMine ? 'Nochmal klicken zum Zurücknehmen' : 'Reagieren'}
                            className={`px-3 py-1.5 rounded-full border text-sm transition-all ${
                                isMine
                                    ? 'bg-fp-cyan/20 border-fp-cyan/50 scale-105'
                                    : 'bg-fp-dark-100 border-fp-silver/10 hover:border-fp-cyan/40 hover:scale-105'
                            }`}
                        >
                            <span className="mr-1">{emoji}</span>
                            {count > 0 && <span className="text-xs text-fp-silver/60">{count}</span>}
                        </button>
                    );
                })}
            </div>

            {/* ---------- Aufgaben ("Werkstatt") ----------
                Inhalte NUR fuer Projekt-Mitglieder. Aussenstehende bekommen vom
                Server ein 403 auf /tasks und sehen hier nur den Fortschritt --
                das ist Absicht, nicht ein Fehler (Produktions-Interna). */}
            {(() => {
                const openTasks = tasks.filter(t => !t.is_done);
                const doneTasks = tasks.filter(t => t.is_done);
                const progress = project.task_progress || { total: 0, done: 0, percent: 0 };
                // Mitglied? Dann kamen die Aufgaben durch (auch eine leere Liste zaehlt).
                const canSeeTasks = tasksLoaded && isProjectMember;

                const dueLabel = (iso) => {
                    if (!iso) return null;
                    const due = new Date(iso);
                    const today = new Date(); today.setHours(0, 0, 0, 0);
                    const days = Math.round((due - today) / 86400000);
                    const text = due.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' });
                    if (days < 0) return { text: `${text} · überfällig`, cls: 'text-fp-magenta-50' };
                    if (days === 0) return { text: `${text} · heute`, cls: 'text-fp-amber' };
                    if (days <= 3) return { text: `${text} · in ${days} Tg.`, cls: 'text-fp-amber' };
                    return { text, cls: 'text-fp-silver/60' };
                };

                return (
                    <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 mb-3 md:mb-6">
                        <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
                            <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2">
                                <ListChecks className="w-5 h-5" /> Aufgaben
                                {canSeeTasks && ` (${openTasks.length} offen)`}
                                {teamOnly('Außenstehende sehen nur den Fortschrittsbalken, nicht die Aufgaben')}
                            </h2>
                            {progress.total > 0 && (
                                <span className="text-sm text-fp-silver/60">
                                    {progress.done}/{progress.total} erledigt
                                </span>
                            )}
                        </div>

                        {/* Fortschritt: sehen auch Aussenstehende -- macht das Projekt lebendig */}
                        {progress.total > 0 && (
                            <div className="h-2 bg-fp-dark-100 rounded-full overflow-hidden mb-5">
                                <div
                                    className="h-full bg-gradient-to-r from-fp-cyan to-green-400 rounded-full transition-all duration-500"
                                    style={{ width: `${progress.percent}%` }}
                                />
                            </div>
                        )}

                        {!canSeeTasks ? (
                            <p className="text-fp-silver/60 text-sm flex items-center gap-2">
                                <Lock className="w-4 h-4" />
                                Die Aufgaben sind nur für Projekt-Mitglieder sichtbar.
                            </p>
                        ) : (
                            <>
                                {/* Offene Aufgaben */}
                                {openTasks.length > 0 ? (
                                    <div className="space-y-2">
                                        {openTasks.map(task => (
                                            <TaskRow key={task.id} projectId={id} task={task} canEdit={canEdit}
                                                members={activeMembers} dueLabel={dueLabel}
                                                onToggle={toggleTask} onDelete={deleteTask}
                                                onSaved={(t) => setTasks(prev => prev.map(x => (x.id === t.id ? t : x)))} />
                                        ))}
                                    </div>
                                ) : (
                                    <p className="text-fp-silver/60 text-sm">
                                        {doneTasks.length > 0 ? 'Alle Aufgaben erledigt.' : 'Noch keine Aufgaben angelegt.'}
                                    </p>
                                )}

                                {/* Erledigte: eingeklappt, damit die Liste ruhig bleibt */}
                                {doneTasks.length > 0 && (
                                    <div className="mt-4">
                                        <button
                                            onClick={() => setShowDoneTasks(v => !v)}
                                            className="text-xs text-fp-silver/60 hover:text-fp-cyan transition-colors"
                                        >
                                            {showDoneTasks ? '▾' : '▸'} {doneTasks.length} erledigt
                                        </button>
                                        {showDoneTasks && (
                                            <div className="space-y-2 mt-2">
                                                {doneTasks.map(task => (
                                                    <TaskRow key={task.id} projectId={id} task={task} canEdit={canEdit}
                                                        members={activeMembers} dueLabel={dueLabel}
                                                        onToggle={toggleTask} onDelete={deleteTask}
                                                        onSaved={(t) => setTasks(prev => prev.map(x => (x.id === t.id ? t : x)))} />
                                                ))}
                                            </div>
                                        )}
                                    </div>
                                )}

                                {/* Neue Aufgabe -- nur fuer Bearbeiter */}
                                {canEdit && (
                                    <div className="mt-4 pt-4 border-t border-fp-cyan/10 flex flex-wrap gap-2">
                                        <input aria-label="Neue Aufgabe"
                                            type="text"
                                            value={newTaskTitle}
                                            onChange={e => setNewTaskTitle(e.target.value)}
                                            onKeyDown={e => { if (e.key === 'Enter') addTask(); }}
                                            placeholder="Was ist zu tun?"
                                            className="flex-1 min-w-[200px] rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan"
                                        />
                                        <input aria-label="Fällig bis (optional)"
                                            type="date"
                                            value={newTaskDue}
                                            onChange={e => setNewTaskDue(e.target.value)}
                                            title="Fällig bis (optional)"
                                            className="rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan"
                                        />
                                        <button
                                            onClick={addTask}
                                            disabled={!newTaskTitle.trim()}
                                            className="px-4 py-2 bg-fp-cyan/20 border border-fp-cyan/40 text-fp-cyan rounded-lg text-sm font-medium hover:bg-fp-cyan/30 transition-colors disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5"
                                        >
                                            <Plus className="w-4 h-4" /> Hinzufügen
                                        </button>
                                    </div>
                                )}
                            </>
                        )}
                    </div>
                );
            })()}

            {/* Team-Chat (ProjectChat.jsx) -- nur in der Team-Ansicht; der Server prueft das ebenso */}
            {isTeamView && <ProjectChat key={project.id} project={project} />}

            {/* Drehtage -- bearbeitet wird auf der Bearbeiten-Seite (ProjectEditForm.jsx #drehtage).
                Aussenstehende sehen nur Monat + Anzahl (Plakat-Ansicht, core/project_access.py):
                genaue Termine verraten, wann wo teure Technik steht. */}
            <MobileSection id="drehtage" title="Drehtage" summary={`${isTeamView ? project.dates?.length || 0 : dateSummary.count || 0} Drehtag(e)`} className="mb-3">
            <div id="drehtage" className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 mb-3 md:mb-6 scroll-mt-24">
                <div className="flex items-center justify-between mb-4 gap-2">
                    <h2 className="text-lg font-semibold text-fp-cyan flex flex-wrap items-center gap-2">
                        <Calendar className="w-5 h-5" /> Drehtage ({isTeamView ? project.dates?.length || 0 : dateSummary.count})
                        {teamOnly('Außenstehende sehen nur Monat und Anzahl der Drehtage')}
                    </h2>
                    {canEdit && (
                        <Link to={`/project/${id}/edit#drehtage`} className="text-sm text-fp-silver/60 hover:text-fp-cyan flex items-center gap-1">
                            <Pencil className="w-3.5 h-3.5" /> Bearbeiten
                        </Link>
                    )}
                </div>
                {!isTeamView ? (
                    dateSummary.count > 0 ? (
                        <p className="text-sm text-fp-silver">
                            📅 {dateRangeText} · {dateSummary.count} {dateSummary.count === 1 ? 'Drehtag' : 'Drehtage'}
                            <span className="block text-xs text-fp-silver/60 mt-1">Genaue Termine sieht nur das Team.</span>
                        </p>
                    ) : <p className="text-fp-silver/60 text-sm">Termine stehen noch nicht fest.</p>
                ) : project.dates?.length > 0 ? (
                    <div className="space-y-2">
                        {[...project.dates]
                            .sort((a, b) => (a.date || '').localeCompare(b.date || ''))
                            .map(d => (
                            <div key={d.id} className="flex items-center gap-3 bg-fp-dark-100 rounded-lg px-4 py-2 border border-fp-cyan/10">
                                <span className="text-fp-cyan font-mono text-sm flex-shrink-0">{new Date(`${d.date}T00:00:00`).toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' })}</span>
                                {(d.start_time || d.end_time) && (
                                    <span className="text-fp-silver/60 text-xs font-mono flex-shrink-0">
                                        {d.start_time || ''}{d.end_time ? `–${d.end_time}` : ''}
                                    </span>
                                )}
                                <span className="text-fp-silver/70 text-sm flex-1 min-w-0 truncate">{d.label}</span>
                                {/* Dispo / Call Sheet (CallSheet.jsx, 2026-10-19) */}
                                <Link to={`/project/${id}/dispo/${d.id}`} className="flex-shrink-0 inline-flex items-center gap-1 rounded-md border border-fp-cyan/30 px-2 py-1 text-xs text-fp-cyan hover:bg-fp-cyan/10">
                                    <ListChecks className="w-3.5 h-3.5" /> Dispo
                                </Link>
                            </div>
                        ))}
                        <p className="text-xs text-fp-silver/55">Außenstehende sehen nur: {dateRangeText} · {dateSummary.count} {dateSummary.count === 1 ? 'Drehtag' : 'Drehtage'}</p>
                    </div>
                ) : (
                    <p className="text-fp-silver/60 text-sm">
                        Noch keine Drehtage festgelegt{canEdit && <> – <Link to={`/project/${id}/edit#drehtage`} className="text-fp-cyan underline underline-offset-2">jetzt hinzufügen</Link></>}
                    </p>
                )}
            </div>
            </MobileSection>

            {/* Drehorte -- bearbeitet auf der Bearbeiten-Seite (#drehorte, mit Adress-Vorschlaegen).
                Aussenstehende sehen nur die Stadt (Privatwohnungen als Set, Diebstahlschutz). */}
            <MobileSection id="drehorte" title="Drehorte" summary={`${isTeamView ? project.locations?.length || 0 : project.location_summary?.count || 0} Drehort(e)`} className="mb-3">
            <div id="drehorte" className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 mb-3 md:mb-6 scroll-mt-24">
                <div className="flex items-center justify-between mb-4 gap-2">
                    <h2 className="text-lg font-semibold text-fp-cyan flex flex-wrap items-center gap-2">
                        <MapPin className="w-5 h-5" /> Drehorte ({isTeamView ? project.locations?.length || 0 : project.location_summary?.count || 0})
                        {teamOnly('Außenstehende sehen nur die Stadt, keine Namen oder Adressen')}
                    </h2>
                    {canEdit && (
                        <Link to={`/project/${id}/edit#drehorte`} className="text-sm text-fp-silver/60 hover:text-fp-cyan flex items-center gap-1">
                            <Pencil className="w-3.5 h-3.5" /> Bearbeiten
                        </Link>
                    )}
                </div>
                {!isTeamView ? (
                    cities.length > 0 ? (
                        <p className="text-sm text-fp-silver">
                            📍 {cities.join(', ')}
                            <span className="block text-xs text-fp-silver/60 mt-1">Genaue Drehorte sieht nur das Team.</span>
                        </p>
                    ) : <p className="text-fp-silver/60 text-sm">{project.location_summary?.count ? 'Drehorte sieht nur das Team.' : 'Drehorte stehen noch nicht fest.'}</p>
                ) : project.locations?.length > 0 ? (
                    <div className="space-y-2">
                        {project.locations.map(l => (
                            <div key={l.id} className="flex items-center gap-3 bg-fp-dark-100 rounded-lg px-4 py-2 border border-fp-cyan/10">
                                <MapPin className="w-4 h-4 text-fp-magenta-50 flex-shrink-0" />
                                <div className="flex-1 min-w-0">
                                    <span className="text-fp-silver text-sm">{l.name}</span>
                                    {(l.city || l.address) && (
                                        <span className="text-fp-silver/60 text-sm ml-2">
                                            {[l.address, [l.postal_code, l.city].filter(Boolean).join(' ')].filter(Boolean).join(', ')}
                                        </span>
                                    )}
                                    {l.notes && <p className="text-fp-silver/55 text-xs mt-0.5">{l.notes}</p>}
                                </div>
                            </div>
                        ))}
                        <p className="text-xs text-fp-silver/55">Außenstehende sehen nur: {cities.length ? cities.join(', ') : 'keinen Ort (keine Stadt eingetragen)'}</p>
                    </div>
                ) : (
                    <p className="text-fp-silver/60 text-sm">
                        Noch keine Drehorte festgelegt{canEdit && <> – <Link to={`/project/${id}/edit#drehorte`} className="text-fp-cyan underline underline-offset-2">jetzt hinzufügen</Link></>}
                    </p>
                )}
            </div>
            </MobileSection>

            {/* Equipment-Bedarf */}
            <MobileSection title="Equipment-Bedarf" summary={`${project.equipment_needs?.length || 0} Teil(e)`} className="mb-3">
            <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 mb-3 md:mb-6">
                <div className="flex items-center justify-between mb-4">
                    <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2">
                        <Camera className="w-5 h-5" /> Equipment ({project.equipment_needs?.length || 0})
                    </h2>
                    {canEdit && (
                        <button
                            onClick={() => setShowEquipmentSearch(!showEquipmentSearch)}
                            className="px-3 py-1.5 bg-fp-cyan/20 text-fp-cyan rounded-lg hover:bg-fp-cyan/30 transition-colors text-sm flex items-center gap-1"
                        >
                            <Plus className="w-4 h-4" /> Equipment suchen
                        </button>
                    )}
                </div>

                {/* Equipment-Suche */}
                {showEquipmentSearch && (
                    <div className="mb-4 p-4 bg-fp-dark-100 rounded-lg border border-fp-cyan/20">
                        {/* Kategorie-Filter zum BROWSEN -- man muss den Namen nicht kennen */}
                        <div className="flex flex-wrap gap-2 mb-2">
                            <select aria-label="Kategorie"
                                value={equipmentSearchCategory}
                                onChange={(e) => setEquipmentSearchCategory(e.target.value)}
                                className="rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-fp-silver text-sm outline-none focus:border-fp-cyan"
                            >
                                <option value="">Alle Kategorien</option>
                                {EQUIPMENT_TAXONOMY.equipment.map(cat => (
                                    <option key={cat.name} value={cat.name}>{istPixel() ? cat.name : `${cat.icon} ${cat.name}`}</option>
                                ))}
                            </select>
                            <div className="relative flex-1 min-w-[10rem]">
                                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-fp-silver/55" />
                                <input aria-label="Equipment nach Name suchen"
                                    type="text"
                                    value={equipmentSearchTerm}
                                    onChange={(e) => setEquipmentSearchTerm(e.target.value)}
                                    placeholder="…oder nach Name suchen"
                                    className="w-full pl-10 pr-4 py-2 rounded-lg border border-fp-cyan/30 bg-fp-dark text-fp-silver text-sm placeholder-fp-silver/55 outline-none focus:border-fp-cyan"
                                />
                            </div>
                            <select aria-label="Drehtage"
                                value={equipmentForDates}
                                onChange={(e) => setEquipmentForDates(e.target.value)}
                                className="rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-fp-silver text-sm outline-none"
                            >
                                <option value="all">Alle Tage</option>
                                {project.dates?.map(d => (
                                    <option key={d.id} value={d.id}>{new Date(d.date).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })} {d.label}</option>
                                ))}
                            </select>
                        </div>
                        {(equipmentSearchCategory || equipmentSearchTerm.length >= 2) && equipmentResults.length === 0 && (
                            <p className="text-fp-silver/55 text-xs py-2">Nichts gefunden in dieser Auswahl.</p>
                        )}
                        {equipmentResults.length > 0 && (
                            <div className="space-y-1">
                                {equipmentResults.map(eq => (
                                    <button
                                        key={eq.id}
                                        onClick={() => addEquipmentNeed(eq)}
                                        className="w-full flex items-center gap-3 p-2 rounded-lg hover:bg-fp-dark-50 text-left transition-colors"
                                    >
                                        {eq.equipment_image ? (
                                            <img {...imgProps(eq.equipment_image, SIZES.thumb)} alt="" className="w-10 h-10 rounded object-cover" />
                                        ) : (
                                            <div className="w-10 h-10 rounded bg-fp-dark-50 flex items-center justify-center">
                                                <Camera className="w-4 h-4 text-fp-silver/30" />
                                            </div>
                                        )}
                                        <div>
                                            <span className="text-fp-silver text-sm">{eq.name}</span>
                                            <span className="text-fp-silver/60 text-xs ml-2">{eq.make} {eq.model}</span>
                                        </div>
                                    </button>
                                ))}
                            </div>
                        )}
                    </div>
                )}

                {/* Equipment-Liste */}
                {project.equipment_needs?.length > 0 ? (
                    <div className="space-y-2">
                        {project.equipment_needs.map(pe => (
                            <div key={pe.id} className="flex items-center justify-between bg-fp-dark-100 rounded-lg px-4 py-3 border border-fp-cyan/10">
                                <div className="flex items-center gap-3 flex-1 min-w-0">
                                    <Camera className="w-4 h-4 text-fp-cyan flex-shrink-0" />
                                    <InlineEditText value={pe.description || pe.equipment?.name || 'Equipment'} canEdit={canEdit}
                                        onSave={(v) => renameNeed('equipment', pe.id, v)} className="text-fp-silver text-sm" maxLength={500} />
                                    <span className={`px-2 py-0.5 rounded text-xs flex-shrink-0 ${
                                        pe.status === 'secured' ? 'bg-green-500/20 text-green-400' :
                                        pe.status === 'requested' ? 'bg-fp-amber/20 text-fp-amber' :
                                        'bg-fp-dark text-fp-silver/60'
                                    }`}>
                                        {pe.status === 'secured' ? 'Gesichert' : pe.status === 'requested' ? (pe.bring_along ? 'Eingeladen' : 'Angefragt') : 'Gesucht'}
                                    </span>
                                    {/* Links: zur Anzeige und (fürs Team) zur Anfrage (2026-10-06) */}
                                    {pe.equipment_id && (
                                        <Link to={`/equipment/${pe.equipment_id}`} className="text-xs text-fp-cyan hover:text-fp-amber flex-shrink-0">Anzeige</Link>
                                    )}
                                    {canEdit && pe.agreement_id && (
                                        <Link to={`/handle/agreements/${pe.agreement_id}`} className="text-xs text-fp-cyan hover:text-fp-amber flex-shrink-0">Anfrage</Link>
                                    )}
                                </div>
                                <div className="flex items-center gap-2 flex-shrink-0">
                                    {canEdit && pe.status === 'needed' && pe.equipment_id && (
                                        <button
                                            onClick={() => requestEquipment(pe.id)}
                                            className="px-3 py-1 bg-fp-amber/20 text-fp-amber rounded-lg hover:bg-fp-amber/30 transition-colors text-xs font-medium flex items-center gap-1"
                                        >
                                            <Send className="w-3 h-3" /> {pe.bring_along ? 'Einladen' : 'Anfragen'}
                                        </button>
                                    )}
                                    {canEdit && (
                                        <button aria-label="Bedarf entfernen" onClick={() => removeEquipmentNeed(pe.id)} className="text-fp-silver/55 hover:text-fp-magenta-50">
                                            <Trash2 className="w-4 h-4" />
                                        </button>
                                    )}
                                </div>
                            </div>
                        ))}
                    </div>
                ) : (
                    <p className="text-fp-silver/60 text-sm">Noch kein Equipment-Bedarf definiert</p>
                )}
            </div>
            </MobileSection>

            {/* Verantwortung für gebuchtes Equipment (2026-10-06, ProjectResponsibility.jsx) -- nur fürs Team */}
            {isProjectMember && !preview && project.equipment_needs?.some(e => e.agreement_id) && (
                <ProjectResponsibility projectId={id} members={activeMembers} />
            )}

            {/* Rollen (Stellen) + Team (Personen) -- siehe ProjectRoles.jsx / ProjectTeam.jsx */}
            <ProjectRoles project={project} setProject={setProject} canEdit={canEdit}
                isProjectMember={isProjectMember} isLoggedIn={Boolean(currentUser?.id)} applications={applications}
                onApply={(pc) => setApplyingTo({ type: 'crew', id: pc.id, label: `Rolle: ${pc.role_name}` })}
                onChanged={reloadAll} />
            <MobileSection title="Team" summary={`${(project.members || []).filter(m => (m.status || 'active') === 'active').length} Person(en)`} className="mb-3">
            <ProjectTeam project={project} setProject={setProject} myKey={preview ? null : myKey} onMembershipChanged={reloadAll} />
            </MobileSection>

            {/* Bilder mit Unterschrift + Vollbild-Galerie (ProjectGallery.jsx) */}
            {/* Kosten teilen (ProjectCosts.jsx, 2026-10-20) -- nur Team */}
            {isTeamView && (
            <MobileSection title="Kosten teilen" summary="Wer hat was ausgelegt?" className="mb-3">
              <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 mb-3 md:mb-6">
                <h2 className="mb-3 text-lg font-semibold text-fp-cyan flex items-center gap-2"><Wallet className="w-5 h-5" /> Kosten teilen</h2>
                <ProjectCosts projectId={project.id} />
              </div>
            </MobileSection>
            )}

            <MobileSection title="Bilder" summary={(project.images || []).length ? `${project.images.length} Bild(er)` : 'noch keine'} className="mb-3">
            <ProjectGallery project={project} setProject={setProject} canEdit={canEdit} isTeamView={isTeamView} />
            </MobileSection>

            {/* Links */}
            <MobileSection title="Links" summary={(project.links || []).length ? `${project.links.length} Link(s)` : 'noch keine'} className="mb-3">
            <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 mb-3 md:mb-6">
                <div className="flex items-center justify-between mb-4">
                    <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2">
                        <ExternalLink className="w-5 h-5" /> Links ({project.links?.length || 0})
                    </h2>
                    {canEdit && (
                        <Link to={`/project/${id}/edit#links`} className="text-sm text-fp-silver/60 hover:text-fp-cyan flex items-center gap-1">
                            <Pencil className="w-3.5 h-3.5" /> Bearbeiten
                        </Link>
                    )}
                </div>

                {isTeamView && project.links?.length > 0 && (
                    <p className="text-xs text-fp-silver/60 mb-3 -mt-2">Drehbuch, Dispo & Co. sind nur fürs Team – Teaser und Trailer dürfen öffentlich sein. Umstellen auf der Bearbeiten-Seite.</p>
                )}
                {project.links?.length > 0 ? (
                    <div className="space-y-2">
                        {project.links.map(link => (
                            <div key={link.id} className="flex items-center justify-between bg-fp-dark-100 rounded-lg px-4 py-2 border border-fp-cyan/10">
                                <a
                                    href={/^https?:\/\//i.test(link.url || '') ? link.url : undefined}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="flex items-center gap-3 text-fp-silver hover:text-fp-cyan transition-colors flex-1"
                                >
                                    <span className="text-lg">{getLinkIcon(link.link_type)}</span>
                                    <div>
                                        <span className="text-sm font-medium">{link.label || link.url}</span>
                                        {link.label && <span className="text-fp-silver/55 text-xs ml-2">{link.link_type}</span>}
                                    </div>
                                </a>
                                {isTeamView && (
                                    <span className="ml-2 flex flex-shrink-0 items-center gap-1 text-xs text-fp-silver/60"
                                        title={link.is_public ? 'Auch Außenstehende sehen diesen Link' : 'Nur das Team sieht diesen Link'}>
                                        {link.is_public ? <><Globe className="h-3 w-3" /> Öffentlich</> : <><Lock className="h-3 w-3" /> Nur Team</>}
                                    </span>
                                )}
                            </div>
                        ))}
                    </div>
                ) : (
                    <p className="text-fp-silver/60 text-sm">Noch keine Links hinzugefügt</p>
                )}
            </div>
            </MobileSection>

            {/* ---------- Eingegangene Meldungen (nur Projektleitung) ---------- */}
            {isProjectMember && applications.length > 0 && (
                <div className="bg-fp-dark-50 border border-fp-amber/30 rounded-xl p-4 md:p-6 mb-3 md:mb-6">
                    <h2 className="text-lg font-semibold text-fp-amber flex items-center gap-2 mb-4">
                        <UserPlus className="w-5 h-5" /> Meldungen ({applications.filter(a => a.status === 'pending').length} offen)
                    </h2>
                    <div className="space-y-3">
                        {applications.map(app => (
                            <div key={app.id} className="bg-fp-dark-100 rounded-lg p-4 border border-fp-cyan/10">
                                <div className="flex items-start gap-3">
                                    <button
                                        onClick={() => navigate(app.applicant_type === 'user'
                                            ? `/user/profile/${app.applicant_id}` : `/equipment_owner/${app.applicant_id}`)}
                                        className="flex-shrink-0"
                                        title="Profil ansehen"
                                    >
                                        <Avatar src={app.applicant_image} size="w-10 h-10" iconSize="w-5 h-5" />
                                    </button>
                                    <div className="flex-1 min-w-0">
                                        <button
                                            onClick={() => navigate(app.applicant_type === 'user'
                                                ? `/user/profile/${app.applicant_id}` : `/equipment_owner/${app.applicant_id}`)}
                                            className="text-fp-silver font-medium hover:text-fp-cyan transition-colors"
                                        >
                                            {app.applicant_name}
                                        </button>
                                        <span className="text-xs text-fp-silver/60 ml-2">
                                            {app.project_crew_id ? 'bewirbt sich auf eine Rolle' : 'bietet Equipment an'}
                                        </span>
                                        {app.message && (
                                            <p className="text-sm text-fp-silver/70 mt-1 italic">„{app.message}"</p>
                                        )}
                                        {app.offered_equipment && (
                                            <p className="text-xs text-fp-cyan mt-1">
                                                {listingTitle(app.offered_equipment.make, app.offered_equipment.name)}
                                            </p>
                                        )}
                                    </div>
                                    <div className="flex-shrink-0">
                                        {app.status === 'pending' ? (
                                            canEdit && (
                                                <div className="flex gap-2">
                                                    <button
                                                        onClick={() => decideApplication(app.id, 'accepted')}
                                                        className="px-3 py-1 bg-green-500/20 border border-green-500/40 text-green-400 rounded-lg text-xs font-medium hover:bg-green-500/30 transition-colors"
                                                    >
                                                        Zusagen
                                                    </button>
                                                    <button
                                                        onClick={() => decideApplication(app.id, 'declined')}
                                                        className="px-3 py-1 bg-fp-dark border border-fp-silver/20 text-fp-silver/60 rounded-lg text-xs hover:border-fp-magenta/40 hover:text-fp-magenta-50 transition-colors"
                                                    >
                                                        Ablehnen
                                                    </button>
                                                </div>
                                            )
                                        ) : (
                                            <span className={`px-2 py-1 rounded-full text-xs font-medium ${
                                                app.status === 'accepted'
                                                    ? 'bg-green-500/20 text-green-400 border border-green-500/30'
                                                    : 'bg-fp-silver/10 text-fp-silver/60 border border-fp-silver/20'
                                            }`}>
                                                {app.status === 'accepted' ? 'Zugesagt' : 'Abgelehnt'}
                                            </span>
                                        )}
                                    </div>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* ---------- Pinnwand: bewusst KEIN Chat ----------
                Beiträge bleiben stehen und sind für später Dazukommende lesbar.
                Ein Chat verliert Informationen, eine Pinnwand baut sie auf. */}
            <MobileSection title="Fragen & Kommentare" summary={comments.length ? `${comments.length} Beitrag/Beiträge` : 'noch keine – frag etwas'} className="mb-3">
            <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 mb-3 md:mb-6">
                <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2 mb-1">
                    <MessageCircle className="w-5 h-5" /> Fragen & Kommentare ({comments.length})
                </h2>
                <p className="mb-4 flex items-center gap-1 text-xs text-fp-silver/60">
                    <Globe className="h-3 w-3" /> Öffentlich – für alle, die das Projekt sehen.{isTeamView && ' Interne Absprachen gehören in den Team-Chat.'}
                </p>

                {currentUser?.id ? (
                    <div className="flex gap-2 mb-5">
                        <textarea aria-label="Kommentar"
                            value={newComment}
                            onChange={e => setNewComment(e.target.value)}
                            rows={2}
                            placeholder="Frag etwas oder hinterlasse einen Gruß – alle können es lesen…"
                            className="flex-1 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan resize-none"
                        />
                        <button
                            onClick={postComment}
                            disabled={!newComment.trim()}
                            className="px-4 self-stretch bg-fp-cyan/20 border border-fp-cyan/40 text-fp-cyan rounded-lg text-sm font-medium hover:bg-fp-cyan/30 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                        >
                            Senden
                        </button>
                    </div>
                ) : (
                    <p className="text-fp-silver/60 text-sm mb-4">
                        <button onClick={() => navigate('/login', { state: loginState() })} className="text-fp-cyan hover:underline">Melde dich an</button>
                        , um mitzureden.
                    </p>
                )}

                {comments.length > 0 ? (
                    <div className="space-y-3">
                        {comments.map(c => {
                            const isMine = currentUser?.id === c.author_id && role === c.author_type;
                            return (
                                <div key={c.id} className="flex items-start gap-3 group">
                                    <button aria-label={`Profil von ${c.author_name}`}
                                        onClick={() => c.author_id && navigate(c.author_type === 'user'
                                            ? `/user/profile/${c.author_id}`
                                            : (c.author_linked_user_id ? `/user/profile/${c.author_linked_user_id}` : `/equipment_owner/${c.author_id}`))}
                                        className="flex-shrink-0"
                                    >
                                        <Avatar src={c.author_image} size="w-8 h-8" iconSize="w-4 h-4" />
                                    </button>
                                    <div className="flex-1 min-w-0">
                                        <div className="flex items-baseline gap-2 flex-wrap">
                                            <button
                                                onClick={() => c.author_id && navigate(c.author_type === 'user'
                                                    ? `/user/profile/${c.author_id}`
                                                    : (c.author_linked_user_id ? `/user/profile/${c.author_linked_user_id}` : `/equipment_owner/${c.author_id}`))}
                                                className="text-sm font-medium text-fp-silver hover:text-fp-cyan transition-colors"
                                            >
                                                {c.author_name}
                                            </button>
                                            <span className="text-xs text-fp-silver/55">
                                                {new Date(c.created_at).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: '2-digit' })}
                                            </span>
                                        </div>
                                        {c.moderation
                                            ? <p className="text-sm italic text-fp-silver/60">{MODERATION_TEXT[c.moderation]}</p>
                                            : <p className="text-sm text-fp-silver/80 whitespace-pre-wrap break-words">{c.content}</p>}
                                    </div>
                                    {currentUser?.id && !isMine && !c.moderation && (
                                        <button
                                            onClick={() => setReportingComment(c)}
                                            className="text-fp-silver/55 hover:text-fp-magenta-50 transition-colors md:opacity-0 md:group-hover:opacity-100 flex-shrink-0"
                                            title="Kommentar melden"
                                        >
                                            <Flag className="w-4 h-4" />
                                        </button>
                                    )}
                                    {(isMine || canEdit) && (
                                        <button
                                            onClick={() => deleteComment(c.id)}
                                            className="text-fp-silver/55 hover:text-fp-magenta-50 transition-colors md:opacity-0 md:group-hover:opacity-100 flex-shrink-0"
                                            title="Löschen"
                                        >
                                            <Trash2 className="w-4 h-4" />
                                        </button>
                                    )}
                                </div>
                            );
                        })}
                    </div>
                ) : (
                    <p className="text-fp-silver/60 text-sm">Noch keine Beiträge.</p>
                )}
            </div>
            </MobileSection>

            {reportingComment && (
                <ReportContentModal kind="comment" itemId={reportingComment.id} authorName={reportingComment.author_name}
                    onClose={() => setReportingComment(null)}
                    onReported={(res) => { if (res.hidden) setComments(prev => prev.map(x => (x.id === reportingComment.id ? { ...x, moderation: 'hidden', content: null } : x))); }} />
            )}

            {/* Bewerbungs-Dialog */}
            {applyingTo && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
                    <div className="bg-fp-dark-50 border border-fp-cyan/30 rounded-xl p-6 max-w-md w-full shadow-2xl">
                        <div className="flex items-center justify-between mb-3">
                            <h3 className="text-fp-cyan font-semibold">
                                {applyingTo.type === 'crew' ? 'Auf Rolle bewerben' : 'Equipment anbieten'}
                            </h3>
                            <button aria-label="Schließen" onClick={() => { setApplyingTo(null); setApplyMessage(''); }} className="text-fp-silver/55 hover:text-fp-silver">
                                <X className="w-5 h-5" />
                            </button>
                        </div>
                        <p className="text-sm text-fp-silver/70 mb-3">{applyingTo.label}</p>
                        <textarea aria-label="Deine Nachricht"
                            value={applyMessage}
                            onChange={e => setApplyMessage(e.target.value)}
                            rows={4}
                            placeholder={applyingTo.type === 'crew'
                                ? 'Erzähl kurz, warum du passt (Erfahrung, Verfügbarkeit…)'
                                : 'Was genau kannst du beisteuern?'}
                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan resize-none mb-4"
                        />
                        <div className="flex gap-2 justify-end">
                            <button
                                onClick={() => { setApplyingTo(null); setApplyMessage(''); }}
                                className="px-4 py-2 text-sm text-fp-silver/60 hover:text-fp-silver"
                            >
                                Abbrechen
                            </button>
                            <button
                                onClick={submitApplication}
                                className="px-4 py-2 bg-fp-amber text-fp-dark rounded-lg text-sm font-semibold hover:bg-fp-magenta-200 hover:text-white transition-colors"
                            >
                                Absenden
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Re-Request Modal */}
            {showReRequestModal && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
                    <div className="bg-fp-dark-50 border border-fp-cyan/30 rounded-xl p-6 max-w-lg w-full mx-4 shadow-2xl max-h-[80vh] overflow-y-auto">
                        <div className="flex items-center justify-between mb-4">
                            <div className="flex items-center gap-3">
                                <RefreshCw className="w-6 h-6 text-fp-cyan" />
                                <h3 className="text-lg font-bold text-fp-silver">Erneut anfragen</h3>
                            </div>
                            <button aria-label="Schließen" onClick={() => setShowReRequestModal(false)} className="text-fp-silver/55 hover:text-fp-magenta-50">
                                <X className="w-5 h-5" />
                            </button>
                        </div>

                        <p className="text-fp-silver/70 text-sm mb-4">
                            Wähle aus, was du erneut anfragen möchtest, oder frage alles auf einmal an.
                        </p>

                        {/* Name der Sammelbestellung (2026-10-06): alle Anfragen dieses Schritts
                            landen in EINER Bestellung mit diesem Namen -- steht oben in der Übersicht */}
                        <label className="block mb-4 text-sm text-fp-silver/80">
                            Name der Sammelbestellung
                            <input type="text" maxLength={120} value={collectionName}
                                onChange={(e) => setCollectionName(e.target.value)}
                                placeholder={`${project.title} – ${new Date().toLocaleDateString('de-DE')}`}
                                className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan" />
                        </label>

                        {/* Quick action: Request all */}
                        <button
                            onClick={() => handleReRequest('all')}
                            disabled={reRequesting}
                            className="w-full mb-4 py-3 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white transition-all text-sm disabled:opacity-50"
                        >
                            {reRequesting ? 'Wird gesendet...' : 'Alles erneut anfragen'}
                        </button>

                        <div className="border-t border-fp-cyan/20 pt-4">
                            <p className="text-fp-silver/60 text-xs mb-3 font-medium uppercase tracking-wider">Oder einzeln auswählen:</p>

                            {/* Equipment checkboxes */}
                            {project.equipment_needs?.filter(e => e.equipment_id).length > 0 && (
                                <div className="mb-3">
                                    <p className="text-fp-cyan text-sm font-medium mb-2 flex items-center gap-1">
                                        <Camera className="w-3.5 h-3.5" /> Equipment
                                    </p>
                                    <div className="space-y-1">
                                        {project.equipment_needs.filter(e => e.equipment_id).map(pe => (
                                            <label key={pe.id} className={`flex items-center gap-3 p-2 rounded-lg cursor-pointer transition-colors ${
                                                selectedEquipmentIds.includes(pe.id) ? 'bg-fp-cyan/10 border border-fp-cyan/30' : 'hover:bg-fp-dark-100 border border-transparent'
                                            }`}>
                                                <input
                                                    type="checkbox"
                                                    checked={selectedEquipmentIds.includes(pe.id)}
                                                    onChange={() => toggleEquipmentSelection(pe.id)}
                                                    className="accent-fp-cyan"
                                                />
                                                <span className="text-fp-silver text-sm">{pe.description || 'Equipment'}</span>
                                                <span className={`px-2 py-0.5 rounded text-xs ml-auto ${
                                                    pe.status === 'secured' ? 'bg-green-500/20 text-green-400' :
                                                    pe.status === 'requested' ? 'bg-fp-amber/20 text-fp-amber' :
                                                    'bg-fp-dark text-fp-silver/60'
                                                }`}>
                                                    {pe.status === 'secured' ? 'Gesichert' : pe.status === 'requested' ? (pe.bring_along ? 'Eingeladen' : 'Angefragt') : 'Gesucht'}
                                                </span>
                                            </label>
                                        ))}
                                    </div>
                                </div>
                            )}

                            {/* Crew checkboxes */}
                            {project.crew_needs?.filter(c => c.user_id || c.owner_id).length > 0 && (
                                <div className="mb-3">
                                    <p className="text-fp-amber text-sm font-medium mb-2 flex items-center gap-1">
                                        <Users className="w-3.5 h-3.5" /> Crew
                                    </p>
                                    <div className="space-y-1">
                                        {project.crew_needs.filter(c => c.user_id || c.owner_id).map(pc => (
                                            <label key={pc.id} className={`flex items-center gap-3 p-2 rounded-lg cursor-pointer transition-colors ${
                                                selectedCrewIds.includes(pc.id) ? 'bg-fp-amber/10 border border-fp-amber/30' : 'hover:bg-fp-dark-100 border border-transparent'
                                            }`}>
                                                <input
                                                    type="checkbox"
                                                    checked={selectedCrewIds.includes(pc.id)}
                                                    onChange={() => toggleCrewSelection(pc.id)}
                                                    className="accent-fp-amber"
                                                />
                                                <span className="text-fp-silver text-sm">{pc.role_name}</span>
                                                <span className={`px-2 py-0.5 rounded text-xs ml-auto ${
                                                    pc.status === 'confirmed' ? 'bg-green-500/20 text-green-400' :
                                                    pc.status === 'requested' ? 'bg-fp-amber/20 text-fp-amber' :
                                                    'bg-fp-dark text-fp-silver/60'
                                                }`}>
                                                    {pc.status === 'confirmed' ? 'Bestätigt' : pc.status === 'requested' ? 'Angefragt' : 'Gesucht'}
                                                </span>
                                            </label>
                                        ))}
                                    </div>
                                </div>
                            )}

                            {(selectedEquipmentIds.length > 0 || selectedCrewIds.length > 0) && (
                                <button
                                    onClick={() => handleReRequest('cherry-pick')}
                                    disabled={reRequesting}
                                    className="w-full mt-3 py-2.5 bg-fp-cyan/20 text-fp-cyan font-semibold rounded-lg hover:bg-fp-cyan/30 transition-colors text-sm disabled:opacity-50"
                                >
                                    {reRequesting ? 'Wird gesendet...' : `Ausgewählte anfragen (${selectedEquipmentIds.length + selectedCrewIds.length})`}
                                </button>
                            )}
                        </div>
                    </div>
                </div>
            )}
        </div>
        </div>
    );
}

export default ProjectDisplay;
