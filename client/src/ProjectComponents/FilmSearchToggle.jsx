import React, { useContext, useEffect, useState } from 'react';
import { Globe } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import { apiRequest, errorText } from '../utils/apiRequest';

// Film freiwillig in Suchmaschinen (2026-10-28, server core/seo_public.py + POST /projects/<id>/search).
// Nur fuer Projekt-Admins; Standard aus. Die oeffentliche Seite zeigt keine Personen-Namen.
// `version` aendert sich, wenn das Ergebnis gespeichert wurde -> Bedingungen neu laden.
function FilmSearchToggle({ projectId, version }) {
  const apiUrl = useContext(ApiUrlContext);
  const [state, setState] = useState(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiRequest(apiUrl, `projects/${projectId}/search`).then(({ ok, data }) => { if (ok) setState(data); });
  }, [apiUrl, projectId, version]);

  if (!state) return null;

  const send = async (visible) => {
    setBusy(true);
    const { ok, data } = await apiRequest(apiUrl, `projects/${projectId}/search`, 'POST', { visible, consent });
    setBusy(false);
    if (!ok) { toast.error(errorText(data)); return; }
    setState(data);
    setConsent(false);
    toast.success(visible ? 'Der Film kann jetzt in Suchmaschinen erscheinen.' : 'Die öffentliche Seite ist ausgeschaltet.');
  };

  return (
    <div className="mt-4 border-t border-fp-cyan/20 pt-3 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-silver">
        <Globe className="h-4 w-4 text-fp-cyan" aria-hidden="true" /> In Google und anderen Suchmaschinen zeigen
      </p>
      <p className="mt-1 text-xs text-fp-silver/70">
        Eine öffentliche Seite mit Titel, Kurzbeschreibung, Standbild, Genre, Jahr, Teamgröße und dem Link zum Film.
        Nie: Namen von Personen. Ausschalten geht jederzeit.
      </p>
      {state.visible ? (
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <a href={state.path} target="_blank" rel="noopener noreferrer" className="text-fp-cyan underline underline-offset-2">Öffentliche Seite ansehen</a>
          <button type="button" disabled={busy} onClick={() => send(false)}
            className="rounded-lg border border-fp-cyan/40 px-3 py-1 text-fp-silver hover:border-fp-cyan disabled:opacity-60">
            Ausschalten
          </button>
        </div>
      ) : state.problem ? (
        <p className="mt-2 text-xs text-fp-amber">
          {state.switched_on ? 'Eingeschaltet, aber gerade nicht sichtbar: ' : 'Noch nicht möglich: '}{state.problem}
          {state.switched_on && (
            <button type="button" disabled={busy} onClick={() => send(false)} className="ml-2 text-fp-silver underline underline-offset-2">Ausschalten</button>
          )}
        </p>
      ) : (
        <div className="mt-2 space-y-2">
          <label className="flex items-start gap-2 text-xs text-fp-silver/85">
            <input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} className="mt-0.5 shrink-0" />
            <span>Alle Personen, die im Film zu sehen oder zu hören sind, sind volljährig und damit einverstanden, dass der Film über Suchmaschinen gefunden wird.</span>
          </label>
          <button type="button" disabled={!consent || busy} onClick={() => send(true)}
            className="rounded-lg bg-fp-cyan px-4 py-1.5 font-medium text-fp-dark hover:bg-fp-cyan/80 disabled:opacity-60">
            Einschalten
          </button>
        </div>
      )}
    </div>
  );
}

export default FilmSearchToggle;
