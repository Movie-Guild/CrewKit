import React, { useContext, useState, useEffect, useRef, useCallback } from "react";
import { Link, useNavigate } from 'react-router';
import { Menu, X, User, MessageSquare, Plus, LogOut, FolderKanban, Shield, MapPinned, Bell, ShoppingCart } from 'lucide-react';

import { UserSessionContext } from "../UserComponents/SessionContext";
import Logo from '../design/Logo';
import PixelIcon from '../design/PixelIcon';
import ApiUrlContext from "../Api";
import NotificationDropdown from "./NotificationDropdown";
import useRentalSummary from "../RentalComponents/useRentalSummary";
import useVisibleInterval from '../utils/useVisibleInterval';
import { loginState } from '../utils/links'
import { leavePush } from '../utils/push'

// Menue-Symbole: im Pixel-Design 16-px-Pixel-Symbole (wie die Tab-Leiste am Handy), im alten Design die lucide-Symbole.
const PIXEL_FUER = new Map([[FolderKanban, 'klappe'], [MapPinned, 'drehort'], [MessageSquare, 'nachricht'], [ShoppingCart, 'koffer'],
  [User, 'crew'], [Shield, 'schild'], [Plus, 'plus'], [Bell, 'glocke'], [LogOut, 'ausgang']]);
function Sym({ icon: Icon, className, tinte }) {
  return <PixelIcon name={PIXEL_FUER.get(Icon)} scale={1} tinte={tinte} klassik={<Icon className={className} />} />;
}

function NavBar() {
  const apiUrl = useContext(ApiUrlContext);
  const [isToggleOpen, setIsToggleOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const notifRef = useRef(null);        // Glocke in der breiten Leiste (ab xl)
  const notifRefMobile = useRef(null);  // Glocke neben dem Klapp-Menue (unter xl)
  const { currentUser, role, setCurrentUser, setRole, checkSession } = UserSessionContext();

  const unreadCount = notifications.filter(n => !n.is_read).length;
  // Zahl am Reiter "Anfragen": was wartet gerade auf mich (neue Anfragen, Zusagen,
  // Rueckgaben) -- ueber Nutzer- UND verknuepftes Anbieter-Konto (2026-10-05)
  const { count: rentalTodo } = useRentalSummary(apiUrl, currentUser?.id);
  const rentalBadge = rentalTodo > 0 && (
    <span className="ml-1 bg-fp-magenta-200 text-white text-[10px] font-bold min-w-[1rem] h-4 px-1 rounded-full flex items-center justify-center">
      {rentalTodo > 9 ? '9+' : rentalTodo}
    </span>
  );

  // 2026-09-30: haengt an der Nutzer-ID statt am ganzen currentUser-Objekt -- das wird bei
  // JEDER Sitzungspruefung (checkSession) neu erzeugt, die Abfrage startete dadurch
  // staendig neu (Dutzende Anfragen in Sekunden). Und bei 401 (Sitzung abgelaufen)
  // wird jetzt die Sitzung neu geprueft -> currentUser wird null -> Abfrage stoppt,
  // statt endlos weiter "nicht angemeldet" zu kassieren.
  const userId = currentUser?.id;
  const fetchNotifications = useCallback(() => {
    if (!userId) return;
    fetch(`${apiUrl}my/notifications`, { credentials: 'include' })
      .then(r => {
        if (r.status === 401) { checkSession(); return []; }
        return r.ok ? r.json() : [];
      })
      .then(data => setNotifications(data))
      .catch(() => {});
  }, [userId, apiUrl, checkSession]);

  useEffect(() => { fetchNotifications(); }, [fetchNotifications]);
  useVisibleInterval(fetchNotifications, 60000);

  // Close dropdown on outside click (es gibt zwei Glocken, je nach Bildschirmbreite
  // ist genau eine sichtbar -- ein Klick in EINE davon zaehlt als "innen")
  useEffect(() => {
    const handler = (e) => {
      const inside = [notifRef, notifRefMobile].some(r => r.current && r.current.contains(e.target));
      if (!inside) {
        setNotifOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const renderBell = (ref) => (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setNotifOpen(o => !o)}
        title="Benachrichtigungen"
        className="relative ml-1 p-2 text-fp-silver/60 hover:text-fp-amber transition-colors rounded-lg"
      >
        <Sym icon={Bell} className="w-4 h-4" />
        {unreadCount > 0 && (
          <span className="absolute -top-0.5 -right-0.5 bg-fp-magenta-200 text-white text-[10px] font-bold w-4 h-4 rounded-full flex items-center justify-center">
            {unreadCount > 9 ? '9+' : unreadCount}
          </span>
        )}
      </button>
      {notifOpen && (
        <NotificationDropdown
          notifications={notifications}
          apiUrl={apiUrl}
          onClose={() => setNotifOpen(false)}
          onRefresh={fetchNotifications}
        />
      )}
    </div>
  );

  const navigate = useNavigate();

  const closeMobileView = () => {
    setIsToggleOpen(false);
  };

  function userHandleLogout() {
    // Web-Push (2026-11-21): dieses Gerät abmelden, solange die Sitzung noch gilt (sonst kämen Hinweise der Person weiter auf einem fremden Gerät an)
    leavePush(apiUrl).then(() => fetch(`${apiUrl}logout`, {
      method: "DELETE",
      credentials: 'include'
    })).then(() => {
      setCurrentUser(null);
      setRole('');
      closeMobileView();
      navigate(`/`);
    });
  }

  // Kleinanzeigen-Style: Logged in Navigation
  let userLoggedInDisplay = (
    <header className="sticky top-0 z-50 w-full bg-fp-dark border-b border-fp-cyan/20 shadow-lg">
      <div className="max-w-7xl mx-auto px-4">
        <nav aria-label="Hauptnavigation" className="flex h-16 items-center justify-between gap-4">
          {/* Logo */}
          <Link to="/" aria-label="CrewKit – Startseite" className="flex items-center gap-2 hover:opacity-80 transition-opacity shrink-0">
            <Logo />
          </Link>

          {/* Desktop Navigation -- erst ab xl (1280px): eingeloggt braucht die Leiste ~1140px,
              bei lg (1024px) ragte sie 136px ueber den Rand und die ganze Seite liess sich
              seitlich verschieben. Darunter gibt es das Klapp-Menue. */}
          <div className="hidden xl:flex items-center gap-2">
            <Link
              to="/equipment"
              className="text-fp-silver hover:text-fp-amber hover:drop-shadow-[0_0_8px_rgba(244,164,96,0.6)] transition-all duration-300 px-3 py-2 text-sm"
            >
              Equipment
            </Link>

            <Link
              to="/people"
              className="text-fp-silver hover:text-fp-amber hover:drop-shadow-[0_0_8px_rgba(244,164,96,0.6)] transition-all duration-300 px-3 py-2 text-sm"
            >
              Personen
            </Link>

            <Link
              to="/projects"
              className="text-fp-silver hover:text-fp-amber hover:drop-shadow-[0_0_8px_rgba(244,164,96,0.6)] transition-all duration-300 px-3 py-2 flex items-center gap-1 text-sm"
            >
              <Sym icon={FolderKanban} className="w-4 h-4" />
              Projekte
            </Link>

            <Link
              to="/locations"
              className="text-fp-silver hover:text-fp-magenta-50 hover:drop-shadow-[0_0_8px_rgba(255,0,110,0.6)] transition-all duration-300 px-3 py-2 flex items-center gap-1 text-sm"
            >
              <Sym icon={MapPinned} className="w-4 h-4" />
              Drehorte
            </Link>

            {/* Messages Link - Prominent for Kleinanzeigen-style */}
            <Link
              to="/inbox"
              className="text-fp-silver hover:text-fp-cyan hover:drop-shadow-[0_0_8px_rgba(0,217,255,0.6)] transition-all duration-300 px-3 py-2 flex items-center gap-1 text-sm"
            >
              <Sym icon={MessageSquare} className="w-4 h-4" />
              Nachrichten
            </Link>

            {/* Anfragen: ALLE Anfragen & Ausleihen (eigene + fuer die eigenen Anzeigen) mit Zahl,
                was gerade auf mich wartet. 2026-10-05: fuehrte vorher nur in den Anfrage-Korb
                (/cart) -- eingehende Anfragen fuer die eigenen Anzeigen tauchten dort nie auf. */}
            <Link
              to="/dashboard"
              state={{ view: 'Rental Agreements' }}
              title={rentalTodo > 0 ? `${rentalTodo} ${rentalTodo === 1 ? 'Anfrage wartet' : 'Anfragen warten'} auf dich` : 'Anfragen & Ausleihen'}
              className="text-fp-silver hover:text-fp-amber hover:drop-shadow-[0_0_8px_rgba(244,164,96,0.6)] transition-all duration-300 px-3 py-2 flex items-center gap-1 text-sm"
            >
              <Sym icon={ShoppingCart} className="w-4 h-4" />
              Anfragen
              {rentalBadge}
            </Link>

            {/* Direct link to Dashboard - no dropdown */}
            <Link
              to="/dashboard"
              className="flex items-center gap-1 text-fp-silver hover:text-fp-cyan hover:drop-shadow-[0_0_8px_rgba(0,217,255,0.6)] transition-all duration-300 px-3 py-2 text-sm"
            >
              <Sym icon={User} className="w-4 h-4" />
              Mein Bereich
            </Link>

            {/* Admin Link */}
            {role === 'admin' && (
              <Link
                to="/admin"
                className="flex items-center gap-1 text-fp-magenta-50 hover:text-fp-magenta-50 hover:drop-shadow-[0_0_8px_rgba(255,0,110,0.6)] transition-all duration-300 px-3 py-2 text-sm font-semibold"
              >
                <Sym icon={Shield} className="w-4 h-4" />
                Admin
              </Link>
            )}

            {/* CTA Button - "Anzeige aufgeben" - Always visible & prominent */}
            <Link
              to="/list_equipment"
              className="ml-2 px-4 py-2 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white hover:shadow-[0_0_15px_rgba(255,0,110,0.5)] transition-all duration-300 flex items-center gap-2"
            >
              <Sym icon={Plus} className="w-4 h-4" tinte="rgb(var(--fp-dark))" />
              Anzeige aufgeben
            </Link>

            {/* Notification Bell */}
            {renderBell(notifRef)}

            {/* Logout */}
            <button
              onClick={userHandleLogout}
              title="Abmelden"
              className="ml-1 p-2 text-fp-silver/60 hover:text-fp-magenta-50 transition-colors rounded-lg"
            >
              <Sym icon={LogOut} className="w-4 h-4" />
            </button>
          </div>

          {/* Mobile: Glocke + Menu Button (die Glocke fehlte hier frueher -- auf dem Handy
              gab es keinen Weg zu den Benachrichtigungen) */}
          <div className="flex xl:hidden items-center gap-3">
            {renderBell(notifRefMobile)}
            <button
              onClick={() => setIsToggleOpen(!isToggleOpen)}
              className="hidden md:inline-flex relative text-fp-silver hover:text-fp-amber"
              aria-label={rentalTodo > 0 ? `Menü – ${rentalTodo} offene Anfragen` : 'Menü'}
            >
              {isToggleOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
              {!isToggleOpen && rentalTodo > 0 && (
                <span className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-fp-magenta-200" />
              )}
            </button>
          </div>
        </nav>

        {/* Mobile Navigation */}
        {isToggleOpen && (
          <div className="xl:hidden py-4 border-t border-fp-cyan/20">
            <div className="flex flex-col gap-3">
              {/* CTA Button - Mobile */}
              <Link
                to="/list_equipment"
                onClick={closeMobileView}
                className="mx-4 px-4 py-3 bg-fp-amber text-fp-dark font-semibold rounded-lg text-center flex items-center justify-center gap-2"
              >
                <Sym icon={Plus} className="w-5 h-5" tinte="rgb(var(--fp-dark))" />
                Anzeige aufgeben
              </Link>

              <Link
                to="/equipment"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-amber transition-colors px-4 py-2"
              >
                Equipment
              </Link>

              <Link
                to="/people"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-amber transition-colors px-4 py-2"
              >
                Personen
              </Link>

              <Link
                to="/projects"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-amber transition-colors px-4 py-2 flex items-center gap-2"
              >
                <Sym icon={FolderKanban} className="w-5 h-5" />
                Projekte
              </Link>

              <Link
                to="/locations"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-magenta-50 transition-colors px-4 py-2 flex items-center gap-2"
              >
                <Sym icon={MapPinned} className="w-5 h-5" />
                Drehorte
              </Link>

              <Link
                to="/inbox"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-cyan transition-colors px-4 py-2 flex items-center gap-2"
              >
                <Sym icon={MessageSquare} className="w-5 h-5" />
                Nachrichten
              </Link>

              <Link
                to="/dashboard"
                state={{ view: 'Rental Agreements' }}
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-amber transition-colors px-4 py-2 flex items-center gap-2"
              >
                <Sym icon={ShoppingCart} className="w-5 h-5" />
                Anfragen
                {rentalBadge}
              </Link>

              <Link
                to="/dashboard"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-cyan transition-colors px-4 py-2 flex items-center gap-2"
              >
                <Sym icon={User} className="w-5 h-5" />
                Mein Bereich
              </Link>

              {/* Admin-Link fehlte im Klapp-Menue (gleiche Bedingung wie oben) */}
              {role === 'admin' && (
                <Link
                  to="/admin"
                  onClick={closeMobileView}
                  className="text-fp-magenta-50 transition-colors px-4 py-2 flex items-center gap-2 font-semibold"
                >
                  <Sym icon={Shield} className="w-5 h-5" />
                  Admin
                </Link>
              )}

              <button
                onClick={userHandleLogout}
                className="mx-4 px-4 py-2 bg-fp-dark-50 text-fp-silver border border-fp-cyan/30 rounded-lg hover:bg-fp-dark-100 hover:text-fp-magenta-50 transition-all duration-200 flex items-center justify-center gap-2"
              >
                <Sym icon={LogOut} className="w-5 h-5" />
                Abmelden
              </button>
            </div>
          </div>
        )}
      </div>
    </header>
  );

  // Kleinanzeigen-Style: Not logged in Navigation
  let userNotLoggedInDisplay = (
    <header className="sticky top-0 z-50 w-full bg-fp-dark border-b border-fp-cyan/20 shadow-lg">
      <div className="max-w-7xl mx-auto px-4">
        <nav aria-label="Hauptnavigation" className="flex h-16 items-center justify-between gap-4">
          {/* Logo */}
          <Link to="/" aria-label="CrewKit – Startseite" className="flex items-center gap-2 hover:opacity-80 transition-opacity shrink-0">
            <Logo />
          </Link>

          {/* Desktop Navigation */}
          <div className="hidden lg:flex items-center gap-2">
            <Link
              to="/equipment"
              className="text-fp-silver hover:text-fp-amber hover:drop-shadow-[0_0_8px_rgba(244,164,96,0.6)] transition-all duration-300 px-3 py-2 text-sm"
            >
              Equipment
            </Link>

            <Link
              to="/people"
              className="text-fp-silver hover:text-fp-amber hover:drop-shadow-[0_0_8px_rgba(244,164,96,0.6)] transition-all duration-300 px-3 py-2 text-sm"
            >
              Personen
            </Link>

            <Link
              to="/projects"
              className="text-fp-silver hover:text-fp-amber hover:drop-shadow-[0_0_8px_rgba(244,164,96,0.6)] transition-all duration-300 px-3 py-2 flex items-center gap-1 text-sm"
            >
              <Sym icon={FolderKanban} className="w-4 h-4" />
              Projekte
            </Link>

            <Link
              to="/locations"
              className="text-fp-silver hover:text-fp-magenta-50 hover:drop-shadow-[0_0_8px_rgba(255,0,110,0.6)] transition-all duration-300 px-3 py-2 flex items-center gap-1 text-sm"
            >
              <Sym icon={MapPinned} className="w-4 h-4" />
              Drehorte
            </Link>

            <Link
              to="/login" state={loginState()}
              className="px-3 py-2 text-fp-cyan hover:text-fp-cyan hover:drop-shadow-[0_0_8px_rgba(0,217,255,0.6)] transition-all duration-300 text-sm"
            >
              Anmelden
            </Link>

            <Link
              to="/signup"
              className="px-4 py-2 bg-fp-dark-50 border border-fp-cyan/50 text-fp-silver rounded-lg hover:bg-fp-dark-100 hover:border-fp-cyan transition-all duration-200 text-sm"
            >
              Registrieren
            </Link>

            {/* CTA Button - "Anzeige aufgeben" - Always visible */}
            <Link
              to="/login" state={loginState()}
              className="ml-2 px-4 py-2 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white hover:shadow-[0_0_15px_rgba(255,0,110,0.5)] transition-all duration-300 flex items-center gap-2"
            >
              <Sym icon={Plus} className="w-4 h-4" tinte="rgb(var(--fp-dark))" />
              Anzeige aufgeben
            </Link>
          </div>

          {/* Mobile Menu Button */}
          <button
            onClick={() => setIsToggleOpen(!isToggleOpen)}
            className="hidden md:block lg:hidden text-fp-silver hover:text-fp-amber"
          >
            {isToggleOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </nav>

        {/* Mobile Navigation */}
        {isToggleOpen && (
          <div className="lg:hidden py-4 border-t border-fp-cyan/20">
            <div className="flex flex-col gap-3">
              {/* CTA Button - Mobile */}
              <Link
                to="/login" state={loginState()}
                onClick={closeMobileView}
                className="mx-4 px-4 py-3 bg-fp-amber text-fp-dark font-semibold rounded-lg text-center flex items-center justify-center gap-2"
              >
                <Sym icon={Plus} className="w-5 h-5" tinte="rgb(var(--fp-dark))" />
                Anzeige aufgeben
              </Link>

              <Link
                to="/equipment"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-amber transition-colors px-4 py-2"
              >
                Equipment
              </Link>

              <Link
                to="/people"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-amber transition-colors px-4 py-2"
              >
                Personen
              </Link>

              <Link
                to="/projects"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-amber transition-colors px-4 py-2 flex items-center gap-2"
              >
                <Sym icon={FolderKanban} className="w-5 h-5" />
                Projekte
              </Link>

              <Link
                to="/locations"
                onClick={closeMobileView}
                className="text-fp-silver hover:text-fp-magenta-50 transition-colors px-4 py-2 flex items-center gap-2"
              >
                <Sym icon={MapPinned} className="w-5 h-5" />
                Drehorte
              </Link>

              <Link
                to="/login" state={loginState()}
                onClick={closeMobileView}
                className="text-fp-cyan hover:text-fp-cyan transition-colors px-4 py-2"
              >
                Anmelden
              </Link>

              <Link
                to="/signup"
                onClick={closeMobileView}
                className="mx-4 px-4 py-2 bg-fp-dark-50 border border-fp-cyan/50 text-fp-silver rounded-lg text-center"
              >
                Registrieren
              </Link>
            </div>
          </div>
        )}
      </div>
    </header>
  );

  return currentUser ? userLoggedInDisplay : userNotLoggedInDisplay;
}

export default NavBar;
