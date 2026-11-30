import React, { useState } from 'react';
import { Link } from 'react-router'
import { imgProps, SIZES } from '../../utils/images'
import { formatCents } from '../../utils/rentalPolicy'
import { PixelBild } from '../../design/PixelIcon'

// Abgeschlossene Ausleihen im Dashboard (Mieter), eine nach der anderen.
// 28.11.2026: kleine WebP-Groessen statt Original (vorher bis 2048 px), Bild nicht mehr verzerrt und am Handy nicht breiter
// als die Spalte, Bild ist ein echter Link (Tastatur), Datum und Betrag deutsch ("bis" statt "to", "12,50 €").
const tag = (value) => {
  const iso = String(value || '').slice(0, 10)
  const date = new Date(`${iso}T00:00:00`)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

function Bild({ src, alt, to, onOpen }) {
  const [kaputt, setKaputt] = useState(false)
  return (
    <Link to={to} onClick={onOpen} className="block w-full max-w-[350px] aspect-[7/5] overflow-hidden rounded-lg bg-fp-dark-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-fp-cyan">
      {src && !kaputt ? (
        <img key={src} alt={alt} className="h-full w-full object-cover" {...imgProps(src, SIZES.carousel, { onError: () => setKaputt(true) })} />
      ) : (
        <span className="flex h-full w-full items-center justify-center" role="img" aria-label={alt}>
          <PixelBild name="kamera" scale={3} klassik={<span className="text-4xl text-fp-silver/20" aria-hidden="true">📷</span>} />
        </span>
      )}
    </Link>
  )
}

function RentedItemUserCarousel({ currentUser, setFromOwnerDash }) {
  const [currentIndex, setCurrentIndex] = useState(0)

  const carouselItems = (currentUser?.cart || []).flatMap(item =>
    (item.cart_item || []).flatMap(cartItem => {
      // Geloeschtes Equipment hinterlaesst einen Cart-Item ohne .equipment -> Position ueberspringen.
      if (!cartItem?.equipment) return []
      const equipment = cartItem.equipment
      return (cartItem.agreements || [])
        .filter(agreement => agreement.agreement_status === 'completed')
        .map(agreement => {
          const start = tag(agreement.rental_start_date)
          const end = tag(agreement.rental_end_date)
          return {
            id: agreement.id,
            name: `${equipment.make || ''} ${equipment.model || ''}`.trim(),
            src: equipment.equipment_image,
            duration: end && end !== start ? `${start} bis ${end}` : start,
            quantityRented: cartItem?.quantity || 1,
            amountTotal: formatCents(item.total),
            // Fehlende Werte (Sichtbarkeits-Einstellung des Anbieters) bleiben leer, nicht "null".
            ownerEmail: equipment.owner?.email || null,
            ownerPhone: equipment.owner?.phone || null,
          }
        })
    })
  )

  if (carouselItems.length === 0) {
    return (
      <div className="flex items-center justify-center h-full text-center text-fp-silver p-4">
        <p className="text-base font-medium">Du hast noch kein Equipment gemietet</p>
      </div>
    )
  }

  const index = Math.min(currentIndex, carouselItems.length - 1)
  const current = carouselItems[index]
  const goToPrevious = () => setCurrentIndex(index === 0 ? carouselItems.length - 1 : index - 1)
  const goToNext = () => setCurrentIndex(index === carouselItems.length - 1 ? 0 : index + 1)
  const knopf = 'bg-fp-cyan/20 hover:bg-fp-cyan text-fp-silver hover:text-fp-dark font-medium py-1.5 px-4 rounded-lg text-sm transition-colors'

  return (
    <div className="h-full flex flex-col">
      <h2 className="ck-pixelschrift text-sm font-medium text-center py-2 bg-fp-dark-100 text-fp-silver border-b border-fp-cyan/20">
        Deine Ausleihen
      </h2>
      <div className="flex w-full bg-fp-dark-100 flex-1 min-h-0 items-center">
        <div className="w-1/2 p-3">
          <Bild key={current.id} src={current.src} alt={current.name} to={`/handle/agreements/${current.id}`} onOpen={() => setFromOwnerDash(true)} />
        </div>
        <div className="w-1/2 min-w-0 p-3 flex flex-col justify-between">
          <div aria-live="polite">
            <p className="text-base font-semibold text-fp-cyan break-words">
              {current.name}
              {carouselItems.length > 1 && <span className="sr-only"> ({index + 1} von {carouselItems.length})</span>}
            </p>
            <p className="text-sm text-fp-silver/70">Anzahl: {current.quantityRented}</p>
            <p className="text-sm text-fp-silver/70">Gesamt: {current.amountTotal}</p>
            {current.duration && <p className="text-sm text-fp-silver/70">{current.duration}</p>}
            {current.ownerPhone && <p className="text-sm text-fp-silver/70 break-words">Tel: {current.ownerPhone}</p>}
            {current.ownerEmail && <p className="text-sm text-fp-silver/70 mb-2 break-all">E-Mail: {current.ownerEmail}</p>}
          </div>
          {carouselItems.length > 1 && (
            <div className="flex justify-start space-x-2 mt-2">
              <button type="button" className={knopf} onClick={goToPrevious} aria-label="Vorherige Ausleihe">←</button>
              <button type="button" className={knopf} onClick={goToNext} aria-label="Nächste Ausleihe">→</button>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default RentedItemUserCarousel
