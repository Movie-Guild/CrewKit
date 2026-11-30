import React, { useContext, useState, useEffect } from 'react'
import ApiUrlContext from '../Api'
import { authFetch } from '../utils/authFetch'
import {
  TrendingUp, Eye, Search, LogIn, Users, Building2, Camera, MapPin,
  RefreshCw, Calendar, BarChart2
} from 'lucide-react'

function StatCard({ icon: Icon, label, value, color = 'cyan', sub }) {
  const colorMap = {
    cyan: 'text-fp-cyan bg-fp-cyan/10 border-fp-cyan/20',
    amber: 'text-fp-amber bg-fp-amber/10 border-fp-amber/20',
    magenta: 'text-fp-magenta-50 bg-fp-magenta/10 border-fp-magenta/20',
    silver: 'text-fp-silver bg-fp-silver/5 border-fp-silver/10',
  }
  return (
    <div className={`border rounded-lg p-4 ${colorMap[color]}`}>
      <div className="flex items-center gap-2 mb-2">
        <Icon className="w-4 h-4" />
        <span className="text-xs font-medium opacity-80">{label}</span>
      </div>
      <p className="text-2xl font-bold">{value ?? '—'}</p>
      {sub && <p className="text-xs opacity-80 mt-1">{sub}</p>}
    </div>
  )
}

function MiniBar({ label, value, max }) {
  const pct = max > 0 ? Math.round((value / max) * 100) : 0
  return (
    <div className="flex items-center gap-3 text-sm">
      <span className="text-fp-silver/60 w-24 truncate text-xs">{label}</span>
      <div className="flex-1 bg-fp-dark-100 rounded-full h-1.5">
        <div
          className="bg-fp-cyan h-1.5 rounded-full transition-all duration-500"
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="text-fp-silver text-xs w-8 text-right">{value}</span>
    </div>
  )
}

export default function AdminAnalytics() {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [days, setDays] = useState(30)

  function load() {
    setLoading(true)
    authFetch(`${apiUrl}admin/analytics?days=${days}`)
      .then(r => r.ok ? r.json() : null)
      .then(d => { setData(d); setLoading(false) })
      .catch(() => setLoading(false))
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst nur bei Zeitraum-Wechsel neu laden; die Lade-Funktion entsteht bei jedem Rendern neu (als Abhaengigkeit: Endlosschleife)
  useEffect(() => { load() }, [days, apiUrl])

  const snapshots = data?.snapshots ?? []
  const today = data?.today ?? {}
  const platform = data?.platform ?? {}

  // Summen über Zeitraum
  const periodTotals = snapshots.reduce((acc, s) => ({
    page_views: acc.page_views + (s.page_views || 0),
    equipment_views: acc.equipment_views + (s.equipment_views || 0),
    searches: acc.searches + (s.searches || 0),
    logins: acc.logins + (s.logins || 0),
    registrations: acc.registrations + (s.registrations || 0),
    unique_sessions: acc.unique_sessions + (s.unique_sessions || 0),
  }), { page_views: 0, equipment_views: 0, searches: 0, logins: 0, registrations: 0, unique_sessions: 0 })

  // Letzte 14 Snapshots für Mini-Balkendiagramm
  const chartData = snapshots.slice(-14)
  const maxPageViews = Math.max(...chartData.map(s => s.page_views || 0), 1)

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-fp-silver flex items-center gap-2">
            <BarChart2 className="w-6 h-6 text-fp-cyan" />
            Anonyme Analytics
          </h1>
          <p className="text-fp-silver/60 text-sm mt-1">
            Alle Daten anonymisiert — keine personenbezogenen Informationen
          </p>
        </div>
        <div className="flex items-center gap-3">
          <select aria-label="Zeitraum"
            value={days}
            onChange={e => setDays(Number(e.target.value))}
            className="bg-fp-dark-100 border border-fp-cyan/20 text-fp-silver text-sm rounded-lg px-3 py-2 focus:border-fp-cyan focus:outline-none"
          >
            <option value={7}>Letzte 7 Tage</option>
            <option value={30}>Letzte 30 Tage</option>
            <option value={90}>Letzte 90 Tage</option>
          </select>
          <button
            onClick={load}
            disabled={loading}
            className="flex items-center gap-2 px-3 py-2 text-sm bg-fp-dark-100 border border-fp-cyan/20 text-fp-silver rounded-lg hover:border-fp-cyan transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Aktualisieren
          </button>
        </div>
      </div>

      {loading && !data && (
        <div className="text-fp-silver/60 text-center py-12">Lade Daten…</div>
      )}

      {data && (
        <>
          {/* Heutige Live-Zahlen */}
          <section>
            <h2 className="text-sm font-semibold text-fp-silver/60 uppercase tracking-wider mb-3 flex items-center gap-2">
              <Calendar className="w-4 h-4" /> Heute (live)
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <StatCard icon={Eye} label="Seitenaufrufe" value={today.page_views} color="cyan" />
              <StatCard icon={Camera} label="Equipment-Views" value={today.equipment_views} color="cyan" />
              <StatCard icon={Search} label="Suchen" value={today.searches} color="amber" />
              <StatCard icon={LogIn} label="Logins" value={today.logins} color="silver" />
            </div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-3">
              <StatCard icon={MapPin} label="Drehort-Views" value={today.location_views} color="magenta" />
              <StatCard icon={Users} label="Neue Accounts" value={today.registrations} color="amber" />
              <StatCard icon={TrendingUp} label="Sessions" value={today.unique_sessions} color="silver"
                sub="Eindeutige Browser-Sessions" />
              <StatCard icon={TrendingUp} label="Gesamt Events" value={today.total_events} color="silver" />
            </div>
          </section>

          {/* Plattform-Gesamtzahlen */}
          <section>
            <h2 className="text-sm font-semibold text-fp-silver/60 uppercase tracking-wider mb-3 flex items-center gap-2">
              <Building2 className="w-4 h-4" /> Plattform (aktuell)
            </h2>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
              <StatCard icon={Users} label="Benutzer" value={platform.total_users} color="cyan" />
              <StatCard icon={Building2} label="Anbieter" value={platform.total_owners} color="cyan" />
              <StatCard icon={Camera} label="Equipment gesamt" value={platform.total_equipment} color="amber" />
              <StatCard icon={Camera} label="Equipment aktiv" value={platform.active_equipment} color="amber" />
              <StatCard icon={MapPin} label="Drehorte" value={platform.total_locations} color="magenta" />
            </div>
          </section>

          {/* Zeitraum-Summen */}
          <section>
            <h2 className="text-sm font-semibold text-fp-silver/60 uppercase tracking-wider mb-3 flex items-center gap-2">
              <TrendingUp className="w-4 h-4" /> Letzte {days} Tage (Summen)
            </h2>
            {snapshots.length === 0 ? (
              <div className="text-fp-silver/55 text-sm bg-fp-dark-50 border border-fp-cyan/10 rounded-lg p-6 text-center">
                Noch keine Snapshot-Daten vorhanden. Snapshots werden täglich um 01:00 Uhr erstellt.
              </div>
            ) : (
              <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
                <StatCard icon={Eye} label="Seitenaufrufe" value={periodTotals.page_views.toLocaleString('de-DE')} color="cyan" />
                <StatCard icon={Camera} label="Equipment-Views" value={periodTotals.equipment_views.toLocaleString('de-DE')} color="cyan" />
                <StatCard icon={Search} label="Suchen" value={periodTotals.searches.toLocaleString('de-DE')} color="amber" />
                <StatCard icon={LogIn} label="Logins" value={periodTotals.logins.toLocaleString('de-DE')} color="silver" />
                <StatCard icon={Users} label="Neue Accounts" value={periodTotals.registrations.toLocaleString('de-DE')} color="amber" />
                <StatCard icon={TrendingUp} label="Sessions" value={periodTotals.unique_sessions.toLocaleString('de-DE')} color="silver" />
              </div>
            )}
          </section>

          {/* Mini-Balkendiagramm (letzte 14 Tage Seitenaufrufe) */}
          {chartData.length > 0 && (
            <section>
              <h2 className="text-sm font-semibold text-fp-silver/60 uppercase tracking-wider mb-3">
                Seitenaufrufe — letzte {chartData.length} Tage
              </h2>
              <div className="bg-fp-dark-50 border border-fp-cyan/10 rounded-lg p-4 space-y-2">
                {chartData.map(s => (
                  <MiniBar
                    key={s.date}
                    label={s.date}
                    value={s.page_views || 0}
                    max={maxPageViews}
                  />
                ))}
              </div>
            </section>
          )}

          {/* Datenschutz-Hinweis */}
          <section className="bg-fp-dark-50 border border-fp-cyan/10 rounded-lg p-4">
            <p className="text-fp-silver/60 text-xs">
              <span className="text-fp-cyan font-medium">Datenschutz:</span> Alle erfassten Daten sind vollständig anonymisiert.
              Es werden keine User-IDs, IP-Adressen oder persönliche Daten gespeichert.
              Session-IDs sind zufällig generiert und enden beim Schließen des Tabs.
              Rohdaten werden nach 90 Tagen automatisch gelöscht. Tägliche Snapshots
              bleiben als aggregierte Statistiken dauerhaft erhalten.
            </p>
          </section>
        </>
      )}
    </div>
  )
}
