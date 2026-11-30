import React,{useContext, useEffect, useState, Fragment} from "react";
import CartItem from "./CartItem";
import CreateNewCart from "./CreateNewCart";
import ApiUrlContext from '../Api'
import { Link, useNavigate } from "react-router";
import {toast} from 'react-toastify'
import { PAYMENTS_ENABLED } from '../utils/rentalPolicy'
import { UserSessionContext } from "../UserComponents/SessionContext";
import LoadingPage from "../ExtraPageComponents/LoadingPage";
import { getCookie } from '../utils/apiRequest';
import { PixelBild } from '../design/PixelIcon';

// Die rohen Vereinbarungs-Zustaende werden fuer den Filter zu 3 menschlichen
// Gruppen kondensiert -- niemand oeffnet seinen Warenkorb, um nach "both-accepted"
// zu filtern. Echter Lebenszyklus: in-progress -> both-accepted -> active -> completed.
// 'action' = du musst was tun (zusagen & abschliessen), 'waiting' = laeuft gerade.
const FILTER_BUCKETS = {
  all: null,
  action: ['both-accepted'],
  waiting: ['in-progress', 'pending', 'active'],
  done: ['completed'],
}
const FILTERS = [
  { key: 'all', label: 'Alle' },
  { key: 'action', label: 'Du bist dran' },
  { key: 'waiting', label: 'Läuft' },
  { key: 'done', label: 'Abgeschlossen' },
]

function Cart(){

  const { currentUser, role, setCurrentUser, checkSession} = UserSessionContext() 
  const apiUrl = useContext(ApiUrlContext)
  const [currentCart, setCurrentCart] = useState(0)
  const [cartData, setCartData] = useState([])
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [individualTotal, setIndividualTotal] = useState([])
  const [availableToCheckOutTotal, setAvailableToCheckOutTotal] = useState(0)

  const [cartItemFiltering, setCartItemFiltering] = useState('all')
  const [filteredCartItems, setFilteredCartItems] = useState([])
  const [cartItemsChecked] = useState({})

  const [isLoading, setIsLoading] = useState(true)

  const [toggleDelete, setToggleDelete] = useState(false)

  const navigate = useNavigate()

  // Rechtlich einzeln anzuklickende Zustimmungen (nicht in AGB-Haken gebündelt) --
  // je eine, klar formulierte Checkbox pro Sachverhalt, siehe CREWKIT_CORE.md 5.2.
  const [withdrawalConsent, setWithdrawalConsent] = useState(false)
  const [depositConsent, setDepositConsent] = useState(false)

  // Handles navigating to the checkout mit der Liste der Stripe-Sessions
  // (Mietgebuehr pro Owner + ggf. Kaution pro Ausleihe, siehe StripeCheckout.jsx)
  const handleCheckoutNavigation = (sessions) => {
    navigate('/checkout', { state: { sessions } });
  }

  useEffect(() => {

    let itemsBothPartiesAgreedOn = 0

    if(Array.isArray(individualTotal)){
  // Individual total is calculated inside of CartItem.jsx, values passed in via props below in the return.
  // Filter items belonging to the current cart, filter any time need something for x, so I'm trying to only track totals for this specific cart, filter by cart ID.
  const itemsInCurrentCartBothAgreed = individualTotal?.filter(item => item?.cart_id === cartData[currentCart]?.id && item?.agreement_status === 'both-accepted')

  // if(itemsInCurrentCartBothAgreed.length > 0){
  // } else{

  // Sum up the costs of these items in the users current cart
  itemsInCurrentCartBothAgreed.forEach((item) => {
    // Can likely just do a +1 here or prevCount => prevCount +1 state for the cart number

    if(item.isChecked) {
      itemsBothPartiesAgreedOn += item.cost
    }

  })

 }
// Calculates current carts total, and the available to check out total (meaning both parties accepted the rental agreement)
setAvailableToCheckOutTotal(itemsBothPartiesAgreedOn)

}, [cartData, individualTotal, currentCart])  // currentCart: Summe auch beim Korb-Wechsel neu (2026-09-30)

// Math to check for the total amounts both backend and front end

// useEffect(() => {
// }, [cartData, currentCart])

useEffect(() => {
  const statuses = FILTER_BUCKETS[cartItemFiltering]
  // Verwaiste Positionen rausfiltern: wurde das Equipment geloescht, ist item.equipment
  // null und das Rendering (item.equipment.make) wuerde crashen. Ebenso Positionen
  // ohne Vereinbarung.
  const items = (cartData[currentCart]?.cart_item || []).filter(
    item => item.equipment && item.agreements?.length > 0
  )
  if (!statuses) {
    // 'all' -> alle (validen) Objekte der Anfrage
    setFilteredCartItems(items)
  } else {
    // Gruppe -> Objekte, deren Vereinbarung einen der Zustaende der Gruppe hat
    setFilteredCartItems(
      items.filter(item => item.agreements.some(a => statuses.includes(a.agreement_status)))
    )
  }
}, [cartItemFiltering, cartData, currentCart, currentUser])

// UseEffect for initial cart load,
  useEffect(() => {
    if (role === 'user') {
      setCartData(currentUser.cart)
      setIsLoading(false)
    } else if (role === 'owner') {
      toast.warn(`🛒 Anbieter-Konten haben keine eigenen Anfragen.`,{
        "autoClose" : 2000
      })

    }
  }, [currentUser, currentCart, role])

  //If a user has no items in cart or no cart created display this instead
  if (role === 'owner'){
      return <div className="min-h-screen bg-fp-dark text-fp-silver/60 flex items-center justify-center">Für Anbieter-Konten nicht verfügbar.</div>
  }

  if (isLoading){
    return <LoadingPage loadDetails="Deine Anfrage" variant="rows" />
  }

  //Changes cart based on cart ID
  const handleCartChange = (e) => {
    const cartId = parseInt(e.target.value, 10) // assuming your IDs are integers
    const cartIndex = cartData.findIndex(cart => cart.id === cartId)
    setCurrentCart(cartIndex)
  }

  // //Needed to move this here to have the state update for a re-render, allows for creating a new cart.

  const addCart = (newCart) => {
    setCartData(prevCartData => {
      const updatedCartData = [...prevCartData, newCart]
      setCurrentCart(updatedCartData.length - 1) // Set currentCart to the index of the new cart
      return updatedCartData
    })
  }

  //Simple open modal for cart creation
  const toggleModal = () => {
    setIsModalOpen(!isModalOpen)
  }

  const cartOptions = currentUser?.cart?.length > 0 ? (
    cartData?.map((item) => (
      <option key={item.id} value={item.id}>{item.cart_name}</option>
    ))
  ) : (
    <option key="no-cart" value="" disabled>Keine Anfrage vorhanden</option>
  )

  // This function handles the actual checkout aspect, and grabbing the client_secret that is passed into the embedded from located in the StripeCheckout component. This is needed to create the options for the checkout provider.
  // Essentially we map over the filtered cart items (and we check to see if that item has been checked for checkout with isChecked) we then map over and send that item as json to the backend so we can map over it and include it in the line items for the checkout. In the end it just navigates you to the page and stripe handles checkout
  const handleCheckoutStripe = async () => {
    const itemsReadyForCheckout = filteredCartItems.filter(item => item.isChecked)
    .map(item => {
      return {
        agreement_status: item.agreements[0].agreement_status,
        delivery: item.agreements[0].delivery,
        delivery_address: item.agreements[0].delivery_address,
        quantity: item.quantity,
        price_cents_at_addition: item.price_cents_at_addition,
        price_cents_if_changed : item.price_cents_if_changed,
        rental_rate: item.rental_rate,
        rental_length: item.rental_length,
        equipment_id: item.equipment_id,
        cart_id: item.cart_id,
        cart_item_id: item.id,
        user_id: currentUser.id
      }
    })

    // Or I can likely use this : o, but this is just checkboxed, so I'd need something to determine it previously (cart amount ready to checkout )

    if (itemsReadyForCheckout.length === 0) {
      toast.warn(`🛒 Du hast noch nichts zum Abschließen ausgewählt.`,{
        "autoClose" : 2500
      })
      return
    }

    try {
      const response = await fetch(`${apiUrl}v1/checkout/sessions`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-TOKEN": getCookie('csrf_access_token'),
        },
        credentials: 'include',
        body: JSON.stringify({
          items: itemsReadyForCheckout,
          withdrawal_consent: withdrawalConsent,
          deposit_consent: depositConsent,
        }),
      })

      if (response.ok) {
        const data = await response.json()
        if (data.activated_without_payment || !data.sessions || data.sessions.length === 0) {
          toast.success('Alles kostenlos – die Ausleihe ist aktiv.', {
            "autoClose": 3000
          })
          await fetchAndUpdateCartData()
        } else {
          handleCheckoutNavigation(data.sessions)
        }
      } else {
        const errorData = await response.json()
        if (errorData.withdrawal_consent_required || errorData.deposit_consent_required) {
          toast.warn(`⚠️ ${errorData.error}`, { "autoClose": 4000 })
        } else {
          toast.warn(`🚧 Der Anbieter hat seine Zahlungs-Einrichtung wahrscheinlich noch nicht abgeschlossen, oder die verfügbare Menge stimmt nicht. Bitte kontaktiere den Anbieter dieses Equipments.`,{
          "autoClose" : 6000
          })
        }
        console.error('Error Response:', errorData)
      }
    } catch (error) {
      console.error('Fetch Error:', error)
    }
  }

// This function maps over the filteredCartItems, and is passed to cart_item to be incorporated with the checkbox. When an item is checked it gives the isChecked a value of true, which then allows for that item to be checked out. 
// This way if a user has say 5 items, and only wants to check out 2, they are able to select the 2 they'd like to checkout.
//If it matches, a new object is created using the spread operator to copy all existing properties of the item. Then, the `isChecked` property is set to the new value provided by the `isChecked` parameter.
const handleItemCheck = (cartItemId, isChecked) => {
  const updatedCartItems = filteredCartItems.map(item => 
    item.id === cartItemId ? {...item, isChecked} : item
  )
  setFilteredCartItems(updatedCartItems)
}

// Toggle for delete button
const handleToggleDelete = () => {
  setToggleDelete(!toggleDelete)
}

//Handles deleting the cart item!
const handleDeleteCart = async (cartId) => {
  try {
    const response = await fetch(`${apiUrl}user/${currentUser.id}/cart/${cartId}`, {
      method: 'DELETE',
      headers: { "X-CSRF-TOKEN": getCookie('csrf_access_token') },
      credentials: 'include',
    })

    if (response.ok) {
      // Filter out the deleted cart
      // Update the state
      await fetchAndUpdateCartData()
      setToggleDelete(!toggleDelete)
      toast.success(`💥 Anfrage gelöscht.`, {
        "autoClose": 2000
    })
    } else {
      const data = await response.json().catch(() => ({}))
      toast.error(data.error || `Löschen fehlgeschlagen – bitte erneut versuchen.`,
      {
        "autoClose" : 2000
      })
    }
  } catch (error) {
    // Handle fetch errors
    toast.error(`Löschen fehlgeschlagen – bitte erneut versuchen.`,
    {
      "autoClose" : 2000
    })
  }
}

const onItemDeleted = (deletedItemId) => {
  const updatedCartItems = filteredCartItems.filter(item => item.id !== deletedItemId)
  setFilteredCartItems(updatedCartItems)

  fetchAndUpdateCartData()
  
}

const fetchAndUpdateCartData = async () => {
  try {
    const response = await fetch(`${apiUrl}user/${currentUser.id}/cart`, { credentials: 'include' })
    if (response.ok) {
      const updatedCartData = await response.json()
      if (updatedCartData.length === 0) {
        // No carts are available
        setCartData([])
        setCurrentCart(-1) // Resetting currentCart
        checkSession()
      } else {
        // Carts are available
        setCartData(updatedCartData)
        setCurrentUser(prevUser => ({
          ...prevUser,
          cart: updatedCartData
        }))
        checkSession()
      }
    } else {
      const errorData = await response.json()
      console.error("An error occurred:", errorData.message)
      setCartData([])
      setCurrentCart(-1)
      checkSession()
      toast.error(`Fehler: ${errorData.message}`,
      {
        "autoClose" : 2000
      })
    }
  } catch (error) {
    // Handle network/JS errors
    console.error("A network or JavaScript error occurred:", error.message)
    toast.error(`Netzwerkfehler: ${error.message}`,
    {
      "autoClose" : 2000
    })
  }
}

  // Fuer die Zustimmungs-Checkboxen: was ist aktuell zum Checkout ausgewaehlt?
  const itemsChecked = filteredCartItems?.filter(item => item.isChecked) || []
  const hasPaidItem = availableToCheckOutTotal > 0
  const hasDeposit = itemsChecked.some(item => (item.agreements?.[0]?.deposit_amount_cents || 0) > 0)
  const canCheckout = (!hasPaidItem || withdrawalConsent) && (!hasDeposit || depositConsent)
  const checkoutLabel = itemsChecked.length === 0
    ? 'Ausgewählte abschließen'
    : hasPaidItem ? 'Weiter zur Zahlung' : 'Kostenlos abschließen'

    return(
      <div className="bg-fp-dark pt-10 pb-5">
        <div className="container mx-auto">
        <div className="container mx-auto px-6">
        <h1 className="mb-6 text-center text-2xl font-bold text-fp-silver flex items-center justify-center gap-2">
          <span className="text-fp-cyan">🛒</span> Deine Anfrage
        </h1>
        {/* Ruhige Ablauf-Zeile: erklaert das System in einem Satz, damit es sich
            nicht komplex anfuehlt. */}
        <p className="mb-5 text-center text-sm text-fp-silver/60 max-w-xl mx-auto px-4">
          {PAYMENTS_ENABLED ? (
            <>Anfrage senden → beide Seiten sagen zu → abschließen.
            <span className="text-fp-silver/55"> Eine Kaution wird nur reserviert, nicht abgebucht.</span></>
          ) : (
            <>Anfrage senden → Verleiher:in nimmt an → du bestätigst verbindlich (mit Übersicht der Absage-Regeln).</>
          )}
        </p>

        {/* Kompakte Filter-Pills statt 6 Radiobuttons */}
        <div className="mb-6 flex flex-wrap justify-center gap-2 px-4">
          {FILTERS.map(f => (
            <button
              key={f.key}
              onClick={() => setCartItemFiltering(f.key)}
              className={`px-3.5 py-1.5 rounded-full text-sm border transition-colors ${
                cartItemFiltering === f.key
                  ? 'bg-fp-cyan/20 border-fp-cyan/50 text-fp-cyan'
                  : 'bg-fp-dark-50 border-fp-cyan/10 text-fp-silver/60 hover:text-fp-silver hover:border-fp-cyan/30'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
        </div>
    
    <div className="mx-auto max-w-5xl justify-center px-6 md:flex md:space-x-6 xl:px-0">
      <div className="rounded-lg md:w-2/3">
      <select aria-label="Anfrage auswählen"
            key={`cart-select-${cartData.length}`}
            className="w-full max-w-full md:w-auto text-sm mb-3 font-medium text-fp-silver bg-fp-dark-100 border border-fp-cyan/20 rounded-lg px-3 py-2 outline-none focus:border-fp-cyan"
            value={currentCart >= 0 && currentCart < cartData.length ? cartData[currentCart].id : ''}
            onChange={handleCartChange}>
            <option value="" disabled>– Anfrage wählen –</option>
            {cartOptions}

      </select>
       {/* Button to open the modal */}
       <button
          onClick={toggleModal}
          className="bg-fp-cyan/20 border border-fp-cyan/40 text-fp-cyan text-sm px-4 py-2 rounded-lg hover:bg-fp-cyan/30 transition-colors ml-3 mb-2"
        >
          + Neue Anfrage
        </button>

        {!toggleDelete ? (
                <button
                    onClick={handleToggleDelete}
                    className="bg-fp-dark-100 border border-fp-magenta/30 text-fp-magenta-50 text-sm px-4 py-2 rounded-lg hover:bg-fp-magenta/10 transition-colors ml-3 mb-2"
                >
                    Anfrage löschen
                </button>
            ) : (
                <>
                    <button
                        onClick={() => handleDeleteCart(cartData[currentCart]?.id)}
                        className="bg-fp-magenta-200 text-white text-sm px-4 py-2 rounded-lg hover:bg-fp-magenta/80 transition-colors ml-3 mb-2"
                    >
                        Ja, löschen
                    </button>
                    <button
                        onClick={handleToggleDelete}
                        className="bg-fp-dark-100 text-fp-silver p-2 rounded-md hover:bg-fp-dark focus:outline-none focus:ring-2 focus:ring-fp-cyan/40 ml-4 mb-2"
                    >
                        Abbrechen
                    </button>
                </>
          )}

        {/* Modal */}
        {isModalOpen && (
          <div className="fixed inset-0 bg-opacity-50 z-40 mt-36 overflow-y-auto h-full w-full" onClick={toggleModal}>
            {/* Modal */}
            <div className="relative top-20 mx-auto p-5 border border-fp-cyan/20 w-96 shadow-2xl rounded-xl bg-fp-dark-50 z-50" onClick={(e) => e.stopPropagation()}>
              <div className="mt-3 text-center">
                <div className="mx-auto flex items-center justify-center h-12 w-12 rounded-full bg-green-100">
                <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" fill="#3b82f6" className="bi bi-cart-plus-fill" viewBox="0 0 16 16">
                  <path d="M.5 1a.5.5 0 0 0 0 1h1.11l.401 1.607 1.498 7.985A.5.5 0 0 0 4 12h1a2 2 0 1 0 0 4 2 2 0 0 0 0-4h7a2 2 0 1 0 0 4 2 2 0 0 0 0-4h1a.5.5 0 0 0 .491-.408l1.5-8A.5.5 0 0 0 14.5 3H2.89l-.405-1.621A.5.5 0 0 0 2 1H.5zM6 14a1 1 0 1 1-2 0 1 1 0 0 1 2 0zm7 0a1 1 0 1 1-2 0 1 1 0 0 1 2 0zM9 5.5V7h1.5a.5.5 0 0 1 0 1H9v1.5a.5.5 0 0 1-1 0V8H6.5a.5.5 0 0 1 0-1H8V5.5a.5.5 0 0 1 1 0z"/>
                </svg>
                </div>
                <h3 className="text-lg leading-6 font-medium text-fp-silver">Neue Anfrage anlegen</h3>
                <CreateNewCart addCart={addCart} toggleModal={toggleModal} setCurrentCart={setCurrentCart}/>
              </div>
            </div>
          </div>
        )}

      {/* <CreateNewCart addCart={addCart}/> */}

    {filteredCartItems && filteredCartItems.length > 0? (
        filteredCartItems.map((item) => {
          return (
            <CartItem
              key={item.id}  /* eindeutige Positions-ID; die fruehere Kombi aus Anzeige+Zeitstempel+Modell kam doppelt vor (React-Warnung) */
              equipment_image={item.equipment.equipment_image}
              equipmentId={item.equipment.id}
              make={item.equipment.make}
              model={item.equipment.model}
              cartItemRentalLength={item.rental_length}
              cartItemQuantity={item.quantity}
              priceCentsAtAddition={item.price_cents_at_addition}
              priceCentsIfChanged={item.price_cents_if_changed}
              depositAmountCents={item.agreements[0].deposit_amount_cents}
              setIndividualTotal={setIndividualTotal}
              cartItemId={item.id}
              cartId={item.cart_id}
              agreementStatus={item.agreements[0].agreement_status}
              agreementId={item.agreements[0]?.id}
              proceedToCheckout={cartItemsChecked[item.id]}
              handleItemCheck={handleItemCheck}
              setFilteredCartItems={setFilteredCartItems}
              filteredCartItems={filteredCartItems}
              onItemDeleted={onItemDeleted}
            />
          )
        })
      )  : (
        <p className="text-center text-fp-silver/60 py-10">
          {cartItemFiltering === 'all'
            ? 'Diese Anfrage ist noch leer – füge Equipment aus dem Katalog hinzu.'
            : 'Nichts in dieser Ansicht. Wechsle oben auf „Alle“.'}
        </p>
      )
    }

{cartData.length === 0 && (
          <div className="text-center p-10 text-fp-silver">
            <PixelBild name="koffer" scale={5} className="mb-4" />
            <h2 className="ck-pixelschrift text-2xl font-bold mb-4">Noch keine Anfrage</h2>
            <p className="text-fp-silver/60">Lege oben mit „+ Neue Anfrage“ eine an, um loszulegen.</p>
          </div>
        )}

      </div>
      {!PAYMENTS_ENABLED ? (
      <div className="mt-6 h-full rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-6 shadow-md md:mt-12 md:w-1/3 text-sm text-fp-silver/80 space-y-3">
        <p className="font-semibold text-fp-silver">Beta: keine Online-Zahlung</p>
        <p>Bestätigen, Ändern und Absagen machst du direkt in der jeweiligen Anfrage. Mehrere angenommene Teile von derselben Person bestätigst du dort gemeinsam.</p>
        <p>Miete und eine mögliche Kaution klärt ihr direkt miteinander.</p>
        <Link to="/dashboard" state={{ view: 'Rental Agreements' }} className="inline-block text-fp-cyan hover:text-fp-amber">Zu „Anfragen &amp; Ausleihen“ →</Link>
      </div>
      ) : (
      <div className="mt-6 h-full rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-6 shadow-md md:mt-12 md:w-1/3">
        <div className="mb-4 text-fp-silver">
          <div className="flex justify-between">
            <span>Zur Zahlung bereit:</span>
            <span className="font-semibold">{availableToCheckOutTotal.toFixed(2)} €</span>
          </div>
          <p className="mt-1 text-xs text-fp-silver/70">
            Kautionen werden separat als Autorisierung gehalten und bei Rückgabe freigegeben.
          </p>
        </div>

        {hasPaidItem && (
          <label className="mb-3 flex items-start gap-2 text-xs text-fp-silver/80">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 flex-shrink-0"
              checked={withdrawalConsent}
              onChange={(e) => setWithdrawalConsent(e.target.checked)}
            />
            Ich stimme zu, dass die Ausleihe sofort beginnt, sobald beide Seiten zugestimmt haben, und dass mein Widerrufsrecht damit erlischt (§ 356 Abs. 4 BGB).
          </label>
        )}

        {hasDeposit && (
          <label className="mb-3 flex items-start gap-2 text-xs text-fp-silver/80">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 flex-shrink-0"
              checked={depositConsent}
              onChange={(e) => setDepositConsent(e.target.checked)}
            />
            Mir ist bekannt, dass die Kaution nur als Reservierung auf meiner Zahlungsmethode gehalten wird — keine zusätzliche Abbuchung außer bei nachgewiesenem Schaden.
          </label>
        )}

        <button
        className="w-full rounded-md bg-fp-magenta-200 py-3 font-medium text-white transition-colors hover:bg-fp-magenta/80 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-fp-magenta-200"
        onClick={handleCheckoutStripe}
        disabled={!canCheckout}
        >
        {checkoutLabel}
        </button>
      </div>
      )}

      </div>
    </div>
  </div>
    )
}

export default Cart