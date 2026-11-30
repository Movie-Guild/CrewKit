import { useCallback, useContext, useEffect, useState } from 'react';
import { Link } from 'react-router';
import { toast } from 'react-toastify';
import { Handshake } from 'lucide-react';
import ApiUrlContext from '../Api';
import Avatar from '../components/Avatar';
import { collabRequest } from './collaborationApi';

// Nur auf dem EIGENEN Profil: offene Anfragen an mich, meine Kollaborateure, gesendete
// Anfragen (GET /my/collaborations, server/routes/collaborations.py).
function PersonRow({ person, children }) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 py-2 border-b border-fp-cyan/10 last:border-b-0">
      <Link to={person.profile_path} className="flex items-center gap-2 min-w-0 hover:text-fp-cyan">
        <Avatar src={person.profileImage} size="w-8 h-8" iconSize="w-4 h-4" />
        <span className="truncate text-fp-silver">{person.firstName} {person.lastName}</span>
        {person.profession && <span className="text-fp-silver/55 text-xs truncate">{person.profession}</span>}
      </Link>
      <div className="flex items-center gap-2">{children}</div>
    </li>
  );
}

export default function MyCollaborations() {
  const apiUrl = useContext(ApiUrlContext);
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    fetch(`${apiUrl}my/collaborations`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(setData)
      .catch(() => setData(null));
  }, [apiUrl]);

  useEffect(() => { load(); }, [load]);

  if (!data) return null;

  const act = async (path, method, body, successMsg) => {
    setBusy(true);
    const { ok, data: res } = await collabRequest(apiUrl, path, method, body);
    setBusy(false);
    if (ok) toast.success(successMsg);
    else toast.error(res.error || 'Das hat leider nicht geklappt');
    load();
  };

  const small = 'text-xs px-2 py-1 rounded-lg border transition-colors disabled:opacity-50';
  const { incoming = [], accepted = [], outgoing = [] } = data;

  return (
    <div className="p-4 bg-fp-dark rounded-lg border border-fp-cyan/10 text-sm">
      <h3 className="text-fp-silver font-semibold flex items-center gap-2 mb-1">
        <Handshake className="w-4 h-4 text-fp-amber" /> Deine Kollaborateure
      </h3>
      <p className="text-fp-silver/60 text-xs mb-3">
        Kollaborateure sehen gegenseitig eure Kontaktdaten mit der Stufe „Kollaborateure“. Anfragen
        schickst du über den Knopf auf einem fremden Profil. Zusätzlich sehen sie automatisch – nur
        solange ein Projekt läuft – Ersteller:in, Admins und Mitglieder mit „Bearbeiten“ deiner Projekte.
      </p>

      {incoming.length > 0 && (
        <div className="mb-3">
          <p className="text-fp-amber text-xs font-semibold mb-1">Anfragen an dich ({incoming.length})</p>
          <ul>
            {incoming.map(p => (
              <PersonRow key={p.collaboration_id} person={p}>
                <button disabled={busy} onClick={() => act(`collaborations/${p.collaboration_id}`, 'PATCH', { action: 'accept' }, 'Ihr seid jetzt Kollaborateure')}
                  className={`${small} bg-fp-cyan text-fp-dark border-fp-cyan font-semibold`}>Annehmen</button>
                <button disabled={busy} onClick={() => act(`collaborations/${p.collaboration_id}`, 'PATCH', { action: 'decline' }, 'Anfrage abgelehnt')}
                  className={`${small} border-fp-silver/20 text-fp-silver/60 hover:text-fp-magenta-50`}>Ablehnen</button>
              </PersonRow>
            ))}
          </ul>
        </div>
      )}

      {accepted.length > 0 ? (
        <ul className="mb-3">
          {accepted.map(p => (
            <PersonRow key={p.collaboration_id} person={p}>
              <button disabled={busy}
                onClick={() => window.confirm(`Verbindung mit ${p.firstName} beenden?`)
                  && act(`collaborations/${p.collaboration_id}`, 'DELETE', null, 'Verbindung beendet')}
                className={`${small} border-fp-silver/20 text-fp-silver/55 hover:text-fp-magenta-50`}>beenden</button>
            </PersonRow>
          ))}
        </ul>
      ) : (
        <p className="text-fp-silver/55 text-xs mb-3">Noch keine bestätigten Kollaborateure.</p>
      )}

      {outgoing.length > 0 && (
        <div>
          <p className="text-fp-silver/60 text-xs font-semibold mb-1">Gesendet, wartet auf Antwort ({outgoing.length})</p>
          <ul>
            {outgoing.map(p => (
              <PersonRow key={p.collaboration_id} person={p}>
                <button disabled={busy} onClick={() => act(`collaborations/${p.collaboration_id}`, 'DELETE', null, 'Anfrage zurückgezogen')}
                  className={`${small} border-fp-silver/20 text-fp-silver/55 hover:text-fp-magenta-50`}>zurückziehen</button>
              </PersonRow>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
