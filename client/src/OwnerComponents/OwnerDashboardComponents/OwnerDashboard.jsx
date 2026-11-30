import React, { useContext, useState, useEffect, Fragment } from 'react';
import { Link, useNavigate, Navigate, useLocation } from 'react-router'
import { ChevronLeft } from 'lucide-react'
import MeHub from './MeHub'
import { useIsMobile } from '../../components/MobileSection'
import useRentalSummary from '../../RentalComponents/useRentalSummary'
import Avatar from '../../components/Avatar'

//Owner Imports//
import ProductCollection from '../../EquipmentComponents/ProductCollection'
import BringHintBanner from '../../EquipmentComponents/BringHintBanner'
import OwnerEditForm from '../OwnerEditForm';
import UserCard from '../../UserComponents/UserCard';
import ApiUrlContext from '../../Api';

//User Imports//
import RentalAgreementsCollection from '../../RentalComponents/RentalAgreementsCollection';
import RentalTodoPanel from '../../RentalComponents/RentalTodoPanel';
import ProductCard from '../../EquipmentComponents/ProductCard'
import OwnerCard from '../OwnerCard';


import { UserSessionContext } from '../../UserComponents/SessionContext';

//Chart imports
import DoughnutChart from '../../ChartComponents/DoughnutChart';
import BarChart from '../../ChartComponents/BarChart';

// AgreementFiltering 
import AgreementFiltering from './AgreementFiltering';

// Carousels' Import
import FavoriteCarousel from './FavoritedCarousel';
import RentedItemUserCarousel from './RentedItemUserCarousel';

//Insurnace Recommendations for User import

//Rental Monitor
import RentalMonitor from './RentalMonitor';

// Projekte
import MyProjectsView from './MyProjectsView';
import NewMessageThreads from '../../MessagingComponents/NewMessageThreads';
// Gespeicherte Suchen + Institutionen im Dashboard statt eigener Seite (2026-10-27: Seitenleiste verschwand)
import { MySavedSearches } from '../../components/SavedSearches';
import { OrganizationsPage } from '../../OrgComponents/Organizations';
import RankingsPage from '../../components/Rankings';

//404 / Extra Page Import
import LoadingPage from '../../ExtraPageComponents/LoadingPage';
import { leavePush } from '../../utils/push';
import { KategorieSymbol } from '../../design/PixelIcon';

// Die internen View-Schluessel sind englisch und stecken in der Routing-Logik
// (switch/case). Hier nur die ANZEIGE uebersetzen -- die Schluessel bleiben,
// damit nichts an der Navigation kaputtgeht.
const VIEW_TITLES = {
  'Home': 'Übersicht',
  'Account Settings': 'Mein Profil',
  'Active Listings': 'Meine Anzeigen',
  'Rental Agreements': 'Anfragen & Ausleihen',
  'Owner Favorites': 'Favoriten',
  'User Favorites': 'Favoriten',
  'Favorites': 'Favoriten',
  'Meine Suchen': 'Meine Suchen',
  'Institutionen': 'Institutionen',
  'Ranglisten': 'Ranglisten',
};

// CrewKit ist in der Closed Beta komplett kostenfrei (siehe CREWKIT_CORE.md,
// "Payments: Stripe -- vorbereitet, deaktiviert"). Die Stripe-Onboarding-Buttons
// unten waren trotz dieser Doku-Aussage noch live verdrahtet -- auf true setzen,
// sobald Stripe/Bezahlfunktionen tatsaechlich aktiviert werden.
const STRIPE_ENABLED = false;

function OwnerDashboard({fromOwnerDash, setFromOwnerDash}) {
    // Honestly with currentUser, we can just make this for both users and owners

    const { currentUser, role, checkSession} = UserSessionContext()
    const apiUrl = useContext(ApiUrlContext)

    // Direkt in einen Bereich springen: navigate('/dashboard', { state: { view: 'Account Settings' } })
    // (z.B. "Sichtbarkeit ändern" auf dem eigenen Profil, siehe OwnContactOverview.jsx)
    const location = useLocation()
    const initialView = location.state?.view
    const [currentView, setCurrentView] = useState(initialView || 'home')
    const [pageTitle, setPageTitle] = useState(initialView || 'Home')
    // Auch wenn man schon im Dashboard ist und oben auf "Anfragen" klickt, den Bereich wechseln
    // (useState liest initialView nur beim ersten Anzeigen).
    useEffect(() => {
        if (location.state?.view) {
            setCurrentView(location.state.view)
            setPageTitle(location.state.view)
        }
    }, [location.key, location.state?.view])
    const [stripeAccount, setStripeAccount] = useState('')
    const [dashLoad, setDashLoad] = useState(true)
    // 2026-09-27: die Sidebar war fest 224px breit und IMMER sichtbar, egal wie
    // schmal der Bildschirm -- auf dem Handy blieben dadurch nur ~150px fuer den
    // eigentlichen Inhalt, alles wirkte gequetscht/uebereinander. Jetzt auf
    // Mobile standardmaessig eingeklappt, ueber ein Hamburger-Menue oeffenbar
    // (Overlay mit abdunkelndem Hintergrund), ab md: wie bisher immer sichtbar.
    const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
    // Favoriten-Filter hier oben statt in UserFavorites: die inneren Ansichten werden als Funktion aufgerufen (s. LoggedInDisplay)
    const [selectedFavorite, setSelectedFavorite] = useState('equipment')
    // Handy (2026-10-19): "Ich"-Bereich statt Uebersicht + Seitenleiste (MeHub.jsx, CREWKIT_PROJEKTAUFBAU.md 22)
    const mobile = useIsMobile()
    const { count: rentalTodo } = useRentalSummary(apiUrl, currentUser?.id)
    const isHome = !currentView || currentView === 'Home' || currentView === 'home'

    // 2026-09-27 gefunden: Wer als 'user' zum ersten Mal ueber "Anzeige aufgeben"
    // automatisch einen verknuepften Shadow-Owner-Account bekommt (gleiche E-Mail,
    // siehe /user/become_owner), sah seine eigene Anzeige danach nirgends in seinem
    // eigenen Dashboard wieder -- "Meine Anzeigen" gab es nur fuer die 'owner'-Rolle,
    // die dieser Account aber nie explizit hat. Rein lesend per /user/<id>/shadow_owner
    // nachladen, damit der eigene Shadow-Owner-Besitz trotzdem sichtbar ist.
    const [shadowOwnerEquipment, setShadowOwnerEquipment] = useState(null)
    useEffect(() => {
        if (role === 'user' && currentUser?.id) {
            fetch(`${apiUrl}user/${currentUser.id}/shadow_owner`, { credentials: 'include' })
                .then(r => r.ok ? r.json() : null)
                .then(data => setShadowOwnerEquipment(data?.exists ? data.equipment : []))
                .catch(() => setShadowOwnerEquipment([]))
        }
    }, [role, currentUser?.id, apiUrl])

    //     labels: [],
    //     datasets: []
    
    const navigate = useNavigate()
    // Can use include like in the session context or same-origin I believe
    useEffect(() => {
        const fetchStripeAccount = async () => {
          try {
            const response = await fetch(`${apiUrl}v1/accounts/${currentUser.stripe_id}`, {
              method: 'GET',
              headers: {
                'Content-Type': 'application/json',
              },
              credentials: 'include'
            })

            if (!response.ok) {
              throw new Error(`HTTP error! status: ${response.status}`)
            }

            const data = await response.json()
            setStripeAccount(data)
            setDashLoad(false)
          } catch (error) {
            console.error('Error fetching Stripe account:', error)
            setDashLoad(false)
            // Not sure if I'd like to have an error state
          }
        }
    
        if (role === 'owner' && currentUser.stripe_id) {
            fetchStripeAccount()
            // checkSession()
          } else {
            setDashLoad(false)
          }

      // eslint-disable-next-line react-hooks/exhaustive-deps -- Stripe-Konto nur einmal beim Laden abfragen (Stripe ist in der Beta ohnehin deaktiviert)
      }, [])

    // Wait for useEffect to load before displaying the page
    if (dashLoad) {
        return <><LoadingPage loadDetails="Dein Bereich" variant="rows" /></>
    }

    //After a lot of consideration, users will also have a dashboard. Seems friendlier 

    //--------------------user--------
    //----- Variables in the order they appear ----- These are ALL being moved to components shortly.

    // SOLUTION? https://stackoverflow.com/questions/70071418/flask-jwt-extended-missing-csrf-access-token

    const getCookie = (name) => {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';')
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim()
                // Does this cookie string begin with the name we want?
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1))
                    break
                }
            }
        }
        return cookieValue
    }

    const handleStripeAccountCreation = () => {
        fetch(`${apiUrl}v1/accounts`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRF-TOKEN": getCookie("csrf_access_token"),
            },
            credentials: 'include'
        }).then((resp) => {
            if (resp.ok) {
                // If the response is OK
                resp.json().then((data) => {
                    setStripeAccount(data)
                    checkSession()
                })
            } else {
                // If the response is not OK, handle errors
                resp.json().then((errorData) => {
                    console.error('Error Response:', errorData)
                })
            }
        }).catch((error) => {
            //  catch network errors and other issues with the fetch request
            console.error('Fetch Error:', error)
        })
    }

    const handleStripeOnboarding = () => {
        // Needed to set onboard link to a variable to get this to work
        if (stripeAccount?.charges_enabled === false || stripeAccount?.details_submitted === false) {
            // Make a request to the backend to generate a new onboarding link
            fetch(`${apiUrl}v1/account_links`, {
                method: "POST",
                headers: {
                  "Content-Type": "application/json",
                  "X-CSRF-TOKEN": getCookie("csrf_access_token"),
                },
                credentials: 'include'
            }).then((resp) => {
            if (resp.ok) {
                // If the response is OK
                resp.json().then((data) => {
                    if (data) {
                        // Redirect the user to the new onboarding link
                      const onboardLink = data.url
                      window.open(onboardLink, '_blank')
                    }
                })
            } else {
                // If the response is not OK, handle errors
                resp.json().then((errorData) => {
                    console.error('Error Response:', errorData)
                })
            }
              }).catch(error => {
                console.error('Error generating Stripe onboarding link:', error)
              })
        }
    }

    // Handles creating a stripe login link for a user to get into their dashboard, that way they have a stripe dashboard also
    const handleStripeLoginLink = () => {
        // Needed to set onboard link to a variable to get this to work
            // Make a request to the backend to generate a new onboarding link
            fetch(`${apiUrl}v1/accounts/${currentUser.stripe_id}/login_links`, {
                method: "POST",
                headers: {
                  "Content-Type": "application/json",
                  "X-CSRF-TOKEN": getCookie("csrf_access_token"),
                },
                credentials: 'include'
            }).then((resp) => {
            if (resp.ok) {
                // If the response is OK
                resp.json().then((data) => {
                    if (data) {
                        // Redirect the user to the new onboarding link
                      const dashBoardLink = data.url
                      window.open(dashBoardLink, '_blank')
                    }
                })
            } else {
                // If the response is not OK, handle errors
                resp.json().then((errorData) => {
                    console.error('Error Response:', errorData)
                })
            }
              }).catch(error => {
                console.error('Error generating Stripe onboarding link:', error)
              })
        
    }

    // The rental agreements portion, allow for filtering etc,
    function RentalAgreements() {
        fromOwnerDash = true
        // agreementFiltering={agreementFiltering}
        return(<>
            <RentalAgreementsCollection setFromOwnerDash={setFromOwnerDash} fromOwnerDash={fromOwnerDash} /> 
        </>)
    }

    // Handles finding a users favorites, along with it there are radio buttons to filter through whether they're looking for equipment or owners that they have favorited
    function UserFavorites() {

        if(currentUser?.user_favorite.length === 0){
            // Leerer Zustand als eine Zeile mit Weg weiter (2026-10-19) -- vorher Bild + grosse Schrift in einem Kasten
            return (
                <p className="m-3 md:m-6 rounded-lg border border-fp-cyan/15 bg-fp-dark-50 px-4 py-3 text-sm text-fp-silver/70">
                    Noch keine Favoriten. Tippe bei einer Anzeige oder Person auf das Herz.{' '}
                    <Link to="/equipment" className="text-fp-cyan underline underline-offset-2">Anzeigen entdecken ›</Link>
                </p>
            )
        }

        const handleRadioChange = (event) => {
            setSelectedFavorite(event.target.value)
        }

        return (
            <div className="p-3 md:p-0 md:ml-6">

                <form className="flex flex-row items-center mb-3 md:mb-4">

                <div className="flex items-center ml-4 mr-2 mt-4">
                <input
                    className="form-radio h-5 w-5 text-fp-silver/70" 
                    type="radio" 
                    name="fav_option" 
                    value="equipment" 
                    id="equipment" 
                    onChange={handleRadioChange} 
                    checked={selectedFavorite === 'equipment'}
                />
                <label htmlFor="equipment" className="ml-2 text-fp-silver">Equipment</label>
                </div>

                <div className="flex items-center ml-4 mr-2 mt-4">
                <input
                    className="form-radio h-5 w-5 text-fp-silver/70" 
                    type="radio" 
                    name="fav_option" 
                    value="owner" 
                    id="owner" 
                    onChange={handleRadioChange} 
                    checked={selectedFavorite === 'owner'}
                />
                <label htmlFor="owner" className="ml-2 text-fp-silver">Anbieter</label>
                </div>

                </form>

                <div className="grid gap-2 md:flex md:flex-row md:flex-wrap md:justify-start md:gap-0"> 
                {currentUser?.user_favorite?.map((favorite) => {
                    if (selectedFavorite === 'equipment' && favorite.equipment_id && favorite.equipment) {
                        return (
                            <ProductCard
                                key={favorite.id}
                                id={favorite.equipment.id}
                                name={favorite.equipment.name} 
                                model={favorite.equipment.model}
                                make={favorite.equipment.make}
                                address_line_2={favorite.equipment.address_line_2} 
                                address={favorite.equipment.address} 
                                city={favorite.equipment.city} 
                                state={favorite.equipment.state} 
                                postal_code={favorite.equipment.postal_code}
                                equipment_image={favorite.equipment.equipment_image}
                                item={favorite.equipment}
                            />
                        )
                    } else if (selectedFavorite === 'owner' && favorite.owner_id && favorite.owner){
                        return (
                            <OwnerCard
                            key={favorite.id}
                            id={favorite.owner.id}
                            firstName={favorite.owner.firstName}
                            lastName={favorite.owner.lastName} 
                            address_line_2={favorite.owner.address_line_2} 
                            address={favorite.owner.address} 
                            city={favorite.owner.city} 
                            state={favorite.owner.state} 
                            postal_code={favorite.owner.postal_code}
                            phone={favorite.owner.phone}
                            profileImage={favorite.owner.profileImage} 
                            />
                        )
                    }
                    return null
                })}
                </div>
            </div>
        )
    }

//-------------------------------------------------------------OWNER CONDITIONAL DATA --------------------------------------------------------------------
function OwnerFavorites() {
    // Conditional to test if the owner_favorites array in the Owner data object.
    if (!currentUser?.owner_favorite?.length){
        // Vorher englischer Text in grossem Kasten (2026-10-19)
        return (
            <p className="m-3 md:m-6 rounded-lg border border-fp-cyan/15 bg-fp-dark-50 px-4 py-3 text-sm text-fp-silver/70">
                Noch keine Favoriten. Tippe bei einer Person auf das Herz.{' '}
                <Link to="/people" className="text-fp-cyan underline underline-offset-2">Crew entdecken ›</Link>
            </p>
        )
    }
    return (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2 md:gap-4 p-3 md:p-4">
            {currentUser?.owner_favorite?.map((favorite) => {
            return (
                <UserCard
                    key={favorite.id}
                    id={favorite.user_id}
                    firstName={favorite.user.firstName}
                    lastName={favorite.user.lastName}
                    email={favorite.user.email}
                    phone={favorite.user.phone}
                    profileImage={favorite.user.profileImage}
                    address_line_2={favorite.user.address_line_2} 
                    address={favorite.user.address} 
                    city={favorite.user.city} 
                    state={favorite.user.state} 
                    postal_code={favorite.user.postal_code}
                />)
            })}
        </div>
    )
}

//----------------------------------------activeListings------------------------------
// Need to build out a back to dash button here for owners along with edit functionality 
function ActiveListings(){
    if (!currentUser) return null
    // 'owner'-Rolle: currentUser IST der Owner, currentUser.equipment ist direkt da.
    // 'user'-Rolle: die eigenen Anzeigen haengen (falls vorhanden) am verknuepften
    // Shadow-Owner-Account, siehe shadowOwnerEquipment-Fetch oben.
    // Angeheftete Anzeige zuerst (wie im Profil, server core/listing_promo.py)
    const equipmentArray = [...((role === 'owner' ? currentUser.equipment : shadowOwnerEquipment) || [])]
        .sort((a, b) => (b.pinned_at ? 1 : 0) - (a.pinned_at ? 1 : 0))
    return(
    <div>
        {role === 'user' && equipmentArray.length === 0 && (
            <p className="text-fp-silver/60 text-sm px-4 pt-4">
                Noch keine Anzeigen erstellt. Über "Anzeige aufgeben" kannst du dein erstes Equipment einstellen.
            </p>
        )}
        <BringHintBanner listings={equipmentArray} />
        <ProductCollection equipmentArray={equipmentArray} showPinned/>
    </div>
    )
}

//---------------------------------------accountSettings------------------------------------

function AccountSettings() {
    if (!currentUser) return null
    // THIS ALMOST CONFUSED ME, BUT THIS FORM  EDITS BOTH USERS AND OWNERS
    return (
        <>
            <OwnerEditForm/>
        </>
    )
}

//------------------------------------------------------------------------------------
//------------------------------------------------------------------------------------
// I'll be removing these useEffects soon enough: 
    // (Frueher: handleInboxNavigation navigierte auf /messaging und riss dabei die
    // Dashboard-Seitenleiste weg. Nachrichten sind jetzt eine eingebettete Ansicht --
    // siehe case 'Nachrichten' in renderCurrentView.)

    // Handles user logout
    const handleLogout = () => {
        // Web-Push (2026-11-21): dieses Gerät abmelden, solange die Sitzung noch gilt
        leavePush(apiUrl).then(() => fetch(`${apiUrl}logout`, {
            method: 'DELETE',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-TOKEN': getCookie('csrf_access_token'),
            },
            credentials: 'include',
        }))
        .then((resp) => {
            if (resp.ok) {
                checkSession()
                navigate('/')
            }
        })
        .catch((error) => {
            console.error('Logout error:', error)
        })
    }

//----------------------------------------------------------AGREEEMENT FILTERING----------------------------------------------------------------------------------------

    function DashHome() {
        return(
            <div>
                <div className="flex-grow p-4 md:p-6 overflow-auto bg-fp-dark">
                    {/* 2026-09-27: war fest grid-cols-3 ohne Breakpoint -- auf dem Handy
                        quetschten sich die 384px hohen Karten in Drittel-Spalten von
                        ca. 100px Breite. Jetzt auf Mobile eine Spalte (untereinander),
                        ab md: wie bisher 3 Spalten nebeneinander. */}
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-4 md:gap-6">

                        <div className="h-24 col-span-1 md:col-span-3 bg-fp-dark-50 border border-fp-cyan/20 text-center flex items-center justify-center">
                        <h2 className="text-2xl font-semibold text-fp-silver">Willkommen, {currentUser.firstName}</h2>
                        </div>

                        {/* Was wartet gerade auf mich? (2026-10-05) */}
                        <div className="col-span-1 md:col-span-3">
                            <RentalTodoPanel onShowAll={() => handleViewClick('Rental Agreements')} />
                        </div>

                        {role === 'owner' && (
                        <div className="h-96 py-2 col-span-1 bg-fp-dark-50 border border-fp-cyan/20">
                        <DoughnutChart currentUser={currentUser} role={role}/>
                        </div>
                        )}

                        <div className={`h-96 w-full col-span-1 ${role === 'owner' ? 'md:col-span-2' : 'md:col-span-3'} bg-fp-dark-50 border border-fp-cyan/20 rounded-lg p-4`}>
                        {role === 'owner' &&
                        <BarChart currentUser={currentUser} setDashLoad={setDashLoad}/>}

                        {role === 'user' &&
                        <RentedItemUserCarousel currentUser={currentUser} setFromOwnerDash={setFromOwnerDash} role={role}/>}
                        </div>

                        <div className="max-h-96 md:h-96 col-span-1 bg-fp-dark-50 border border-fp-cyan/20 overflow-y-auto">
                        {/* // ----------------- agreement selection options ------------------- */}
                       {/* {selectionAgreementForm} */}

                        {/* {agreementFiltering === 'newest' ? sortedAscendingAgreements : sortedDescendingAgreements} */}

                        <AgreementFiltering currentUser={currentUser} role={role}/>

                        </div>
                        <div className="h-96 col-span-1 bg-fp-dark-50 border border-fp-cyan/20 p-4 overflow-hidden">

                        {/* {role === 'owner' && */}
                        <FavoriteCarousel currentUser={currentUser} setFromOwnerDash={setFromOwnerDash} role={role}/>
                        
                        </div>
                        <div className="h-96 col-span-1 bg-fp-dark-50 border border-fp-cyan/20">
                            <RentalMonitor currentUser={currentUser} role={role}/>
                        </div>
                    </div>
                </div>
            </div>
        )
    }
    // Two empty divs that was above
    // <div className="h-24 col-span-1 bg-fp-dark-50 border border-fp-cyan/20"></div>
    // <div className="h-24 col-span-2 bg-fp-dark-50 border border-fp-cyan/20"></div>

    // Assists in rendering the current view with a switch statement, prior I was using state
    const renderCurrentView = () => {
        switch (currentView) {
            case 'Home':
                return mobile ? MobileHome() : DashHome()
            case 'Active Listings':
                return ActiveListings()
            case 'Rental Agreements':
                return RentalAgreements()
            case 'Owner Favorites':
                return OwnerFavorites()
            case 'User Favorites':
                return UserFavorites()
            case 'Account Settings':
                return AccountSettings()
            case 'Projekte':
                return <MyProjectsView />
            case 'Nachrichten':
                // Eingebettet, damit die Seitenleiste stehen bleibt -- frueher navigierte
                // dieser Menuepunkt auf /inbox und ersetzte das ganze Dashboard-Layout.
                return <NewMessageThreads embedded fromOwnerDash={fromOwnerDash} setFromOwnerDash={setFromOwnerDash} />
            case 'Meine Suchen':
                return <MySavedSearches embedded />
            case 'Institutionen':
                return <OrganizationsPage embedded />
            case 'Ranglisten':
                return <RankingsPage embedded />
            default:
                return mobile ? MobileHome() : DashHome()
        }
    }

    function MobileHome() {
        const listingsCount = role === 'owner' ? (currentUser.equipment || []).length : (shadowOwnerEquipment ? shadowOwnerEquipment.length : null)
        return <MeHub currentUser={currentUser} role={role} listingsCount={listingsCount} rentalTodo={rentalTodo}
            onOpen={handleViewClick} onLogout={handleLogout} checkSession={checkSession} />
    }
    // {renderCurrentView()}

    const handleViewClick = (viewName) => {

    if (viewName === 'Owner Favorites' || viewName === 'User Favorites') {
        setPageTitle('Favorites')
    } else {
        setPageTitle(viewName)
    }
        setCurrentView(viewName)
        setMobileMenuOpen(false)  // Drawer nach Auswahl schliessen (nur auf Mobile sichtbar)
    }
    
    function LoggedInDisplay(){
        return(
            <>
                {/* Handy (2026-10-17): kein Scrollbereich im Scrollbereich mehr -- die Seite selbst scrollt. Ab md wie vorher
                    (fester Bildschirm, Seitenleiste links, Inhalt scrollt rechts). */}
                <div className="flex w-full md:w-screen min-h-screen md:h-screen text-fp-silver bg-fp-dark relative md:overflow-hidden">

                    {/* Abdunkelnder Hintergrund hinter der Mobile-Drawer-Sidebar -- schliesst beim Antippen.
                        2026-10-06: Schublade + Hintergrund beginnen UNTER der Kopfleiste (top-16, z-40/z-30
                        unter deren z-50) -- vorher lag die Schublade ueber dem CrewKit-Logo. */}
                    {mobileMenuOpen && (
                        <div
                            className="fixed inset-x-0 top-16 bottom-0 bg-black/60 z-30 md:hidden"
                            onClick={() => setMobileMenuOpen(false)}
                        />
                    )}

                    <div className={`flex flex-col w-56 border-r border-fp-cyan/20 bg-fp-dark-50 fixed md:static top-16 bottom-0 md:top-auto md:bottom-auto left-0 z-40 md:z-auto transition-transform duration-200 ${mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'} md:translate-x-0 md:transform-none`}>
                    <div className="flex items-center gap-3 w-full h-16 px-4 border-b border-fp-cyan/20 hover:bg-fp-dark-100">
                    <Avatar src={currentUser.profileImage} size="h-10 w-10" iconSize="w-5 h-5" />
                    <span className="font-medium truncate">
                        {currentUser.firstName} {currentUser.lastName}
                    </span>
                    </div>
                        <div className="flex flex-col w-56 flex-grow p-3 overflow-auto">
                            {/* Knöpfe statt <span onClick> (28.11.2026, WCAG 2.1.1): vorher mit der Tastatur nicht bedienbar */}

                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Home')}>Übersicht</button>

                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Account Settings')}>Mein Profil</button>

                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Active Listings')}>Meine Anzeigen</button>

                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Rental Agreements')}>Anfragen &amp; Ausleihen</button>

                             <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick(role === 'owner' ? 'Owner Favorites' : 'User Favorites')}>
                                Favoriten
                             </button>

                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Projekte')}>Projekte</button>

                            {/* Gespeicherte Suchen + Institutionen: im Dashboard (2026-10-27), vorher eigene Seiten ohne Seitenleiste */}
                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Meine Suchen')}><KategorieSymbol emoji="🔔" className="mr-1.5" />Meine Suchen</button>
                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Institutionen')}><KategorieSymbol emoji="🏫" className="mr-1.5" />Institutionen</button>
                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Ranglisten')}><KategorieSymbol emoji="🏆" className="mr-1.5" />Ranglisten</button>

                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none" onClick={() => handleViewClick('Nachrichten')}>Nachrichten</button>

                            <div className="border-t border-fp-cyan/20 my-2"></div>

                            <button type="button" className="w-full text-left flex items-center flex-shrink-0 cursor-pointer h-9 px-2 text-sm font-medium rounded hover:bg-fp-dark-100 leading-none text-fp-magenta-50" onClick={handleLogout}>Abmelden</button>

                        </div>

                    </div>
                    <div className="flex flex-col md:overflow-auto flex-grow bg-fp-dark min-w-0">
                    {/* Handy: im Ich-Bereich keine Kopfzeile (der hat einen eigenen Kopf), in Unterseiten "‹ Ich" zurueck
                        statt eines zweiten Menues (2026-10-19). Ab md wie vorher. */}
                    <div className={`${mobile && isHome ? 'hidden' : 'flex'} md:flex items-center justify-between flex-shrink-0 h-12 md:h-16 px-3 md:px-8 border-b border-fp-cyan/20 bg-fp-dark-50`}>

                            <div className="flex items-center gap-1 md:gap-3 min-w-0">
                                <button
                                    type="button"
                                    className="md:hidden flex-shrink-0 flex items-center gap-0.5 py-2 pr-2 -ml-1 text-sm text-fp-cyan"
                                    onClick={() => handleViewClick('Home')}
                                    aria-label="Zurück zu Ich"
                                >
                                    <ChevronLeft className="w-5 h-5" /> Ich
                                </button>
                                <span className="md:hidden text-fp-silver/30">·</span>
                                <h1 className="text-base md:text-lg font-medium truncate">{VIEW_TITLES[pageTitle] || pageTitle}</h1>
                            </div>
                            {role === 'owner' && 
                            <div className="hidden md:flex justify-end items-center space-x-2">
                            <Link to='/list_equipment'>
                                <button
                                className="flex items-center justify-center h-10 px-4 ml-auto mr-2 rounded-lg bg-fp-amber py-3 text-center text-sm font-semibold text-fp-dark outline-none ring-fp-cyan transition duration-100 hover:bg-fp-cyan focus-visible:ring active:bg-fp-cyan"
                                onClick={() => setFromOwnerDash(true)}> Anzeige aufgeben</button>
                            </Link>

                            {STRIPE_ENABLED && !currentUser.stripe_id && !stripeAccount && (
                                 <button
                                 className="flex items-center justify-center h-10 px-4 ml-auto mr-2 rounded-lg bg-fp-amber py-3 text-center text-sm font-semibold text-fp-dark outline-none ring-fp-cyan transition duration-100 hover:bg-fp-cyan focus-visible:ring active:bg-fp-cyan"
                                 onClick={handleStripeAccountCreation}> Auszahlungskonto einrichten
                                 </button>
                            )}

                            {STRIPE_ENABLED && ((stripeAccount && stripeAccount?.details_submitted === false) || stripeAccount?.charges_enabled === false) && (
                                 <button
                                 className="flex items-center justify-center h-10 px-4 ml-auto mr-2 rounded-lg bg-fp-amber py-3 text-center text-sm font-semibold text-fp-dark outline-none ring-fp-cyan transition duration-100 hover:bg-fp-cyan focus-visible:ring active:bg-fp-cyan"
                                 onClick={handleStripeOnboarding}> Stripe-Einrichtung abschließen
                                 </button>
                            )}

                                {STRIPE_ENABLED && ((stripeAccount && stripeAccount?.details_submitted === true) || stripeAccount?.charges_enabled === true) && (
                                 <button
                                 className="flex items-center justify-center h-10 px-4 ml-auto mr-2 rounded-lg bg-fp-amber py-3 text-center text-sm font-semibold text-fp-dark outline-none ring-fp-cyan transition duration-100 hover:bg-fp-cyan focus-visible:ring active:bg-fp-cyan"
                                 onClick={handleStripeLoginLink}> Stripe Dashboard
                                 </button>
                            )}
                            </div>
                            }

                        </div>
                        {renderCurrentView()}
                    </div>
                </div>
            </>
        )
    }

    return (
        <>
            {/* currentUser === undefined: Sitzung wird noch geprueft (siehe App.jsx RequireLogin).
                Nicht angemeldet -> zum Login statt der frueheren halb-englischen
                "Seite nicht gefunden / You Must be Logged in"-Seite (2026-09-30). */}
            {currentUser === undefined
            ? <LoadingPage />
            : currentUser
                // Als Funktion aufrufen, nicht als <LoggedInDisplay/> (2026-10-27): innere Komponenten bekommen bei jedem
                // Neu-Zeichnen einen neuen Typ -- React baute den ganzen Bereich neu auf, sobald die Ausleih-Zahl (60 s) kam:
                // Eingaben in „Mein Profil“, Scroll-Position und offene Fenster gingen verloren, Listen luden neu.
                ? LoggedInDisplay()
                : <Navigate to="/login" replace />
        }
        </>
    )
}

export default OwnerDashboard