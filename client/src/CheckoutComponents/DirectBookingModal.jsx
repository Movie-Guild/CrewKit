import React, { useContext, useState, useEffect } from 'react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import Calendar from '../CalendarComponents/Calendar'
import { toast } from 'react-toastify'
import { CalendarDays, Package, Truck, MapPin } from 'lucide-react'
import useDisclaimer from '../hooks/useDisclaimer'
import DisclaimerModal from '../ExtraPageComponents/DisclaimerModal'
import PolicyBox, { usePolicyPreview } from '../RentalComponents/PolicyBox'
import { useConfirm } from '../components/ConfirmDialog'
import { daysBetween, unusualRentalText, formatCents } from '../utils/rentalPolicy'
import { announceRentalsChanged } from '../RentalComponents/useRentalSummary'
import { getCookie } from '../utils/apiRequest'
import RulesAcceptance, { needsRules } from '../components/RulesAcceptance'
import { imgProps, SIZES } from '../utils/images'
import { addressLine } from '../utils/address'
import InactiveNotice from '../components/InactiveNotice'
import PixelIcon from '../design/PixelIcon';

function DirectBookingModal({ equip_id, oneEquipment, toggleModal, isModalOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser, checkSession } = UserSessionContext()
  const { showModal: showDisclaimer, requireDisclaimer, onAccept: onDisclaimerAccept, onClose: onDisclaimerClose } = useDisclaimer()

  const [equipmentQuantity, setEquipmentQuantity] = useState(1)
  const [isDelivery, setIsDelivery] = useState(false)
  // Abholung vorausgewählt (2026-10-21): vorher musste man sie anklicken, auch wenn Lieferung gar nicht angeboten wird
  const [deliveryAddress, setDeliveryAddress] = useState('Pickup')
  const [startRental, setStartRental] = useState('')
  const [endRental, setEndRental] = useState('')
  const [rentalLength, setRentalLength] = useState(1)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [rulesAccepted, setRulesAccepted] = useState(false)   // Leihregeln der Institution gelesen (I27)

  const { equipment_image } = oneEquipment
  // Bestand: seit 2026-10-05 als stock_total vom Server (status[0] war der ÄLTESTE Eintrag)
  const stockTotal = oneEquipment?.stock_total || 1
  const isPlace = ['location', 'studio'].includes(oneEquipment?.listing_type)
  const policy = usePolicyPreview(apiUrl, equip_id, startRental, endRental, equipmentQuantity)
  const [confirmDialog, ask] = useConfirm()

  const currentUserAddress = addressLine(currentUser)

  // Calculate rental length from dates
  useEffect(() => {
    if (startRental && endRental) {
      setRentalLength(daysBetween(startRental, endRental))   // erster und letzter Tag zählen mit
    }
  }, [startRental, endRental])

  const decrementQuantity = () => {
    setEquipmentQuantity(prev => (prev > 1 ? prev - 1 : 1))
  }

  const incrementQuantity = () => {
    setEquipmentQuantity(prev => prev < stockTotal ? prev + 1 : stockTotal)
  }

  const handleCheckboxChange = (e) => {
    if (e.target.checked) {
      setDeliveryAddress(currentUserAddress)
    } else {
      setDeliveryAddress('')
    }
  }

  const handlePickupChange = () => {
    setIsDelivery(false)
    setDeliveryAddress('Abholung')
  }

  async function handleDirectBooking() {
    if (!startRental || !endRental) {
      return toast.warn('Bitte Start- und Enddatum auswählen.', { autoClose: 2000 })
    }
    if (!deliveryAddress) {
      return toast.warn('Bitte Abholung oder Lieferadresse angeben.', { autoClose: 2000 })
    }
    if (needsRules(oneEquipment) && !rulesAccepted) {
      return toast.warn('Bitte bestätige zuerst, dass du die Leihregeln gelesen hast.', { autoClose: 3000 })
    }
    // Ungewöhnlich viel oder lange? EINE gemeinsame Rückfrage für Menge und Dauer
    const unusual = unusualRentalText({ name: oneEquipment.name, unitValue: oneEquipment.estimated_value,
      quantity: equipmentQuantity, days: rentalLength, isPlace })
    if (unusual && !(await ask({ title: 'Stimmt die Anfrage so?', text: unusual }))) return

    setIsSubmitting(true)

    try {
      const response = await fetch(`${apiUrl}direct/booking`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRF-TOKEN': getCookie('csrf_access_token'),
        },
        credentials: 'include',
        body: JSON.stringify({
          equipment_id: equip_id,
          user_id: currentUser.id,
          owner_id: oneEquipment.owner_id,
          rental_start_date: new Date(startRental).toISOString(),
          rental_end_date: new Date(endRental).toISOString(),
          quantity: equipmentQuantity,
          delivery: isDelivery,
          delivery_address: deliveryAddress,
          rules_accepted: needsRules(oneEquipment) ? rulesAccepted : undefined,
        })
      })

      if (response.ok) {
        toast.success(
          `Anfrage für ${equipmentQuantity}x ${oneEquipment.name} gesendet! Du bekommst Bescheid, sobald geantwortet wird.`,
          { autoClose: 4000 }
        )
        announceRentalsChanged()
        checkSession()
        toggleModal()
      } else {
        const err = await response.json()
        toast.error(err.error || 'Fehler beim Erstellen der Anfrage.', { autoClose: 3000 })
      }
    } catch (error) {
      toast.error('Netzwerkfehler. Bitte versuche es erneut.', { autoClose: 3000 })
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <>
      <button
        onClick={() => requireDisclaimer(toggleModal)}
        className="w-full flex items-center justify-center gap-2 rounded-lg bg-fp-cyan px-8 py-3 text-center font-semibold text-fp-dark transition duration-200 hover:bg-fp-amber hover:shadow-[0_0_15px_rgba(244,164,96,0.4)]"
        type="button"
      >
        <CalendarDays className="w-5 h-5" />
        Direkt anfragen
      </button>
      <DisclaimerModal show={showDisclaimer} onAccept={onDisclaimerAccept} onClose={onDisclaimerClose} />
      {confirmDialog}

      {isModalOpen && (
        <div
          className="fixed top-0 left-0 right-0 bottom-0 z-50 flex justify-center items-center overflow-x-hidden overflow-y-auto bg-black/50 backdrop-blur-sm"
          onClick={toggleModal}
        >
          <div
            className="relative w-full max-w-lg max-h-[90vh] bg-fp-dark-50 rounded-lg shadow-xl border border-fp-cyan/20 overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              onClick={toggleModal}
              type="button"
              className="absolute top-3 right-2.5 text-fp-silver bg-fp-dark hover:bg-fp-cyan/20 hover:text-fp-cyan rounded-lg text-sm w-8 h-8 inline-flex justify-center items-center transition-colors z-10"
            >
              X
            </button>

            <div className="px-6 py-6">
              <h3 className="mb-4 text-xl font-medium text-fp-silver">Direkt anfragen</h3>

              {/* Equipment Preview */}
              <div className="flex items-center gap-4 mb-6 bg-fp-dark rounded-lg p-3 border border-fp-cyan/20">
                {equipment_image ? (
                  <img {...imgProps(equipment_image, SIZES.thumb)} alt={oneEquipment.name} className="w-16 h-16 rounded-lg object-cover" />
                ) : (
                  <div className="w-16 h-16 rounded-lg bg-fp-dark-100 flex items-center justify-center">
                    <PixelIcon name="koffer" scale={2} klassik={<Package className="w-6 h-6 text-fp-silver/30" />} />
                  </div>
                )}
                <div>
                  {/* Titel = Anzeigen-Name; vorher „Canon Canon C70“ (Marke doppelt, 2026-10-21) */}
                  <h4 className="font-bold text-fp-silver">{oneEquipment.name}</h4>
                  <p className="text-sm text-fp-silver/70">{[oneEquipment.make, oneEquipment.model].filter(Boolean).join(' · ')}</p>
                </div>
              </div>

              <InactiveNotice months={oneEquipment?.owner?.inactive_months} variant="banner" subject="owner" className="mb-4" />

              {/* Calendar */}
              <div className="mb-4">
                <Calendar
                  startRental={startRental}
                  setStartRental={setStartRental}
                  endRental={endRental}
                  setEndRental={setEndRental}
                />
              </div>

              {startRental && endRental && (
                <p className="text-sm text-fp-cyan mb-4">
                  Dauer: {rentalLength} {rentalLength === 1 ? 'Tag' : 'Tage'}{policy?.total_price_cents > 0 && <> · Miete {formatCents(policy.total_price_cents)}</>}
                </p>
              )}
              {policy && (
                <div className="mb-4">
                  <PolicyBox policy={policy} compact title="Wenn die Ausleihe bestätigt ist" />
                </div>
              )}

              {/* Quantity -- 2026-09-27: der Waehler erschien bisher IMMER, auch fuer
                  Anzeigen mit nur einem Stueck (der Ersteller haette bei der Erstellung
                  ja "1" gelassen, ohne "mehrere Stueck" auszuwaehlen). Nur noch zeigen,
                  wenn tatsaechlich mehr als 1 Stueck existiert. */}
              {stockTotal > 1 && !isPlace ? (
              <div className="mb-4">
                <label className="block text-sm font-bold text-fp-silver mb-2">Menge</label>
                <div className="flex items-center gap-2">
                  <button
                    onClick={decrementQuantity}
                    className="rounded bg-fp-dark border border-fp-cyan/30 py-1 px-3.5 text-fp-silver hover:bg-fp-cyan hover:text-fp-dark transition-colors"
                  >
                    -
                  </button>
                  <input aria-label="Menge"
                    className="h-8 w-12 border border-fp-cyan/30 bg-fp-dark text-fp-silver text-center text-sm outline-none rounded"
                    type="number"
                    value={equipmentQuantity}
                    onChange={(e) => setEquipmentQuantity(Math.min(stockTotal, Math.max(1, parseInt(e.target.value, 10) || 1)))}
                    min="1"
                    max={stockTotal}
                  />
                  <button
                    onClick={incrementQuantity}
                    className="rounded bg-fp-dark border border-fp-cyan/30 py-1 px-3 text-fp-silver hover:bg-fp-cyan hover:text-fp-dark transition-colors"
                  >
                    +
                  </button>
                </div>
              </div>
              ) : null}

              {/* Delivery Options */}
              <div className="mb-6">
                <label className="block text-sm font-bold text-fp-silver mb-2">Übergabe</label>
                <div className="flex items-center gap-4">
                  <label className="inline-flex items-center cursor-pointer">
                    <input
                      type="radio"
                      className="form-radio text-fp-cyan"
                      name="deliveryOption"
                      value="pickup"
                      checked={!isDelivery}
                      onChange={handlePickupChange}
                    />
                    <span className="ml-2 text-fp-silver flex items-center gap-1">
                      <MapPin className="w-4 h-4" /> Abholung
                    </span>
                  </label>

                  {oneEquipment.delivery === 'True' && (
                    <label className="inline-flex items-center cursor-pointer">
                      <input
                        type="radio"
                        className="form-radio text-fp-cyan"
                        name="deliveryOption"
                        value="delivery"
                        checked={isDelivery}
                        onChange={() => { setIsDelivery(true); setDeliveryAddress('') }}
                      />
                      <span className="ml-2 text-fp-silver flex items-center gap-1">
                        <Truck className="w-4 h-4" /> Lieferung
                      </span>
                    </label>
                  )}
                </div>

                {isDelivery && (
                  <div className="mt-3 space-y-2">
                    <label className="inline-flex items-center cursor-pointer">
                      <input
                        type="checkbox"
                        className="form-checkbox text-fp-cyan"
                        checked={!!currentUserAddress && deliveryAddress === currentUserAddress}
                        onChange={handleCheckboxChange}
                      />
                      <span className="ml-2 text-sm text-fp-silver">Meine Adresse verwenden</span>
                    </label>
                    <input aria-label="Lieferadresse"
                      type="text"
                      placeholder="Lieferadresse"
                      className="block w-full px-3 py-2 bg-fp-dark border border-fp-cyan/30 rounded-md text-fp-silver focus:outline-none focus:ring-fp-cyan/50 focus:border-fp-cyan"
                      value={deliveryAddress}
                      onChange={(e) => setDeliveryAddress(e.target.value)}
                    />
                  </div>
                )}
              </div>

              <RulesAcceptance equipment={oneEquipment} accepted={rulesAccepted} onChange={setRulesAccepted} />

              {/* Submit */}
              <button
                onClick={handleDirectBooking}
                disabled={isSubmitting}
                className="w-full text-white bg-fp-magenta-200 hover:bg-fp-magenta/80 focus:ring-4 focus:outline-none focus:ring-fp-magenta/30 font-medium rounded-lg text-sm px-5 py-3 text-center transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isSubmitting ? 'Wird gesendet...' : 'Anfrage senden'}
              </button>

              <p className="text-xs text-fp-silver/60 mt-3">
                * Deine Anfrage geht direkt an die Anbieter:in.
              </p>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

export default DirectBookingModal
