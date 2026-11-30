import React, { useContext, useState, useEffect } from 'react';
import { AdminVerifyButton, VerifiedBadge } from '../components/ListingExtras';
import ApiUrlContext from '../Api';
import Reviews from '../ReviewComponents/Reviews';
import EquipmentMap from '../MapComponents/EquipmentMap';
import Avatar from '../components/Avatar';
import { UserSessionContext } from './SessionContext';
import { useParams, useNavigate } from 'react-router';
import LoadingPage from '../ExtraPageComponents/LoadingPage';
import SkillsSelector from './SkillsSelector';
import AppScoreBadge from './AppScoreBadge';
import RatingBadge from '../ReviewComponents/RatingBadge';
import { Heart, MapPin, Mail, Phone as PhoneIcon, Briefcase, Flag } from 'lucide-react';
import { toast } from 'react-toastify';
import ReportModal from '../ReportComponents/ReportModal';
import ContactModal from '../MessagingComponents/ContactModal';
import ProductCard from '../EquipmentComponents/ProductCard';
import BringsChip from '../EquipmentComponents/BringsChip';
import OwnContactOverview from './OwnContactOverview';
import CollaborationPanel from './CollaborationPanel';
import MyCollaborations from './MyCollaborations';
import WorkStats from './WorkStats';
import ReliabilityChips from '../RentalComponents/ReliabilityChips'
import GuildBadges from './GuildBadges';
import MobileSection from '../components/MobileSection'
import { getCookie } from '../utils/apiRequest'
import { availabilityText } from '../data/availability';
import { loginState } from '../utils/links'
import InactiveNotice from '../components/InactiveNotice'


function UserProfile({fromOwnerDash, setFromOwnerDash}) {
  const { currentUser, role, checkSession } = UserSessionContext()
  const apiUrl = useContext(ApiUrlContext)

  const [userProfile, setUserProfile] = useState({})
  const [isFavorited, setIsFavorited] = useState(false)
  const [loading, setLoading] = useState(true)
  // 404 = die Person gibt es nicht (mehr) oder sie ist fuer dich nicht sichtbar (geloescht, Adresse nie bestaetigt): Hinweis statt leerer Huelle mit Knoepfen
  const [missing, setMissing] = useState(false)
  const [showReportModal, setShowReportModal] = useState(false)
  const [ownerReviews, setOwnerReviews] = useState([])
  // 2026-09-28: Shadow-Owner-Vereinheitlichung -- wenn diese Person zusaetzlich
  // einen verknuepften Anbieter-Account hat (siehe linked_owner_id, gesetzt von
  // attach_linked_account_ids in app.py), zeigt dieses EINE Profil auch deren
  // Equipment-Anzeigen mit, statt auf ein getrenntes Owner-Profil verweisen zu
  // muessen -- sonst waere der Klick auf den Namen von einer Equipment-
  // Anzeige aus ein Rueckschritt (Anzeige nicht mehr sichtbar).
  const [linkedOwnerData, setLinkedOwnerData] = useState(null)
  const navigate = useNavigate();
  const { id } = useParams()

  // Helper function to get CSRF token

  // Load user profile data
  useEffect(() => {
    setMissing(false)
    fetch(`${apiUrl}user/${id}`, {
      credentials: 'include'
    })
      .then((resp) => {
        if (resp.status === 404) setMissing(true)
        if (!resp.ok) throw new Error('Failed to load profile')
        return resp.json()
      })
      .then((data) => {
        setUserProfile(data)
        setLoading(false)
      })
      .catch(err => {
        console.error('Error loading profile:', err)
        setLoading(false)
      })
  }, [apiUrl, id])

  // Verknuepften Anbieter-Account nachladen (siehe linked_owner_id oben) --
  // eigener Effekt, weil die ID erst nach dem Haupt-Profil-Fetch bekannt ist.
  useEffect(() => {
    if (!userProfile.linked_owner_id) {
      setLinkedOwnerData(null)
      return
    }
    fetch(`${apiUrl}equipment_owner/${userProfile.linked_owner_id}`, { credentials: 'include' })
      .then(resp => resp.ok ? resp.json() : null)
      .then(data => setLinkedOwnerData(data))
      .catch(() => setLinkedOwnerData(null))
  }, [apiUrl, userProfile.linked_owner_id])

  // Anonyme Besucher duerfen dieses Profil nicht sehen (Privacy) -- PeopleList.jsx
  // leitet den Klick schon vorher auf /login um, dieser Guard schliesst die
  // Luecke fuer alle ANDEREN Wege hierher (z.B. ueber eine Equipment-Anzeige,
  // wo bisher Name/Bio/Skills ungeschuetzt sichtbar waren).
  useEffect(() => {
    if (currentUser === null) {
      navigate('/login', { state: loginState() })
    }
  }, [currentUser, navigate])

  // Kollaborateur-Status/-Abzeichen: seit 2026-10-01 in CollaborationPanel.jsx (manuelle
  // Verbindung + "Ihr habt bereits zusammengearbeitet") statt ueber Ausleihen.

  // Check favorite status when currentUser changes
  useEffect(() => {
    if (currentUser && role === 'owner') {
      const favoriteStatus = currentUser?.owner_favorite?.some(
        favorite => favorite.user_id === parseInt(id, 10)
      )
      setIsFavorited(favoriteStatus || false)
    }
  }, [currentUser, id, role])

  // Eigenes Profil? Direkt als Nutzer:in -- ODER ueber den verknuepften Anbieter-Account
  // (Shadow-Owner = dieselbe Person, siehe linked_owner_id). Nie nur die nackte ID
  // vergleichen: Nutzer- und Anbieter-IDs ueberschneiden sich (Anbieter 3 != Nutzer 3).
  const isOwnUserAccount = Boolean(currentUser && role === 'user' && currentUser.id === parseInt(id, 10))
  const isOwnProfile = isOwnUserAccount ||
    Boolean(currentUser && role === 'owner' && userProfile.linked_owner_id === currentUser.id)
  const source = isOwnUserAccount ? currentUser : userProfile

  const {
    email = '',
    firstName = '',
    lastName = '',
    state = '',
    city = '',
    postal_code = '',
    phone = '',
    profession = '',
    profileImage = '',
    bio = ''
  } = source || {}


  // Nur vorhandene Teile -- die PLZ ist je nach Sichtbarkeits-Einstellung geschwärzt (war dann "null")
  const userLocation = [city, [state, postal_code].filter(Boolean).join(' ')].filter(Boolean).join(', ')

  // Zahlen vom Server (2026-10-21): abgeschlossene Ausleihen (beide Rollen) und erhaltene Bewertungen. Vorher zählte
  // die Seite den alten Status 'both-accepted' bzw. Bewertungen in die falsche Richtung – bei fremden Profilen immer 0.
  const agreementCounter = userProfile?.rental_stats?.completed ?? 0

  useEffect(() => {
    setOwnerReviews(source.review?.filter(reviewSubmission => reviewSubmission.reviewer_type === 'owner') || [])
  }, [source.review])

  const handleReviewDelete = (deletedReviewId) => {
    setOwnerReviews(currentReviews => currentReviews.filter(review => review.id !== deletedReviewId));
  }

  // Handle favorite toggle - only for owners favoriting users
  const handleFavoriteSelection = async () => {
    if (!currentUser || role !== 'owner') {
      toast.info('Nur Anbieter können Nutzer favorisieren')
      return
    }

    const method = !isFavorited ? "POST" : "DELETE"
    const url = !isFavorited
      ? `${apiUrl}owner/${currentUser.id}/favorite/user/${id}`
      : `${apiUrl}remove/owner/${currentUser.id}/favorite/user/${id}`

    try {
      const resp = await fetch(url, {
        method: method,
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-TOKEN": getCookie('csrf_access_token')
        },
        credentials: 'include',
        body: JSON.stringify({ "owner_id": currentUser.id, "user_id": id })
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

  const navigateBackToDash = () => {
    setFromOwnerDash(!fromOwnerDash)
    navigate(`/dashboard`)
  }

  let allOwnerReviewsVar = ownerReviews?.map((item) => (
    <Reviews
      key={item.id}
      stars={item.review_stars}
      comment={item.review_comment}
      commentPrivate={item.comment_private}
      image={item.owner?.profileImage}
      firstName={item.owner?.firstName}
      lastName={item.owner?.lastName}
      profession={item.owner?.profession}
      onDelete={handleReviewDelete}
      reviewId={item.id}
      itemUserId={item.user_id}
      itemOwnerId={item.owner_id}
    />
  ))

  const allOwnerReviews = allOwnerReviewsVar?.length > 0
    ? allOwnerReviewsVar
    : <div className="text-fp-silver/60">Noch keine Bewertungen vorhanden.</div>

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
          <h1 className="ck-pixelschrift mt-3 text-xl font-semibold text-fp-silver">Person nicht gefunden</h1>
          <p className="mt-2 text-sm text-fp-silver/70">Vielleicht hat die Person ihr Konto gelöscht, oder die Adresse stimmt nicht.</p>
          <button type="button" onClick={() => navigate('/people')} className="mt-5 rounded-lg bg-fp-cyan px-5 py-2.5 text-sm font-semibold text-fp-dark hover:bg-fp-amber">Zur Crew-Liste</button>
        </div>
      </section>
    )
  }

  // Can this user favorite? Only owners can favorite users
  const canFavorite = currentUser && role === 'owner' && !isOwnProfile

  return (
    <div className="bg-fp-dark min-h-screen">
      {/* Header Banner */}
      <div className="h-48 bg-gradient-to-r from-fp-dark via-fp-dark-50 to-fp-dark"></div>

      <div className="container mx-auto px-4 -mt-24">
        <div className="bg-fp-dark-50 rounded-xl border border-fp-cyan/20 shadow-xl overflow-hidden">
          {/* Profile Header */}
          <div className="p-6 md:p-8">
            <div className="flex flex-col md:flex-row items-center md:items-start gap-6">
              {/* Profile Image */}
              <div className="relative flex-shrink-0">
                <Avatar src={profileImage} size="w-32 h-32 md:w-40 md:h-40" iconSize="w-14 h-14 md:w-16 md:h-16" className="border-4" />
                {/* Favorite Button */}
                {canFavorite && (
                  <button
                    onClick={handleFavoriteSelection}
                    className={`absolute -bottom-2 -right-2 p-3 rounded-full shadow-lg transition-all ${
                      isFavorited
                        ? 'bg-fp-magenta-200 text-white'
                        : 'bg-fp-dark-100 text-fp-silver hover:bg-fp-cyan hover:text-fp-dark'
                    }`}
                    title={isFavorited ? 'Aus Favoriten entfernen' : 'Zu Favoriten hinzufügen'}
                  >
                    <Heart className={`w-5 h-5 ${isFavorited ? 'fill-current' : ''}`} />
                  </button>
                )}
              </div>

              {/* Profile Info */}
              <div className="flex-1 text-center md:text-left">
                <div className="flex flex-wrap items-center gap-3 mb-2">
                  <h1 className="text-3xl font-bold text-fp-silver">
                    {firstName} {lastName}
                  </h1>
                  <VerifiedBadge verification={userProfile?.verification} />
                  {role === 'admin' && <AdminVerifyButton person={{ type: 'user', id: Number(id) }} />}
                </div>
                {!isOwnProfile && <InactiveNotice months={userProfile?.inactive_months} variant="banner" className="mb-3 text-left" />}
                {profession && (
                  <p className="text-fp-cyan text-lg mb-4">{profession}</p>
                )}
                {/* Verfügbar für Drehs (2026-10-20, nur für eingeloggte Mitglieder vom Server mitgeliefert) */}
                {availabilityText(source) && (
                  <p className="-mt-2 mb-4 text-sm text-fp-silver/80">📅 Verfügbar: {availabilityText(source)}</p>
                )}

                {/* Stats */}
                <div className="flex flex-wrap justify-center md:justify-start gap-6 mb-4">
                  <div className="text-center">
                    <span className="text-2xl font-bold text-fp-silver block">{agreementCounter}</span>
                    <span className="text-fp-silver/60 text-sm">Ausleihen</span>
                  </div>
                  <div className="text-center">
                    <span className="text-2xl font-bold text-fp-silver block">{ownerReviews.length}</span>
                    <span className="text-fp-silver/60 text-sm">Bewertungen</span>
                  </div>
                </div>

                {/* Contact Info -- auf dem eigenen Profil alles mit "wer sieht was?"-Etikett,
                    sonst nur das, was das Backend fuer diesen Betrachter freigegeben hat */}
                {isOwnProfile ? (
                  <MobileSection title="Deine Kontaktdaten" summary="Wer sieht was?" className="mt-3 text-left">
                  <OwnContactOverview person={source} canEdit={isOwnUserAccount} />
                  </MobileSection>
                ) : (
                <div className="flex flex-wrap justify-center md:justify-start gap-4 text-sm text-fp-silver/70">
                  {city && (
                    <span className="flex items-center gap-1">
                      <MapPin className="w-4 h-4" />
                      {userLocation}
                    </span>
                  )}
                  {email && (
                    <span className="flex items-center gap-1">
                      <Mail className="w-4 h-4" />
                      {email}
                    </span>
                  )}
                  {phone && (
                    <span className="flex items-center gap-1">
                      <PhoneIcon className="w-4 h-4" />
                      {phone}
                    </span>
                  )}
                </div>
                )}

                {/* Statistik (alle Profile) + Kollaborateur-Abzeichen/-Knopf (nur fremde Profile) */}
                <WorkStats stats={userProfile.work_stats} isOwn={isOwnProfile} />
                {/* Zuverlässigkeit als Ausleih-Partner:in -- nur für angemeldete Mitglieder (2026-10-05) */}
                {currentUser && (
                  <div className="mt-3 w-full text-left"><ReliabilityChips kind="user" id={id} as="both" /></div>
                )}
                {currentUser && !isOwnProfile && (
                  <CollaborationPanel kind="user" id={id} name={firstName} />
                )}

                {/* App Score Badge */}
                <div className="mt-4">
                  <AppScoreBadge userId={id} role="user" />
                </div>
                {/* Rating Badge */}
                <div className="mt-3">
                  <RatingBadge targetId={id} targetRole="user" />
                </div>

                {/* Direkt anschreiben -- unabhängig von Projekten.
                    Jede eingeloggte Person kann jede andere kontaktieren; nur nicht
                    sich selbst. Das ist der fehlende "einfach mal Hallo sagen"-Weg. */}
                {currentUser && !isOwnProfile && (
                  <div className="mt-4">
                    <ContactModal
                      recipientID={parseInt(id)}
                      recipientType="user"
                      firstName={firstName}
                      lastName={lastName}
                      source="profile"
                      buttonText="Nachricht schreiben"
                      buttonIcon={<Mail className="w-4 h-4" />}
                      buttonClassName="inline-flex items-center gap-2 px-5 py-2.5 bg-fp-cyan text-fp-dark font-semibold rounded-lg hover:bg-fp-amber transition-colors"
                    />
                  </div>
                )}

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
                        targetId={{ userId: parseInt(id) }}
                        targetName={`${firstName} ${lastName}`}
                        onClose={() => setShowReportModal(false)}
                      />
                    )}
                  </>
                )}
              </div>
            </div>

            {/* Bio */}
            {bio && (
              <div className="mt-6 p-4 bg-fp-dark rounded-lg border border-fp-cyan/10">
                <h2 className="text-fp-silver font-semibold mb-2 flex items-center gap-2">
                  <Briefcase className="w-4 h-4 text-fp-cyan" />
                  Über mich
                </h2>
                <p className="text-fp-silver/80">{bio}</p>
              </div>
            )}

            {/* Gilden-Abzeichen (server/core/badges.py) */}
            <MobileSection title="Abzeichen" summary={userProfile.guild?.badges ? `${userProfile.guild.badges.filter(b => b.rank > 0).length} von ${userProfile.guild.badges.length} Gilden` : 'Gilden-Abzeichen'} className="mt-4">
            <div className="mt-6">
              <GuildBadges guild={userProfile.guild} isOwn={isOwnProfile} name={firstName} />
            </div>
            </MobileSection>
          </div>

          {/* Skills Section */}
          <div className="px-6 md:px-8 pb-6">
            <SkillsSelector
              userId={id}
              role="user"
              initialSkills={source?.user_skills || []}
            />
          </div>

          {/* Equipment-Anzeigen des verknuepften Anbieter-Accounts (siehe
          linked_owner_id oben) -- diese Person ist auf CrewKit EIN Auftritt,
          auch wenn sie intern zwei Datensaetze hat. */}
          {linkedOwnerData?.equipment?.length > 0 && (
            <div className="px-6 md:px-8 pb-6">
              <h2 className="ck-pixelschrift text-fp-silver font-semibold mb-2">Anzeigen</h2>
              <BringsChip items={linkedOwnerData.equipment} className="mb-4" />
              {/* Raster wie in Entdecken (2026-10-27): vorher flex-wrap + basis-1/3 -- Karten breiter als der Rahmen, auf dem Handy rechts abgeschnitten */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {linkedOwnerData.equipment.map((item) => (
                  <ProductCard
                    key={item.id}
                    id={item.id} name={item.name} model={item.model} make={item.make}
                    state={item.state} city={item.city} address={item.address}
                    address_line_2={item.address_line_2} postal_code={item.postal_code}
                    item={item} equipment_image={item.equipment_image} showPinned
                  />
                ))}
              </div>
            </div>
          )}

          {/* Reviews Section */}
          <div className="px-6 md:px-8 pb-6">
            <h2 className="ck-pixelschrift text-fp-silver font-semibold mb-4">Bewertungen</h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {allOwnerReviews}
            </div>
          </div>

          {/* Map Section -- 2026-09-27 KRITISCH gefunden: lief bisher ohne jede
              Login-Schranke, jede*r nicht eingeloggte Besucher sah einen
              Kartenausschnitt zur Wohngegend. Gleiches Muster wie bei
              OwnerDisplay.jsx/ProductDisplay.jsx jetzt auch hier. */}
          {city && (
            <div className="px-6 md:px-8 pb-8">
              <h2 className="ck-pixelschrift text-fp-silver font-semibold mb-4">Standort</h2>
              {currentUser ? (
                <div className="rounded-lg overflow-hidden border border-fp-cyan/20">
                  <EquipmentMap
                    location={userLocation}
                    userDisplayHeight={250}
                    userDisplayZoom={12}
                    activeRadius={source?.active_radius || 0}
                    isLocationPublic={source?.location_public || false}
                  />
                </div>
              ) : (
                <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6 text-center">
                  <p className="text-fp-silver/70 text-sm">Melde dich an, um den ungefähren Standort auf der Karte zu sehen</p>
                </div>
              )}
            </div>
          )}

          {/* Eigene Kollaborateure + offene Anfragen */}
          {isOwnProfile && (
            <div className="px-6 md:px-8 pb-6">
              <MyCollaborations />
            </div>
          )}

                        {/* Debug-Log: nur noch in „Profil bearbeiten“ (28.11.2026, ein Hinweis an einer Stelle) */}

          {/* Back Button */}
          {fromOwnerDash && (
            <div className="px-6 md:px-8 pb-8">
              <button
                onClick={navigateBackToDash}
                className="bg-fp-amber hover:bg-fp-cyan text-fp-dark font-medium px-6 py-2 rounded-lg transition-colors"
              >
                Zurück zum Dashboard
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default UserProfile;
