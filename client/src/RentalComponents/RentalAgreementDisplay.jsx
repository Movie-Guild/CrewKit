import React, {useState, useContext, useEffect} from "react"
import RentalAgreementCard from "./RentalAgreementCard";
import RentalReturnAndDamage from "./RentalReturnAndDamage";
import DamageCases from "./DamageCases";
import ConditionReportSection from "./ConditionReportSection";
import { UserSessionContext } from "../UserComponents/SessionContext";
import { CartAvailProviderContext } from "../CheckoutComponents/AvailToCheckoutContext";
import { useParams, useNavigate, useLocation, Link } from 'react-router'
import ApiUrlContext from "../Api";
import {toast} from 'react-toastify'
import AgreementStatusPanel from "./AgreementStatusPanel";
import RentalChat from "./RentalChat";
import { announceRentalsChanged } from "./useRentalSummary";
import MobileSection from "../components/MobileSection";
import { getCookie } from '../utils/apiRequest';

function RentalAgreementDisplay() {
    const apiUrl = useContext(ApiUrlContext)
    const { currentUser, role, checkSession} = UserSessionContext()
    
    const [currentAgreementIndex, setCurrentAgreementIndex] = useState(0)
    const [waitingReports, setWaitingReports] = useState(0)   // Zustandsberichte der Gegenseite, die auf mich warten (28.11.2026)
    const [selectedDecision, setSelectedDecision] = useState('')
    const [isDelivery, setIsDelivery] = useState(false)
    const [deliveryChoice, setDeliveryChoice] = useState(null)
    const [deliveryAddress, setDeliveryAddress] = useState(false)
    const [toggleDelete, setToggleDelete] = useState(false)
    const [allRentalAgreementsState, setAllRentalAgreementsState] = useState(false)
    const { rental_agreement_id } = useParams()
    const { calculateReadyToCheckout } = CartAvailProviderContext()

    const navigate = useNavigate()
    const location = useLocation()
    const { fromOwnerDash } = location.state || {}

    const formatDate = (date) => {
        // Was having a lot of issues and couldn't tell where from, so I wrote some validations to test what could be going wrong
        let newDate = new Date(date)
        if (!(newDate instanceof Date)) {
          console.error('Invalid date provided to formatDate:', newDate)
          return null
        }
        if (isNaN(newDate)) return null
        // Reine Tage (Projekt-Drehtage, "2026-10-12") ohne Uhrzeit anzeigen
        // Ausleihen sind tageweise: nur den Tag zeigen (die Uhrzeit war meist ein
        // Zeitzonen-Rest wie "01:00" und hat eher verwirrt)
        return newDate.toLocaleDateString('de-DE', { weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit' })
      }
    
    let rentalCardDisplay = []
    let allAgreements = []
    let rentalCard
    // Need to find a way to map over an array that's nested inside of an array.
    //Went with flat map, but since there's another nested array inside of cart.cart_item, I needed to flatten that also, and finally, I map over item.agreements to get the agreement dates.
    // Had to change USER to contain OWNER information for comments, changed USER to owner in this IF with user. The one under it was already properly done!
    //Luckily with flatmap, everything was available!

    useEffect(() => {
        setAllRentalAgreementsState(allAgreements)
    // eslint-disable-next-line react-hooks/exhaustive-deps -- allAgreements wird bei jedem Rendern neu gebaut (als Abhaengigkeit: Endlosschleife); Neuaufbau nur bei neuen Sitzungsdaten
    }, [currentUser])

    // Beim Oeffnen frisch laden (2026-10-05): kommt man ueber die Glocke/E-Mail hierher,
    // ist die Ausleihe oft NEUER als die Sitzungsdaten -- vorher zeigte die Seite dann
    // einfach die erste Ausleihe der Liste an (eine ganz andere!).
    const [sessionFresh, setSessionFresh] = useState(false)
    useEffect(() => {
        Promise.resolve(checkSession()).finally(() => setSessionFresh(true))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur einmal beim Oeffnen bzw. bei einer anderen Ausleihe
    }, [rental_agreement_id])

    if (role === 'user'){
        (rentalCard = currentUser?.cart?.flatMap(cart => 
        cart.cart_item?.flatMap(item => 
        item.agreements?.map(agreement=>{
        rentalCard = (<RentalAgreementCard
        key={agreement.id}
        rentalId={agreement.id}   // vorher id= -> Bewerten-Knopf blieb bei „…“ (2026-10-21)
        perspective="user"
        cartName={cart.cart_name}
        quantity={item.quantity}
        equipmentName={item.equipment.name}
        rentalStart={formatDate(agreement.rental_start_date)}
        rentalEnd={formatDate(agreement.rental_end_date)}
        rentalDelivery={agreement.delivery}
        rentalDeliveryAddress={agreement.delivery_address}
        rentalRevisions={agreement.revisions}
        rentalStatus={agreement.agreement_status} ownerDecision={agreement.owner_decision}
        rentalCreatedAt={agreement.created_at}
        rentalUpdatedAt={agreement.updated_at}
        renterFirstName={currentUser.firstName}
        renterLastName={currentUser.lastName}
        state={item.equipment.state}
        postal_code={item.equipment.postal_code}
        city={item.equipment.city}
        address={item.equipment.address}
        addressLine2={item.equipment.address_line_2}
        ownerEmail ={item.equipment.owner.email}
        ownerFirstName = {item.equipment.owner.firstName}
        ownerLastName ={item.equipment.owner.lastName}
        renterId={currentUser.id}
        ownerId={agreement.owner_id ?? item.equipment.owner.id}
        existingReviews={agreement.review}
        ownerLinkedUserId={item.equipment.owner.linked_user_id}
        equipmentId={item.equipment.id}
        isPlace={['location', 'studio'].includes(item.equipment.listing_type)}
        />)
        rentalCardDisplay.push(rentalCard)
        const singleAgreement = agreement
        allAgreements.push({theAgreement : singleAgreement, owner: item.equipment.owner, side: 'user',
            equipmentName: item.equipment.name, equipmentId: item.equipment.id, quantity: item.quantity, serialNumber: item.equipment.serial_number || '',
            isPlace: ['location', 'studio'].includes(item.equipment.listing_type)})
        return null
        }) || []
        ) || []
        ))}
    // Anfragen fuer die EIGENEN Anzeigen: bei 'owner'-Konten currentUser.agreements, bei
    // Nutzerkonten mit verknuepftem Shadow-Owner currentUser.incoming_agreements (siehe
    // /check_session). 2026-09-30: vorher gab es fuer Nutzerkonten gar keinen Weg,
    // Anfragen fuer die eigene Anzeige zu sehen oder anzunehmen.
    {
        const incomingAgreements = role === 'owner' ? currentUser?.agreements : currentUser?.incoming_agreements
        ;(incomingAgreements ?? []).filter(agreement => agreement?.cart_item?.equipment).map(agreement => {
        rentalCard = <div className="ml-16"><RentalAgreementCard
        key={agreement.id}
        rentalId={agreement.id}   // vorher id= -> Bewerten-Knopf blieb bei „…“ (2026-10-21)
        perspective="owner"
        cartName={agreement.cart_item.cart.cart_name}
        quantity={agreement.cart_item.quantity}
        equipmentName={agreement.cart_item.equipment.name}
        rentalStart={formatDate(agreement.rental_start_date)}
        rentalEnd={formatDate(agreement.rental_end_date)}
        rentalDelivery={agreement.delivery}
        rentalDeliveryAddress={agreement.delivery_address}
        rentalRevisions={agreement.revisions}
        rentalStatus={agreement.agreement_status} ownerDecision={agreement.owner_decision}
        rentalCreatedAt={agreement.created_at}
        rentalUpdatedAt={agreement.updated_at}
        renterFirstName={agreement.cart_item.cart.user.firstName}
        renterLastName={agreement.cart_item.cart.user.lastName}
        state={agreement.cart_item.equipment.state ?? currentUser.state}
        postal_code={agreement.cart_item.equipment.postal_code ?? currentUser.postal_code}
        city={agreement.cart_item.equipment.city ?? currentUser.city}
        address={agreement.cart_item.equipment.address ?? currentUser.address}
        addressLine2={agreement.cart_item.equipment.address_line_2 ?? currentUser.address_line_2}
        ownerEmail ={currentUser.email}
        ownerFirstName = {currentUser.firstName}
        ownerLastName ={currentUser.lastName}
        renterId={agreement.user_id ?? agreement.cart_item.cart.user?.id}
        ownerId={agreement.owner_id}
        existingReviews={agreement.review}
        ownerLinkedUserId={role === 'user' ? currentUser.id : null}
        equipmentId={agreement.cart_item.equipment.id}
        isPlace={['location', 'studio'].includes(agreement.cart_item.equipment.listing_type)}
        />  
        </div>
        rentalCardDisplay.push(rentalCard)
        const singleAgreement = agreement
        allAgreements.push({theAgreement : singleAgreement, user: agreement.cart_item.cart.user, side: 'owner',
            equipmentName: agreement.cart_item.equipment.name, equipmentId: agreement.cart_item.equipment.id, quantity: agreement.cart_item.quantity, serialNumber: agreement.cart_item.equipment.serial_number || '',
            isPlace: ['location', 'studio'].includes(agreement.cart_item.equipment.listing_type)})
        return null
    })
    }

    // Welche Seite bin ich bei der GERADE angezeigten Vereinbarung? Ersetzt unten alle
    // frueheren 'role'-Abfragen (Entscheidung, Kommentar-Absender, Loeschen, Formular).
    const side = allRentalAgreementsState[currentAgreementIndex]?.side || role
    const [damageRefresh, setDamageRefresh] = useState(0)   // neue Schadensmeldung -> Fall-Liste neu laden

    // iterate over allAgreements and find the agreement within each theAgreement property, match it with useParams that was clicked on the card. 
   
    // Take what we just did with find, but we're only really looking for the index since we have all the agreement information anyway.
    //     agreementObj.theAgreement.id.toString() === rental_agreement_id

    // if(selectedAgreementIndex){
    //  

    // Looping because issue where it causes an infinite loop

    useEffect(() => {
        if (Array.isArray(allRentalAgreementsState)) {
            const selectedAgreementIndex = allRentalAgreementsState.findIndex(agreementObj => 
                agreementObj.theAgreement.id.toString() === rental_agreement_id
            )

            if (selectedAgreementIndex !== -1) {
                setCurrentAgreementIndex(selectedAgreementIndex)
            }
        }
    }, [rental_agreement_id, allRentalAgreementsState])

    // if (role === 'owner'){
    //     otherUser = allRentalAgreementsState[currentAgreementIndex]?.user
    // } else if (role === 'user'){
    //     otherUser = allRentalAgreementsState[currentAgreementIndex]?.owner

    let otherUser = allRentalAgreementsState[currentAgreementIndex]?.user || allRentalAgreementsState[currentAgreementIndex]?.owner
    const requestedMissing = Boolean(rental_agreement_id) && sessionFresh && Array.isArray(allRentalAgreementsState)
        && !allRentalAgreementsState.some(a => a.theAgreement.id.toString() === rental_agreement_id)

    //So I decided to make an object be pushed into allRentalAgreementsState, that way I'll have access to user information too, and it'll be much cleaner. It's one rental agreement per, so I didn't need to grab the currentAgreementIndex for it. This puts out all the comments

    // I'm pretty sure what I had before would've worked, but I eventually needed to include origin. Initially I had a ternary that would test the user_id being present or owner_id being present, and in my seed file I was only sending one in. However since I have two types of users, both an owner and a regular user, I can have two IDS of 1. So the user_id can match the currentUser.id of 1, and it could be two different people. This is the reason I decided to include an origin. 

    // Also, when I was mapping:         allRentalAgreementsState.push({theAgreement : singleAgreement, owner: item.equipment.owner})
    // I had this as user: cart.user, this being the mapped rental agreements for user, meant I was just filling the array with more user information that was already available since they're the currently signed in user. However, I spotted it in time for my sanity, and realized that it was just the same user as the currently signed in user. It would be different for owner, because there I remembered to properly set it to grab the users information that is acquiring the rental agreement. 

    // Such a foolish mistake that took so long, but we learn and move on!

    // Profil der anderen Person (Shadow-Owner -> verknüpftes Nutzerprofil)
    const linkAgreement = allRentalAgreementsState[currentAgreementIndex]?.theAgreement
    const otherProfilePath = side === 'owner'
        ? (linkAgreement?.user_id ? `/user/profile/${linkAgreement.user_id}` : null)
        : (otherUser?.linked_user_id ? `/user/profile/${otherUser.linked_user_id}` : (otherUser?.id ? `/equipment_owner/${otherUser.id}` : null))

    const currentEntry = allRentalAgreementsState[currentAgreementIndex]
    const currentAgreement = currentEntry?.theAgreement
    const handedOverOrReturning = Boolean(currentAgreement?.handed_over_at || currentAgreement?.user_return_confirmed || currentAgreement?.owner_return_confirmed)
    // Zustandsberichte der Gegenseite, die auf mich warten -- am Handy ist der Bereich eingeklappt und lädt dann nichts (28.11.2026)
    const reportAgreementId = currentAgreement?.agreement_status === 'active' ? currentAgreement.id : null
    useEffect(() => {
        if (!reportAgreementId) return undefined
        let cancelled = false
        fetch(`${apiUrl}rental/agreements/${reportAgreementId}/condition-reports`, { credentials: 'include' })
            .then(r => (r.ok ? r.json() : []))
            .then(list => { if (!cancelled) setWaitingReports((Array.isArray(list) ? list : []).filter(r => r.status === 'pending' && r.created_by !== side).length) })
            .catch(() => {})
        return () => { cancelled = true }
    }, [apiUrl, reportAgreementId, side])
    const waiting = reportAgreementId ? waitingReports : 0
    // Sammelausleihe: alle von DERSELBEN Person angenommenen, noch nicht bestätigten Anfragen
    // (die aktuelle zuerst) -- lassen sich in der Übersicht gemeinsam bestätigen.
    const confirmCandidates = Array.isArray(allRentalAgreementsState) && currentAgreement ? allRentalAgreementsState
        .filter(e => e.side === 'user' && e.theAgreement.owner_id === currentAgreement.owner_id
            && e.theAgreement.agreement_status === 'in-progress' && e.theAgreement.owner_decision === 'accept'
            && e.theAgreement.user_decision !== 'accept')
        .sort((x, y) => (x.theAgreement.id === currentAgreement.id ? -1 : y.theAgreement.id === currentAgreement.id ? 1 : 0))
        .map(e => ({ id: e.theAgreement.id, name: e.equipmentName || 'Ausleihe', equipmentId: e.equipmentId, start: e.theAgreement.rental_start_date,
            end: e.theAgreement.rental_end_date, quantity: e.quantity || 1 })) : []
    const [busy, setBusy] = useState(false)

    const refreshAfterChange = () => {
        announceRentalsChanged()   // Zahl am Reiter "Anfragen" sofort aktualisieren
        if (side === 'user') {
            checkSession().then(updatedUserData => calculateReadyToCheckout(updatedUserData?.cart))
                .catch(error => console.error("Error in checkSession:", error))
        } else {
            checkSession()
        }
    }

    // Annehmen / Ablehnen / Bestaetigen direkt per Knopf (2026-10-05, vorher Auswahlpunkt +
    // "Aenderungen speichern" und englische Meldungen; Fehler wie "schon verliehen" kamen nie an).
    // terms (nur beim Annehmen der Verleih-Seite, Paket 3 B4): { agreed_value, agreed_deposit } in Euro
    const sendDecision = async (decision, terms) => {
        if (!currentAgreement || busy) return
        const field = side === 'owner' ? 'owner_decision' : 'user_decision'
        setBusy(true)
        try {
            const resp = await fetch(`${apiUrl}rental/agreements/${currentAgreement.id}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json", "X-CSRF-TOKEN": getCookie('csrf_access_token') },
                credentials: 'include',
                body: JSON.stringify({ [field]: decision, ...(side === 'owner' && decision === 'accept' && terms && typeof terms === 'object'
                    ? { ...(terms.agreed_value != null ? { agreed_value: terms.agreed_value } : {}), ...(terms.agreed_deposit != null ? { agreed_deposit: terms.agreed_deposit } : {}) } : {}) }),
            })
            const data = await resp.json().catch(() => ({}))
            if (!resp.ok) {
                toast.error(data.error || 'Das hat leider nicht geklappt', { autoClose: 5000 })
                return
            }
            const other = otherUser?.firstName || 'Die andere Seite'
            if (data.agreement_status === 'active') {
                toast.success('🎬 Ausleihe bestätigt! Übergabe, Miete und Kaution klärt ihr direkt miteinander.', { autoClose: 6000 })
            } else if (data.agreement_status === 'both-accepted') {
                toast.success('🤝 Beide haben zugesagt – schließe die Ausleihe jetzt im Anfrage-Korb ab.', { autoClose: 6000 })
            } else if (decision === 'accept') {
                toast.success(`✅ Angenommen! ${other} bekommt Bescheid und bestätigt die Ausleihe.`, { autoClose: 5000 })
            } else if (decision === 'decline') {
                toast.info(`${side === 'owner' ? 'Abgelehnt' : 'Abgesagt'} – ${other} bekommt Bescheid.`, { autoClose: 5000 })
            }
            refreshAfterChange()
        } catch (error) {
            toast.error('Keine Verbindung – bitte versuche es gleich noch einmal', { autoClose: 4000 })
        } finally {
            setBusy(false)
        }
    }

    // Lieferung/Abholung aendern (nur Anbieter:in, solange die Anfrage offen ist)
    const handleAgreementEdit = () => {
        let decision = side === 'owner' ? 'owner_decision' : 'user_decision'
        let updatedAgreement

        //Handle agreement submission
        if((deliveryChoice || deliveryChoice === true) && deliveryAddress){
        updatedAgreement = {
            [decision]: selectedDecision,
            delivery: deliveryChoice,
            delivery_address: deliveryAddress
        }}else if (deliveryChoice || deliveryChoice === false){
        updatedAgreement = {
            [decision]: selectedDecision,
            delivery: deliveryChoice,
        }}else if (deliveryAddress){
        updatedAgreement = {
            [decision]: selectedDecision,
            delivery_address: deliveryAddress
        }}else{
        updatedAgreement = {
            [decision]: selectedDecision,}
        }

        if (!selectedDecision) {
            // Nur Lieferung aendern, Entscheidung bleibt wie sie ist
            delete updatedAgreement[decision]
        }
        if(deliveryChoice === true && !deliveryAddress){
            return toast.warn('Bitte gib eine Lieferadresse an.', { "autoClose" : 3000 })
        }

        fetch(`${apiUrl}rental/agreements/${allRentalAgreementsState[currentAgreementIndex]?.theAgreement.id}`, {
            method: "PATCH",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-TOKEN": getCookie('csrf_access_token'),
            },
            credentials: 'include',
            body: JSON.stringify(updatedAgreement),
        }).then(async (resp) => {
            const data = await resp.json().catch(() => ({}))
            if (!resp.ok) {
                toast.error(data.error || 'Das hat leider nicht geklappt', { "autoClose" : 4000 })
                return
            }
            toast.success('Lieferung gespeichert – die andere Seite sieht es sofort.', { "autoClose" : 3000 })
            resetAgreementForm()
            refreshAfterChange()
        })
    }

    // USEEFFECT FOR HAVING RIGHT ARROW NAD LEFT ARROW KEY trigger next and previous 
    useEffect(() => {
        const keyDownHandler = (e) => {
        if(e.key === 'ArrowRight'){
            goToNextAgreement()
        } else if(e.key === 'ArrowLeft'){
            goToPreviousAgreement()
        }}
        document.addEventListener("keydown", keyDownHandler)

        // clean up
        return () => {
          document.removeEventListener("keydown", keyDownHandler)
        }
      // eslint-disable-next-line react-hooks/exhaustive-deps -- Pfeiltasten-Handler; die Blaetter-Funktionen nutzen funktionale Updates, nur die Anzahl zaehlt
      }, [allRentalAgreementsState.length])

    // Go to next agreement,
    const goToNextAgreement = () => {
        //go to next agreement
        setCurrentAgreementIndex((prevIndex) =>
          prevIndex < allRentalAgreementsState.length - 1 ? prevIndex + 1 : 0
        )
        resetAgreementForm()
      }
    
    // Go to previous agreement,
    const goToPreviousAgreement = () => {
        //go to previous agreement
        setCurrentAgreementIndex((prevIndex) => (prevIndex > 0 ? prevIndex - 1 : allRentalAgreementsState.length - 1))
        resetAgreementForm()
    }

    // Handle a change in the delivery
    const handleDeliveryChange = (e) => {
        // IF IsDelivery set to false ( meaning it the checkbox was clicked again you set choice to false)
        setDeliveryChoice(e.target.value === 'true')
    }

    // Handles the actual toggle of the delivery /address
    const handleDeliveryToggle = () => {
        //Toggle delivery field, then set delivery to false if you click it again
        setIsDelivery(!isDelivery)
    }

    // Resets the agreement form
    const resetAgreementForm = () => {
        setIsDelivery(false);
        setDeliveryAddress('');
        setSelectedDecision('');
        setDeliveryChoice(null); // Explicitly set to null
    }

    // Delete a cart item
    const handleDeleteRentalAgreement = async (rentalAgreementId) => {
        try {
            const response = await fetch(`${apiUrl}rental/agreements/${rentalAgreementId}/${side}`, {
            method: 'DELETE',
            headers: {
                "X-CSRF-TOKEN": getCookie('csrf_access_token'),
            },
            credentials: 'include',
            })
            
            if (response.ok) {
            // Filter out the deleted item
            const updatedAgreements = allRentalAgreementsState.filter(agreement => agreement.theAgreement.id !== rentalAgreementId)
            setAllRentalAgreementsState(updatedAgreements)
            toast.success('Anfrage gelöscht', { "autoClose" : 3000 })
            announceRentalsChanged()
            setToggleDelete(false)
            checkSession()
            // Zur Liste statt „Ausleihe nicht gefunden“ (2026-10-21; die Adresse /handle/agreements/<id> gibt es nicht mehr)
            navigate('/dashboard', { state: { view: 'Rental Agreements' } })
            } else {
            const data = await response.json().catch(() => ({}))
            toast.error(data.error || 'Löschen hat nicht geklappt', { "autoClose" : 4000 })
            setToggleDelete(false)
            }
        } catch (error) {
            console.error('Fetch Error:', error)
            toast.error('Keine Verbindung – bitte versuche es gleich noch einmal', { "autoClose" : 3000 })
            // Handle fetch errors
        }
        }
    
        // Toggle for delete button
        const handleToggleDelete = () => {
        setToggleDelete(!toggleDelete)
        }

        const navigateBackToOwnerDash = () => {
            navigate(`/dashboard`)
        }
    
    if (requestedMissing) {
        return (
            <section className="bg-fp-dark min-h-screen px-4 py-16">
                <div className="max-w-md mx-auto bg-fp-dark-50 border border-fp-cyan/20 rounded-lg p-6 text-center">
                    <h1 className="ck-pixelschrift text-xl font-semibold text-fp-silver">Ausleihe nicht gefunden</h1>
                    <p className="text-fp-silver/70 text-sm mt-2">Diese Anfrage gibt es nicht mehr (z. B. zurückgezogen) oder sie gehört nicht zu deinem Konto.</p>
                    <button onClick={() => navigate('/dashboard', { state: { view: 'Rental Agreements' } })}
                        className="mt-5 bg-fp-amber text-fp-dark text-sm px-5 py-2.5 rounded-lg hover:bg-fp-cyan transition">
                        Zu meinen Anfragen
                    </button>
                </div>
            </section>
        )
    }

    return(
        <section className="bg-fp-dark min-h-screen">
        <div key={currentAgreementIndex} className="py-6 md:py-16 lg:py-20 mx-auto w-full max-w-7xl px-4 md:px-10">
            {/* B15: Seitentitel fuer Vorleseprogramme (sichtbar steht der Titel in der Karte) */}
            <h1 className="sr-only">Ausleihe{currentAgreement?.id ? ` ${currentAgreement.id}` : ''}</h1>
            <div className="flex flex-col items-start lg:flex-row lg:space-x-12">
           
            <div className="flex-[1_1_500px] max-[991px]:w-full max-[991px]:flex-none">
                <div className="max-w-3xl mb-8 md:mb-12 lg:mb-16">
                {rentalCardDisplay[currentAgreementIndex]}
                <AgreementStatusPanel
                    agreement={currentAgreement ? { ...currentAgreement, cart_item: { ...(currentAgreement.cart_item || {}), quantity: currentEntry?.quantity } } : currentAgreement}
                    side={side}
                    otherName={otherUser ? `${otherUser.firstName || ''}`.trim() : ''}
                    busy={busy}
                    onDecision={sendDecision}
                    onDelete={handleToggleDelete}
                    confirmCandidates={confirmCandidates}
                    isPlace={Boolean(currentEntry?.isPlace)}
                    onChanged={refreshAfterChange}
                    otherProfilePath={otherProfilePath}
                />
                {/* Handy (2026-10-17, CREWKIT_PROJEKTAUFBAU.md 21): Rueckgabe und Zustandsberichte einklappbar, mit
                    Zusammenfassung; offen, sobald sie dran sind. Beide gibt es nur bei laufender Ausleihe (sonst null). */}
                {currentAgreement?.agreement_status === 'active' ? <>
                <MobileSection title="Rückgabe & Schaden"
                    summary={handedOverOrReturning ? 'Rückgabe bestätigen · Schaden melden' : 'Erst nach der Übergabe · Schaden melden'}
                    defaultOpen={handedOverOrReturning} highlight={handedOverOrReturning} className="mt-6">
                <RentalReturnAndDamage
                    agreement={allRentalAgreementsState[currentAgreementIndex]?.theAgreement}
                    isPlace={Boolean(currentEntry?.isPlace)}
                    onUpdated={() => { checkSession(); setDamageRefresh(n => n + 1) }}
                    side={side}
                />
                </MobileSection>
                <MobileSection title="Zustand dokumentieren"
                    summary={waiting > 0 ? `${waiting === 1 ? 'Ein Bericht wartet' : `${waiting} Berichte warten`} auf deine Bestätigung`
                        : currentEntry?.isPlace ? 'Fotos zu Beginn und am Ende – schützt euch beide' : 'Fotos bei Abholung und Rückgabe – schützt euch beide'}
                    highlight={!currentAgreement?.handed_over_at || waiting > 0} className="mt-4">
                <ConditionReportSection
                    agreement={allRentalAgreementsState[currentAgreementIndex]?.theAgreement}
                    side={side}
                    isPlace={Boolean(currentEntry?.isPlace)}
                    serialNumber={currentEntry?.serialNumber || ''}
                    onWaiting={setWaitingReports}
                />
                </MobileSection>
                </> : <>
                <RentalReturnAndDamage
                    agreement={allRentalAgreementsState[currentAgreementIndex]?.theAgreement}
                    isPlace={Boolean(currentEntry?.isPlace)}
                    onUpdated={() => { checkSession(); setDamageRefresh(n => n + 1) }}
                    side={side}
                />
                <ConditionReportSection
                    agreement={allRentalAgreementsState[currentAgreementIndex]?.theAgreement}
                    side={side}
                    isPlace={Boolean(currentEntry?.isPlace)}
                    serialNumber={currentEntry?.serialNumber || ''}
                />
                </>}
                {/* Schadensfälle mit Status, Verlauf und Einigung -- auch nach Abschluss sichtbar (2026-10-20) */}
                <DamageCases agreementId={currentAgreement?.id} refreshKey={damageRefresh} />
                {/* Abgeschlossene Ausleihe: die Zustandsdokumentation ist weg (nur bei laufender Ausleihe), das Protokoll bleibt als Nachweis druckbar (4.11.2026) */}
                {currentAgreement?.agreement_status === 'completed' && (
                    <p className="mt-4 text-sm text-fp-silver/70">
                        <Link to={`/handle/agreements/${currentAgreement.id}/protokoll`} className="text-fp-cyan underline hover:text-fp-cyan/80">Übergabeprotokoll ansehen / drucken</Link>
                    </p>
                )}
                </div>

                {currentAgreement?.agreement_status === 'in-progress' && side === 'owner' && (
                <div className="mt-6 bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-4">
                <input
                type="checkbox"
                id="delivery_checkbox"
                name="delivery"
                value="delivery"
                checked={isDelivery}
                onChange={handleDeliveryToggle}
                className="text-fp-cyan"
                />
                <label htmlFor="delivery_checkbox" className="ml-2 text-fp-silver">Lieferung/Abholung ändern</label>

                {isDelivery && (
                    <div className="mt-4 flex flex-wrap gap-6">
                    <label className="inline-flex items-center font-medium text-fp-silver">
                        <input
                            type="radio"
                            className="form-radio text-fp-cyan"
                            name="decline_delivery"
                            value="false"
                            checked={deliveryChoice === false}
                            onChange={handleDeliveryChange}
                        />
                        <span className="ml-2">Abholung</span>
                    </label>
                    <label className="inline-flex items-center font-medium text-fp-silver">
                        <input
                            type="radio"
                            className="form-radio text-fp-cyan"
                            name="allow_delivery"
                            value="true"
                            checked={deliveryChoice === true}
                            onChange={handleDeliveryChange}
                        />
                        <span className="ml-2">Ich bringe es vorbei</span>
                    </label>
                    </div>
                )}
                {isDelivery && deliveryChoice && (
                    <input aria-label="Lieferadresse"
                        type="text"
                        placeholder="Lieferadresse"
                        name="delivery_address"
                        className="mt-3 block w-full px-3 py-2 bg-fp-dark-100 border border-fp-cyan/30 rounded-lg focus:outline-none focus:border-fp-cyan text-fp-silver"
                        value={deliveryAddress || ''}
                        onChange={(e) => setDeliveryAddress(e.target.value)}
                    />
                )}
                {isDelivery && (
                    <button
                    onClick={handleAgreementEdit}
                    disabled={busy}
                    className="mt-4 bg-fp-amber text-fp-dark text-sm px-5 py-2 rounded-lg transition duration-200 hover:bg-fp-cyan focus:outline-none disabled:opacity-50">
                    Lieferung speichern
                    </button>
                )}
                </div>
                )}

                {toggleDelete && (
                    <div className="fixed inset-0 bg-fp-dark/80 z-40 overflow-y-auto h-full w-full px-4" onClick={() => setToggleDelete(false)}>
                        <div className="relative top-20 mx-auto p-6 border border-fp-cyan/30 w-full max-w-md shadow-lg rounded-lg bg-fp-dark-50" onClick={(e) => e.stopPropagation()}>
                            <h3 className="text-lg font-medium leading-6 text-fp-silver">
                                {currentAgreement?.agreement_status === 'in-progress' || currentAgreement?.agreement_status === 'both-accepted'
                                    ? (side === 'owner' ? 'Anfrage wirklich ablehnen und löschen?' : 'Anfrage wirklich zurückziehen?')
                                    : 'Diese Anfrage aus der Liste löschen?'}
                            </h3>
                            <p className="mt-3 mb-6 text-fp-silver/70 text-sm">
                                Die Anfrage wird für euch beide gelöscht. {otherUser?.firstName || 'Die andere Seite'} bekommt Bescheid, falls sie noch offen war.
                            </p>
                            <div className="flex items-center justify-center gap-4">
                                <button
                                    onClick={() => handleDeleteRentalAgreement(currentAgreement?.id)}
                                    className="rounded-lg bg-fp-magenta-200 py-2 px-4 text-white hover:bg-red-600 transition"
                                >
                                    Ja, löschen
                                </button>
                                <button
                                    onClick={handleToggleDelete}
                                    className="rounded-lg bg-fp-dark-100 border border-fp-cyan/30 py-2 px-4 text-fp-silver transition"
                                >
                                    Abbrechen
                                </button>
                            </div>
                        </div>
                    </div>
                )}

            </div>

            <div className="flex-[1_1_500px] max-[991px]:w-full max-[991px]:flex-none bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-4">
                {/* Aufbewahrung (server core/retention.py, 2026-10-28) */}
                {currentAgreement?.content_purged_at && (
                    <p className="mb-3 rounded-lg border border-fp-silver/20 bg-fp-dark px-3 py-2 text-xs text-fp-silver/70">
                        Diese Ausleihe ist länger als 6 Monate vorbei. Kommentare, Zustandsberichte, Fotos und die Lieferadresse
                        wurden deshalb automatisch gelöscht.
                    </p>
                )}
                {/* Seit 2026-10-06: Ausschnitt aus dem EINEN Chat mit der Person (statt eigener
                    Kommentar-Kanal). Alte Kommentare zeigt RentalChat weiter mit an. */}
                <MobileSection title={`Nachrichten${otherUser?.firstName ? ` mit ${otherUser.firstName}` : ''}`}
                    summary="Ausschnitt aus eurem Chat zu dieser Ausleihe" className="mb-4">
                <RentalChat agreementId={currentAgreement?.id}
                    otherName={otherUser ? `${otherUser.firstName || ''}`.trim() : ''}
                    otherProfilePath={otherProfilePath} />
                </MobileSection>
                <div className="flex justify-center items-center space-x-4 mb-8">
                    <button
                        onClick={goToPreviousAgreement}
                        className="p-2 text-fp-cyan hover:text-fp-amber transition"
                        aria-label="Vorherige Vereinbarung">
                        <svg xmlns="http://www.w3.org/2000/svg" fill="currentColor" className="w-10 h-10" viewBox="0 0 16 16">
                        <path d="M16 14a2 2 0 0 1-2 2H2a2 2 0 0 1-2-2V2a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2zm-4.5-6.5H5.707l2.147-2.146a.5.5 0 1 0-.708-.708l-3 3a.5.5 0 0 0 0 .708l3 3a.5.5 0 0 0 .708-.708L5.707 8.5H11.5a.5.5 0 0 0 0-1"/>
                        </svg>
                    </button>

                    <button
                        onClick={goToNextAgreement}
                        className="p-2 text-fp-cyan hover:text-fp-amber transition"
                        aria-label="Nächste Vereinbarung">
                        <svg xmlns="http://www.w3.org/2000/svg" fill="currentColor" className="w-10 h-10" viewBox="0 0 16 16">
                        <path d="M0 14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V2a2 2 0 0 0-2-2H2a2 2 0 0 0-2 2zm4.5-6.5h5.793L8.146 5.354a.5.5 0 1 1 .708-.708l3 3a.5.5 0 0 1 0 .708l-3 3a.5.5 0 0 1-.708-.708L10.293 8.5H4.5a.5.5 0 0 1 0-1"/>
                        </svg>
                    </button>
                </div>

                {fromOwnerDash &&
              <button className="inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap rounded-lg bg-fp-amber px-5 text-sm font-medium text-fp-dark transition duration-200 hover:bg-fp-cyan"  onClick={navigateBackToOwnerDash}>
               Zurück zum Dashboard
              </button>}
            </div>
            </div>

        </div>
        </section>
    )
}

export default RentalAgreementDisplay;