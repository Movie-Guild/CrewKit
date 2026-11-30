import React, { useState } from 'react';
import { Link } from 'react-router'
import { imgProps, SIZES } from '../../utils/images'
import { PixelBild } from '../../design/PixelIcon'

// Favoriten im Dashboard, eins nach dem anderen.
// 28.11.2026: kleine WebP-Groessen statt Original (vorher bis 2048 px fuer ein 350-px-Feld), Bild nicht mehr verzerrt,
// Bild ist ein echter Link (Tastatur), Favorit "Anbieter" fuehrt zum Anbieter-Profil (vorher zu /equipment/<Anbieter-Nr.>).
const Leer = ({ children }) => (
  <div className="flex items-center justify-center h-full text-center text-fp-silver p-4">
    <p className="text-base font-medium">{children}</p>
  </div>
)

function Bild({ src, alt, to, symbol, onOpen }) {
  const [kaputt, setKaputt] = useState(false)
  return (
    <Link to={to} onClick={onOpen} className="block w-full max-w-[350px] aspect-[7/5] overflow-hidden rounded-lg bg-fp-dark-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-fp-cyan">
      {src && !kaputt ? (
        <img key={src} alt={alt} className="h-full w-full object-cover" {...imgProps(src, SIZES.carousel, { onError: () => setKaputt(true) })} />
      ) : (
        <span className="flex h-full w-full items-center justify-center" role="img" aria-label={alt}>
          <PixelBild name={symbol} scale={4} klassik={<span className="text-4xl text-fp-silver/20" aria-hidden="true">📷</span>} />
        </span>
      )}
    </Link>
  )
}

function FavoriteCarousel({ currentUser, setFromOwnerDash, role }) {
  const [currentIndex, setCurrentIndex] = useState(0)
  const onOpen = () => setFromOwnerDash(true)

  if (role === 'owner') {
    const equipment = currentUser?.equipment || []
    if (equipment.length === 0) return <Leer>Lade erst Equipment hoch, damit es favorisiert werden kann</Leer>
    if (!equipment.some(item => item.user_favorite?.length > 0)) return <Leer>Noch keine Favoriten von Nutzern</Leer>
  } else if (role === 'user' && !(currentUser?.user_favorite?.length > 0)) {
    return <Leer>Du hast noch nichts favorisiert</Leer>
  }

  const carouselItems = []
  if (role === 'user') {
    currentUser.user_favorite.forEach((favorite) => {
      const owner = favorite?.owner
      const item = favorite?.equipment
      if (owner) {
        const name = `${owner.firstName || ''} ${owner.lastName || ''}`.trim()
        carouselItems.push({ key: `o${owner.id}`, name, src: owner.profileImage, to: `/equipment_owner/${owner.id}`, symbol: 'crew' })
      } else if (item) {
        const name = `${item.make || ''} ${item.model || ''}`.trim()
        carouselItems.push({ key: `e${item.id}`, name, src: item.equipment_image, to: `/equipment/${item.id}`, symbol: 'kamera' })
      }
    })
  } else {
    (currentUser?.equipment || []).forEach((item) => {
      if (item?.user_favorite?.length > 0) {
        const name = `${item.make || ''} ${item.model || ''}`.trim()
        carouselItems.push({ key: `e${item.id}`, name, src: item.equipment_image, to: `/equipment/${item.id}`, symbol: 'kamera' })
      }
    })
  }
  if (carouselItems.length === 0) return <Leer>Du hast noch nichts favorisiert</Leer>

  const index = Math.min(currentIndex, carouselItems.length - 1)
  const current = carouselItems[index]
  const goToPrevious = () => setCurrentIndex(index === 0 ? carouselItems.length - 1 : index - 1)
  const goToNext = () => setCurrentIndex(index === carouselItems.length - 1 ? 0 : index + 1)
  const knopf = 'bg-fp-cyan/20 hover:bg-fp-cyan text-fp-silver hover:text-fp-dark font-medium py-1 px-3 rounded-lg text-sm transition-colors'

  return (
    <div className="h-full flex flex-col">
      <h2 className="ck-pixelschrift text-sm font-medium text-center py-2 bg-fp-dark-100 text-fp-silver border-b border-fp-cyan/20">{role === 'owner' ? 'Nutzer-Favoriten' : 'Deine Favoriten'}</h2>
      <div className="flex-grow min-h-0 overflow-hidden w-full flex items-center justify-center bg-fp-dark-100 p-2">
        <Bild key={current.key} src={current.src} alt={current.name} to={current.to} symbol={current.symbol} onOpen={onOpen} />
      </div>
      <div className="flex justify-between items-center w-full px-2 py-2 bg-fp-dark-100 border-t border-fp-cyan/20">
        {carouselItems.length > 1 && <button type="button" className={knopf} onClick={goToPrevious} aria-label="Vorheriger Favorit">←</button>}
        <div className="flex-1 text-center truncate px-3 py-1 text-fp-silver text-sm" aria-live="polite">
          {current.name}{carouselItems.length > 1 && <span className="sr-only"> ({index + 1} von {carouselItems.length})</span>}
        </div>
        {carouselItems.length > 1 && <button type="button" className={knopf} onClick={goToNext} aria-label="Nächster Favorit">→</button>}
      </div>
    </div>
  )
}

export default FavoriteCarousel
