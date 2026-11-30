import { useContext, useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import ApiUrlContext from '../Api';
import Avatar from '../components/Avatar';
import InactiveNotice from '../components/InactiveNotice';
import { apiRequest } from '../utils/apiRequest';

// Kuratierte Gewerke fuer den Berufs-Schnellfilter. Werte sind Teilwoerter, die per
// ilike auf die profession-Freitextfelder passen (server/routes/users.py, /people/search).
export const PROFESSION_FILTERS = [
  'Regie', 'Kamera', 'Ton', 'Licht', 'Schnitt', 'Schauspiel',
  'VFX', 'Color', 'Drehbuch', 'Produktion', 'Setdesign', 'Maske',
];

const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan';

// Personen finden -- nach Beruf BROWSEN und/oder nach Name suchen (man muss den Namen
// nicht kennen). Gemeinsam fuer "Ins Team einladen" (ProjectTeam.jsx) und "Rolle
// besetzen" (ProjectRoles.jsx); vorher gab es zwei leicht verschiedene Kopien.
// Der Server fasst Nutzer- und Anbieter-Konto derselben Person schon zu EINEM Treffer zusammen.
export default function PersonSearch({ onPick, busy = false, isExcluded = () => false, actionLabel = 'Auswählen' }) {
  const apiUrl = useContext(ApiUrlContext);
  const [term, setTerm] = useState('');
  const [profession, setProfession] = useState('');
  const [results, setResults] = useState([]);
  const [searched, setSearched] = useState(false);

  useEffect(() => {
    const q = term.trim();
    if (q.length < 2 && !profession) { setResults([]); setSearched(false); return undefined; }
    let cancelled = false;
    const timer = setTimeout(async () => {
      const params = new URLSearchParams();
      if (q.length >= 2) params.set('q', q);
      if (profession) params.set('profession', profession);
      const { ok, data } = await apiRequest(apiUrl, `people/search?${params.toString()}`);
      if (!cancelled) {
        setResults(ok && Array.isArray(data) ? data : []);
        setSearched(true);
      }
    }, 300);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [term, profession, apiUrl]);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <select value={profession} onChange={e => setProfession(e.target.value)} className={field} aria-label="Gewerk">
          <option value="">Alle Gewerke</option>
          {PROFESSION_FILTERS.map(p => <option key={p} value={p}>{p}</option>)}
        </select>
        <div className="relative min-w-[10rem] flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-fp-silver/55" />
          <input value={term} onChange={e => setTerm(e.target.value)} placeholder="…oder nach Name suchen"
            className={`${field} w-full pl-10`} autoFocus aria-label="Name" />
        </div>
      </div>
      {searched && results.length === 0 && <p className="text-xs text-fp-silver/55">Niemand gefunden in dieser Auswahl.</p>}
      {results.length > 0 && (
        <div className="max-h-72 space-y-1 overflow-y-auto">
          {results.map(person => {
            const excluded = isExcluded(person);
            return (
              <div key={`${person.type}-${person.id}`} className="flex items-center gap-3 rounded-lg p-2 hover:bg-fp-dark-50">
                <Avatar src={person.profileImage} size="w-8 h-8" iconSize="w-3 h-3" />
                <div className="min-w-0 flex-1">
                  <span className="text-sm text-fp-silver">{person.name}</span>
                  {person.profession && <span className="ml-2 text-xs text-fp-silver/60">{person.profession}</span>}
                  {/* Hinweis "laenger nicht angemeldet": hilft bei der Entscheidung, wen man einlaedt (nur Eingeloggte, grobe Stufe) */}
                  {person.inactive_months && <div className="mt-0.5"><InactiveNotice months={person.inactive_months} /></div>}
                </div>
                {excluded ? (
                  <span className="text-xs text-fp-silver/55">{excluded === true ? 'schon dabei' : excluded}</span>
                ) : (
                  <button type="button" disabled={busy} onClick={() => onPick(person)}
                    className="rounded-lg bg-fp-cyan/20 px-3 py-1 text-xs font-medium text-fp-cyan hover:bg-fp-cyan/30 disabled:opacity-50">
                    {actionLabel}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
