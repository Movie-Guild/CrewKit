import React from 'react'
import { Film } from 'lucide-react'
import PixelIcon from './PixelIcon'
import { istPixel } from './design'

// Wortmarke "CrewKit": Pixel-Kamera + eigene Pixel-Schrift. Im Design "klassik" das Neon-Logo (Film-Symbol + Verlauf) wie bis 11/2026.
export default function Logo({ gross = false }) {
  if (!istPixel()) {
    return (
      <>
        <Film aria-hidden="true" className={gross ? 'w-8 h-8 md:w-12 md:h-12 text-fp-amber' : 'w-8 h-8 text-fp-amber'} />
        <span className={`${gross ? '' : 'text-xl font-bold '}bg-gradient-to-r from-fp-amber to-fp-cyan bg-clip-text text-transparent`}>CrewKit</span>
      </>
    )
  }
  return (
    <>
      <PixelIcon name="kamera" scale={gross ? 3 : 2} />
      <span className={`ck-pixelschrift text-fp-amber ${gross ? 'text-[32px] md:text-[48px]' : 'text-2xl ck-logo-klein'}`}>CrewKit</span>
    </>
  )
}
