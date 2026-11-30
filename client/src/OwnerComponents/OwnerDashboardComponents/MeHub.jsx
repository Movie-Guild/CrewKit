import React, { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import {
  ChevronRight, Inbox, Package, Heart, FolderKanban, BellRing, Building2, UserPen, Palmtree,
  MessageCircle, Flag, Mail, ShieldCheck, FileText, Scale, LogOut, Shield, Trophy, BookOpen, MapPin } from 'lucide-react'
import Avatar from '../../components/Avatar'
import ApiUrlContext from '../../Api'
import RentalTodoPanel from '../../RentalComponents/RentalTodoPanel'

// "Ich"-Bereich auf dem Handy (2026-10-19, recherche/2026-10-19_Mobile_Design_Konzept.md, CREWKIT_PROJEKTAUFBAU.md 22).
// Ersetzt auf dem Handy die Dashboard-Uebersicht (grosse, oft leere Kaesten) und die zweite Seitenleiste.
// Muster wie iOS-Einstellungen / Kleinanzeigen "Meins": Kopf mit Bild + Name, "Zu erledigen" oben, darunter
// gruppierte Zeilen (Zahl rechts, Pfeil), Seltenes und Rechtliches unten. Zeilen 48 px (Tippflaeche >= 44 px).

const readCookie = (name) => {
  const v = `; ${document.cookie}`.split(`; ${name}=`)
  return v.length === 2 ? v.pop().split(';').shift() : null
}

function Row({ icon: Icon, label, count, badge, onClick, to, href, danger, right }) {
  const body = (
    <>
      <Icon className={`w-[18px] h-[18px] shrink-0 ${danger ? 'text-fp-magenta-50' : 'text-fp-cyan'}`} />
      <span className={`flex-1 min-w-0 truncate text-sm ${danger ? 'text-fp-magenta-50' : 'text-fp-silver'}`}>{label}</span>
      {right}
      {badge > 0 && (
        <span className="min-w-[1.25rem] h-5 px-1.5 rounded-full bg-fp-magenta-200 text-white text-[11px] font-bold flex items-center justify-center">{badge > 9 ? '9+' : badge}</span>
      )}
      {count != null && !badge && <span className="text-xs text-fp-silver/60">{count}</span>}
      {!right && !danger && <ChevronRight className="w-4 h-4 shrink-0 text-fp-silver/55" />}
    </>
  )
  const cls = 'w-full min-h-[48px] flex items-center gap-3 px-4 text-left active:bg-fp-dark-100'
  // href = Seite vom Server (Ratgeber, Stadt-Seiten) -> normaler Link, React kennt diese Pfade nicht
  if (href) return <a href={href} className={cls}>{body}</a>
  return to ? <Link to={to} className={cls}>{body}</Link> : <button type="button" onClick={onClick} className={cls}>{body}</button>
}

function Group({ title, children }) {
  return (
    <section className="mt-5">
      {title && <h2 className="px-4 mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-fp-silver/60">{title}</h2>}
      <div className="rounded-xl border border-fp-cyan/15 bg-fp-dark-50 divide-y divide-fp-cyan/10 overflow-hidden">{children}</div>
    </section>
  )
}

export default function MeHub({ currentUser, role, listingsCount, onOpen, onLogout, rentalTodo, checkSession }) {
  const apiUrl = useContext(ApiUrlContext)
  const [vacation, setVacation] = useState(Boolean(currentUser?.on_vacation))
  const [vacBusy, setVacBusy] = useState(false)
  // Institutionen nur zeigen, wenn man Mitglied ist (2026-10-19) -- sonst Fußzeile "Für Institutionen"
  const [orgCount, setOrgCount] = useState(0)
  useEffect(() => {
    fetch(`${apiUrl}my/orgs`, { credentials: 'include' }).then(r => (r.ok ? r.json() : [])).then(l => setOrgCount(Array.isArray(l) ? l.length : 0)).catch(() => {})
  }, [apiUrl])
  const favorites = (role === 'owner' ? currentUser?.owner_favorite : currentUser?.user_favorite) || []
  const profilePath = role === 'owner' ? `/equipment_owner/${currentUser.id}` : `/user/profile/${currentUser.id}`

  // Urlaubsmodus direkt hier (gleicher Endpoint wie im Profil-Formular): speichert sofort
  const toggleVacation = async () => {
    const next = !vacation
    setVacBusy(true)
    try {
      const r = await fetch(`${apiUrl}${role === 'owner' ? 'owner' : 'user'}/${currentUser.id}/vacation`, {
        method: 'PATCH', credentials: 'include',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': readCookie('csrf_access_token') },
        body: JSON.stringify({ on_vacation: next }),
      })
      if (!r.ok) throw new Error()
      setVacation(next)
      checkSession && checkSession()
      toast.success(next ? '🌴 Urlaubsmodus an – deine Anzeigen zeigen „nicht verfügbar“' : 'Urlaubsmodus aus')
    } catch {
      toast.error('Urlaubsmodus konnte nicht geändert werden')
    } finally {
      setVacBusy(false)
    }
  }

  return (
    <div className="px-3 pt-3 pb-6">
      <h2 className="sr-only">Mein Bereich</h2>
      {/* Kopf */}
      <Link to={profilePath} className="flex items-center gap-3 px-1 py-2">
        <Avatar src={currentUser.profileImage} size="h-14 w-14" iconSize="w-6 h-6" />
        <span className="min-w-0">
          <span className="block text-lg font-semibold text-fp-silver truncate">{currentUser.firstName} {currentUser.lastName}</span>
          <span className="block text-xs text-fp-cyan">Profil ansehen ›</span>
        </span>
      </Link>

      {/* Zu erledigen: offene Anfragen, Rueckgaben (gleiche Liste wie bisher, kompakt) */}
      <div className="mt-3">
        <RentalTodoPanel onShowAll={() => onOpen('Rental Agreements')} />
      </div>

      <Group title="Ausleihen">
        <Row icon={Inbox} label="Alle Anfragen & Ausleihen" badge={rentalTodo} onClick={() => onOpen('Rental Agreements')} />
        <Row icon={Package} label="Meine Anzeigen" count={listingsCount} onClick={() => onOpen('Active Listings')} />
        <Row icon={Heart} label="Favoriten" count={favorites.length} onClick={() => onOpen(role === 'owner' ? 'Owner Favorites' : 'User Favorites')} />
      </Group>

      <Group title="Projekte & Netzwerk">
        <Row icon={FolderKanban} label="Meine Projekte" onClick={() => onOpen('Projekte')} />
        <Row icon={BellRing} label="Gespeicherte Suchen" onClick={() => onOpen('Meine Suchen')} />
        <Row icon={Trophy} label="Ranglisten" onClick={() => onOpen('Ranglisten')} />
        {orgCount > 0 && <Row icon={Building2} label="Meine Institutionen" count={orgCount} onClick={() => onOpen('Institutionen')} />}
      </Group>

      <Group title="Ratgeber & Städte">
        <Row icon={BookOpen} label="Ratgeber" href="/ratgeber" />
        <Row icon={MapPin} label="Film-Equipment nach Stadt" href="/leihen" />
      </Group>

      <Group title="Konto">
        <Row icon={UserPen} label="Profil bearbeiten" onClick={() => onOpen('Account Settings')} />
        <Row icon={Palmtree} label="Urlaubsmodus" onClick={toggleVacation}
          right={
            <span role="switch" aria-checked={vacation} aria-label="Urlaubsmodus"
              className={`relative w-10 h-6 rounded-full transition-colors ${vacation ? 'bg-fp-amber' : 'bg-fp-dark-100 border border-fp-cyan/20'} ${vacBusy ? 'opacity-50' : ''}`}>
              <span className={`absolute top-0.5 w-5 h-5 rounded-full bg-white transition-all ${vacation ? 'left-[1.125rem]' : 'left-0.5'}`} />
            </span>
          } />
        {role === 'admin' && <Row icon={Shield} label="Admin-Bereich" to="/admin" />}
      </Group>

      <Group title="Hilfe & Rechtliches">
        <Row icon={MessageCircle} label="Feedback geben" onClick={() => window.dispatchEvent(new Event('ck-open-feedback'))} />
        <Row icon={Flag} label="Meine Meldungen" to="/meine-meldungen" />
        <Row icon={Mail} label="Kontakt" to="/contact/us" />
        <Row icon={ShieldCheck} label="Datenschutz" to="/datenschutz" />
        <Row icon={FileText} label="AGB" to="/terms/and/conditions" />
        <Row icon={Scale} label="Impressum" to="/impressum" />
      </Group>

      <Group>
        <Row icon={LogOut} label="Abmelden" danger onClick={onLogout} />
      </Group>
    </div>
  )
}
