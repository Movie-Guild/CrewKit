import React,{useContext, useEffect, useRef, useState} from "react";
import { Link } from 'react-router'
import ApiUrlContext from '../Api'
import {toast} from 'react-toastify'
import { announceRentalsChanged } from '../RentalComponents/useRentalSummary'
import { getCookie } from '../utils/apiRequest'
import { listingTitle } from '../utils/links'
import { imgProps, SIZES } from '../utils/images';

// Menschenlesbare Status-Beschriftung statt roher Zustandsnamen.
// Echter Lebenszyklus: in-progress -> both-accepted -> active -> completed.
// Ampel-Logik: amber = warten, gruen = laeuft/aktiv, grau = erledigt.
// 'both-accepted' bekommt hier bewusst KEINEN Chip -- dort steht stattdessen die
// "Fuer Abschluss auswaehlen"-Checkbox, die die eigentliche Aktion ist.
const STATUS_META = {
  'in-progress': { label: 'Wartet auf Zusage', cls: 'bg-fp-amber/15 text-fp-amber border-fp-amber/30' },
  'pending':     { label: 'Wird geprüft',      cls: 'bg-fp-amber/15 text-fp-amber border-fp-amber/30' },
  'active':      { label: 'Ausleihe läuft',    cls: 'bg-green-500/15 text-green-400 border-green-500/30' },
  'completed':   { label: 'Abgeschlossen',     cls: 'bg-fp-dark text-fp-silver/55 border-fp-silver/15' },
}

function CartItem({equipment_image, name, make, model, cartItemRentalLength, cartItemQuantity, priceCentsAtAddition, priceCentsIfChanged, depositAmountCents, setIndividualTotal, cartItemId, cartId, agreementStatus, agreementId, equipmentId, handleItemCheck, proceedToCheckout, setFilteredCartItems, filteredCartItems, onItemDeleted}){

  const apiUrl = useContext(ApiUrlContext)
  // Dauer kommt aus dem Zeitraum der Anfrage (nur Anzeige). Ändern: in der Anfrage selbst.
  const rentalLength = cartItemRentalLength
  const [equipmentQuantity, setEquipmentQuantity] = useState(cartItemQuantity)
  // Zuletzt vom Server angenommene Anzahl -- dahin springt die Anzeige zurück, wenn der
  // Server ablehnt (vorher blieb z. B. "1000" stehen, obwohl nur 1 gespeichert war).
  const [savedQuantity, setSavedQuantity] = useState(cartItemQuantity)
  const quantityTimer = useRef(null)

  // Echter Mietpreis: (geaenderter Preis falls vorhanden, sonst Preis bei Hinzufuegen) x Menge x Mietdauer.
  // Kostenlose Ausleihen (0) sind hier bewusst erlaubt -- das ist der Pro-Bono-Fall.
  const unitPriceCents = priceCentsIfChanged != null ? priceCentsIfChanged : priceCentsAtAddition
  const calculateCostCents = (quantity, length) => {
    if (unitPriceCents == null || quantity <= 0 || length <= 0) return 0
    return unitPriceCents * quantity * length
  }
  const currentCostCents = calculateCostCents(equipmentQuantity, rentalLength)

  const [toggleDelete, setToggleDelete] = useState(false)

// let testData

// Checks the agreement status of the cart item before allowing any changes to be made. If something is in-progress, completed, or both parties have accepted, you cannot do anything to it. I.E adjust price, rental length, quantity.
// Muss zur `editable`-Regel weiter unten passen: ab both-accepted ist zugesagt,
// ab active bezahlt & laufend, completed erledigt -> keine Aenderung mehr moeglich.
const LOCKED_REASON = {
  'both-accepted': 'Die Ausleihe ist bestätigt – Änderungen schlägst du in der Ausleihe vor',
  'active': 'Die Ausleihe ist bestätigt – Änderungen schlägst du in der Ausleihe vor',
  'completed': 'Diese Ausleihe ist abgeschlossen',
  'cancelled': 'Diese Ausleihe ist abgesagt',
  'Owner has DECLINED this agreement': 'Diese Anfrage wurde abgelehnt',
  'User has DECLINED this agreement': 'Diese Anfrage ist zurückgezogen',
  'expired': 'Diese Anfrage ist abgelaufen',
}

function checkAgreementStatus(agreementStatus) {
  const reason = LOCKED_REASON[agreementStatus]
  if (reason) {
      toast.warn(`🤝 ${reason}.`, {
          "autoClose": 2500
      })
      return true //  prevents further action
  }
  return false // Continue
}

function checkBothAgreedStatus(agreementStatus) {
  return agreementStatus === 'both-accepted'
}

// Anzahl speichern (2026-10-05): mit Anfrage -> über "Anfrage ändern" (Verlauf + Bescheid an
// die andere Seite; nach der Zusage nur als Vorschlag), ohne Anfrage -> Korb-Position.
// Mehrere Klicks auf +/− werden zu EINER Änderung zusammengefasst (kurze Wartezeit).
const reportCost = (quantity) => {
  const costEuros = calculateCostCents(quantity, rentalLength) / 100
  setIndividualTotal(prevTotals => {
    const index = prevTotals.findIndex(item => item.id === cartItemId)
    if (index !== -1) {
      return prevTotals.map((item, idx) => idx === index ? { ...item, cost: costEuros } : item)
    }
    return [...prevTotals, { id: cartItemId, cart_id: cartId, cost: costEuros, agreement_status: agreementStatus }]
  })
}

const sendQuantity = async (newQuantity) => {
  if (!newQuantity || newQuantity === savedQuantity) return
  const url = agreementId ? `${apiUrl}rental/agreements/${agreementId}/changes` : `${apiUrl}cart/${cartId}/item/${cartItemId}`
  try {
    const response = await fetch(url, {
      method: agreementId ? 'POST' : 'PATCH',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ quantity: newQuantity }),
      credentials: 'include',
    })
    const data = await response.json().catch(() => ({}))
    if (!response.ok) {
      toast.error(data.error || 'Änderung konnte nicht gespeichert werden', { autoClose: 4000 })
      setEquipmentQuantity(savedQuantity)
      return
    }
    if (agreementId && data.applied === false) {
      toast.info('Änderung vorgeschlagen – die andere Seite muss zustimmen.', { autoClose: 4000 })
      setEquipmentQuantity(savedQuantity)
      announceRentalsChanged()
      return
    }
    setSavedQuantity(newQuantity)
    reportCost(newQuantity)
    toast.success(agreementId ? 'Anfrage geändert – die andere Seite bekommt Bescheid.' : 'Gespeichert', { autoClose: 2500 })
    announceRentalsChanged()
  } catch (error) {
    toast.error('Keine Verbindung – bitte versuche es gleich noch einmal', { autoClose: 3000 })
    setEquipmentQuantity(savedQuantity)
  }
}

const scheduleQuantity = (newQuantity) => {
  setEquipmentQuantity(newQuantity)
  clearTimeout(quantityTimer.current)
  quantityTimer.current = setTimeout(() => sendQuantity(newQuantity), 700)
}

  // Echten Preis initial eintragen (in Euro, nicht Cent -- siehe calculateCostCents)
  useEffect(() => {
    setIndividualTotal(prevTotals => {
      const index = prevTotals.findIndex(item => item.id === cartItemId)
      const costEuros = currentCostCents / 100

      if (index !== -1) {
        return prevTotals.map((item, idx) =>
          idx === index ? { ...item, cost: costEuros } : item
        )
      } else {
        return [...prevTotals, { id: cartItemId, cart_id: cartId, cost: costEuros, agreement_status: agreementStatus}]
      }
    })
  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst nur beim ersten Anzeigen: Startwerte der Position einmalig an den Warenkorb melden
  }, [])

  const handleEquipmentQuantity = (e) =>{
    if (checkAgreementStatus(agreementStatus)) {
      return
    }
    const newQuantity = Math.max(1, parseInt(e.target.value, 10) || 1)
    scheduleQuantity(newQuantity)
  }

    // -1 / +1 on quantity
    const decrementQuantity = () => {
      if (checkAgreementStatus(agreementStatus)) {
        return
      }
      scheduleQuantity(equipmentQuantity > 1 ? equipmentQuantity - 1 : 1)
    }

    const incrementQuantity = () => {
      if (checkAgreementStatus(agreementStatus)) {
        return
      }
      scheduleQuantity(equipmentQuantity + 1)
    }

    // A prop passed down from the Cart component that assigns a checked flag to the items after mapping over filtered items. 
    // From there a user can go and select certain items to checkout and leave the rest without checking out
    const handleConfirmCheckout = (e) => {
      if (checkBothAgreedStatus(agreementStatus)) {
        const isChecked = e.target.checked

        setIndividualTotal(prevTotals => {
          // Find the index of the item with the same id
          const index = prevTotals.findIndex(item => item.id === cartItemId)
    
          // Update the isChecked status of the existing item
          return prevTotals.map((item, idx) => 
            idx === index ? { ...item, isChecked: isChecked } : item
          )
        })

        handleItemCheck(cartItemId, isChecked)
      }
    }

    // Delete a cart item
    const handleDeleteCartItem = async (cartItemId) => {
      try {
        const response = await fetch(`${apiUrl}cart/item/${cartItemId}`, {
          method: 'DELETE',
          headers: { "X-CSRF-TOKEN": getCookie('csrf_access_token') },
          credentials: 'include',
        })
        
        if (response.ok) {
          // Filter out the deleted item
          const updatedCartItems = filteredCartItems.filter(item => item.id !== cartItemId)
          setFilteredCartItems(updatedCartItems)
          onItemDeleted(cartItemId)

        } else {
          const data = await response.json().catch(() => ({}))
          toast.error(data.error || `Position konnte nicht entfernt werden.`,
          {
            "autoClose" : 2000
          })
        }
      } catch (error) {
        console.error('Fetch Error:', error)
        toast.error(`Position konnte nicht entfernt werden: ${error}`,
          {
            "autoClose" : 2000
          })
        // Handle fetch errors
      }
    }

    // Toggle for delete button
    const handleToggleDelete = () => {
      setToggleDelete(!toggleDelete)
    }

    // Nur waehrend der offenen Anfrage darf Menge/Dauer geaendert werden.
    // Ab both-accepted ist zugesagt, ab active bezahlt & laufend, completed erledigt -> gesperrt.
    const editable = !LOCKED_REASON[agreementStatus]
    const isFree = currentCostCents <= 0

    return (
      <div className={`rounded-xl border p-4 transition-colors ${
        proceedToCheckout && checkBothAgreedStatus(agreementStatus)
          ? 'border-fp-cyan/50 bg-fp-cyan/5'
          : 'border-fp-cyan/15 bg-fp-dark-100'
      }`}>
        <div className="flex gap-4">
          {/* Bild -- dunkler Rahmen statt weißer Fläche */}
          <div className="w-24 h-24 rounded-lg overflow-hidden bg-fp-dark border border-fp-cyan/10 flex-shrink-0">
            {equipment_image ? (
              <img {...imgProps(equipment_image, SIZES.thumb)} alt="" className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full flex items-center justify-center text-fp-cyan/20 text-3xl">🎬</div>
            )}
          </div>

          <div className="flex-1 min-w-0">
            {/* Kopf: Name + Löschen */}
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <h2 className="font-semibold text-fp-silver truncate">
                  {equipmentId ? <Link to={`/equipment/${equipmentId}`} className="hover:text-fp-cyan">{listingTitle(make, name)}</Link> : <>{listingTitle(make, name)}</>}
                </h2>
                {model && <p className="text-xs text-fp-silver/60 truncate">{model}</p>}
              </div>
              <button
                onClick={handleToggleDelete}
                className="text-fp-silver/55 hover:text-fp-magenta-50 transition-colors flex-shrink-0"
                title="Aus Anfrage entfernen"
              >
                <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.8} stroke="currentColor" className="w-5 h-5">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18 18 6M6 6l12 12" />
                </svg>
              </button>
            </div>

            {/* Steuerung: Menge + Dauer -- kompakt in einer Zeile */}
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 mt-3">
              <div className="flex items-center gap-1.5">
                <span className="text-xs text-fp-silver/60">Menge</span>
                <div className="flex items-center">
                  <button onClick={decrementQuantity} disabled={!editable}
                    className="w-7 h-7 rounded-l-lg bg-fp-dark border border-fp-cyan/20 text-fp-silver hover:bg-fp-cyan/20 transition-colors disabled:opacity-40 disabled:cursor-not-allowed">−</button>
                  <input aria-label="Menge" type="number" min="1" value={equipmentQuantity} onChange={handleEquipmentQuantity} disabled={!editable}
                    className="w-10 h-7 border-y border-fp-cyan/20 bg-fp-dark text-fp-silver text-center text-sm outline-none disabled:opacity-60" />
                  <button onClick={incrementQuantity} disabled={!editable}
                    className="w-7 h-7 rounded-r-lg bg-fp-dark border border-fp-cyan/20 text-fp-silver hover:bg-fp-cyan/20 transition-colors disabled:opacity-40 disabled:cursor-not-allowed">+</button>
                </div>
              </div>

              <div className="flex items-center gap-1.5 text-sm text-fp-silver/80">
                <span className="text-xs text-fp-silver/60">Dauer</span>
                {rentalLength} {rentalLength === 1 ? 'Tag' : 'Tage'}
                {agreementId && (
                  <Link to={`/handle/agreements/${agreementId}`} className="ml-1 text-xs text-fp-cyan hover:text-fp-amber">Zeitraum ändern</Link>
                )}
              </div>
            </div>

            {/* Preis + Auswahl -- unten, klar getrennt */}
            <div className="flex items-end justify-between mt-3 pt-3 border-t border-fp-cyan/10">
              <div>
                {checkBothAgreedStatus(agreementStatus) ? (
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input type="checkbox" checked={proceedToCheckout} onChange={handleConfirmCheckout}
                      className="w-4 h-4 accent-fp-cyan" />
                    <span className="text-sm text-fp-silver">Für Abschluss auswählen</span>
                  </label>
                ) : (
                  <span className={`text-xs px-2 py-0.5 rounded-full border ${
                    (STATUS_META[agreementStatus] || { cls: 'bg-fp-dark text-fp-silver/60 border-fp-silver/15' }).cls
                  }`}>
                    {(STATUS_META[agreementStatus] || { label: agreementStatus }).label}
                  </span>
                )}
              </div>
              <div className="text-right">
                <p className={`font-bold ${isFree ? 'text-green-400' : 'text-fp-amber'}`}>
                  {isFree ? 'Kostenlos 💚' : `${(currentCostCents / 100).toFixed(2)} €`}
                </p>
                {depositAmountCents > 0 && (
                  <p className="text-[11px] text-fp-silver/55">
                    + {(depositAmountCents / 100).toFixed(2)} € Kaution (Rückgabe → zurück)
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Löschen-Bestätigung */}
        {toggleDelete && (
          <div className="fixed inset-0 bg-fp-dark/80 z-50 flex items-center justify-center p-4" onClick={() => setToggleDelete(false)}>
            <div className="bg-fp-dark-50 border border-fp-magenta/30 rounded-xl p-6 max-w-sm w-full shadow-2xl" onClick={e => e.stopPropagation()}>
              <h3 className="text-lg font-semibold text-fp-silver mb-2">Aus der Anfrage entfernen?</h3>
              <p className="text-sm text-fp-silver/60 mb-6">
                Damit wird auch die zugehörige Ausleih-Vereinbarung gelöscht.
              </p>
              <div className="flex gap-3">
                <button onClick={handleToggleDelete}
                  className="flex-1 px-4 py-2 bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors">
                  Abbrechen
                </button>
                <button onClick={() => handleDeleteCartItem(cartItemId)}
                  className="flex-1 px-4 py-2 bg-fp-magenta-200 text-white rounded-lg hover:bg-fp-magenta/80 transition-colors">
                  Entfernen
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    )
}

export default CartItem