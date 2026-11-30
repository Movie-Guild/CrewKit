import { Clapperboard, CalendarDays, Users } from 'lucide-react';

// Profil-Statistik "hat bei X Projekten, Y Drehtagen mit Z Leuten gearbeitet" (Wunsch
// 2026-10-01). Kommt als work_stats aus GET /user/<id> bzw. /equipment_owner/<id>
// (server/core/collaborators.py work_stats) -- nur Zahlen, fuer alle sichtbar, verraet
// keine Projekt-Inhalte. Drehtage zaehlen nur, wenn sie schon stattgefunden haben.
function Stat({ icon: Icon, value, one, many }) {
  return (
    <span className="flex items-center gap-1.5">
      <Icon className="w-4 h-4 text-fp-cyan" />
      <span className="text-fp-silver font-semibold">{value}</span>
      <span className="text-fp-silver/60">{value === 1 ? one : many}</span>
    </span>
  );
}

export default function WorkStats({ stats, isOwn = false }) {
  if (!stats) return null;
  const empty = !stats.projects;
  return (
    <div className="mt-3 text-sm">
      {empty ? (
        <p className="text-fp-silver/60">
          {isOwn ? 'Du hast auf CrewKit noch an keinem Projekt mitgearbeitet.' : 'Noch keine Projekte auf CrewKit.'}
        </p>
      ) : (
        <div className="flex flex-wrap justify-center md:justify-start gap-x-4 gap-y-1">
          <Stat icon={Clapperboard} value={stats.projects} one="Projekt" many="Projekte" />
          <Stat icon={CalendarDays} value={stats.shooting_days} one="Drehtag" many="Drehtage" />
          <Stat icon={Users} value={stats.people} one="Person im Team" many="Leute im Team" />
        </div>
      )}
      {isOwn && (
        <p className="text-fp-silver/55 text-xs mt-1">Diese Zahlen sehen alle eingeloggten Mitglieder auf deinem Profil.</p>
      )}
    </div>
  );
}
