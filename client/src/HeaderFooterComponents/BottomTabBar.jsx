import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { Compass, FolderKanban, Plus, MessageSquare, User, Users, LogIn, Package, Search, Clapperboard, X } from 'lucide-react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import useRentalSummary from '../RentalComponents/useRentalSummary'
import useVisibleInterval from '../utils/useVisibleInterval'
import { loginState } from '../utils/links'
import PixelIcon from '../design/PixelIcon'
import { istPixel } from '../design/design'

// Tab-Leiste unten auf dem Handy (2026-10-19, recherche/2026-10-19_Mobile_Design_Konzept.md, CREWKIT_PROJEKTAUFBAU.md 22).
// Sichtbare Navigation statt Hamburger-Menue (NN/g: versteckte Navigation wird ~20 % schlechter gefunden),
// 3-5 Ziele mit Symbol + Text (Apple HIG, Material 3), vertraut aus Kleinanzeigen/Vinted ("+" in der Mitte).
// Nur unter 768 px; Tablet/Laptop behalten die Kopfleiste mit Menue.

const ENTDECKEN = ['/', '/equipment', '/locations', '/people', '/equipment_owner', '/user/profile']
const PROJEKTE = ['/projects', '/project']
const NACHRICHTEN = ['/messaging', '/inbox']
const ICH = ['/dashboard', '/owner', '/suchen', '/orgs', '/org', '/cart', '/handle', '/meine-meldungen', '/checkout']

const isIn = (path, prefixes) => prefixes.some(p => (p === '/' ? path === '/' : path === p || path.startsWith(`${p}/`)))

function Badge({ n }) {
  if (!n) return null
  return (
    <span aria-hidden="true" className="absolute -top-1 left-1/2 ml-1.5 min-w-[1rem] h-4 px-1 rounded-full bg-fp-magenta-200 text-white text-[10px] font-bold flex items-center justify-center">
      {n > 9 ? '9+' : n}
    </span>
  )
}

function Tab({ to, state, icon: Icon, pixel, label, active, badge, onClick }) {
  const inner = (
    <>
      <span className="relative">
        <PixelIcon name={pixel} scale={2} klassik={<Icon className="w-[22px] h-[22px]" strokeWidth={active ? 2.4 : 1.8} />} />
        <Badge n={badge} />
      </span>
      <span className={`text-[11px] leading-none ${active ? 'font-semibold' : ''}`}>{label}</span>
      {badge > 0 && <span className="sr-only">, {badge > 9 ? 'mehr als 9' : badge} neu</span>}
    </>
  )
  const cls = `flex-1 flex flex-col items-center justify-center gap-1 min-h-[52px] ${active ? 'text-fp-cyan' : 'text-fp-silver/60'}`
  return onClick
    ? <button type="button" onClick={onClick} className={cls} aria-label={label}>{inner}</button>
    // Name für Vorleseprogramme: „Nachrichten, 3 neu“ statt „3Nachrichten“ (2026-10-27). Seit 28.10. über unsichtbaren Text
    // statt aria-label: der Name muss den sichtbaren Text enthalten (axe label-content-name-mismatch).
    : <Link to={to} state={state} className={cls} aria-current={active ? 'page' : undefined}>{inner}</Link>
}

// Ausserhalb von CreateSheet definiert: sonst baut React die Zeilen bei jeder Aktualisierung neu (Tipp geht ins Leere)
function SheetRow({ icon: Icon, pixel, title, text, onClick }) {
  return (
    <button type="button" onClick={onClick}
      className="w-full flex items-center gap-3 px-4 py-3 text-left rounded-lg hover:bg-fp-dark-100 active:bg-fp-dark-100">
      <span className="w-10 h-10 shrink-0 rounded-full bg-fp-cyan/10 text-fp-cyan flex items-center justify-center"><PixelIcon name={pixel} scale={2} klassik={<Icon className="w-5 h-5" />} /></span>
      <span className="min-w-0">
        <span className="block text-sm font-semibold text-fp-silver">{title}</span>
        <span className="block text-xs text-fp-silver/60">{text}</span>
      </span>
    </button>
  )
}

function CreateSheet({ onClose }) {
  const navigate = useNavigate()
  const go = (to, state) => { onClose(); navigate(to, state ? { state } : undefined) }
  return (
    <div className="md:hidden fixed inset-0 z-[60] bg-black/60" onClick={onClose}>
      <div className="absolute inset-x-0 bottom-0 rounded-t-2xl bg-fp-dark-50 border-t border-fp-cyan/20 p-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))]"
        onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Neu erstellen">
        <div className="flex items-center justify-between px-2 pb-2">
          <span className="text-sm font-semibold text-fp-silver">Was möchtest du erstellen?</span>
          <button type="button" onClick={onClose} aria-label="Schließen" className="p-2 -mr-2 text-fp-silver/60"><X className="w-5 h-5" /></button>
        </div>
        <SheetRow icon={Package} pixel="koffer" title="Anzeige aufgeben" text="Equipment verleihen oder selbst mitbringen, Studio oder Drehort anbieten" onClick={() => go('/list_equipment')} />
        <SheetRow icon={Search} pixel="suche" title="Gesuch aufgeben" text="Du suchst etwas, das es noch nicht gibt" onClick={() => go('/list_equipment', { intent: 'request' })} />
        <SheetRow icon={Clapperboard} pixel="klappe" title="Projekt starten" text="Crew finden, Drehtage und Equipment planen" onClick={() => go('/project/new')} />
      </div>
    </div>
  )
}

export default function BottomTabBar() {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const { pathname } = useLocation()
  const [sheet, setSheet] = useState(false)
  const [unread, setUnread] = useState(0)
  const { count: rentalTodo } = useRentalSummary(apiUrl, currentUser?.id)
  const userId = currentUser?.id

  // Ungelesene Nachrichten fuer die Zahl am Reiter (GET /my/threads liefert "unread" je Gespraech)
  const loadUnread = useCallback(() => {
    if (!userId) return
    fetch(`${apiUrl}my/threads`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : []))
      .then(list => setUnread((Array.isArray(list) ? list : []).reduce((s, t) => s + (t.unread || 0), 0)))
      .catch(() => {})
  }, [apiUrl, userId])
  useEffect(() => { loadUnread() }, [loadUnread, pathname])
  useVisibleInterval(loadUnread, 60000)
  // Chat gelesen/gelöscht (NewMessageThreads): Zahl sofort anpassen, nicht erst nach 60 s (B4 2026-10-21)
  useEffect(() => {
    window.addEventListener('crewkit:unread-changed', loadUnread)
    return () => window.removeEventListener('crewkit:unread-changed', loadUnread)
  }, [loadUnread])
  useEffect(() => { setSheet(false) }, [pathname])

  return (
    <>
      <nav aria-label="Tab-Leiste"
        className="md:hidden fixed inset-x-0 bottom-0 z-40 border-t border-fp-cyan/20 bg-fp-dark/95 backdrop-blur pb-[env(safe-area-inset-bottom)]">
        <div className="flex items-stretch">
          {currentUser ? <>
            <Tab to="/equipment" icon={Compass} pixel="suche" label="Entdecken" active={isIn(pathname, ENTDECKEN)} />
            <Tab to="/projects" icon={FolderKanban} pixel="klappe" label="Projekte" active={isIn(pathname, PROJEKTE)} />
            <div className="flex-1 flex items-center justify-center">
              <button type="button" onClick={() => setSheet(true)} aria-label="Neu erstellen"
                className={istPixel()
                  ? 'w-12 h-12 -mt-3 bg-fp-amber text-fp-dark flex items-center justify-center'
                  : 'w-12 h-12 -mt-3 rounded-full bg-fp-amber text-fp-dark shadow-[0_4px_14px_rgba(244,164,96,0.45)] flex items-center justify-center active:scale-95 transition'}>
                <PixelIcon name="plus" scale={2} tinte="rgb(var(--fp-dark))" klassik={<Plus className="w-6 h-6" strokeWidth={2.6} />} />
              </button>
            </div>
            <Tab to="/messaging" icon={MessageSquare} pixel="nachricht" label="Nachrichten" active={isIn(pathname, NACHRICHTEN)} badge={unread} />
            <Tab to="/dashboard" state={{ view: 'Home' }} icon={User} pixel="crew" label="Ich" active={isIn(pathname, ICH)} badge={rentalTodo} />
          </> : <>
            <Tab to="/equipment" icon={Compass} pixel="suche" label="Entdecken" active={isIn(pathname, ENTDECKEN) && !pathname.startsWith('/people')} />
            <Tab to="/projects" icon={FolderKanban} pixel="klappe" label="Projekte" active={isIn(pathname, PROJEKTE)} />
            <Tab to="/people" icon={Users} pixel="crew" label="Crew" active={pathname.startsWith('/people')} />
            <Tab to="/login" state={loginState()} icon={LogIn} pixel="schild" label="Anmelden" active={pathname === '/login' || pathname === '/signup'} />
          </>}
        </div>
      </nav>
      {sheet && <CreateSheet onClose={() => setSheet(false)} />}
    </>
  )
}
