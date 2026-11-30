import { EQUIPMENT_TAXONOMY } from '../data/equipmentTaxonomy'
import { EMOJI_ZU_PIXEL } from './pixelIcons'

// Pixel-Symbol fuer eine Anzeige: ueber den Kategorie-Namen (type) und das Emoji der Taxonomie; sonst nach Anzeigen-Art.
const NACH_ART = { equipment: 'kamera', studio: 'studio', location: 'drehort' }

export function symbolFuer(listingType = 'equipment', typeName = '') {
  const liste = EQUIPMENT_TAXONOMY[listingType] || []
  const eintrag = liste.find((c) => c.name === typeName)
  return (eintrag && EMOJI_ZU_PIXEL[eintrag.icon]) || NACH_ART[listingType] || 'kamera'
}
