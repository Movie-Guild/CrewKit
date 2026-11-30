import React from 'react'
import { AdminVerifyButton, VerifiedBadge } from '../components/ListingExtras'
import { useContext, useEffect, useState } from 'react'
import { Navigate, useParams, useNavigate } from 'react-router'
import CommunityProfile from './CommunityProfile'
import EquipmentMap from '../MapComponents/EquipmentMap'
import ContactModal from '../MessagingComponents/ContactModal'
import ProductCard from '../EquipmentComponents/ProductCard'
import BringsChip from '../EquipmentComponents/BringsChip'
import Reviews from '../ReviewComponents/Reviews'
import RatingBadge from '../ReviewComponents/RatingBadge'
import AppScoreBadge from '../UserComponents/AppScoreBadge'
import { UserSessionContext } from '../UserComponents/SessionContext'
import ApiUrlContext from '../Api'
import LoadingPage from '../ExtraPageComponents/LoadingPage'
import { Heart, Flag, User, Mail, Phone } from 'lucide-react'
import PixelIcon from '../design/PixelIcon'
import { toast } from 'react-toastify'
import ReportModal from '../ReportComponents/ReportModal'
import OwnContactOverview from '../UserComponents/OwnContactOverview'
import CollaborationPanel from '../UserComponents/CollaborationPanel'
import MyCollaborations from '../UserComponents/MyCollaborations'
import WorkStats from '../UserComponents/WorkStats'
import ReliabilityChips from '../RentalComponents/ReliabilityChips'
import GuildBadges from '../UserComponents/GuildBadges'
import MobileSection from '../components/MobileSection'
import { getCookie } from '../utils/apiRequest'
import { availabilityText } from '../data/availability';
import { loginState } from '../utils/links'
import { imgProps, SIZES } from '../utils/images';
import InactiveNotice from '../components/InactiveNotice';

function OwnerDisplay({fromOwnerDash, setFromOwnerDash}) {
  const [owner, setOwner] = useState({})
  const { currentUser, role, checkSession } = UserSessionContext()
  const { firstName, lastName, state, city, postal_code, bio, profession, profileImage, active_radius, location_public } = owner
  const [isFavorited, setIsFavorited] = useState(false)
  const [loading, setLoading] = useState(true)
  // 404 = das Anbieter-Konto gibt es nicht (mehr) oder es ist fuer dich nicht sichtbar: Hinweis statt leerer Huelle mit Knoepfen
  const [missing, setMissing] = useState(false)
  const [userReviews, setUserReviews] = useState([])
  const [showReportModal, setShowReportModal] = useState(false)

  // Nur vorhandene Teile -- die PLZ ist je nach Sichtbarkeits-Einstellung geschwärzt (war dann "null")
  const ownerLocation = [city, [state, postal_code].filter(Boolean).join(' ')].filter(Boolean).join(', ')

  const { id } = useParams()
  const apiUrl = useContext(ApiUrlContext)
  const navigate = useNavigate();

  // Helper function to get CSRF token

  // Load owner profile
  useEffect(() => {
    setMissing(false)
    fetch(`${apiUrl}equipment_owner/${id}`, {
      credentials: 'include'
    })
      .then((resp) => {
        if (resp.status === 404) setMissing(true)
        if (!resp.ok) throw new Error('Failed to load profile')
        return resp.json()
      })
      .then((data) => {
        setOwner(data)
        setLoading(false)
      })
      .catch(err => {
        console.error('Error loading profile:', err)
        setLoading(false)
      })
  }, [apiUrl, id])

  // Anonyme Besucher duerfen dieses Profil nicht sehen (Privacy) -- PeopleList.jsx
  // leitet den Klick schon vorher auf /login um, dieser Guard schliesst die
  // Luecke fuer alle ANDEREN Wege hierher (z.B. ueber eine Equipment-Anzeige,
  // wo bisher Name/Bio/Equipmentliste ungeschuetzt sichtbar waren).
  useEffect(() => {
    if (currentUser === null) {
      navigate('/login', { state: loginState() })
    }
  }, [currentUser, navigate])

  // Check favorite status when currentUser changes
  useEffect(() => {
    if (currentUser && role === 'user') {
      const favoriteStatus = currentUser?.user_favorite?.some(
        favorite => favorite.owner_id === parseInt(id, 10)
      )
      setIsFavorited(favoriteStatus || false)
    }
  }, [currentUser, id, role])

  // Handle favorite toggle - only for users favoriting owners
  const handleFavoriteSelection = async () => {
    if (!currentUser || role !== 'user') {
      toast.info('Bitte melde dich an, um Favoriten zu speichern')
      return
    }

    const method = !isFavorited ? "POST" : "DELETE"
    const url = !isFavorited
      ? `${apiUrl}user/${currentUser.id}/favorite/owner/${id}`
      : `${apiUrl}remove/user/${currentUser.id}/favorite/owner/${id}`

    try {
      const resp = await fetch(url, {
        method: method,
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-TOKEN": getCookie('csrf_access_token')
        },
        credentials: 'include',
        body: JSON.stringify({ "user_id": currentUser.id, "owner_id": id })
      })

      if (!resp.ok) {
        throw new Error("Favorite failed")
      }

      // Toggle favorite state
      setIsFavorited(!isFavorited)

      // Show feedback
      if (!isFavorited) {
        toast.success(`${firstName} wurde zu deinen Favoriten hinzugefügt`)
      } else {
        toast.info(`${firstName} wurde aus deinen Favoriten entfernt`)
      }

      // Refresh session data
      await checkSession()
    } catch (error) {
      console.error('Error:', error)
      toast.error('Fehler beim Aktualisieren der Favoriten')
    }
  }

  const equipmentCards = owner.equipment?.map((item) => {
    return(  <div key={item.id} className="flex-none flex-grow flex-shrink-0 basis-1/3 space-x-4"> 
    <ProductCard key={item.id} id={item.id} name={item.name} model={item.model} make={item.make} state ={item.state } city={item.city} address={item.address} address_line_2={item.address_line_2} postal_code={item.postal_code}  item={item} equipment_image={item.equipment_image} showPinned/>
    </div>)
  
})

const displayAllEquipment = equipmentCards?.length > 0 ? equipmentCards : <div className="text-fp-silver/60 text-sm py-2">Keine Anzeigen vorhanden.</div>

// handleEquipmentDelete={handleEquipmentDelete} handleEditEquipment={handleEditEquipment}

    const navigateBackToDash = () => {
        setFromOwnerDash(!fromOwnerDash)
        navigate(`/dashboard`)
    }

    const navigateToLogin = () => {
        navigate(`/login`)
    }

    //-----------------------------------------------------------------
    // The portion below handled setting the owners reviews, did this because it makes the delete easier.
    useEffect(() => {
    // When component mounts, initialize userReviews
    setUserReviews(owner.review?.filter(review => review.reviewer_type === 'user'))
    }, [owner.review]) // Depend on owner.review

    // Handles immediately removing the the review a user removes.
    const handleReviewDelete = (deletedReviewId) => {
    // Update userReviews state
    setUserReviews(currentReviews => currentReviews.filter(review => review.id !== deletedReviewId));
    }
    //-----------------------------------------------------------------

    let userReviewsVar = userReviews?.map((item) => (
        <Reviews key={item.id} stars={item.review_stars} comment={item.review_comment} commentPrivate={item.comment_private} image={item.user.profileImage} firstName={item.user.firstName} lastName={item.user.lastName} profession={item.user.profession} onDelete={handleReviewDelete} reviewId={item.id} itemOwnerId={item.owner_id} itemUserId={item.user_id}/>
    ))
    
    const allUserReviews = userReviewsVar?.length > 0 ? userReviewsVar : <div className="text-fp-silver/60 text-sm py-2">Noch keine Bewertungen vorhanden.</div>

// Render loading page if display is still loading, oder solange der Login-
// Status noch unbekannt ist (currentUser === undefined) -- verhindert, dass
// das Profil kurz aufblitzt, bevor der Redirect fuer anonyme Besucher greift.
  if (loading || currentUser === undefined) {
    return <LoadingPage loadDetails="Profil" />
  }
  if (currentUser === null) {
    return null
  }
  if (missing) {
    return (
      <section className="min-h-screen bg-fp-dark px-5 py-16">
        <div className="mx-auto max-w-md rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-8 text-center">
          <p className="text-4xl">🔎</p>
          <h1 className="ck-pixelschrift mt-3 text-xl font-semibold text-fp-silver">Anbieter:in nicht gefunden</h1>
          <p className="mt-2 text-sm text-fp-silver/70">Vielleicht hat die Person ihr Konto gelöscht, oder die Adresse stimmt nicht.</p>
          <button type="button" onClick={() => navigate('/equipment')} className="mt-5 rounded-lg bg-fp-cyan px-5 py-2.5 text-sm font-semibold text-fp-dark hover:bg-fp-amber">Zu den Anzeigen</button>
        </div>
      </section>
    )
  }
  // System-Konten sind keine Personen (2026-10-07, server/core/system_accounts.py):
  // Institution -> ihre eigene Seite, "CrewKit Community" -> Uebersicht der Community-Drehorte
  if (owner?.system_kind === 'org' && owner.org_slug) {
    return <Navigate to={`/org/${owner.org_slug}`} replace />
  }
  if (owner?.system_kind === 'community') {
    return <CommunityProfile owner={owner} />
  }

  // Eigenes Profil? Direkt als Anbieter:in -- ODER ueber den verknuepften Nutzer-Account
  // (dieselbe Person, siehe linked_user_id). Nie nur die nackte ID vergleichen:
  // Nutzer- und Anbieter-IDs ueberschneiden sich (Nutzer 3 != Anbieter 3).
  const isOwnOwnerAccount = Boolean(currentUser && role === 'owner' && currentUser.id === owner?.id)
  const isOwnProfile = isOwnOwnerAccount ||
    Boolean(currentUser && role === 'user' && owner?.linked_user_id && owner.linked_user_id === currentUser.id)

  return (

        // text-fp-silver: ohne Farbe waren Name, "Über mich" und "Mehr" schwarz auf Dunkelblau (B15, 2026-10-28)
        <div className="bg-fp-dark text-fp-silver">
        <div className="container mx-auto py-8">
            <div className="grid grid-cols-4 sm:grid-cols-12 gap-6 px-4">
                <div className="col-span-4 sm:col-span-3">
                    <div className="bg-fp-dark-50 shadow rounded-lg p-6">
                        <div className="flex flex-col items-center">
                            {profileImage ? (
                              <img {...imgProps(profileImage, SIZES.avatar)} className="w-32 h-32 bg-fp-dark-100 rounded-full mb-4 shrink-0 object-cover" alt={`${firstName} ${lastName}`} onError={(e) => { e.target.style.display = 'none' }} />
                            ) : (
                              <div className="w-32 h-32 bg-fp-dark-100 rounded-full mb-4 flex items-center justify-center">
                                <PixelIcon name="crew" scale={3} klassik={<User className="w-12 h-12 text-fp-cyan/30" />} />
                              </div>
                            )}
                            <h1 className="text-xl font-bold"> {firstName} {lastName}</h1>
                            <div className="mt-1 flex flex-wrap justify-center gap-2">
                              <VerifiedBadge verification={owner?.verification} />
                              {role === 'admin' && <AdminVerifyButton person={{ type: 'owner', id: owner?.id }} />}
                            </div>
                            <p className="text-fp-silver/70">{profession}</p>
                            {!isOwnProfile && <InactiveNotice months={owner?.inactive_months} variant="banner" className="mt-3 w-full text-left" />}
                            {availabilityText(owner) && <p className="mt-1 text-sm text-fp-silver/80">📅 Verfügbar: {availabilityText(owner)}</p>}
                            <div className="mt-3">
                              <RatingBadge targetId={id} targetRole="owner" />
                            </div>
                            <div className="mt-2">
                              <AppScoreBadge userId={id} role="owner" />
                            </div>
                            {/* Statistik (alle Profile) + Kollaborateur-Abzeichen/-Knopf (nur fremde Profile) */}
                            <div className="w-full flex flex-col items-center text-center">
                              <WorkStats stats={owner.work_stats} isOwn={isOwnProfile} />
                              {/* Zuverlässigkeit als Ausleih-Partner:in -- nur für angemeldete Mitglieder (2026-10-05) */}
                              {currentUser && (
                                <div className="mt-3 w-full text-left"><ReliabilityChips kind="owner" id={id} as="both" /></div>
                              )}
                              {currentUser && !isOwnProfile && (
                                <CollaborationPanel kind="owner" id={id} name={firstName} />
                              )}
                            </div>
                            {/* Gilden-Abzeichen (server/core/badges.py) */}
                            {/* Handy (2026-10-17): Abzeichen und eigene Kontaktdaten einklappbar (zusammen ~1.700 px) */}
                            <MobileSection title="Abzeichen" summary={owner.guild?.badges ? `${owner.guild.badges.filter(b => b.rank > 0).length} von ${owner.guild.badges.length} Gilden` : 'Gilden-Abzeichen'} className="mt-4 w-full text-left">
                            <div className="mt-4 w-full text-left">
                              <GuildBadges guild={owner.guild} isOwn={isOwnProfile} name={firstName} />
                            </div>
                            </MobileSection>
                            {/* Kontaktdaten: auf dem eigenen Profil alles mit "wer sieht was?"-Etikett,
                                sonst nur, was das Backend fuer diesen Betrachter freigegeben hat
                                (vorher zeigte diese Seite E-Mail/Telefon gar nicht an). */}
                            {isOwnProfile ? (
                              <MobileSection title="Deine Kontaktdaten" summary="Wer sieht was?" className="mt-3 w-full text-left">
                              <div className="w-full"><OwnContactOverview person={owner} canEdit={isOwnOwnerAccount} /></div>
                              </MobileSection>
                            ) : (owner.email || owner.phone) && (
                              <div className="mt-3 flex flex-col items-center gap-1 text-sm text-fp-silver/70 break-all">
                                {owner.email && <span className="flex items-center gap-1"><Mail className="w-4 h-4 flex-shrink-0" />{owner.email}</span>}
                                {owner.phone && <span className="flex items-center gap-1"><Phone className="w-4 h-4 flex-shrink-0" />{owner.phone}</span>}
                              </div>
                            )}
                            <div className="mt-6 flex flex-wrap gap-4 justify-center">
                                {isOwnProfile ? null :
                                (role === 'user' || role === 'owner') ?
                                <ContactModal recipientID={id} recipientType="owner" firstName={firstName} lastName={lastName} source="profile"/> 
                                :
                                
                                <button type="button"
                                className="bg-fp-dark-100 hover:bg-fp-dark-50 text-fp-silver py-2 px-4 rounded cursor-pointer"
                                onClick={navigateToLogin}>
                                Anmelden zum Kontaktieren
                                </button>
                                }
                                
                                {/* <ContactModal recipientID={id}/> */}
                                {/* <span className="bg-fp-dark-100 hover:bg-fp-dark-50 text-fp-silver py-2 px-4 rounded"> {website} </span> */}
                                {/* Favorite Button - only for logged-in users viewing other owners */}
                                {currentUser && role === 'user' && !isOwnProfile && (
                                  <button
                                    onClick={handleFavoriteSelection}
                                    className={`rounded-full w-10 h-10 p-0 border-0 inline-flex items-center justify-center ml-4 transition-all ${
                                      isFavorited
                                        ? 'bg-fp-magenta-200 text-fp-dark'
                                        : 'bg-fp-cyan hover:bg-fp-magenta-200 text-fp-dark hover:text-white'
                                    }`}
                                    title={isFavorited ? 'Aus Favoriten entfernen' : 'Zu Favoriten hinzufügen'}
                                  >
                                    <Heart className={`w-5 h-5 ${isFavorited ? 'fill-current' : ''}`} />
                                  </button>
                                )}
                            </div>
                            {/* Person melden */}
                            {currentUser && !isOwnProfile && (
                              <>
                                <button
                                  onClick={() => setShowReportModal(true)}
                                  className="flex items-center gap-1 text-fp-silver/55 hover:text-fp-magenta-50 text-xs transition-colors mt-3"
                                >
                                  <Flag className="w-3 h-3" />
                                  Person melden
                                </button>
                                {showReportModal && (
                                  <ReportModal
                                    reportType="person"
                                    targetId={{ ownerId: parseInt(id) }}
                                    targetName={`${firstName} ${lastName}`}
                                    onClose={() => setShowReportModal(false)}
                                  />
                                )}
                              </>
                            )}
                        </div>
                        <hr className="my-6 border-t border-fp-cyan/20"/>
                        <div className="flex flex-col">
                            <span className="text-fp-silver/70 text-center uppercase font-bold tracking-wider mb-2">Du findest mich hier</span>
                            {/* although it says equipmentMap, this map is really universal, so name may be prone to CHANGE */}
                            {/* 2026-09-27 KRITISCH gefunden: die Karte lief bisher komplett OHNE
                                Login-Schranke und OHNE isLocationPublic/activeRadius -- jede*r,
                                auch nicht eingeloggt, sah einen Kartenausschnitt zur Postleitzahl-
                                Gegend dieser Person. Gleiches Muster wie bei der Equipment-Karte
                                (ProductDisplay.jsx) jetzt auch hier: Karte nur fuer eingeloggte
                                Nutzer:innen, UND respektiert jetzt tatsaechlich die eigene
                                Sichtbarkeits-Einstellung (location_public/active_radius) statt
                                sie stillschweigend zu ignorieren. */}
                            <div className="w-full">
                            {currentUser ? (
                                <EquipmentMap location={ownerLocation} userDisplayHeight={200} userDisplayZoom={12} isLocationPublic={location_public || false} activeRadius={active_radius || 0}/>
                            ) : (
                                <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6 text-center">
                                    <p className="text-fp-silver/70 text-sm">Melde dich an, um den ungefähren Standort auf der Karte zu sehen</p>
                                </div>
                            )}
                            </div>

                        </div>
                    </div>
                </div>

                {/* --- Right hand side content --- */}
                <div className="col-span-4 sm:col-span-9">
                    <div className="bg-fp-dark-50 shadow rounded-lg p-6">
                        <h2 className="ck-pixelschrift text-xl font-bold mb-4">Über mich</h2>
                        <p className="text-fp-silver"> {bio}
                        </p>


                        {/* social media links  */}


                        {/* Skills & Kompetenzen Section */}
                        {owner?.owner_skills && owner.owner_skills.length > 0 && (
                            <div className="mb-8">
                                <h2 className="text-xl font-bold mb-4 flex items-center gap-2">
                                    <svg className="w-6 h-6 text-fp-cyan" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                                    </svg>
                                    Skills & Kompetenzen
                                </h2>
                                <div className="flex flex-wrap gap-2">
                                    {owner.owner_skills.map((ownerSkill) => (
                                        <div
                                            key={ownerSkill.id}
                                            className="bg-fp-dark-100 border border-fp-cyan/30 rounded-lg px-4 py-2 hover:border-fp-cyan hover:bg-fp-dark-50 transition-all"
                                        >
                                            <span className="text-fp-silver font-medium text-sm">
                                                {ownerSkill.skill?.name}
                                            </span>
                                        </div>
                                    ))}
                                </div>
                            </div>
                        )}

                        {/* can possibly include the individuals featured equipment here, replacing the resume styled format */}
                        <h2 className="ck-pixelschrift text-xl font-bold mt-6 mb-4"> Mehr </h2>
                        <div className="mb-6">
                            <div className="flex justify-between">
                                {/* angeheftete Anzeige steht vorn (Server sortiert, Abzeichen "Angeheftet") */}
                                <span className="text-fp-silver/70 font-bold">Anzeigen</span>
                            </div>
                            <BringsChip items={owner.equipment} className="mt-2" />
                            <div className="flex overflow-x-auto space-x-4 py-4">
                            {displayAllEquipment}
                            </div>
                        </div>


                        <div className="mb-6">
                            
                        </div>
                        {/* px-5 md:px-10  */}
                        <div className="mx-auto w-full max-w-7xl py-16 md:py-24 lg:py-32">
                        <div className="flex justify-between">
                                <span className="text-fp-silver/70 font-bold mb-4">Bewertungen</span>
                        </div>
                            <div className="mb-6 grid grid-cols-1 gap-5 sm:grid-cols-2 md:grid-cols-2 md:mb-16">
                        {allUserReviews}
                            </div>
                        </div>
                        {/* Eigene Kollaborateure + offene Anfragen */}
                        {isOwnProfile && (
                          <div className="mb-6"><MyCollaborations /></div>
                        )}
                        {/* Debug-Log: nur noch in „Profil bearbeiten“ (28.11.2026, ein Hinweis an einer Stelle) */}

                        {fromOwnerDash === true &&
                        <div className="ml-auto flex items-center px-6 lg:ml-0 lg:p-0">
                            <button className="inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap rounded-lg bg-fp-amber px-5 text-sm font-semibold text-fp-dark transition duration-200 hover:bg-fp-cyan"  onClick={navigateBackToDash}>
                            Zurück zum Dashboard
                            </button>
                        </div>}
                        
                    </div>
                    
                </div>

                {/* --- right hand side content --- */}

            </div>
        </div>

    </div>

  )
}

export default OwnerDisplay
