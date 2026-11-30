import React, { useState } from 'react';
import { User } from 'lucide-react';
import { imgProps, SIZES } from '../utils/images';
import PixelIcon from '../design/PixelIcon';

// Pixel-Design: Personen-Symbol in ganzen 16-px-Stufen (scharf). Groesste Breite aus iconSize, z. B. 'md:w-16' -> 64 px -> Stufe 4.
function pixelStufe(iconSize) {
  const px = Math.max(0, ...[...iconSize.matchAll(/w-(\d+(?:\.\d+)?)/g)].map((m) => parseFloat(m[1]) * 4));
  return Math.max(1, Math.floor(px / 16));
}

// Privacy-first Avatar: zeigt das hochgeladene Bild, sonst ein generisches Icon --
// NIE einen externen Platzhalter-Dienst (z.B. via.placeholder.com), da das der
// "keine externen Bilder"-Philosophie widerspricht und selbst ausfallen kann
// (war die Ursache für kaputt wirkende Profilbilder: Fallback zeigte auf ein
// nicht existierendes /default-avatar.png, das dann via externem Dienst "repariert"
// werden sollte).
function Avatar({ src, size = 'w-32 h-32', iconSize = 'w-12 h-12', className = '' }) {
  const [failed, setFailed] = useState(false);
  const showImage = !!src && !failed;

  return (
    <div className={`${size} rounded-full bg-fp-dark-100 border-2 border-fp-cyan/30 overflow-hidden flex items-center justify-center flex-shrink-0 ${className}`}>
      {showImage ? (
        <img
          {...imgProps(src, SIZES.avatar, { onError: () => setFailed(true) })}
          alt="Profilbild"
          className="w-full h-full object-cover"
        />
      ) : (
        <PixelIcon name="crew" scale={pixelStufe(iconSize)} klassik={<User className={`${iconSize} text-fp-cyan/50`} />} />
      )}
    </div>
  );
}

export default Avatar;
