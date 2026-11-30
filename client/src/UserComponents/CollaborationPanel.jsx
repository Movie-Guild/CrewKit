import { useCallback, useContext, useEffect, useState } from 'react';
import { Link } from 'react-router';
import { toast } from 'react-toastify';
import { Clapperboard, Handshake, UserCheck, UserX, Clock } from 'lucide-react';
import ApiUrlContext from '../Api';
import { collabRequest } from './collaborationApi';
import { statusLabel } from '../data/projectStatus';

// Auf FREMDEN Profilen (UserProfile.jsx / OwnerDisplay.jsx), Wunsch 2026-10-01:
//  - Abzeichen "Ihr habt bereits zusammengearbeitet" -- beim Drueberfahren (Handy: Tippen)
//    die gemeinsamen Projekte. Gibt KEINE Kontaktdaten frei.
//  - Knopf fuer die manuelle Kollaborateur-Verbindung (wie Freundschaften): anfragen,
//    annehmen/ablehnen, zurueckziehen, beenden. Server: routes/collaborations.py.
export default function CollaborationPanel({ kind, id, name }) {
  const apiUrl = useContext(ApiUrlContext);
  const [info, setInfo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [showProjects, setShowProjects] = useState(false);

  const load = useCallback(() => {
    fetch(`${apiUrl}collaboration/with/${kind}/${id}`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(setInfo)
      .catch(() => setInfo(null));
  }, [apiUrl, kind, id]);

  useEffect(() => { load(); }, [load]);

  if (!info || info.status === 'self') return null;

  const act = async (path, method, body, successMsg) => {
    setBusy(true);
    const { ok, data } = await collabRequest(apiUrl, path, method, body);
    setBusy(false);
    if (ok) {
      if (successMsg) toast.success(successMsg);
    } else {
      toast.error(data.error || 'Das hat leider nicht geklappt');
    }
    load();
  };

  const cid = info.collaboration_id;
  const shared = info.shared_projects || [];
  const workedTogether = shared.some(p => p.status !== 'planning');
  const btn = 'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm transition-colors disabled:opacity-50';

  return (
    <div className="mt-3 flex flex-col items-center md:items-start gap-2">
      {shared.length > 0 && (
        <div
          className="relative"
          onMouseEnter={() => setShowProjects(true)}
          onMouseLeave={() => setShowProjects(false)}
        >
          <button
            type="button"
            onClick={() => setShowProjects(v => !v)}
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-sm bg-fp-cyan/10 text-fp-cyan border border-fp-cyan/30"
          >
            <Clapperboard className="w-4 h-4" />
            {workedTogether ? 'Ihr habt bereits zusammengearbeitet' : 'Ihr seid gemeinsam in einem Projekt'}
          </button>
          {showProjects && (
            // pt-1 statt mt-1: sonst verliert die Maus auf dem Weg ins Fenster den Hover
            <div className="absolute left-0 top-full pt-1 z-20">
              <div className="w-72 max-w-[85vw] p-3 bg-fp-dark-100 border border-fp-cyan/20 rounded-lg shadow-xl text-left">
                <p className="text-xs text-fp-silver/60 mb-2">Gemeinsame Projekte</p>
                <ul className="space-y-1">
                  {shared.map(p => (
                    <li key={p.id} className="text-sm">
                      <Link to={`/project/${p.id}`} className="text-fp-silver hover:text-fp-cyan">{p.title}</Link>
                      <span className="text-xs text-fp-silver/55"> · {statusLabel(p.status)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>
      )}

      {info.status === 'none' && (
        <button
          disabled={busy}
          onClick={() => act('collaborations', 'POST', { target_type: kind, target_id: Number(id) }, 'Anfrage gesendet')}
          title="Kollaborateure sehen gegenseitig die Kontaktdaten, die ihr auf „Kollaborateure“ gestellt habt."
          className={`${btn} bg-fp-amber/15 text-fp-amber border border-fp-amber/30 hover:bg-fp-amber/25`}
        >
          <Handshake className="w-4 h-4" /> Als Kollaborateur:in anfragen
        </button>
      )}

      {info.status === 'pending_outgoing' && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="inline-flex items-center gap-1.5 text-fp-silver/60"><Clock className="w-4 h-4" /> Kollaborations-Anfrage gesendet</span>
          <button disabled={busy} onClick={() => act(`collaborations/${cid}`, 'DELETE', null, 'Anfrage zurückgezogen')}
            className="text-xs text-fp-silver/55 hover:text-fp-magenta-50 underline">zurückziehen</button>
        </div>
      )}

      {info.status === 'pending_incoming' && (
        <div className="flex flex-wrap items-center justify-center md:justify-start gap-2 text-sm">
          <span className="text-fp-silver/80">{name} möchte sich mit dir als Kollaborateur:in verbinden.</span>
          <button disabled={busy} onClick={() => act(`collaborations/${cid}`, 'PATCH', { action: 'accept' }, 'Ihr seid jetzt Kollaborateure')}
            className={`${btn} bg-fp-cyan text-fp-dark font-semibold hover:bg-fp-amber`}>
            <UserCheck className="w-4 h-4" /> Annehmen
          </button>
          <button disabled={busy} onClick={() => act(`collaborations/${cid}`, 'PATCH', { action: 'decline' }, 'Anfrage abgelehnt')}
            className={`${btn} border border-fp-silver/20 text-fp-silver/70 hover:text-fp-magenta-50`}>
            <UserX className="w-4 h-4" /> Ablehnen
          </button>
        </div>
      )}

      {info.status === 'accepted' && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-fp-amber/20 text-fp-amber border border-fp-amber/30">
            <Handshake className="w-4 h-4" /> Kollaborateure
          </span>
          <button disabled={busy}
            onClick={() => window.confirm(`Verbindung mit ${name} beenden? Ihr seht dann eure Kontaktdaten mit der Stufe „Kollaborateure“ nicht mehr.`)
              && act(`collaborations/${cid}`, 'DELETE', null, 'Verbindung beendet')}
            className="text-xs text-fp-silver/55 hover:text-fp-magenta-50 underline">beenden</button>
        </div>
      )}

      {info.status === 'declined_cooldown' && (
        <p className="text-xs text-fp-silver/60">
          Deine Kollaborations-Anfrage wurde nicht angenommen. Erneut möglich ab{' '}
          {new Date(info.retry_after).toLocaleDateString('de-DE')}.
        </p>
      )}
    </div>
  );
}
