import React, { useContext, useState, useEffect, useRef, Fragment } from 'react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import Calendar from '../CalendarComponents/Calendar'
import CreateNewCart from './CreateNewCart'
import {toast} from 'react-toastify'
import { announceRentalsChanged } from '../RentalComponents/useRentalSummary'
import useDisclaimer from '../hooks/useDisclaimer'
import DisclaimerModal from '../ExtraPageComponents/DisclaimerModal'
import PolicyBox, { usePolicyPreview } from '../RentalComponents/PolicyBox'
import { useConfirm } from '../components/ConfirmDialog'
import { daysBetween, unusualRentalText, formatCents } from '../utils/rentalPolicy'
import { getCookie } from '../utils/apiRequest'
import { listingTitle } from '../utils/links'
import { imgProps, SIZES } from '../utils/images'
import { addressLine } from '../utils/address'
import RulesAcceptance, { needsRules } from '../components/RulesAcceptance'

function AddToCartModal({equip_id, oneEquipment, toggleModal, isModalOpen }){

  //Grab apiUrl from context + user info
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser, role, checkSession } = UserSessionContext()
  const { showModal: showDisclaimer, requireDisclaimer, onAccept: onDisclaimerAccept, onClose: onDisclaimerClose } = useDisclaimer()

  //States to capture info, day ranges, costs, length of rental, quantity, and track modal, cart
  //This might be multiple states for now, but the plan is to convert it to one big state object.
  const [selectedRate] = useState("daily")
  const [dayRange] = useState('days')
  const [rentalLength, setRentalLength] = useState(1)
  const [equipmentQuantity, setEquipmentQuantity] = useState(1)
  const [currentCart, setCurrentCart] = useState(null) 
  const [cartData, setCartData] = useState([])
  const [isDelivery, setIsDelivery] = useState(false)
  const [rulesAccepted, setRulesAccepted] = useState(false)   // Leihregeln der Institution gelesen (I27)
  // Abholung vorausgewählt (2026-10-21): vorher musste man sie anklicken, auch wenn Lieferung gar nicht angeboten wird
  const [deliveryAddress, setDeliveryAddress] = useState('Pickup')

  const [isNewCartModalOpen, setIsNewCartModalOpen] = useState(false)
  
  //State for calendar
  const [startRental, setStartRental] = useState('')
  const [endRental, setEndRental] = useState('')

  //Destructure for equipment_price
  const { equipment_image } = oneEquipment
  // Bestand: seit 2026-10-05 als stock_total vom Server (status[0] war der ÄLTESTE Eintrag)
  const stockTotal = oneEquipment?.stock_total || 1
  const isPlace = ['location', 'studio'].includes(oneEquipment?.listing_type)
  const policy = usePolicyPreview(apiUrl, equip_id, startRental, endRental, equipmentQuantity)
  const [confirmDialog, ask] = useConfirm()

  // Swapped the ifs here to test whether the role is user (not really needed since button is hidden, but hey, better than not doing it?) and whether current cart exists. if it does, exit the if, and just set cart data.
  // Nur echte Sammel-Anfragen zur Auswahl (2026-10-21): Direktanfragen sind schon gesendet und archivierte erledigt –
  // vorher standen sie mit in der Liste, und neue Teile landeten in „Direktanfrage: …“. Neueste zuerst.
  const collections = (currentUser?.cart || [])
    .filter(c => !(c.cart_name || '').startsWith('Direktanfrage') && c.cart_status !== 'archived')
    .sort((a, b) => b.id - a.id)
  useEffect(() => {
    if (role === 'user' && currentCart != null) {
    setCartData(collections)
    } else if (role === 'user' && collections.length > 0){
    setCartData(collections)
    setCurrentCart(collections[0])
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps -- collections wird aus currentUser abgeleitet
  }, [currentUser, role, currentCart])

  const currentUserAddress = addressLine(currentUser)

  const addCart = (newCart) => {
    setCartData((cartData) => [...cartData, newCart])
  }

  // Cart options are mapped from a users cart data, using the value to find and set current cart
  const cartOptions = cartData?.map((item) => {
    return (
    <Fragment key={`${item.id} ${item.cart_name}`}>
    <option className="text-black"value={item.id}>{item.cart_name}</option> 
    </Fragment>)
  })

  // //Toggles modal to ADD to cart

 //Toggles modal to CREATE a new cart
  const toggleCartCreationModal = () => {
    setIsNewCartModalOpen(!isNewCartModalOpen)
}
  
  //Selects which cart you're trying to add it to
  const handleCartChange = (e) => {
    // this has been grabbing the ID. But I made currentCart an object, wonder if it is the best practice? I think so.
    // Ended up using a variable to grab the target . value, state would set it in one go, and then you'd need to click again to get that state value.
    const selectedCartId = e.target.value

    const selectedCart = cartData.find(item => item.id.toString() === selectedCartId)
    if (selectedCart) {
        setCurrentCart(selectedCart)
    }
  }

    //----------------------
    // -1 on quantity
    const decrementQuantity = () => {
      setEquipmentQuantity((prevequipmentQuantity) => (prevequipmentQuantity > 1 ? prevequipmentQuantity - 1 : 1))
    }

    // +1 on quantity (capped at available_quantity)
    const incrementQuantity = () => {
      setEquipmentQuantity(prevequipmentQuantity =>
        prevequipmentQuantity < stockTotal ? prevequipmentQuantity + 1 : stockTotal
      )
    }

  // Handles adding item to cart, may need to create a cart first, haha...ha......ha.
  // So the post works, but you have to play around with it, I needto capture values prior to 

  const sendingRef = useRef(false)   // kein doppeltes Absenden während die Anfrage läuft (2026-10-21)
  async function handleAddToCartClick() {
    if (sendingRef.current) return
    if(startRental === '' || endRental === ''){
      return toast.warn('📆 Bitte zuerst ein Datum wählen.',
        {
        "autoClose" : 2000
        })
    } if(deliveryAddress ===''){
      return toast.warn(`📆 Bitte Lieferadresse angeben oder Abholung wählen.`,
      {
      "autoClose" : 2000
      })
    }
    if (needsRules(oneEquipment) && !rulesAccepted) {
      return toast.warn('Bitte bestätige zuerst, dass du die Leihregeln gelesen hast.', { autoClose: 3000 })
    }
    if (!currentCart || Object.keys(currentCart).length === 0) {
      return toast.warn(`📋 Bitte Anfrage auswählen oder neue erstellen.`,
      {
      "autoClose" : 2000
      })
    }
    // Ungewöhnlich viel oder lange? EINE gemeinsame Rückfrage für Menge und Dauer
    const unusual = unusualRentalText({ name: oneEquipment.name, unitValue: oneEquipment.estimated_value,
      quantity: equipmentQuantity, days: rentalLength, isPlace })
    if (unusual && !(await ask({ title: 'Stimmt die Anfrage so?', text: unusual }))) return
    let newCartItem ={
      'rental_length' : rentalLength,
      'rental_rate' : selectedRate,
      'quantity' : equipmentQuantity,
      'equipment_id' : equip_id
    }
    // Have useEffect to fix initial load and selecting first in users cart array
    sendingRef.current = true
    setTimeout(() => { sendingRef.current = false }, 4000)
    fetch(`${apiUrl}cart/${currentCart?.id}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-TOKEN": getCookie('csrf_access_token'),
        },
        body: JSON.stringify(newCartItem),
        credentials: 'include'
      }).then((resp) => {
        if (resp.ok) {
          resp.json().then((newCartData) => {
            if(startRental && endRental){
            let cartAndEquipment = {
              'cart_id': currentCart.id,
              'equipment_id': oneEquipment.id
            }

            let newRentalAgreement = {
              'rental_start_date': new Date(startRental).toISOString(),
              'rental_end_date': new Date(endRental).toISOString(),
              'owner_id': oneEquipment.owner_id,
              'user_id': currentUser.id,
              'cart_item_id': newCartData.id,
              'delivery' : isDelivery,
              'delivery_address': deliveryAddress,
              'rules_accepted': needsRules(oneEquipment) ? rulesAccepted : undefined
            }

            //Spread two above objects into the bodyData object
            let bodyData = {
              ...cartAndEquipment,
              ...newRentalAgreement
            }

            fetch(`${apiUrl}rental/agreements`, {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
                "X-CSRF-TOKEN": getCookie('csrf_access_token'),
              },
              body: JSON.stringify(bodyData),
              credentials: 'include'
            }).then(async (resp) => {
              if (resp.ok) {
                await resp.json().catch(() => null)
                toast.success(`✓ Angefragt: ${newCartItem.quantity}x ${oneEquipment.name}. Du bekommst Bescheid, sobald geantwortet wird.`,
                {
                  "autoClose" : 4000
                })
                announceRentalsChanged()
                checkSession()
                toggleModal()   // Fenster schließen (2026-10-21: blieb offen -> zweite Anfrage per Doppel-Klick möglich)
              } else {
                // Anfrage abgelehnt (z. B. schon verliehen, eigene Anzeige, Datum in der
                // Vergangenheit): Grund zeigen und die eben angelegte Korb-Position wieder
                // entfernen, statt sie als "Leiche" ohne Anfrage im Korb liegen zu lassen.
                const err = await resp.json().catch(() => ({}))
                toast.error(err.error || 'Die Anfrage hat nicht geklappt', { "autoClose" : 6000 })
                fetch(`${apiUrl}cart/item/${newCartData.id}`, {
                  method: 'DELETE',
                  headers: { "X-CSRF-TOKEN": getCookie('csrf_access_token') },
                  credentials: 'include',
                }).finally(() => checkSession())
              }
            })}
          })
        } else{
          return resp.json().catch(() => ({})).then(err => toast.error(err.error || `Das hat nicht geklappt – bitte versuche es gleich noch einmal.`,
          {
          "autoClose" : 8000
          }))
        }
      })
  }

  // Calculate rental length in days from date difference
  useEffect(() => {
    if (startRental && endRental) {
      setRentalLength(daysBetween(startRental, endRental))   // erster und letzter Tag zählen mit
    }
  }, [startRental, endRental]) 
  //toast

  const handleCheckboxChange = (e) => {
    if (e.target.checked) {
        // If the checkbox is checked, set the delivery address to the user's address
        setDeliveryAddress(currentUserAddress)
    } else {
        // If the checkbox is unchecked, clear the delivery address
        setDeliveryAddress('')
    }
  }

  const handlePickupChange = () => {
        // If pickup selected setDelivery to false
        setIsDelivery(false)
        // If the checkbox is unchecked, clear the delivery address
        setDeliveryAddress('Pickup')
  }

    return(
      <>
      <button onClick={() => requireDisclaimer(toggleModal)} className="block text-white bg-fp-magenta-200 hover:bg-fp-magenta/80 focus:ring-4 focus:outline-none focus:ring-fp-magenta/30 font-medium rounded-lg text-sm px-5 py-2.5 text-center" type="button">
      Zur Anfrage hinzufügen
      </button>
      <DisclaimerModal show={showDisclaimer} onAccept={onDisclaimerAccept} onClose={onDisclaimerClose} />
      {confirmDialog}
      {isModalOpen && (
      <div
          id="authentication-modal"
          tabIndex="-1"
          aria-hidden="true"
          onClick={toggleModal}
          className="fixed top-0 left-0 right-0 bottom-0 z-50 flex justify-center items-center overflow-x-hidden overflow-y-auto bg-black/50 backdrop-blur-sm"
      >
          <div className="relative w-full max-w-2xl max-h-3/5 bg-fp-dark-50 rounded-lg shadow-xl border border-fp-cyan/20 overflow-y-auto" onClick={(e) => e.stopPropagation()}>
              <div className="">
                  <button
                      onClick={toggleModal}
                      type="button"
                      className="absolute top-3 right-2.5 text-fp-silver bg-fp-dark hover:bg-fp-cyan/20 hover:text-fp-cyan rounded-lg text-sm w-8 h-8 ml-auto inline-flex justify-center items-center transition-colors"
                  >
                      X
                  </button>

                  <div className="px-6 py-6 lg:px-8 overflow-y-auto">
                      <h3 className="mb-4 text-xl font-medium text-fp-silver">Meine Anfrage</h3>
                      <div className="space-y-6 " action="#">
                          <div className="flex justify-between">

                              <div className="flex items-start">
                                  {/* ANFRAGE SELECTION*/}
                                  <select aria-label="Anfrage auswählen"
                                        className="text-sm font-medium bg-fp-dark text-fp-silver border-2 border-fp-cyan/30 rounded px-2 py-1"
                                        value={currentCart?.id}
                                        onChange={handleCartChange}>
                                        {cartOptions}
                                  </select>
                                  <p className="text-sm ml-2 font-medium text-fp-silver/70">
                                  Prüfe, ob die richtige Anfrage ausgewählt ist.
                                  </p>
                              </div>
                          </div>

                          <div className="space-y-6 overflow-y-auto max-h-96">

                          {/* Equipment Details */}
                          <div className="justify-between mb-6 rounded-lg bg-fp-dark border border-fp-cyan/20 p-6 shadow-md sm:flex sm:justify-start">
                              {/* Image Preview */}
                              <img {...imgProps(equipment_image, SIZES.card)} alt="Anzeigenfoto" className=" object-contain w-full rounded-lg sm:w-40" />

                              <div className="sm:ml-4 sm:flex sm:w-full sm:justify-between">
                                  {/* Product Details */}
                                  <div className="mt-5 sm:mt-0">
                                      <h2 className="text-lg font-bold text-fp-silver">{listingTitle(oneEquipment.make, oneEquipment.name)}</h2>
                                      <p className="mt-1 text-xs text-fp-silver/70 mb-2">{oneEquipment.model}</p>
                                      
                                      <Calendar startRental={startRental} setStartRental={setStartRental} endRental={endRental} setEndRental={setEndRental} durationType={dayRange} duration={rentalLength}/>
                                      
                                      {/* THE BUTTONS TO TOGGLE DELIVERY AND OR PICK UP */}
                                      <div className="mt-4">
                                      <div className="mt-4 flex items-center">
                                        <label className="inline-flex items-center">
                                            <input
                                                type="radio"
                                                className="form-radio"
                                                name="deliveryOption"
                                                value="pickup"
                                                checked={!isDelivery}
                      onChange={handlePickupChange}
                                            />
                                            <span className="ml-2 font-bold text-fp-silver">Abholung</span>
                                        </label>

                                        {oneEquipment.delivery === 'True' ?
                                        <label className="inline-flex items-center ml-6">
                                            <input
                                                type="radio"
                                                className="form-radio"
                                                name="deliveryOption"
                                                value="delivery"
                                                checked={isDelivery}
                        onChange={() => { setIsDelivery(true); setDeliveryAddress('') }}
                                            />
                                            <span className="ml-2 font-bold text-fp-silver">Lieferung</span>
                                        </label>
                                        :
                                        <span className="ml-4 font-bold text-fp-silver/60">Lieferung nicht verfügbar</span>}
                                        </div>
                                        {isDelivery && (
                                          <> 
                                          {/* https://www.w3schools.com/jsref/prop_radio_defaultchecked.asp#:~:text=Description,default%2C%20otherwise%20it%20returns%20false. */}
                                          <label className="inline-flex items-center">
                                          <input
                                              type="checkbox"
                                              className="form-checkbox"
                                              name="delivery_address"
                                              checked={!!currentUserAddress && deliveryAddress === currentUserAddress}
                                              onChange={handleCheckboxChange}
                                          />
                                            <span className="ml-2 font-bold text-fp-silver">Meine Adresse verwenden</span>
                                        </label>
                                            <input aria-label="Lieferadresse"
                                                type="text"
                                                placeholder="Lieferadresse"
                                                name="delivery_address"
                                                className="mt-2 block w-full px-3 py-2 bg-fp-dark border border-fp-cyan/30 rounded-md shadow-sm focus:outline-none focus:ring-fp-cyan/50 focus:border-fp-cyan text-fp-silver"
                                                value={deliveryAddress}
                                                onChange={(e) => setDeliveryAddress(e.target.value)}
                                            />
                                          </>
                                        )}
                                    </div>
                                          {/* This is the div holding the calendar also */}
                                  </div>

                                  <div className="mt-4 flex justify-between sm:space-y-6 sm:mt-0 sm:block sm:space-x-6">
                                      {/* Menge -- 2026-09-27: nur zeigen, wenn wirklich mehr als 1 Stueck
                                          existiert (der Ersteller haette sonst "mehrere Stueck" gar nicht
                                          angegeben), siehe ProductForm.jsx "Ich habe mehrere Stück davon". */}
                                      {stockTotal > 1 && !isPlace && (
                                      <div className="flex items-center justify-end space-x-2">
                                          {/* Quantity Adjustment */}
                                          <span className='text-fp-silver'> Menge </span>
                                          <button type="button" aria-label="Eins weniger" className="cursor-pointer rounded-l bg-fp-dark border border-fp-cyan/30 py-1 px-3.5 duration-100 hover:bg-fp-cyan hover:text-fp-dark" onClick={decrementQuantity}>-</button>
                                          <input aria-label="Menge"
                                                className="h-8 w-8 border border-fp-cyan/30 bg-fp-dark text-fp-silver text-center text-xs outline-none"
                                                type="number"
                                                value={equipmentQuantity}
                                                onChange={(e) => setEquipmentQuantity(Math.min(stockTotal, Math.max(1, parseInt(e.target.value, 10) || 1)))}
                                                min="1" max={stockTotal} />
                                          <button type="button" aria-label="Eins mehr" className="cursor-pointer rounded-r bg-fp-dark border border-fp-cyan/30 py-1 px-3 duration-100 hover:bg-fp-cyan hover:text-fp-dark" onClick={incrementQuantity}>+</button>
                                      </div>
                                      )}

                                      <div className="flex items-center justify-end space-x-2 mt-2">
                                          <span className='text-fp-silver text-sm'>
                                            Dauer: {rentalLength} {rentalLength === 1 ? 'Tag' : 'Tage'}{policy?.total_price_cents > 0 && <> · Miete {formatCents(policy.total_price_cents)}</>}
                                          </span>
                                      </div>
                                      {policy && (
                                        <div className="mt-3">
                                          <PolicyBox policy={policy} compact title="Wenn die Ausleihe bestätigt ist" />
                                        </div>
                                      )}

                                  </div>
                              </div>
                          </div>
                          
                          {/* Grab this for the map */}

                        </div>

                          <RulesAcceptance equipment={oneEquipment} accepted={rulesAccepted} onChange={setRulesAccepted} />
                          <div className="flex justify-end">

                          <p className="text-xs font-medium text-fp-silver/60 mr-auto">
                          * Hinweis: <br></br>
                          Das Startdatum darf nicht in der Vergangenheit liegen.<br></br>
                          Das Enddatum muss am gleichen Tag oder später sein.<br></br>
                          Die Anfrage geht sofort an die Anbieter:in. Teile in derselben Sammelanfrage kommen als eine Nachricht an.
                          </p>
                              <button
                                onClick={toggleCartCreationModal}
                                className="text-fp-dark p-2 rounded-md bg-fp-cyan hover:bg-fp-cyan/80 focus:outline-none focus:ring-4 focus:ring-fp-cyan/30 mr-4 transition-colors"
                              >
                                Neue Anfrage erstellen
                              </button>

                              {/* Neue Anfrage Modal */}
                                {isNewCartModalOpen && (
                                  <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-40 mt-36 overflow-y-auto h-full w-full" onClick={toggleCartCreationModal}>
                                    <div className="relative top-20 mx-auto p-5 border-2 border-fp-cyan/30 w-96 shadow-lg rounded-md bg-fp-dark-50 z-50" onClick={(e) => e.stopPropagation()}>
                                      <div className="mt-3 text-center">
                                        <div className="mx-auto flex items-center justify-center h-12 w-12 rounded-full bg-fp-cyan/20">
                                        <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" fill="currentColor" className="text-fp-cyan" viewBox="0 0 16 16">
                                          <path d="M8 4a.5.5 0 0 1 .5.5v3h3a.5.5 0 0 1 0 1h-3v3a.5.5 0 0 1-1 0v-3h-3a.5.5 0 0 1 0-1h3v-3A.5.5 0 0 1 8 4z"/>
                                        </svg>
                                        </div>
                                        <h3 className="text-lg leading-6 font-medium text-fp-silver mt-2">Neue Anfrage erstellen</h3>
                                        <CreateNewCart addCart={addCart} toggleModal={toggleCartCreationModal} setCurrentCart={setCurrentCart}/>
                                      </div>
                                    </div>
                                  </div>
                                )}
                              <button
                                  onClick={handleAddToCartClick}
                                  className="text-white bg-fp-magenta-200 hover:bg-fp-magenta/80 focus:ring-4 focus:outline-none focus:ring-fp-magenta/30 font-medium rounded-lg text-sm px-5 py-2.5 text-center transition-colors"
                              >
                                  Zur Anfrage hinzufügen
                              </button>
                          </div>
                          
                      </div>
                  </div>
              </div>
          </div>
      </div>
      )}
      </>
    )
}

export default AddToCartModal