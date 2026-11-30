import { useCallback, useContext, useEffect, useState } from 'react';
import { Flag, Check, X, ShieldCheck } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from '../Api';
import { apiRequest, errorText } from '../utils/apiRequest';
import { SkeletonRows } from '../components/Skeleton'

// "Meine Meldungen" (2026-10-05): Stand der eigenen Meldungen + Zustimmung, wenn die
// Moderation um mehr Zusammenhang bittet (10 statt 5 Nachrichten davor/danach).
// Regeln: server/core/moderation.py

const STATUS = {
  pending: { label: 'Eingegangen', cls: 'border-fp-amber/30 bg-fp-amber/10 text-fp-amber' },
  investigating: { label: 'In Prüfung', cls: 'border-fp-cyan/30 bg-fp-cyan/10 text-fp-cyan' },
  resolved: { label: 'Erledigt – Maßnahme ergriffen', cls: 'border-green-500/30 bg-green-500/10 text-green-400' },
  dismissed: { label: 'Erledigt – kein Verstoß', cls: 'border-fp-silver/20 text-fp-silver/60' },
};

export default function MyReports() {
  const apiUrl = useContext(ApiUrlContext);
  const [reports, setReports] = useState(null);
  const [busy, setBusy] = useState(null);

  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, 'my/reports');
    setReports(ok && Array.isArray(data) ? data : []);
  }, [apiUrl]);

  useEffect(() => { load(); }, [load]);

  const answer = async (report, approve) => {
    setBusy(report.id);
    const { ok, data } = await apiRequest(apiUrl, `report/${report.id}/expansion`, 'POST', { approve });
    setBusy(null);
    if (!ok) { toast.error(errorText(data, 'Antwort konnte nicht gespeichert werden')); return; }
    toast.success(approve ? 'Danke – die Moderation sieht jetzt etwas mehr Zusammenhang' : 'Abgelehnt – es bleibt beim bisherigen Ausschnitt');
    load();
  };

  return (
    <div className="min-h-screen bg-fp-dark">
      <div className="mx-auto max-w-3xl px-4 py-8">
        <h1 className="mb-2 flex items-center gap-2 text-2xl font-bold text-fp-silver"><Flag className="h-6 w-6 text-fp-magenta-50" /> Meine Meldungen</h1>
        <p className="mb-6 flex items-start gap-2 text-sm text-fp-silver/60">
          <ShieldCheck className="mt-0.5 h-4 w-4 flex-shrink-0 text-fp-cyan" />
          Bei gemeldeten Nachrichten sieht die Moderation nur den Ausschnitt, den du mitgeschickt hast. Braucht sie mehr, fragt sie hier – du entscheidest.
        </p>
        {reports === null ? (
          <SkeletonRows count={2} label="Meldungen werden geladen" />
        ) : reports.length === 0 ? (
          <p className="rounded-xl border border-fp-cyan/10 bg-fp-dark-50 p-6 text-center text-sm text-fp-silver/60">Du hast noch nichts gemeldet.</p>
        ) : (
          <div className="space-y-3">
            {reports.map(r => {
              const st = STATUS[r.status] || STATUS.pending;
              return (
                <div key={r.id} className="rounded-xl border border-fp-cyan/15 bg-fp-dark-50 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-medium text-fp-silver">{r.label}<span className="ml-2 text-xs text-fp-silver/55">Meldung #{r.id}</span></p>
                    <span className={`rounded-full border px-2 py-0.5 text-xs ${st.cls}`}>{st.label}</span>
                  </div>
                  <p className="mt-1 text-xs text-fp-silver/60">
                    {r.context || 'Meldung'} · {r.created_at ? new Date(r.created_at).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : ''}
                  </p>
                  {r.expansion_pending && (
                    <div className="mt-3 rounded-lg border border-fp-amber/40 bg-fp-amber/10 p-3">
                      <p className="text-sm text-fp-silver">
                        Die Moderation bittet um <strong>mehr Zusammenhang</strong>: 10 statt 5 Nachrichten vor und nach der gemeldeten Nachricht – nur aus dem Gespräch, das du ohnehin siehst.
                      </p>
                      <div className="mt-2 flex gap-2">
                        <button type="button" disabled={busy === r.id} onClick={() => answer(r, true)}
                          className="inline-flex items-center gap-1 rounded-lg bg-fp-amber px-3 py-1.5 text-sm font-semibold text-fp-dark disabled:opacity-50"><Check className="h-4 w-4" /> Freigeben</button>
                        <button type="button" disabled={busy === r.id} onClick={() => answer(r, false)}
                          className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/30 px-3 py-1.5 text-sm text-fp-silver/70 disabled:opacity-50"><X className="h-4 w-4" /> Lieber nicht</button>
                      </div>
                    </div>
                  )}
                  {r.expansion_answer && (
                    <p className="mt-2 text-xs text-fp-silver/55">Mehr Zusammenhang: {r.expansion_answer === 'granted' ? 'freigegeben' : 'abgelehnt'}</p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
