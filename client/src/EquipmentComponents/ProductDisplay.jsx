import React from 'react'
import { useContext, useEffect, useRef, useState, Fragment } from 'react'
import { useParams, useNavigate, Link } from 'react-router'
import { useAnalytics } from '../hooks/useAnalytics'
import EquipmentMap from '../MapComponents/EquipmentMap'
import { OrgRulesBox } from '../OrgComponents/OrgDomainsRules'
import AddToCartModal from '../CheckoutComponents/AddToCartModal'
import DirectBookingModal from '../CheckoutComponents/DirectBookingModal'
import ListingDiscounts from '../RentalComponents/ListingDiscounts'
import { isPlaceType, PlaceDetailsView } from '../components/PlaceDetails'
import { DamageList } from '../components/DamageDocs'
import { CommunityEditPanel, CommunityProposeBox } from '../components/CommunityEdits'
import { CalendarSyncBox, InstantBadge, KitContentsView, parseKit, PermitHelp, ServiceLog, VerifiedBadge } from '../components/ListingExtras'
import ContactModal from '../MessagingComponents/ContactModal'
import RelatedListings from './RelatedListings'
// import UserContext from '../UserComponents/UserContext'
// import OwnerContext from '../OwnerComponents/OwnerContext'

import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { Lock, MapPin, User, Camera, MessageSquare, Building2, MapPinned, UserCheck, Package, Flag, AlertTriangle, RefreshCw, Clock, Info, Copy, Trash2, EyeOff, Eye, FolderPlus, CalendarOff, ThumbsUp, Zap, Heart, Send, Hash, Wrench, Euro } from 'lucide-react'
import ReportModal from '../ReportComponents/ReportModal'
import LocationReviewPanel from './LocationReviewPanel'
import { toast } from 'react-toastify'
import ShareButton from '../components/ShareButton'
import BlockedDatesManager from '../components/BlockedDatesManager'

import LoadingPage from '../ExtraPageComponents/LoadingPage'
import { imgProps, SIZES } from '../utils/images'
import { apiRequest, errorText, getCookie } from '../utils/apiRequest'
import { loginState } from '../utils/links'
import InactiveNotice from '../components/InactiveNotice'
import BringAlongInvite from './BringAlongInvite'
import { SafetyBox, RequestGateNotice } from './SafetyBox'
import { WHO_MAY_REQUEST_SHORT } from './WhoMayRequestPicker'
import PixelIcon, { PixelBild } from '../design/PixelIcon';
import { symbolFuer } from '../design/kategorie';
import { GRADE_LABELS, GRADE_HINTS } from './condition';
import { formatCents } from '../utils/rentalPolicy';

const TIER_LABELS = { 1: 'Einsteiger', 2: 'Mittelklasse', 3: 'Profi', 4: 'Kino' };
const TIER_COLORS = {
  1: 'bg-fp-silver/10 text-fp-silver/60 border-fp-silver/20',
  2: 'bg-fp-cyan/10 text-fp-cyan border-fp-cyan/20',
  3: 'bg-fp-amber/10 text-fp-amber border-fp-amber/20',
  4: 'bg-fp-magenta/10 text-fp-magenta-50 border-fp-magenta/20',
};
const TIER_DESCRIPTIONS = {
  1: 'Einsteiger-Equipment bis ~300 €',
  2: 'Mittelklasse, 300–1.500 €',
  3: 'Profi-Equipment, 1.500–5.000 €',
  4: 'Kino-Equipment über 5.000 €',
};

function TierBadge({ tier }) {
  const [showTooltip, setShowTooltip] = useState(false);
  return (
    <div className="relative inline-flex items-center">
      <button
        type="button"
        onMouseEnter={() => setShowTooltip(true)}
        onMouseLeave={() => setShowTooltip(false)}
        onClick={() => setShowTooltip(v => !v)}
        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md border text-xs font-medium cursor-pointer transition-opacity hover:opacity-80 ${TIER_COLORS[tier]}`}
      >
        T{tier} {TIER_LABELS[tier]}
        <Info className="w-3 h-3 opacity-70" />
      </button>
      {showTooltip && (
        // Oeffnet nach UNTEN (top-full), nicht nach oben: die Badge sitzt oft nah am
        // Seitenanfang, direkt unter dem sticky Header (siehe NavBar.jsx, "sticky top-0
        // z-50"). Bei "nach oben" (bottom-full) ragte das Tooltip-Fenster hinter/unter
        // diesen Header, wodurch die Ueberschrift (damals "Versicherungstier-System", seit 2026-10-15 "Wertklassen") unlesbar
        // war (Nutzerfeedback 2026-09-29: "T1 Budget... nicht lesbar weil Banner oben
        // blockiert/drueber liegt" -- per DOM-Messung bestaetigt: Tooltip-Top lag bei
        // y=35, Header-Bottom bei y=65, also 30px verdeckt).
        <div className="absolute top-full left-0 mt-2 z-50 w-64 pointer-events-none">
          <div className="w-2.5 h-2.5 bg-fp-dark border-l border-t border-fp-cyan/40 rotate-45 absolute left-4 -top-1.5"></div>
          <div className="bg-fp-dark border border-fp-cyan/40 rounded-xl p-3 shadow-xl text-xs text-fp-silver">
            <p className="font-semibold text-fp-cyan mb-2">Wertklassen (keine Versicherung)</p>
            <div className="space-y-1.5">
              {[1,2,3,4].map(t => (
                <div key={t} className={`flex items-center gap-2 px-2 py-1 rounded ${t === tier ? 'bg-fp-dark-50 border border-fp-cyan/20' : ''}`}>
                  <span className={`font-bold ${TIER_COLORS[t].split(' ')[1]}`}>T{t}</span>
                  <span className="text-fp-silver/70">{TIER_DESCRIPTIONS[t]}</span>
                </div>
              ))}
            </div>
            <p className="mt-2 text-fp-silver/60 text-[10px]">Basiert auf Kaufpreis + Zustand + Alter</p>
          </div>
        </div>
      )}
    </div>
  );
}

// Formatiert die durchschnittliche Antwortzeit (in Stunden, vom Backend berechnet)
// menschenlesbar -- Nutzerfeedback 2026-09-29.
function formatResponseTime(hours) {
  if (hours < 1) return 'unter einer Stunde'
  if (hours < 24) return `${Math.round(hours)} Std.`
  const days = Math.round(hours / 24)
  return `${days} ${days === 1 ? 'Tag' : 'Tagen'}`
}

function EquipmentDisplay() {
  // THE ID HERE IS THE EQUIPMENT ID.
  const { id } = useParams()

  // Likely need the owner context also + its check session

  const apiUrl = useContext(ApiUrlContext)
  const { currentUser, role, checkSession} = UserSessionContext()
  const { track } = useAnalytics()
  const [oneEquipment, setOneEquipment] = useState([])
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [isDirectBookingOpen, setIsDirectBookingOpen] = useState(false)
  const [showReportModal, setShowReportModal] = useState(false)
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false)
  const [showBlockedDates, setShowBlockedDates] = useState(false)
  const [showAddToProject, setShowAddToProject] = useState(false)
  const [myProjects, setMyProjects] = useState(null)
  const [publishSaving, setPublishSaving] = useState(false)
  const [heartColor, setHeartColor] = useState('white')
  const [availability, setAvailability] = useState([])
  const [isFavorited, setIsFavorited] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(false)
  const [selectedImage, setSelectedImage] = useState(null)
  // Handy (2026-10-19, CREWKIT_PROJEKTAUFBAU.md 22): feste Aktionsleiste unten (wie Airbnb/Kleinanzeigen),
  // sobald die Knoepfe im Text nicht mehr zu sehen sind. Sie loest die ECHTEN Knoepfe aus (ref + click),
  // damit Haftungshinweis, Entwurf und alle Pruefungen gleich bleiben.
  const ctaRef = useRef(null)
  const contactBtnRef = useRef(null)
  const bookBtnRef = useRef(null)
  const [ctaInView, setCtaInView] = useState(true)
  useEffect(() => {
    // Beobachtet den wichtigsten echten Knopf (Anfragen, sonst Nachricht, sonst den ganzen Block).
    // Unten 56 px abziehen: die Tab-Leiste verdeckt diesen Streifen.
    const el = bookBtnRef.current || contactBtnRef.current || ctaRef.current
    if (loading || !el || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver(([e]) => setCtaInView(e.intersectionRatio > 0.95),
      { rootMargin: '0px 0px -56px 0px', threshold: [0, 0.5, 1] })
    io.observe(el)
    return () => io.disconnect()
  }, [loading])

  const { model, name, make, state, city, address, address_line_2, postal_code, equipment_image, owner } = oneEquipment
  
  // Nur vorhandene Teile -- bei privaten Drehorten fehlt die genaue Adresse bewusst (2026-10-06)
  const equipmentLocation = [[address, address_line_2].filter(Boolean).join(', '), city,
    [state, postal_code].filter(Boolean).join(' ')].filter(Boolean).join(', ');
  const placeMode = isPlaceType(oneEquipment?.listing_type)

  let firstName, lastName
  if (oneEquipment && oneEquipment.owner) {
    ({ firstName, lastName } = oneEquipment.owner)
  }

  const navigate = useNavigate()

  useEffect(() => {
    // 2026-09-30 gefunden: fehlendes credentials:'include' -- der Server bekam bei
    // JEDEM Aufruf dieser Anzeige NIE die Login-Cookie mit (localhost:3000 -> :5555
    // ist cross-origin, ohne dieses Flag werden Cookies dort nicht mitgeschickt),
    // wusste serverseitig also nie, wer wirklich zuschaut -- betraf u.a. die neuen
    // Aufruf-Zaehler/Besitzer-Einblicke (immer 0/nie sichtbar) UND die serverseitige
    // Kontakt-Redaktion fuer Kolleg:innen (redact_nested_owners). Alle anderen fetch-
    // Aufrufe auf dieser Seite haben credentials:'include' bereits korrekt gesetzt --
    // nur dieser, ganz am Anfang stehende, urspruengliche Aufruf hatte es nie.
    fetch(`${apiUrl}equipment/${id}`, { credentials: 'include' })
      .then((resp) => {
        if (!resp.ok) throw new Error('Equipment nicht gefunden');
        const contentType = resp.headers.get("content-type");
        if (contentType && contentType.includes("application/json")) {
          return resp.json();
        }
        throw new Error('Ungültige Antwort');
      })
      .then((data) => {
        setOneEquipment(data)
        setLoading(false)
        const eventType = data.listing_type === 'location' ? 'location_view' : 'equipment_view'
        track(eventType, { listing_type: data.listing_type, category: data.type, city: data.city })
      })
      .catch(() => {
        // Nicht gefunden / unveröffentlicht / intern: eigene Ansicht statt leerer Seite mit "undefined" (B6)
        setLoadError(true)
        setLoading(false);
      })
  }, [apiUrl, id, track])  // track ist stabil (useCallback in useAnalytics)

  // Fetch 7-day availability
  useEffect(() => {
    if (id) {
      fetch(`${apiUrl}equipment/${id}/availability`, { credentials: 'include' })
        .then(r => r.ok ? r.json() : null)
        .then(data => {
          if (data && data.availability) setAvailability(data.availability)
        })
        .catch(() => {})
    }
  }, [apiUrl, id])

  // Bestand: stock_total vom Server (status[0] war der ÄLTESTE Eintrag, 2026-10-06)
  const quantity = oneEquipment?.stock_total ?? ((oneEquipment?.status?.[0]?.available_quantity > 0) ? oneEquipment.status[0].available_quantity : 0)
  
  // Privacy: Standort - nur Stadt/Bundesland wenn nicht eingeloggt. Community-Drehorte sind
  // oeffentliche Orte, dort immer die volle Adresse (isCommunity: siehe unten).
  const getPrivateLocation = () => {
    if (!currentUser && !isCommunity) {
      return `${city || 'Unbekannt'}, ${state || 'Deutschland'}`;
    }
    return equipmentLocation;
  }

  // Owner name - always visible
  const getOwnerName = () => {
    return `${firstName} ${lastName}`;
  }

    //Toggles modal to ADD to cart
    const toggleModal = () => {
      setIsModalOpen(!isModalOpen)
  }

  // Verlängern/Reaktivieren/Unveröffentlichen mit sichtbarer Antwort (B6): vorher blieben Fehler wie
  // "Reaktivierungsfrist abgelaufen" stumm, und "Unveröffentlichen" schickte ein Feld, das der Server ignoriert.
  const lifecycle = async (action) => {
    const { ok, data } = await apiRequest(apiUrl, `equipment/${id}/${action}`, 'POST')
    if (!ok) { toast.error(errorText(data)); return false }
    if (action === 'renew') {
      setOneEquipment(prev => ({ ...prev, renewed_at: data.renewed_at, renewal_reminder_sent: false }))
      toast.success('Anzeige verlängert')
    } else if (action === 'reactivate') {
      setOneEquipment(prev => ({ ...prev, is_active: true, deactivated_at: null, renewed_at: new Date().toISOString() }))
      toast.success('Anzeige wieder veröffentlicht')
    } else {
      setOneEquipment(prev => ({ ...prev, is_active: false, deactivated_at: data.deactivated_at }))
      toast.success('Anzeige unveröffentlicht – nur noch für dich sichtbar')
    }
    return true
  }
  const handleRenewListing = () => lifecycle('renew')

  // Hervorheben (2026-10-22): anheften = ganz oben im eigenen Profil, hochschieben = in Entdecken nach oben (1x/Woche)
  const togglePin = async () => {
    const on = !oneEquipment.pinned_at
    const { ok, data } = await apiRequest(apiUrl, `equipment/${id}/pin`, on ? 'POST' : 'DELETE')
    if (!ok) return toast.error(errorText(data))
    setOneEquipment(prev => ({ ...prev, pinned_at: on ? data.pinned_at : null }))
    toast.success(on ? 'Angeheftet – steht jetzt ganz oben in deinem Profil' : 'Nicht mehr angeheftet')
  }
  const bump = async () => {
    const { ok, data } = await apiRequest(apiUrl, `equipment/${id}/bump`, 'POST')
    if (!ok) return toast.error(errorText(data))
    setOneEquipment(prev => ({ ...prev, bumped_at: data.bumped_at, next_bump_at: data.next_bump_at }))
    toast.success('Hochgeschoben – steht jetzt oben in Entdecken')
  }
  const nextBump = oneEquipment.next_bump_at ? new Date(oneEquipment.next_bump_at) : null
  const handleReactivateListing = () => lifecycle('reactivate')

  const isGesuch = oneEquipment.intent === 'request'
  const extraImages = (oneEquipment.images || []).filter(img => img.imageURL && img.imageURL !== equipment_image)
  // Oeffentlicher Community-Drehort (2026-10-06): niemand kann annehmen -> keine Anfrage/Buchung
  const isCommunity = !!oneEquipment.is_community_owned
  const noBooking = isGesuch || isCommunity
  const ownerOnVacation = !!oneEquipment.owner?.on_vacation
  const [matches, setMatches] = useState([])

  // Bei einem Gesuch: einfache, regelbasierte Vorschläge bestehender Angebote
  // (Kategorie + Ort) laden -- siehe EquipmentMatches in app.py.
  useEffect(() => {
    if (isGesuch && id) {
      fetch(`${apiUrl}equipment/${id}/matches`, { credentials: 'include' })
        .then(r => r.ok ? r.json() : [])
        .then(setMatches)
        .catch(() => setMatches([]))
    }
  }, [isGesuch, id, apiUrl])

  // Lifecycle helpers
  // Shadow-Owner-Faelle (siehe attach_linked_account_ids() in app.py): wer als 'user'
  // eingeloggt ist (Login prueft IMMER zuerst die User-Tabelle, ein verknuepfter
  // Owner-Account wird nie direkt eingeloggt), aber ueber sein Profil auf eine eigene
  // Equipment-Anzeige klickt, hatte bisher role !== 'owner' -- die Anzeige wirkte wie
  // eine fremde, kein Hinweis, kein Bearbeiten-Button. oneEquipment.owner.linked_user_id
  // kommt vom selben Backend-Helper, der auch /people & Co. vereinheitlicht.
  // Community-Drehorte gehören der Community (2026-10-06): keine Besitzer-Knöpfe mehr, auch nicht
  // für die Person, die den Ort übergeben hat -- Pflege über CommunityEditPanel
  // can_manage vom Server: eigenes Konto, Shadow-Owner UND Manager:innen der Institution (vorher sahen diese keine Knöpfe)
  const isOwner = !oneEquipment.is_community_owned && (oneEquipment.can_manage ?? ((role === 'owner' && currentUser?.id === oneEquipment.owner_id) ||
    (role === 'user' && currentUser?.id === oneEquipment.owner?.linked_user_id)))
  const lifecycleBase = oneEquipment.renewed_at || oneEquipment.listed_at
  const expiresAt = lifecycleBase ? new Date(new Date(lifecycleBase).getTime() + 120 * 24 * 60 * 60 * 1000) : null
  const daysLeft = expiresAt ? Math.ceil((expiresAt - new Date()) / (1000 * 60 * 60 * 24)) : null
  const deactivatedDaysAgo = oneEquipment.deactivated_at
    ? Math.floor((new Date() - new Date(oneEquipment.deactivated_at)) / (1000 * 60 * 60 * 24))
    : null
  const canReactivate = deactivatedDaysAgo !== null && deactivatedDaysAgo <= 240
  // Parse inst because the ues params makes it into a string
  useEffect( () => {
    // (Frueher wurde hier zusaetzlich ein "In den Warenkorb"-Knopf in einen Zustand gelegt,
    // der nie angezeigt wurde -- 2026-09-30 entfernt; das Anfragen laeuft ueber die
    // Buttons unten auf der Seite.)
    if (role === 'user') {
      const favoriteStatus = currentUser?.user_favorite?.some(favorite => favorite.equipment_id === parseInt(id, 10))
      setHeartColor(favoriteStatus ? "red" : "white")
      // I can't just set is favorited and try it with heart color, it's just too quick and defaults, so I make a variable that contains data and set it to that.
      setIsFavorited(favoriteStatus)
    }
  }, [role, currentUser, id])

  //may need to include owner here (in models)

  const handleFavoriteSelection = () => {
    // Conditional method and URL based on whether is favorited doesn't exist off the useEffect
    const method = !isFavorited ? "POST" : "DELETE"
    const url = !isFavorited ? `${apiUrl}user/${currentUser.id}/favorite/equipment/${id}` : `${apiUrl}remove/user/${currentUser.id}/favorite/equipment/${id}`
  
    fetch(url, {
      method: method,
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-TOKEN": getCookie('csrf_access_token'),
      },
      credentials: 'include',
      body: JSON.stringify({ "user_id": currentUser.id, "equipment_id": id })
    })
    .then(resp => {
      if (!resp.ok) {
        throw new Error("Favorite failed")
      }
      //Toggle the isFavorite (t or f if it exists), then set heartcolor based on that
      setIsFavorited(!isFavorited)
      setHeartColor(!isFavorited ? "red" : "white")
      checkSession() // Update user data
    })
    .catch(error => {
      console.error('Error:', error)
      // Revert UI on error
      setHeartColor(isFavorited ? "red" : "white")
    })
  }

  const handleEditNavigation = (e) => {
    navigate(`/equipment/${oneEquipment.id}/edit`, { state: { oneEquipment } })
  }

  // Duplizieren/Loeschen direkt von der Detailseite aus (Nutzerfeedback 2026-09-29:
  // vorher nur ueber "Equipment bearbeiten" -> dort erst der Loeschen-Bereich).
  const handleDuplicate = () => {
    navigate('/list_equipment', { state: { duplicateFrom: oneEquipment } })
  }

  const handleDeleteFromDisplay = async () => {
    const { ok, data } = await apiRequest(apiUrl, `equipment/${oneEquipment.id}`, 'DELETE')
    setShowDeleteConfirm(false)
    if (!ok) return toast.error(errorText(data, 'Löschen hat nicht geklappt – bitte erneut versuchen.'))
    // Mit laufenden Ausleihen/Bewertungen archiviert der Server nur -- das sagen statt "gelöscht" (B6)
    toast.success(data?.archived ? data.message : 'Anzeige gelöscht', { autoClose: data?.archived ? 7000 : 2500 })
    navigate('/dashboard')
  }

  const handleTogglePublished = async () => {
    setPublishSaving(true)
    await lifecycle(oneEquipment.is_active ? 'deactivate' : 'reactivate')
    setPublishSaving(false)
  }

  // "Zu Projekt hinzufügen" -- Nutzerfeedback 2026-09-29. Nutzt den schon
  // vorhandenen Endpunkt POST /project/<id>/equipment (sonst für den "Bedarf
  // anmelden"-Flow gedacht) mit status='secured': als Eigentümer:in braucht man für
  // das EIGENE Equipment keine Anfrage/Bestätigung, es ist sofort zugesichert.
  const openAddToProject = () => {
    setShowAddToProject(true)
    if (myProjects === null) {
      fetch(`${apiUrl}my/projects`, { credentials: 'include' })
        .then(r => (r.ok ? r.json() : []))
        // Nur Projekte, in denen ich Inhalte aendern darf -- bei "Nur lesen" lehnt der
        // Server das Hinzufuegen ab (403). viewer.permission rechnet der Server aus.
        .then(data => setMyProjects(Array.isArray(data)
          ? data.filter(p => ['creator', 'admin', 'editor'].includes(p.viewer?.permission))
          : []))
        .catch(() => setMyProjects([]))
    }
  }

  const handleAddToProject = async (projectId) => {
    try {
      const res = await fetch(`${apiUrl}project/${projectId}/equipment`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', "X-CSRF-TOKEN": getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ equipment_id: oneEquipment.id, status: 'secured' }),
      })
      if (res.ok) {
        toast.success('Zum Projekt hinzugefügt')
        setShowAddToProject(false)
      } else {
        const err = await res.json().catch(() => ({}))
        toast.error(err.error || 'Hinzufügen fehlgeschlagen')
      }
    } catch {
      toast.error('Netzwerkfehler — bitte erneut versuchen.')
    }
  }

  // Need to make some onclicks for when a user clicks description, reviews, details etc.

  //What can I include in details? Possibly whether or not the vehicle is available for delivery? Deposit ? ETC?

  // Render loading page if dash is still loading
  if (loading) {
    return <><LoadingPage/></>
  }
  if (loadError || !oneEquipment?.id) {
    return (
      <section className="min-h-screen bg-fp-dark px-5 py-16">
        <div className="mx-auto max-w-md rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-8 text-center">
          <p className="text-4xl">🔎</p>
          <h1 className="ck-pixelschrift mt-3 text-xl font-semibold text-fp-silver">Anzeige nicht gefunden</h1>
          <p className="mt-2 text-sm text-fp-silver/70">Vielleicht wurde sie gelöscht oder unveröffentlicht – oder sie ist nur für Mitglieder einer Institution.</p>
          <button type="button" onClick={() => navigate('/equipment')} className="mt-5 rounded-lg bg-fp-cyan px-5 py-2.5 text-sm font-semibold text-fp-dark hover:bg-fp-amber">Weitere Anzeigen ansehen</button>
        </div>
      </section>
    )
  }

  const canMessage = !!currentUser && !isOwner && !isCommunity
  // „Ich bringe es selbst mit“ wird nicht verliehen (Einladung statt Leihe); „Wer darf anfragen“ kann Anfragen sperren
  // (Server: core/request_gate.py liefert request_gate; der Server entscheidet, die Oberflaeche zeigt nur den Grund). 2026-11-07
  const gate = oneEquipment.request_gate || {}
  const bringOnly = !!gate.bring_only && !placeMode
  // Eigene Anzeige: dieselbe Regel aus dem Feld (core/request_gate.bring_only) -- Verleih-Dinge (Wertklasse, Sofort buchen, Rabatte) entfallen. 28.11.2026
  const bringListing = bringOnly || (!placeMode && !isGesuch && oneEquipment.availability_type === 'with_owner')
  const price = oneEquipment.equipment_price?.[0]
  const priceText = !price ? '' : [['daily_rate', 'Tag'], ['hourly_rate', 'Stunde'], ['weekly_rate', 'Woche']]
    .filter(([key]) => price[key] > 0).map(([key, unit]) => `${formatCents(price[key])} / ${unit}`).join(' · ') || 'Kostenlos'
  const gateBlocked = gate.allowed === false && !bringOnly
  const canInvite = role === 'user' && !isOwner && !noBooking && !ownerOnVacation && bringOnly
  const canBook = role === 'user' && !isOwner && !noBooking && !ownerOnVacation && !bringOnly && !gateBlocked
  const showStickyBar = !currentUser || canMessage || canBook || canInvite
  const clickReal = (ref) => ref.current?.querySelector('button')?.click()

  return (
    <>
    <section className="text-fp-silver bg-fp-dark body-font overflow-hidden min-h-screen">
      <div className="container px-5 py-12 mx-auto">
        {/* Login-Hinweis für nicht eingeloggte User */}
        {!currentUser && (
          <div className="mb-6 p-4 bg-fp-dark-50 border border-fp-amber/30 rounded-lg flex items-center gap-3">
            <Lock className="w-5 h-5 text-fp-amber" />
            <p className="text-fp-silver">
              <span className="text-fp-amber font-semibold">Melde dich an</span>, um anzufragen oder zu schreiben.
              <button
                onClick={() => navigate('/login', { state: loginState() })}
                className="ml-2 text-fp-cyan hover:text-fp-amber transition-colors underline"
              >
                Jetzt einloggen
              </button>
            </p>
          </div>
        )}

        {/* Lifecycle Banners — nur für Besitzer sichtbar */}
        {isOwner && !oneEquipment.is_community_owned && (
          <>
            {/* Deaktivierte Anzeige */}
            {oneEquipment.is_active === false && (
              <div className="mb-6 p-4 bg-fp-magenta/10 border border-fp-magenta/40 rounded-lg flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <AlertTriangle className="w-5 h-5 text-fp-magenta-50 flex-shrink-0" />
                  <div>
                    <p className="text-fp-silver font-semibold">Anzeige deaktiviert</p>
                    <p className="text-fp-silver/60 text-sm">
                      {canReactivate
                        ? `Vor ${deactivatedDaysAgo} Tag(en) deaktiviert. Du hast noch ${240 - deactivatedDaysAgo} Tage zum Reaktivieren.`
                        : 'Die Reaktivierungsfrist (8 Monate) ist abgelaufen. Diese Anzeige wird bald gelöscht.'}
                    </p>
                  </div>
                </div>
                {canReactivate && (
                  <button
                    onClick={handleReactivateListing}
                    className="flex items-center gap-2 px-4 py-2 bg-fp-amber/20 text-fp-amber border border-fp-amber/40 rounded-lg hover:bg-fp-amber/30 transition-colors text-sm font-medium flex-shrink-0"
                  >
                    <RefreshCw className="w-4 h-4" />
                    Reaktivieren
                  </button>
                )}
              </div>
            )}

            {/* Ablauf-Warnung (14 Tage oder weniger) */}
            {oneEquipment.is_active !== false && daysLeft !== null && daysLeft <= 14 && (
              <div className="mb-6 p-4 bg-fp-amber/10 border border-fp-amber/40 rounded-lg flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <Clock className="w-5 h-5 text-fp-amber flex-shrink-0" />
                  <div>
                    <p className="text-fp-silver font-semibold">
                      {daysLeft > 0 ? `Anzeige läuft in ${daysLeft} Tag(en) ab` : 'Anzeige ist abgelaufen'}
                    </p>
                    <p className="text-fp-silver/60 text-sm">Verlängere jetzt, damit deine Anzeige sichtbar bleibt.</p>
                  </div>
                </div>
                <button
                  onClick={handleRenewListing}
                  className="flex items-center gap-2 px-4 py-2 bg-fp-amber/20 text-fp-amber border border-fp-amber/40 rounded-lg hover:bg-fp-amber/30 transition-colors text-sm font-medium flex-shrink-0"
                >
                  <RefreshCw className="w-4 h-4" />
                  Verlängern
                </button>
              </div>
            )}
          </>
        )}

        <div className="flex flex-wrap mb-5">
          <div className="lg:w-1/2 w-full lg:pr-10 lg:py-6 mb-6 lg:mb-0">
            <div className="flex items-center gap-3 mb-2 flex-wrap">
              <h2 className="text-sm title-font text-fp-silver/60 tracking-widest uppercase">{placeMode ? [oneEquipment.type, oneEquipment.sub_type].filter(Boolean).join(' › ') : name}</h2>
              {isGesuch && (
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border border-fp-amber bg-fp-amber/20 text-fp-amber">
                  Gesucht
                </span>
              )}
              {/* Listing Type Badge */}
              {oneEquipment.listing_type && oneEquipment.listing_type !== 'equipment' && (
                <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium border ${
                  oneEquipment.listing_type === 'studio'
                    ? 'bg-blue-500/20 text-blue-400 border-blue-500/30'
                    : 'bg-fp-magenta/20 text-fp-magenta-50 border-fp-magenta/30'
                }`}>
                  {oneEquipment.listing_type === 'studio' ? (
                    <>
                      <Building2 className="w-3.5 h-3.5" />
                      Studio
                    </>
                  ) : (
                    <>
                      <MapPinned className="w-3.5 h-3.5" />
                      Drehort
                    </>
                  )}
                </span>
              )}
              {/* Tier Badge mit Tooltip */}
              {!placeMode && !bringListing && oneEquipment.value_tier && oneEquipment.value_status === 'auto_approved' && (
                <TierBadge tier={oneEquipment.value_tier} />
              )}
              {/* Eigene Anzeige -- Nutzerfeedback 2026-09-28: muss klar erkennbar sein,
                  gerade weil dieselbe Seite auch fuer alle anderen die normale/oeffentliche
                  Ansicht ist. */}
              <InstantBadge on={oneEquipment.instant_booking && !noBooking && !bringListing} />
              {oneEquipment.tip && (
                <span title={oneEquipment.tip.note || 'Von der CrewKit-Moderation ausgewählt'} className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold border border-fp-amber/60 bg-fp-amber/15 text-fp-amber">
                  ⭐ Tipp der Woche
                </span>
              )}
              {(oneEquipment.traveling || []).map(t => (
                <span key={t.kind} title={t.hint} className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-semibold border border-fp-amber/50 bg-fp-amber/10 text-fp-amber">
                  {t.emoji} {t.name}
                </span>
              ))}
              {isOwner && (
                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold border border-fp-cyan bg-fp-cyan/15 text-fp-cyan">
                  <UserCheck className="w-3.5 h-3.5" />
                  Das ist deine Anzeige
                </span>
              )}
            </div>
            <div className="flex items-start justify-between gap-3">
              <h1 className="text-fp-silver text-3xl title-font font-medium mb-4">
                {/* Drehorte/Studios (2026-10-19): Name als Ueberschrift, Kategorie klein darueber -- vorher umgekehrt */}
                {placeMode ? name : `${make || ''} ${model || ''}`}
              </h1>
              <ShareButton title={(placeMode ? name : `${make || ''} ${model || ''}`).trim()} text="Gefunden auf CrewKit" className="mt-1" />
            </div>
            <div className="flex mb-4">
              <span className="flex-grow text-fp-cyan border-b-2 border-fp-cyan py-1 text-lg px-1 mr-2">Beschreibung</span>
            </div>
            <p className="leading-relaxed mb-4 text-fp-silver/80">{oneEquipment.description}</p>
            {placeMode && (
              <div className="mb-4">
                <PlaceDetailsView listingType={oneEquipment.listing_type} details={oneEquipment.place_details} addressHidden={oneEquipment.address_hidden} />
              </div>
            )}
            {/* Set-Inhalt, Drehgenehmigung-Hilfe (2026-10-06, components/ListingExtras.jsx) */}
            {!isGesuch && parseKit(oneEquipment.kit_contents).length > 0 && <div className="mb-4"><KitContentsView raw={oneEquipment.kit_contents} /></div>}
            {placeMode && <PermitHelp state={oneEquipment.state} permit={oneEquipment.place_details?.permit} />}

            {/* Bekannte Schäden (2026-10-06, Vorbild MILES) -- nicht bei Gesuchen und Community-Orten */}
            {!noBooking && oneEquipment.listing_type !== 'location' && (
              <div className="mb-4">
                <DamageList equipmentId={id} canManage={isOwner} quantity={quantity} />
                <ServiceLog equipmentId={id} canManage={isOwner} />
              </div>
            )}

            <div className="flex border-t border-fp-cyan/20 py-3">
              <span className="text-fp-silver/60 flex items-center gap-2">
                <MapPin className="w-4 h-4" />
                Standort
              </span>
              <span className="ml-auto text-fp-silver text-right">
                {getPrivateLocation()}
                {oneEquipment.address_hidden && !placeMode && !bringListing && (
                  <span className="block text-xs text-fp-silver/60">Genaue Adresse nach Zusage der Anfrage</span>
                )}
                {/* Bereich + trotzdem Adresse da = du verwaltest die Anzeige (Server laesst sie nur dir) */}
                {oneEquipment.map_mode === 'area' && !oneEquipment.address_hidden && !!address && (
                  <span className="block text-xs text-fp-silver/60">Andere sehen nur PLZ, Ort und einen ungefähren Bereich auf der Karte.</span>
                )}
              </span>
            </div>
            <div className="flex border-t border-fp-cyan/20 py-3">
              <span className="text-fp-silver/60 flex items-center gap-2">
                <User className="w-4 h-4" />
                Anbieter:in
              </span>
              {/* 2026-09-28: verlinkt bei Shadow-Owner-Paaren (siehe attach_linked_account_ids
              in app.py) auf das vereinheitlichte User-Profil statt ein getrenntes
              Owner-Profil -- sonst wirkte dieselbe Person wie zwei verschiedene Menschen. */}
              <Link
                to={owner?.linked_user_id ? `/user/profile/${owner.linked_user_id}` : `/equipment_owner/${owner?.id}`}
                className="ml-auto text-fp-silver hover:text-fp-cyan transition-colors underline"
              >
                {getOwnerName()}
              </Link>
              <VerifiedBadge verification={owner?.verification} className="ml-2 self-center" />
            </div>
            {/* Institution + ihre Ausleih-Regeln (2026-10-07, server core/org_rules.py) */}
            {oneEquipment.org && (
              <div className="border-t border-fp-cyan/20 py-3">
                <div className="flex">
                  <span className="text-fp-silver/60 flex items-center gap-2"><Building2 className="w-4 h-4" /> Institution</span>
                  {/* linked: false = versteckte Institution, Seite nur für Mitglieder (2026-10-29) */}
                  {oneEquipment.org.linked === false
                    ? <span className="ml-auto text-fp-silver">{oneEquipment.org.name}</span>
                    : <Link to={`/org/${oneEquipment.org.slug}`} className="ml-auto text-fp-silver hover:text-fp-cyan underline">{oneEquipment.org.name}</Link>}
                </div>
                <OrgRulesBox rules={oneEquipment.org.rules} className="mt-3" />
              </div>
            )}
            {/* Oeffentliche Antwort-Kennzahlen (Nutzerfeedback 2026-09-29): sollen helfen,
                schnell zu erkennen, wer aktiv/verleihbereit ist. Erst ab genug Daten sichtbar
                (siehe RESPONSE_STATS_MIN_REQUESTS im Backend) -- sonst None. */}
            {(owner?.response_stats?.positive_response_rate !== null && owner?.response_stats?.positive_response_rate !== undefined) && (
              <div className="flex flex-wrap gap-2 border-t border-fp-cyan/20 py-3 text-xs">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-green-500/10 border border-green-500/30 text-green-400">
                  <ThumbsUp className="w-3.5 h-3.5" />
                  {owner.response_stats.positive_response_rate}% positive Antworten
                </span>
                {owner.response_stats.avg_response_hours !== null && (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-fp-cyan/10 border border-fp-cyan/30 text-fp-cyan">
                    <Zap className="w-3.5 h-3.5" />
                    Antwortet meist in {formatResponseTime(owner.response_stats.avg_response_hours)}
                  </span>
                )}
              </div>
            )}
            {/* Verfuegbar/Verleih-Typ ergeben bei einem Gesuch keinen Sinn -- es gibt
                keinen eigenen Bestand */}
            {!noBooking && (
            <>
            {!placeMode && (
            <div className="flex border-t border-fp-cyan/20 py-3">
              <span className="text-fp-silver/60 flex items-center gap-2">
                <Camera className="w-4 h-4" />
                Verfügbar
              </span>
              <span className="ml-auto text-fp-silver">{quantity} Stück</span>
            </div>
            )}
            {/* Zustand (28.11.2026): stand nur auf der Karte -- gerade beim Mitbringen zählt, wie gut das Gerät funktioniert */}
            {!placeMode && GRADE_LABELS[oneEquipment.condition_grade] && (
            <div className="flex border-t border-fp-cyan/20 py-3">
              <span className="text-fp-silver/60 flex items-center gap-2">
                <Wrench className="w-4 h-4" />
                Zustand
              </span>
              <span className="ml-auto text-right text-fp-silver">
                {GRADE_LABELS[oneEquipment.condition_grade]}
                {GRADE_HINTS[oneEquipment.condition_grade] && <span className="block text-xs text-fp-silver/60">{GRADE_HINTS[oneEquipment.condition_grade]}</span>}
              </span>
            </div>
            )}
            {/* Preis (28.11.2026): kam vom Server, stand aber nirgends -- Mieter:innen sahen ihn erst in der Ausleihe. Nicht beim Mitbringen. */}
            {!noBooking && !bringListing && priceText && (
            <div className="flex border-t border-fp-cyan/20 py-3">
              <span className="text-fp-silver/60 flex items-center gap-2">
                <Euro className="w-4 h-4" />
                Preis
              </span>
              <span className="ml-auto text-right text-fp-silver">{priceText}</span>
            </div>
            )}
            {!placeMode && oneEquipment.serial_number && (
            <div className="flex border-t border-fp-cyan/20 py-3">
              <span className="text-fp-silver/60 flex items-center gap-2">
                <Hash className="w-4 h-4" />
                Seriennummer
              </span>
              <span className="ml-auto text-right text-fp-silver">
                <span className="font-mono text-sm">{oneEquipment.serial_number}</span>
                <span className="block text-xs text-fp-silver/50">nur für die Beteiligten sichtbar</span>
              </span>
            </div>
            )}
            <div className="flex border-t border-b mb-6 border-fp-cyan/20 py-3">
              <span className="text-fp-silver/60 flex items-center gap-2">
                {oneEquipment.availability_type === 'with_owner' ? (
                  <UserCheck className="w-4 h-4" />
                ) : (
                  <Package className="w-4 h-4" />
                )}
                Nutzung
              </span>
              <span className="ml-auto text-fp-silver flex items-center gap-2">
                {oneEquipment.availability_type === 'with_owner' ? (
                  <>
                    <span className="px-3 py-1 bg-fp-amber/10 border border-fp-amber/30 rounded-md text-fp-amber text-sm">
                      {placeMode ? 'Ist vor Ort' : 'Kommt mit Besitzer:in'}
                    </span>
                    <span className="text-xs text-fp-silver/60">{placeMode ? '(öffnet und betreut den Ort)' : '(nicht zum Ausleihen)'}</span>
                  </>
                ) : (
                  <>
                    <span className="px-3 py-1 bg-fp-cyan/10 border border-fp-cyan/30 rounded-md text-fp-cyan text-sm">
                      {placeMode ? 'Schlüsselübergabe' : 'Zum Ausleihen'}
                    </span>
                    {!placeMode && WHO_MAY_REQUEST_SHORT[gate.mode] && gate.mode !== 'all' && (
                      <span className="text-xs text-fp-silver/60">({WHO_MAY_REQUEST_SHORT[gate.mode]})</span>
                    )}
                  </>
                )}
              </span>
            </div>
            </>
            )}

            {/* 7-Tage Verfügbarkeit */}
            {!noBooking && availability.length > 0 && (
              <div className="mb-6">
                <p className="text-sm font-medium text-fp-silver/60 mb-2">Verfügbarkeit (nächste 7 Tage)</p>
                <div className="flex gap-1">
                  {availability.map((day, idx) => (
                    <div key={idx} className="flex-1 text-center">
                      <div
                        className={`h-3 rounded-sm ${
                          day.status === 'green' ? 'bg-green-500' :
                          day.status === 'yellow' ? 'bg-yellow-500' :
                          'bg-red-500'
                        }`}
                        title={`${day.label}: ${
                          day.status === 'green' ? 'Verfügbar' :
                          day.status === 'yellow' ? 'Teilweise verfügbar' :
                          'Ausgebucht'
                        }`}
                      />
                      <span className="text-[10px] text-fp-silver/60 mt-1 block">{day.label}</span>
                    </div>
                  ))}
                </div>
                <div className="flex items-center gap-4 mt-2 text-[10px] text-fp-silver/60">
                  <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-green-500 inline-block"></span> Frei</span>
                  <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-yellow-500 inline-block"></span> Teilweise</span>
                  <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-red-500 inline-block"></span> {bringListing ? 'Belegt' : 'Gebucht'}</span>
                </div>
              </div>
            )}

            {/* Urlaubsmodus-Hinweis: Ausleih-CTAs unten werden dafür ausgeblendet,
                Kontaktieren bleibt trotzdem möglich (Etappe F) */}
            {ownerOnVacation && !noBooking && (
              <div className="mb-4 p-3 rounded-lg border border-fp-magenta/30 bg-fp-magenta/10 text-fp-magenta-50 text-sm">
                🌴 Der Anbieter ist gerade im Urlaub und aktuell nicht verfügbar.
              </div>
            )}

            {/* Anbieter:in laenger nicht angemeldet (nur Eingeloggte): hilft zu entscheiden, ob eine Anfrage Sinn hat */}
            {!isOwner && !isCommunity && !ownerOnVacation && (
              <InactiveNotice months={oneEquipment.owner?.inactive_months} variant="banner" subject="owner" className="mb-4" />
            )}

            {/* CTAs - Kleinanzeigen Style: Nachricht senden ist primär.
                Nutzerfeedback 2026-09-29: "Nachricht an Anbieter"/"Direkt anfragen"
                machen bei der EIGENEN Anzeige keinen Sinn -- waren bisher nur an
                currentUser bzw. role==='user' geknuepft, nicht an isOwner. Bei einer
                Shadow-Owner-Session ist role IMMER 'user' (siehe isOwner-Definition
                oben), betraf also genau den Fall, den es hier zu bedenken gilt. */}
            <div className="space-y-3" ref={ctaRef}>
              {/* Primärer CTA: Nachricht senden */}
              {isCommunity && (
                <div className="p-4 rounded-lg border border-fp-cyan/30 bg-fp-cyan/10 text-sm text-fp-silver">
                  <p className="font-semibold text-fp-cyan">🌍 Öffentlicher Community-Drehort</p>
                  <p className="mt-1 text-fp-silver/80">Du brauchst keine Anfrage und keine Buchung. Beachte die Regeln unter „Zum Drehort“ und prüfe vor dem Dreh die Quelle. In Projekten gilt der Ort sofort als gesichert.</p>
                  <p className="mt-1 text-fp-silver/60">Warst du dort? Bewerte den Ort unten, damit die Infos aktuell bleiben.</p>
                </div>
              )}
              {currentUser && !isOwner && !isCommunity && (
                <div className="w-full" ref={contactBtnRef}>
                  <ContactModal
                    recipientID={owner?.id}
                    recipientType="owner"
                    firstName={firstName}
                    lastName={lastName}
                    source="equipment"
                    equipmentId={id}
                    listingType={oneEquipment.listing_type}
                    intent={oneEquipment.intent}
                    buttonClassName="w-full flex items-center justify-center gap-2 rounded-lg bg-fp-magenta-200 px-8 py-3 text-center font-semibold text-white transition duration-200 hover:bg-fp-magenta/80 hover:shadow-[0_0_20px_rgba(255,0,110,0.4)]"
                    buttonText="Nachricht an Anbieter"
                    buttonIcon={<MessageSquare className="w-5 h-5" />}
                  />
                </div>
              )}

              {!noBooking && !bringListing && <ListingDiscounts equipmentId={id} />}

              {/* „Ich bringe es selbst mit“: Einladung statt Leihe; gesperrt („Wer darf anfragen“): Grund statt Knöpfe (2026-11-07) */}
              {canInvite && (
                <div className="w-full" ref={bookBtnRef}>
                  <BringAlongInvite equipment={oneEquipment} />
                </div>
              )}
              {role === 'user' && !isOwner && !noBooking && !ownerOnVacation && <RequestGateNotice gate={gate} />}

              {/* Direkt anfragen (ohne Cart) -- ergibt bei einem Gesuch keinen Sinn, da nichts zum Ausleihen da ist */}
              {canBook && (
                <div className="w-full" ref={bookBtnRef}>
                  <DirectBookingModal
                    equip_id={id}
                    oneEquipment={oneEquipment}
                    toggleModal={() => setIsDirectBookingOpen(!isDirectBookingOpen)}
                    isModalOpen={isDirectBookingOpen}
                  />
                </div>
              )}

              {/* Sekundärer CTA: Zu bestehender Anfrage hinzufügen */}
              <div className="flex flex-row gap-3">
                {canBook && (
                  <div className="flex-1">
                    <AddToCartModal equip_id={id} oneEquipment={oneEquipment} toggleModal={toggleModal} isModalOpen={isModalOpen}/>
                  </div>
                )}

                {/* Favorit-Button -- eigene Anzeige favorisieren ergibt ebenfalls keinen Sinn */}
                {role === 'user' && !isOwner && (
                  <button
                    type="button"
                    aria-label={isFavorited ? 'Aus Favoriten entfernen' : 'Als Favorit merken'}
                    aria-pressed={!!isFavorited}
                    className="rounded-lg w-12 h-12 bg-fp-dark-50 border border-fp-cyan/30 inline-flex items-center justify-center text-fp-silver hover:border-fp-cyan hover:shadow-[0_0_10px_rgba(0,217,255,0.3)] transition-all"
                    onClick={handleFavoriteSelection}
                  >
                    <svg fill={heartColor} strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" className="w-5 h-5" viewBox="0 0 24 24">
                      <path d="M20.84 4.61a5.5 5.5 0 00-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 00-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 000-7.78z"></path>
                    </svg>
                  </button>
                )}
              </div>

              {/* Sicherheits-Kasten dort, wo entschieden wird (2026-11-07) */}
              {!isOwner && !noBooking && <SafetyBox bringAlong={bringOnly} />}

              {/* Owner: vollständiges Aktions-Set statt Miet-CTAs -- Nutzerfeedback
                  2026-09-29: "Nachricht an Anbieter"/"Direkt anfragen" ergeben bei
                  der eigenen Anzeige keinen Sinn, was stattdessen: bearbeiten,
                  sperren (Zeitraum ODER unöffentlich stellen), duplizieren, zu
                  einem eigenen Projekt hinzufügen, löschen. */}
              {isOwner && !isGesuch && !bringListing && (
                <div className="rounded-lg border border-fp-amber/30 bg-fp-dark-50 p-3 text-sm">
                  <label className="flex items-start gap-2 cursor-pointer">
                    <input type="checkbox" checked={!!oneEquipment.instant_booking} className="mt-0.5 w-4 h-4 accent-fp-amber"
                      onChange={async (e) => {
                        const on = e.target.checked
                        const r = await fetch(`${apiUrl}equipment/${id}`, { method: 'PATCH', credentials: 'include',
                          headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') }, body: JSON.stringify({ instant_booking: on }) })
                        if (r.ok) setOneEquipment(prev => ({ ...prev, instant_booking: on }))
                        else toast.error(errorText(await r.json().catch(() => ({}))))
                      }} />
                    <span><strong className="text-fp-amber">⚡ Sofort buchen</strong> <span className="text-fp-silver/70">– Anfragen von Mitgliedern mit geprüftem Ausweis, mind. 3 abgeschlossenen Ausleihen und guter Zuverlässigkeit werden automatisch angenommen.</span></span>
                  </label>
                </div>
              )}
              {isOwner && <CalendarSyncBox equipmentId={id} />}
              {isOwner && (
                <>
                  {/* Private Einblicke -- Nutzerfeedback 2026-09-29: "mehr Einblick in ihre
                      eigenen Anzeigen". Nur fuer den/die Besitzer:in sichtbar (siehe
                      view_count-Redaktion im Backend), NICHT oeffentlich. */}
                  {oneEquipment.owner_insights && (
                    <div className="grid grid-cols-3 gap-2 text-center">
                      <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 py-2.5">
                        <div className="flex items-center justify-center gap-1.5 text-fp-cyan"><Eye className="w-4 h-4" /><span className="text-lg font-bold">{oneEquipment.owner_insights.view_count}</span></div>
                        <p className="text-fp-silver/60 text-[11px] mt-0.5">Aufrufe</p>
                      </div>
                      <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 py-2.5">
                        <div className="flex items-center justify-center gap-1.5 text-fp-magenta-50"><Heart className="w-4 h-4" /><span className="text-lg font-bold">{oneEquipment.owner_insights.favorite_count}</span></div>
                        <p className="text-fp-silver/60 text-[11px] mt-0.5">Favoriten</p>
                      </div>
                      <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 py-2.5">
                        <div className="flex items-center justify-center gap-1.5 text-fp-amber"><Send className="w-4 h-4" /><span className="text-lg font-bold">{oneEquipment.owner_insights.request_count}</span></div>
                        <p className="text-fp-silver/60 text-[11px] mt-0.5">Anfragen</p>
                      </div>
                    </div>
                  )}

                  <button
                    className="w-full flex items-center justify-center gap-2 rounded-lg bg-fp-amber px-8 py-3 text-center font-semibold text-fp-dark transition duration-200 hover:bg-fp-cyan hover:shadow-[0_0_15px_rgba(0,217,255,0.4)]"
                    onClick={handleEditNavigation}
                  >
                    Anzeige bearbeiten
                  </button>

                  <div className="grid grid-cols-2 gap-2">
                    <button
                      className="flex items-center justify-center gap-2 rounded-lg border border-fp-cyan/40 px-4 py-2.5 text-center text-sm font-medium text-fp-cyan transition-colors hover:bg-fp-cyan/10"
                      onClick={() => setShowBlockedDates(v => !v)}
                    >
                      <CalendarOff className="w-4 h-4" /> Sperren
                    </button>
                    <button
                      className="flex items-center justify-center gap-2 rounded-lg border border-fp-cyan/40 px-4 py-2.5 text-center text-sm font-medium text-fp-cyan transition-colors hover:bg-fp-cyan/10 disabled:opacity-50"
                      onClick={handleTogglePublished}
                      disabled={publishSaving}
                    >
                      {oneEquipment.is_active ? <><EyeOff className="w-4 h-4" /> Unveröffentlichen</> : <><Eye className="w-4 h-4" /> Veröffentlichen</>}
                    </button>
                    <button
                      className="flex items-center justify-center gap-2 rounded-lg border border-fp-cyan/40 px-4 py-2.5 text-center text-sm font-medium text-fp-cyan transition-colors hover:bg-fp-cyan/10"
                      onClick={handleDuplicate}
                    >
                      <Copy className="w-4 h-4" /> Duplizieren
                    </button>
                    <button
                      className="flex items-center justify-center gap-2 rounded-lg border border-fp-cyan/40 px-4 py-2.5 text-center text-sm font-medium text-fp-cyan transition-colors hover:bg-fp-cyan/10"
                      onClick={openAddToProject}
                    >
                      <FolderPlus className="w-4 h-4" /> Zu Projekt
                    </button>
                    <button type="button" onClick={togglePin} aria-pressed={!!oneEquipment.pinned_at}
                      title="Ganz oben in deinem Profil zeigen (eine Anzeige je Profil)"
                      className={`flex items-center justify-center gap-2 rounded-lg border px-4 py-2.5 text-center text-sm font-medium transition-colors ${oneEquipment.pinned_at ? 'border-fp-amber/60 bg-fp-amber/15 text-fp-amber' : 'border-fp-cyan/40 text-fp-cyan hover:bg-fp-cyan/10'}`}>
                      📌 {oneEquipment.pinned_at ? 'Angeheftet' : 'Im Profil anheften'}
                    </button>
                    <button type="button" onClick={bump} disabled={!oneEquipment.is_active || !!nextBump}
                      title={nextBump ? `Wieder möglich ab ${nextBump.toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}` : 'In Entdecken wieder ganz oben zeigen'}
                      className="flex items-center justify-center gap-2 rounded-lg border border-fp-cyan/40 px-4 py-2.5 text-center text-sm font-medium text-fp-cyan transition-colors hover:bg-fp-cyan/10 disabled:opacity-50 disabled:cursor-not-allowed">
                      ⬆ {nextBump ? `Hochschieben ab ${nextBump.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })}` : 'Hochschieben'}
                    </button>
                  </div>

                  {showBlockedDates && (
                    <BlockedDatesManager equipmentId={oneEquipment.id} />
                  )}

                  <button
                    className="w-full flex items-center justify-center gap-2 rounded-lg border border-fp-magenta/40 px-4 py-2.5 text-center text-sm font-medium text-fp-magenta-50 transition-colors hover:bg-fp-magenta/10"
                    onClick={() => setShowDeleteConfirm(true)}
                  >
                    <Trash2 className="w-4 h-4" /> Löschen
                  </button>

                  {showAddToProject && (
                    <div className="fixed inset-0 bg-fp-dark/80 z-50 flex items-center justify-center p-4" onClick={() => setShowAddToProject(false)}>
                      <div className="bg-fp-dark-50 border border-fp-cyan/30 rounded-lg p-6 max-w-sm w-full" onClick={e => e.stopPropagation()}>
                        <h3 className="text-lg font-semibold text-fp-silver mb-4">Zu welchem Projekt hinzufügen?</h3>
                        {myProjects === null ? (
                          <p className="text-fp-silver/60 text-sm">Lädt…</p>
                        ) : myProjects.length === 0 ? (
                          <p className="text-fp-silver/60 text-sm">Du hast noch kein Projekt, in dem du Inhalte bearbeiten darfst.</p>
                        ) : (
                          <div className="max-h-60 overflow-y-auto space-y-1.5 mb-4">
                            {myProjects.map(p => (
                              <button
                                key={p.id}
                                onClick={() => handleAddToProject(p.id)}
                                className="w-full text-left px-3 py-2 rounded-lg text-sm text-fp-silver hover:bg-fp-cyan/10 transition-colors border border-fp-cyan/10"
                              >
                                {p.title || p.name}
                              </button>
                            ))}
                          </div>
                        )}
                        <button onClick={() => setShowAddToProject(false)} className="w-full px-4 py-2 bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors">
                          Abbrechen
                        </button>
                      </div>
                    </div>
                  )}

                  {showDeleteConfirm && (
                    <div className="fixed inset-0 bg-fp-dark/80 z-50 flex items-center justify-center p-4" onClick={() => setShowDeleteConfirm(false)}>
                      <div className="bg-fp-dark-50 border border-fp-cyan/30 rounded-lg p-6 max-w-sm w-full" onClick={e => e.stopPropagation()}>
                        <h3 className="text-lg font-semibold text-fp-silver mb-2">Anzeige löschen?</h3>
                        <p className="text-fp-silver/70 mb-6">Das kann nicht rückgängig gemacht werden.</p>
                        <div className="flex gap-3">
                          <button onClick={() => setShowDeleteConfirm(false)} className="flex-1 px-4 py-2 bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors">
                            Abbrechen
                          </button>
                          <button onClick={handleDeleteFromDisplay} className="flex-1 px-4 py-2 bg-fp-magenta-200 text-white rounded-lg hover:bg-fp-magenta/80 transition-colors">
                            Löschen
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </>
              )}

              {/* Nicht eingeloggt */}
              {!currentUser && (
                <button
                  onClick={() => navigate('/login', { state: loginState() })}
                  className="w-full flex items-center justify-center gap-2 rounded-lg bg-fp-amber px-8 py-3 text-center font-semibold text-fp-dark transition duration-200 hover:bg-fp-cyan"
                >
                  Einloggen zum Kontaktieren
                </button>
              )}

              {/* Anzeige melden - nur für eingeloggte Nutzer die nicht der Owner sind */}
              {currentUser && !isOwner && (
                <button
                  onClick={() => setShowReportModal(true)}
                  className="w-full flex items-center justify-center gap-2 text-fp-silver/60 hover:text-fp-magenta-50 text-xs transition-colors py-1"
                >
                  <Flag className="w-3 h-3" />
                  Anzeige melden
                </button>
              )}
              {showReportModal && (
                <ReportModal
                  reportType="equipment"
                  targetId={parseInt(id)}
                  targetName={`${make} ${model} - ${name}`}
                  onClose={() => setShowReportModal(false)}
                />
              )}
            </div>

            {/* Passende Angebote zu diesem Gesuch -- einfacher Kategorie/Ort-Abgleich,
                kein KI-Matching (siehe CREWKIT_CORE.md, "Gesuche") */}
            {isGesuch && matches.length > 0 && (
              <div className="mt-6 pt-6 border-t border-fp-cyan/20">
                <p className="text-sm font-medium text-fp-silver/60 mb-3">Das könnte passen</p>
                <div className="space-y-2">
                  {matches.map(m => (
                    <Link
                      key={m.id}
                      to={`/equipment/${m.id}`}
                      onClick={() => window.scrollTo(0, 0)}
                      className="flex items-center gap-3 p-3 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 cursor-pointer hover:border-fp-cyan/50 transition-colors"
                    >
                      <div className="w-12 h-12 rounded-md bg-fp-dark-100 overflow-hidden flex-shrink-0 flex items-center justify-center">
                        {m.equipment_image ? (
                          <img alt={m.name} className="w-full h-full object-cover" {...imgProps(m.equipment_image, SIZES.thumb)} />
                        ) : (
                          <PixelIcon name={symbolFuer(m.listing_type, m.type)} scale={2} klassik={<span className="text-fp-silver/20 text-lg">📷</span>} />
                        )}
                      </div>
                      <div className="min-w-0">
                        <p className="text-fp-silver text-sm font-medium truncate">{m.model || m.name}</p>
                        <p className="text-fp-silver/60 text-xs truncate">{m.city || m.state}</p>
                      </div>
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Equipment-Bild + Galerie -- Handy/Tablet (2026-10-17): Bild OBEN statt unter den Knoepfen; ohne Foto
              nur ein schmaler Streifen statt eines leeren 320-px-Kastens. Ab lg wie vorher rechts daneben. */}
          <div className="lg:w-1/2 w-full lg:py-6 mb-4 lg:mb-0 order-first lg:order-none">
            <div className={`relative ${(selectedImage || equipment_image) ? 'h-56 sm:h-80' : 'h-16 sm:h-80'} lg:h-96`}>
              {(selectedImage || equipment_image) ? (
                <img
                  key={selectedImage || equipment_image}
                  alt={`${make} ${model}`}
                  className="w-full h-full object-cover object-center rounded-lg border border-fp-cyan/20"
                  {...imgProps(selectedImage || equipment_image, SIZES.detail, { lazy: false, onError: (e) => { e.target.style.display = 'none' } })}
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center bg-fp-dark-100 rounded-lg border border-fp-cyan/20">
                  <><PixelBild name={symbolFuer(oneEquipment?.listing_type, oneEquipment?.type)} scale={2} className="sm:hidden" klassik={<Camera className="w-8 h-8 sm:w-16 sm:h-16 text-fp-silver/20" />} /><PixelBild name={symbolFuer(oneEquipment?.listing_type, oneEquipment?.type)} scale={8} className="hidden sm:inline-grid" /></>
                </div>
              )}
            </div>
            {/* Thumbnails – das Hauptbild steht bei Community-Orten auch in images; nicht doppelt zeigen */}
            {extraImages.length > 0 && (
              <div className="flex gap-2 mt-3 overflow-x-auto pb-1">
                <button
                  onClick={() => setSelectedImage(null)}
                  className={`flex-none w-16 h-16 rounded-md overflow-hidden border-2 transition-colors ${!selectedImage ? 'border-fp-cyan' : 'border-fp-cyan/20 hover:border-fp-cyan/50'}`}
                >
                  <img alt="Hauptbild" className="w-full h-full object-cover" {...imgProps(equipment_image, SIZES.thumb, { onError: (e) => { e.target.style.display = 'none' } })} />
                </button>
                {extraImages.map((img) => (
                  <button
                    key={img.id}
                    onClick={() => setSelectedImage(img.imageURL)}
                    className={`flex-none w-16 h-16 rounded-md overflow-hidden border-2 transition-colors ${selectedImage === img.imageURL ? 'border-fp-cyan' : 'border-fp-cyan/20 hover:border-fp-cyan/50'}`}
                  >
                    <img alt="Weiteres Bild" className="w-full h-full object-cover" {...imgProps(img.imageURL, SIZES.thumb, { onError: (e) => { e.target.style.display = 'none' } })} />
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Passt dazu (2026-10-20): nur bei Equipment-Angeboten */}
        {!placeMode && !isGesuch && !isOwner && <RelatedListings equipmentId={id} />}

        {/* Karte */}
        {/* Pin oder Bereich entscheidet der Server (map_mode, core/place_details.public_view, 2026-10-07).
            Community-Drehorte: immer genauer Pin, auch ohne Login. Bei Orten gibt es keinen Aktionsradius. */}
        {(currentUser || isCommunity) ? (
          <EquipmentMap location={equipmentLocation} userDisplayHeight={280} userDisplayZoom={isCommunity ? 15 : 14}
            isLocationPublic={oneEquipment.map_mode === 'pin'} forcePin={isCommunity}
            lat={oneEquipment.latitude ?? null} lon={oneEquipment.longitude ?? null}
            activeRadius={placeMode ? 0 : (owner?.active_radius || 0)}/>
        ) : (
          <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-8 text-center">
            <MapPin className="w-12 h-12 text-fp-cyan/50 mx-auto mb-3" />
            <p className="text-fp-silver/70">
              Melde dich an, um den genauen Standort auf der Karte zu sehen
            </p>
          </div>
        )}

        {/* Drehort-Review-Panel */}
        {oneEquipment.listing_type === 'location' && (
          <LocationReviewPanel equipmentId={id} />
        )}

        {/* Community-Ort gemeinsam pflegen (Vorschläge + Prüfung, 2026-10-06) */}
        {isCommunity && <CommunityEditPanel equipment={{ ...oneEquipment, id: Number(id) }} loggedIn={!!currentUser} />}

        {/* Community-Übergabe für Drehorte: nur als Vorschlag, Admin prüft (2026-10-19) */}
        {isOwner && oneEquipment.listing_type === 'location' && !oneEquipment.is_community_owned && (
          <CommunityProposeBox equipment={{ ...oneEquipment, id: Number(id) }} onChange={(patch) => setOneEquipment(prev => ({ ...prev, ...patch }))} />
        )}
      </div>
      {/* Platz, damit die feste Leiste nichts verdeckt */}
      {showStickyBar && <div className="md:hidden h-16" aria-hidden="true" />}
    </section>
    {showStickyBar && !ctaInView && (
      <div className="ck-sticky-bar md:hidden fixed inset-x-0 z-30 bottom-[calc(56px+env(safe-area-inset-bottom))] border-t border-fp-cyan/20 bg-fp-dark/95 backdrop-blur px-3 py-2 flex gap-2">
        {!currentUser ? (
          <button type="button" onClick={() => navigate('/login', { state: loginState() })}
            className="flex-1 h-11 rounded-lg bg-fp-amber text-fp-dark text-sm font-semibold">
            Einloggen zum Anfragen
          </button>
        ) : <>
          {canMessage && (
            <button type="button" onClick={() => clickReal(contactBtnRef)}
              className={`${(canBook || canInvite) ? 'flex-1' : 'flex-[2]'} h-11 inline-flex items-center justify-center gap-1.5 rounded-lg border border-fp-magenta/60 text-fp-magenta-50 text-sm font-semibold`}>
              <MessageSquare className="w-4 h-4" /> Nachricht
            </button>
          )}
          {(canBook || canInvite) && (
            <button type="button" onClick={() => clickReal(bookBtnRef)}
              className="flex-[1.4] h-11 inline-flex items-center justify-center gap-1.5 rounded-lg bg-fp-cyan text-fp-dark text-sm font-semibold">
              {canInvite ? 'Einladen' : 'Anfragen'}
            </button>
          )}
        </>}
      </div>
    )}
  </>
  )
}

export default EquipmentDisplay;