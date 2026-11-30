import React, { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { TILE_URL, TILE_ATTRIBUTION } from '../utils/tiles'
import { farbe, istPixel } from '../design/design'

// Kartenansicht in Entdecken (2026-10-20, Vorbild Airbnb/Kleinanzeigen). Bereiche statt Pins: Anzeigen ohne öffentliche
// Adresse erscheinen als Kreis um den Mittelpunkt ihrer PLZ (server core/geo.py), gezählt je PLZ. Nur öffentliche Orte
// (z. B. Community-Drehorte) bekommen einen genauen Punkt. Kacheln wie die Detailseite: OpenStreetMap Deutschland (FOSSGIS).
// Popup-Inhalt wird mit DOM-Knoten gebaut, nie als HTML-Text (Anzeigen-Namen sind Nutzereingaben).

// Farben aus dem Design-Schalter (Leaflet versteht kein var()); Studio im alten Design blau wie bisher
const typFarbe = (typ) => ({ location: farbe('fp-magenta'), studio: istPixel() ? farbe('px-lila') : '#3B82F6' }[typ] || farbe('fp-cyan'))

function popupNode(items, onOpen) {
  const box = document.createElement('div')
  box.style.minWidth = '180px'
  const head = document.createElement('p')
  head.style.cssText = 'margin:0 0 6px;font-weight:600;color:rgb(var(--fp-dark))'
  head.textContent = items.length === 1 ? (items[0].city || '') : `${items.length} Anzeigen · ${items[0].postal_code || ''} ${items[0].city || ''}`
  box.appendChild(head)
  items.slice(0, 6).forEach(item => {
    const a = document.createElement('a')
    a.href = `/equipment/${item.id}`
    a.textContent = item.name
    a.style.cssText = 'display:block;padding:2px 0;color:#0369a1;text-decoration:underline'
    a.addEventListener('click', (e) => { e.preventDefault(); onOpen(item.id) })
    box.appendChild(a)
  })
  if (items.length > 6) {
    const more = document.createElement('p')
    more.style.cssText = 'margin:6px 0 0;color:#555;font-size:12px'
    more.textContent = `… und ${items.length - 6} weitere (Liste zeigt alle)`
    box.appendChild(more)
  }
  return box
}

export default function ListingMap({ items }) {
  const ref = useRef(null)
  const mapRef = useRef(null)
  const layerRef = useRef(null)
  const navigate = useNavigate()

  useEffect(() => {
    if (!ref.current || mapRef.current) return undefined
    mapRef.current = L.map(ref.current, { center: [51.2, 10.4], zoom: 6, scrollWheelZoom: true })
    L.tileLayer(TILE_URL, {
      attribution: TILE_ATTRIBUTION,
      maxZoom: 18,
    }).addTo(mapRef.current)
    layerRef.current = L.layerGroup().addTo(mapRef.current)
    return () => { mapRef.current.remove(); mapRef.current = null }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    layerRef.current.clearLayers()
    const groups = new Map()
    items.filter(i => i.map_lat != null && i.map_lon != null).forEach(i => {
      const key = i.map_precise ? `p${i.id}` : `a${i.map_lat},${i.map_lon}`
      if (!groups.has(key)) groups.set(key, [])
      groups.get(key).push(i)
    })
    const bounds = []
    groups.forEach((group) => {
      const first = group[0]
      const pos = [first.map_lat, first.map_lon]
      bounds.push(pos)
      const color = typFarbe(first.listing_type)
      const layer = first.map_precise
        ? L.circleMarker(pos, { radius: 8, color: farbe('fp-dark'), weight: 2, fillColor: color, fillOpacity: 0.95 })
        : L.circle(pos, { radius: 2500, color, weight: 1.5, fillColor: color, fillOpacity: 0.18 })
      if (!first.map_precise) {
        layer.bindTooltip(String(group.length), { permanent: true, direction: 'center', className: 'ck-map-count' })
      }
      layer.bindPopup(popupNode(group, (id) => navigate(`/equipment/${id}`)))
      layer.addTo(layerRef.current)
    })
    if (bounds.length === 1) map.setView(bounds[0], 11)
    else if (bounds.length > 1) map.fitBounds(bounds, { padding: [30, 30], maxZoom: 12 })
  }, [items, navigate])

  const withoutPlace = items.filter(i => i.map_lat == null).length
  return (
    <div>
      <style>{`.ck-map-count{background:rgb(var(--fp-dark));color:#fff;border:0;border-radius:9999px;padding:2px 7px;font-weight:700;box-shadow:none}
        .ck-map-count:before{display:none}`}</style>
      <div ref={ref} className="isolate z-0 h-[60vh] min-h-[320px] w-full overflow-hidden rounded-lg border border-fp-cyan/20" role="region" aria-label="Karte der Anzeigen" />
      <p className="mt-2 text-xs text-fp-silver/60">Kreise = ungefährer Bereich (PLZ), Punkte = öffentliche Orte. Die genaue Adresse steht erst in der Ausleihe.
        {withoutPlace > 0 && ` ${withoutPlace} Anzeige(n) ohne Ort auf der Karte – siehe Liste.`}</p>
    </div>
  )
}
