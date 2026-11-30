import React, { useState, useEffect } from "react";
import RentalAgreementCard from "./RentalAgreementCard"
import { Link } from "react-router";
import { UserSessionContext } from "../UserComponents/SessionContext";
import { PixelBild } from '../design/PixelIcon';

// Gleiche Kondensierung wie im Warenkorb: die rohen Zustaende werden zu wenigen
// menschlichen Gruppen zusammengefasst. Echter Lebenszyklus:
// in-progress -> both-accepted -> active -> completed.
// Die alten Filter "Owner akzeptiert"/"User akzeptiert" (owner-accepted/user-accepted)
// waren tote Zustaende -- das Backend setzt sie nirgends, sie fanden also nie etwas.
// "Du bist dran" haengt von der SEITE ab (2026-10-05, gleiche Regeln wie der Server in
// core/rental_flow.attention_items): als Anbieter:in bei neuen Anfragen, als Mieter:in bei
// angenommenen Anfragen, beide bei faelligen Rueckgaben. Vorher stand hier nur
// 'both-accepted' -- neue Anfragen fuer die eigenen Anzeigen fand der Filter nie.
const isMyTurn = (a) => {
  const owner = a.perspective === 'owner'
  // Offener Änderungsvorschlag der ANDEREN Seite -> ich muss antworten
  if ((a.changes || []).some(c => c.status === 'pending' && c.proposed_by !== (owner ? 'owner' : 'user'))) return true
  if (a.agreement_status === 'in-progress') {
    return owner ? a.owner_decision === 'pending' : (a.owner_decision === 'accept' && a.user_decision !== 'accept')
  }
  if (a.agreement_status === 'both-accepted') return !owner
  if (a.agreement_status === 'active') {
    const mine = owner ? a.owner_return_confirmed : a.user_return_confirmed
    const theirs = owner ? a.user_return_confirmed : a.owner_return_confirmed
    const end = new Date(String(a.rental_end_date || '').slice(0, 10))
    return !mine && (theirs || (!isNaN(end) && end <= new Date()))
  }
  return false
}
const AGREEMENT_BUCKETS = {
  all: () => true,
  action: isMyTurn,
  waiting: (a) => !isMyTurn(a) && ['in-progress', 'both-accepted', 'active'].includes(a.agreement_status),
  done: (a) => a.agreement_status === 'completed',
}
const AGREEMENT_FILTERS = [
  { key: 'all', label: 'Alle' },
  { key: 'action', label: 'Du bist dran' },
  { key: 'waiting', label: 'Läuft' },
  { key: 'done', label: 'Abgeschlossen' },
]

let lastSessionRefresh = 0

function RentalAgreementsCollection({ setFromOwnerDash, fromOwnerDash}) {
    const { currentUser, role, checkSession } = UserSessionContext()
    // Liste beim Oeffnen frisch laden -- neue Anfragen kommen sonst erst nach einem Neuladen
    // der Seite dazu. Hoechstens alle 15 s: das Dashboard baut diese Liste bei jeder
    // Datenaenderung neu auf (sonst: neu laden -> neu aufbauen -> neu laden ...).
    useEffect(() => {
      if (Date.now() - lastSessionRefresh > 15000) {
        lastSessionRefresh = Date.now()
        checkSession()
      }
    }, [checkSession])
    const [sortedCards, setSortedCards] = useState([])
    const [agreementFiltering, setAgreementFiltering] = useState('newest')
    const [filterKeyWord, setFilterKeyWord] = useState('all')

  //This formatdate function takes the created_at and updated_at dates and changes them into a much simpler format. This reads like the following:
  // Created At: Dec 8, 2023, 07:00:00 PM
  // Updated At: Dec 8, 2023, 07:00:00 PM

  const formatDate = (date) => {
    // Was having a lot of issues and couldn't tell where from, so I wrote some validations to test what could be going wrong
    let newDate = new Date(date)
    // if not an instance of date, return null, but it should always be a date instance because of the newDate creation above
    if (!(newDate instanceof Date)) {
      console.error('Invalid date provided to formatDate:', newDate)
      return null
    }
    // Use options found inside of the above
    if (isNaN(newDate)) return null
    // Ausleihen sind tageweise: nur den Tag
    return newDate.toLocaleDateString('de-DE', { weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit' })
  }
  
  // (Die Filter-Pills setzen filterKeyWord direkt -- der frühere
  // handleRadioChange fuer die Radiobuttons wird nicht mehr gebraucht.)

  // userSortOption, checks whether newest is selected, only other option here is oldest, and sorts by that
  let userSortOption = agreementFiltering === 'newest' ?
  ((a, b) => new Date(b.created_at) - new Date(a.created_at)) : // Newest first
  ((a, b) => new Date(a.created_at) - new Date(b.created_at)) // Oldest first

  //useEffect to track the agreementFiltering 
  useEffect(() => {

    // Filtert nach der gewaehlten Gruppe (siehe AGREEMENT_BUCKETS oben) statt nach
    // einem einzelnen rohen Zustand.
    const filterAgreementsByStatus = (agreement) => (AGREEMENT_BUCKETS[filterKeyWord] || AGREEMENT_BUCKETS.all)(agreement)

    //   return filterKeyWord ? agreement.agreement_status === filterKeyWord : true

    // Flatten the agreements into a single array, I needed the cart, the cart_item for quantity etc, when everything is flattened, spread it into allAgreements
    // Jede Vereinbarung bekommt eine "perspective": bin ICH hier Mieter:in ('user') oder
    // Anbieter:in ('owner')? 2026-09-30: vorher entschied allein die Login-Rolle -- ein
    // Nutzerkonto mit eigenen Anzeigen (Shadow-Owner, siehe /check_session
    // incoming_agreements) sah Anfragen fuer seine Anzeigen dadurch nirgends.
    const outgoing = role === 'user' ? (currentUser?.cart ?? []).flatMap(cart =>
      // Verwaiste Positionen (Equipment geloescht) rausfiltern -- sonst crasht die
      // Karte beim Zugriff auf item.equipment.owner.id.
      (cart.cart_item ?? []).filter(item => item.equipment).flatMap(item =>
        (item.agreements ?? []).map(agreement => ({
          ...agreement,
          cartName: cart.cart_name,
          item,
          perspective: 'user',
        }))
      )
    ) : []
    const incomingSource = role === 'owner' ? currentUser?.agreements : currentUser?.incoming_agreements
    const incoming = (incomingSource ?? [])
      .filter(agreement => agreement?.cart_item?.equipment)
      .map(agreement => ({ ...agreement, perspective: 'owner' }))
    let allAgreements = [...outgoing, ...incoming]

    // Check agreements before filtering

    //If filterKeyWord exists and is not equal to none, go ahead and filter with the function 
    if (filterKeyWord && filterKeyWord !== 'all') {
      // Check agreements after filtering
      allAgreements = allAgreements.filter(filterAgreementsByStatus)
    }

    // if (filterKeyWord && filterKeyWord !== 'none') {
    //   // Check agreements after filtering
    //   allAgreements = allAgreements.filter(filterAgreements)

    // Sort the ( possibly filtered) agreements. Agreements are always sorted regardless if filtering occurs or not.
    const sortedAgreements = allAgreements.sort(userSortOption)

    // Map over sorted agreements to create the cards
    // Kennzeichnung nur noetig, wenn beide Sorten in derselben Liste stehen koennen
    const showPerspectiveBadge = role === 'user' && !!currentUser?.shadow_owner_id
    const cards = sortedAgreements?.map(agreement => (
      agreement.perspective === 'user' ? (
        <RentalAgreementCard
        compact
          key={`${agreement?.id}-${agreement?.created_at}`} // Unique key based on ID and created_at
          rentalId={agreement?.id}
          cartName={agreement?.cartName}
          quantity={agreement?.item.quantity}
          equipmentName={agreement?.item?.equipment?.name}
          isPlace={['location', 'studio'].includes(agreement?.item?.equipment?.listing_type)}
          equipmentModel={agreement?.item?.equipment?.model}
          equipmentMake={agreement?.item?.equipment?.make}
          rentalStart={formatDate(agreement?.rental_start_date)}
          rentalEnd={formatDate(agreement?.rental_end_date)}
          rentalDelivery={agreement?.delivery}
          rentalDeliveryAddress={agreement?.delivery_address}
          rentalRevisions={agreement?.revisions}
          rentalStatus={agreement?.agreement_status} ownerDecision={agreement?.owner_decision}
          rentalCreatedAt={agreement?.created_at}
          rentalUpdatedAt={agreement?.updated_at}
          renterFirstName={currentUser?.firstName}
          renterLastName={currentUser?.lastName}
          renterId={currentUser?.id}
          state={agreement?.item?.equipment?.state }
          city={agreement?.item?.equipment?.city }
          address={agreement?.item?.equipment?.address }
          address_line_2={agreement?.item?.equipment?.address_line_2 }
          postal_code={agreement?.item?.equipment?.postal_code}
          ownerEmail={agreement?.item?.equipment?.owner?.email}
          ownerFirstName={agreement?.item?.equipment?.owner?.firstName}
          ownerLastName={agreement?.item?.equipment?.owner?.lastName}
          ownerId={agreement?.owner_id ?? agreement?.item?.equipment?.owner?.id}
          equipmentId={agreement?.item?.equipment?.id}
          ownerLinkedUserId={agreement?.item?.equipment?.owner?.linked_user_id}
          setFromOwnerDash={setFromOwnerDash}
          fromOwnerDash={fromOwnerDash}
          existingReviews={agreement.review}
          perspective="user"
          showPerspectiveBadge={showPerspectiveBadge}
        />
      ) : (
      <RentalAgreementCard
        compact
        key={agreement?.id}
        rentalId={agreement?.id}
        cartName={agreement?.cart_item?.cart?.cart_name}
        quantity={agreement?.cart_item?.quantity}
        equipmentName={agreement?.cart_item?.equipment?.name}
        isPlace={['location', 'studio'].includes(agreement?.cart_item?.equipment?.listing_type)}
        equipmentModel={agreement?.cart_item?.equipment?.model}
        equipmentMake={agreement?.cart_item?.equipment?.make}
        rentalStart={formatDate(agreement?.rental_start_date)}
        rentalEnd={formatDate(agreement?.rental_end_date)}
        rentalDelivery={agreement?.delivery}
        rentalDeliveryAddress={agreement?.delivery_address}
        rentalRevisions={agreement?.revisions}
        rentalStatus={agreement?.agreement_status} ownerDecision={agreement?.owner_decision}
        rentalCreatedAt={agreement?.created_at}
        rentalUpdatedAt={agreement?.updated_at}
        renterFirstName={agreement?.cart_item.cart.user.firstName}
        renterLastName={agreement?.cart_item.cart.user.lastName}
        renterId = {agreement?.user_id ?? agreement?.cart_item?.cart.user?.id}
        /* Standort der Ausleihe = Standort der Anzeige (vorher die Konto-Adresse, die
           davon abweichen kann); Konto-Adresse nur noch als Rueckfall. */
        state={agreement?.cart_item?.equipment?.state ?? currentUser?.state}
        city={agreement?.cart_item?.equipment?.city ?? currentUser?.city}
        address={agreement?.cart_item?.equipment?.address ?? currentUser?.address}
        address_line_2={agreement?.cart_item?.equipment?.address_line_2 ?? currentUser?.address_line_2}
        postal_code={agreement?.cart_item?.equipment?.postal_code ?? currentUser?.postal_code}
        ownerEmail ={currentUser?.email}
        ownerFirstName = {currentUser?.firstName}
        ownerLastName ={currentUser?.lastName}
        ownerId = {agreement?.owner_id ?? currentUser?.id}
        equipmentId={agreement?.cart_item?.equipment?.id}
        ownerLinkedUserId={role === 'user' ? currentUser?.id : null}
        setFromOwnerDash={setFromOwnerDash} 
        fromOwnerDash={fromOwnerDash}
        existingReviews={agreement.review}
        perspective="owner"
        showPerspectiveBadge={showPerspectiveBadge}
      />
      )
  ))
    // Update state to cause re-render
    setSortedCards(cards)
      //Refires whenever current user changes, agreementFiltering(prop brought in from the parent to decide what you're filtering by) and key word
  // eslint-disable-next-line react-hooks/exhaustive-deps -- role/fromOwnerDash aendern sich nur zusammen mit currentUser bzw. sind reine Durchreichungen; userSortOption leitet sich aus agreementFiltering ab
  }, [currentUser, agreementFiltering, filterKeyWord])

  const handleAgreementSelection = (event) => {
    setAgreementFiltering(event.target.value)
  }

    return (
      <div className="px-3 py-3 md:p-4">
        {role !== 'owner' && (
          <p className="hidden md:block text-sm text-fp-silver/60 mb-2">
            Hier stehen deine Anfragen und die Anfragen für deine Anzeigen. Mehrere Dinge auf einmal anfragen:{' '}
            <Link to="/cart" className="text-fp-cyan hover:text-fp-amber underline underline-offset-2">Anfrage-Korb</Link>
          </p>
        )}
        {/* Handy (2026-10-19): Sortierung und Anfrage-Korb in einer Zeile statt Erklaertext + eigener Zeile */}
        <div className="flex items-center justify-between gap-3 mb-2 md:mb-0">
        <select
                className="block appearance-none w-auto bg-fp-dark-100 border border-fp-cyan/30 text-fp-silver py-1.5 px-3 md:py-2 md:px-4 rounded-lg text-sm focus:outline-none focus:border-fp-cyan md:my-2"
                value={agreementFiltering}
                onChange={handleAgreementSelection}
                aria-label="Sortierung"
            >
                <option value="newest">Neueste zuerst</option>
                <option value="oldest">Älteste zuerst</option>
        </select>
        {role !== 'owner' && (
          <Link to="/cart" className="md:hidden text-sm text-fp-cyan">Anfrage-Korb ›</Link>
        )}
        </div>

        {/* Kompakte Filter-Pills -- gleiche Sprache und Gruppen wie im Warenkorb,
            damit sich beide Seiten wie dieselbe Anwendung anfuehlen. Handy: eine wischbare Zeile. */}
        <div className="flex items-center gap-1.5 md:gap-2 mb-3 md:mb-4 overflow-x-auto md:flex-wrap md:overflow-visible [&>*]:shrink-0">
          {AGREEMENT_FILTERS.map(f => (
            <button
              key={f.key}
              type="button"
              onClick={() => setFilterKeyWord(f.key)}
              className={`px-2.5 py-1 text-xs md:px-3.5 md:py-1.5 md:text-sm rounded-full whitespace-nowrap border transition-colors ${
                filterKeyWord === f.key
                  ? 'bg-fp-cyan/20 border-fp-cyan/50 text-fp-cyan'
                  : 'bg-fp-dark-50 border-fp-cyan/10 text-fp-silver/60 hover:text-fp-silver hover:border-fp-cyan/30'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

  <div className="flex flex-col md:flex-row md:flex-wrap justify-start gap-2 md:gap-4">
    {sortedCards?.length > 0 ? sortedCards : (
                <div className="flex flex-col items-center justify-center p-8 bg-fp-dark-50 border border-fp-cyan/20 rounded-lg max-w-md">
                    <PixelBild name="koffer" scale={5} className="mb-4" klassik={
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 150" className="w-32 h-24 mb-4">
                        <rect width="200" height="150" fill="#0D1224" rx="8"/>
                        <circle cx="100" cy="60" r="25" fill="#00D9FF" opacity="0.2"/>
                        <path d="M90 55 L100 65 L110 50" stroke="#00D9FF" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" fill="none"/>
                        <rect x="60" y="100" width="80" height="6" rx="3" fill="#F4A460" opacity="0.5"/>
                      </svg>
                    } />
                    <p className="text-base text-center text-fp-silver font-medium">
                      {filterKeyWord === 'action' ? 'Gerade wartet nichts auf dich.'
                        : filterKeyWord === 'all' ? 'Noch keine Anfragen.'
                        : 'Hier ist gerade nichts.'}
                    </p>
                    {filterKeyWord === 'all' && (
                      <p className="text-sm text-center text-fp-silver/60 mt-2">
                        Stöbere im <Link to="/equipment" className="text-fp-cyan hover:text-fp-amber underline underline-offset-2">Equipment</Link> und frag an –
                        oder <Link to="/list_equipment" className="text-fp-cyan hover:text-fp-amber underline underline-offset-2">gib selbst eine Anzeige auf</Link>.
                        Anfragen für deine Anzeigen erscheinen dann auch hier.
                      </p>
                    )}
                </div>
            )}
  </div>
  </div>
    )
}

export default RentalAgreementsCollection;

//Need to find a way to map over an array that's nested inside of an array.
//Went with flat map, but since there's another nested array inside of cart.cart_item, I needed to flatten that also, and finally, I map over item.agreements to get the agreement dates.
//Luckily with flatmap, everything was available!
