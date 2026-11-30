import React, { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { apiRequest } from '../utils/apiRequest'
import { TILE_URL, TILE_ATTRIBUTION } from '../utils/tiles'
import { farbe, istPixel } from '../design/design'

// Create marker icon using data URL (more reliable than divIcon)
const createMarkerIcon = () => {
  const svgString = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 32" width="36" height="48">
      <defs>
        <filter id="shadow" x="-50%" y="-50%" width="200%" height="200%">
          <feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="#000000" flood-opacity="0.5"/>
        </filter>
      </defs>
      <path d="M12 0C6 0 1 5 1 11c0 8 11 21 11 21s11-13 11-21c0-6-5-11-11-11z"
            fill="${istPixel() ? '#FF8A80' : '#FF006E'}"
            stroke="#FFFFFF"
            stroke-width="2"
            filter="url(#shadow)"/>
      <circle cx="12" cy="11" r="4" fill="#FFFFFF"/>
    </svg>
  `
  const svgUrl = 'data:image/svg+xml;base64,' + btoa(svgString)

  return L.icon({
    iconUrl: svgUrl,
    iconSize: [36, 48],
    iconAnchor: [18, 48],
    popupAnchor: [0, -48]
  })
}

// Popup als DOM-Element mit textContent (2026-10-07): vorher landete die Adresse als rohes HTML im
// Popup -- eine Adresse wie "<img src=x onerror=...>" haette fremdes Script ausgefuehrt.
const popupContent = (text) => {
  const div = document.createElement('div')
  div.style.fontWeight = '600'
  div.textContent = text || ''
  return div
}

function EquipmentMap({
  location,
  userDisplayHeight,
  userDisplayWidth,
  userDisplayZoom,
  activeRadius, // in km - optional
  showRadiusControl, // show radius slider - optional
  isLocationPublic = false, // whether exact location is public - NEW
  // Nutzerfeedback 2026-09-30: OwnerEditForm.jsx nutzt diese Karte auch, um den EIGENEN
  // Aktionsradius live zu bearbeiten/anzuschauen -- ein ganz anderer Fall als "Anzeige
  // einer fremden Adresse mit Privacy-Ruecksicht": hier ist activeRadius der Wert, den
  // man GERADE konfiguriert, kein Privacy-Fallback/Mindestradius noetig, und der Kreis
  // soll um die ECHTE eigene Position zentriert sein, nicht um einen zufaelligen
  // Versatzpunkt. Ohne dieses Flag griff (mangels isLocationPublic-Prop dort) IMMER der
  // Privacy-Zweig, wodurch der Kreis fest auf 10km haengenblieb, egal was eingestellt
  // wurde ("es passiert nichts egal ob ich 10, 20 oder 100 km eingebe").
  isOwnRadiusPreview = false,
  // 2026-10-07 (Nutzerwunsch): Community-Drehorte zeigen IMMER einen genauen Pin, nie einen
  // Kreis -- auch wenn die Adresse nur ein Park ist ("Englischer Garten", kein Strassen-Treffer).
  forcePin = false,
  // Feste Koordinaten (nur Community-Drehorte): dann keine Adress-Suche bei OpenStreetMap noetig
  lat = null,
  lon = null
}) {
  const mapRef = useRef(null)
  const mapInstanceRef = useRef(null)
  const markerRef = useRef(null)
  const circleRef = useRef(null)
  const [mapError, setMapError] = useState(null)
  const [currentRadius, setCurrentRadius] = useState(activeRadius || 0)
  const [coordinates, setCoordinates] = useState(null)
  const [offsetCoordinates, setOffsetCoordinates] = useState(null)
  // Ob der Geocoding-Treffer tatsaechlich Strassenebene erreicht hat (siehe geocodeAddress
  // unten) -- true als Startwert, damit vor der ersten Antwort nicht kurz faelschlich
  // der Radius statt (potenziell) des Pins aufblitzt.
  const [hasStreetLevel, setHasStreetLevel] = useState(true)
  const effectivelyPublic = forcePin || (isLocationPublic && hasStreetLevel)
  // Fuer die Positionierung (welcher Punkt wird als Zentrum benutzt, Pin ja/nein)
  // zaehlt die eigene Vorschau wie "public" -- es ist die eigene, bekannte Adresse.
  // Fuer den Kreis-RADIUS gilt trotzdem eine eigene Regel (siehe displayRadius unten),
  // die eigene Vorschau ist kein Privacy-Fallback-Fall.
  const usePreciseView = effectivelyPublic || isOwnRadiusPreview

  // Initialize map
  useEffect(() => {
    if (mapRef.current && !mapInstanceRef.current) {
      mapInstanceRef.current = L.map(mapRef.current, {
        zoomControl: true,
        scrollWheelZoom: true
      }).setView([51.1657, 10.4515], 6) // Germany center

      // Kachel-Anbieter, dritter Versuch (Chronik siehe Git-Historie dieser Datei):
      // 1) tile.openstreetmap.org direkt -- laut eigener Nutzungsrichtlinie nur fuer
      //    gelegentliches Testen gedacht, blockte irgendwann mit 403.
      // 2) CARTO -- brauchte doch einen (kostenlosen) Account+Key seit 2023, zeigte
      //    im echten Kartenaufruf "API KEY REQUIRED"-Wasserzeichen statt Kacheln.
      // 3) Wikimedia Maps -- funktionierte beim ersten Test, blockte aber ab einer
      //    bestimmten Zoomstufe (Nutzermeldung 2026-09-29: "schwarz beim Reinzoomen,
      //    wieder da beim Rauszoomen" + erneuter 403) -- per curl bestaetigt: 403 ab
      //    Zoom 12, nur bei Zoom <=10 noch 200. Nicht verlaesslich fuer eine Karte,
      //    die genau bei nahen Zoomstufen (Standort einer Anzeige) gebraucht wird.
      // 4) Esri "World Dark Gray Canvas" -- kostenloser Basemap-Dienst, ausdruecklich
      //    fuer genau diese Art Einbettung gedacht (kein Key noetig, im Gegensatz zu
      //    CARTO), ueber mehrere Zoomstufen (6/12/14/17) UND mehrere Kacheln
      //    hintereinander getestet, durchgehend 200 -- passt zudem farblich besser
      //    zum dunklen CrewKit-Design als die anderen Optionen. Zwei Layer wie von
      //    Esri vorgesehen: "Base" (Flaechen/Farben) + "Reference" (Beschriftung).
      // 5) seit 2026-10-15: tile.openstreetmap.de (FOSSGIS e.V., Server in Deutschland). Grund: Esri ist ein
      //    US-Dienst (Besucher-IPs gingen in die USA), die Datenschutzerklaerung nannte aber nur OpenStreetMap,
      //    und CrewKit soll offen/lokal bleiben. Per curl getestet: Zoom 6/12/15/17 -> 200. Dunkles Design
      //    ueber einen CSS-Filter auf den Kacheln (index.css, .ck-dark-tiles), nicht ueber einen Fremd-Dienst.
      L.tileLayer(TILE_URL, {
        attribution: TILE_ATTRIBUTION,
        maxZoom: 18,
        className: 'ck-dark-tiles',
      }).addTo(mapInstanceRef.current)
    }

    return () => {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove()
        mapInstanceRef.current = null
      }
    }
  }, [])

  // Geocode and add marker
  useEffect(() => {
    const hasFixedCoords = Number.isFinite(lat) && Number.isFinite(lon)
    if ((!location && !hasFixedCoords) || !mapInstanceRef.current) return

    const geocodeAddress = async () => {
      try {
        // Feste Koordinaten: gleiche Form wie eine Nominatim-Antwort mit Strassen-Treffer
        const data = hasFixedCoords ? [{ lat, lon, address: { road: 'fixed' } }] : await searchAddress()
        if (data && data.length > 0) {
          const { lat, lon } = data[0]
          const latNum = parseFloat(lat)
          const lonNum = parseFloat(lon)
          // Nutzerfeedback 2026-09-29: ein genauer Pin wurde auch dann gezeigt, wenn
          // nur PLZ+Stadt bekannt war (keine Straße) -- Nominatim geokodiert das dann
          // auf einen "repräsentativen" Punkt der PLZ-Fläche, der aber wie eine exakte
          // Adresse aussah. addressdetails=1 oben liefert address.road NUR, wenn die
          // Treffer-Genauigkeit tatsächlich Straßenebene erreicht -- ohne das (nur
          // PLZ/Stadt bekannt) bleibt es beim Radius, UNABHÄNGIG von isLocationPublic.
          const hasStreetLevelMatch = !!data[0].address?.road
          setHasStreetLevel(hasStreetLevelMatch)
          const effectivelyPublic = forcePin || (isLocationPublic && hasStreetLevelMatch)
          const usePreciseView = effectivelyPublic || isOwnRadiusPreview

          setCoordinates({ lat: latNum, lon: lonNum })

          // Calculate random offset for privacy (5-8km in random direction)
          const offsetDistance = 5 + Math.random() * 3 // 5-8 km
          const offsetAngle = Math.random() * 2 * Math.PI
          const latOffset = (offsetDistance / 111) * Math.cos(offsetAngle) // ~111km per degree latitude
          const lonOffset = (offsetDistance / (111 * Math.cos(latNum * Math.PI / 180))) * Math.sin(offsetAngle)

          const offsetLat = latNum + latOffset
          const offsetLon = lonNum + lonOffset
          setOffsetCoordinates({ lat: offsetLat, lon: offsetLon })

          // Remove existing marker
          if (markerRef.current) {
            markerRef.current.remove()
          }

          // If location is public (or this is the own-radius preview), show exact
          // location, otherwise show offset
          const displayLat = usePreciseView ? latNum : offsetLat
          const displayLon = usePreciseView ? lonNum : offsetLon

          // Karte schon wieder weg (Seitenwechsel/Neu-Rendern, bevor die Adresse kam)?
          // Dann nichts mehr zeichnen -- vorher "Cannot read properties of null (setView)".
          if (!mapInstanceRef.current) return

          // Set map view
          mapInstanceRef.current.setView([displayLat, displayLon], userDisplayZoom || 12)

          // Add marker if location is public, or this is the own-radius preview
          // (eigene, bekannte Adresse -- kein Privacy-Grund, den Pin zu verstecken)
          if (usePreciseView) {
            markerRef.current = L.marker([latNum, lonNum], {
              icon: createMarkerIcon(),
              zIndexOffset: 1000
            })
              .addTo(mapInstanceRef.current)
              .bindPopup(popupContent(location))
          }

          setMapError(null)
        } else {
          setMapError('Adresse nicht gefunden')
        }
      } catch (error) {
        console.error('Geocoding error:', error)
        setMapError('Karte konnte nicht geladen werden')
      }
    }

    // Adresse -> Punkt ueber unseren Server (Audit F148/F151, 2026-10-29): kein Abruf mehr von jedem Besucher bei Nominatim.
    // Antwortform bleibt wie bei Nominatim ([{ lat, lon, address: { road } }]), damit der Rest unveraendert bleibt.
    const searchAddress = async () => {
      const res = await apiRequest(import.meta.env.VITE_API_URL, `geo/place?q=${encodeURIComponent(location)}`)
      if (!res.ok) throw new Error('Geocoding failed')
      return res.data.lat === undefined ? [] : [{ lat: res.data.lat, lon: res.data.lon, address: res.data.street_level ? { road: 'ja' } : {} }]
    }

    geocodeAddress()
  }, [location, userDisplayZoom, isLocationPublic, isOwnRadiusPreview, forcePin, lat, lon])

  // Update radius circle
  useEffect(() => {
    if (!mapInstanceRef.current || !coordinates) return

    // Remove existing circle
    if (circleRef.current) {
      circleRef.current.remove()
    }

    // Nutzerfeedback 2026-09-30 gefunden: hier stand vorher IMMER hart "10", sobald
    // effectivelyPublic falsch war -- was in der eigenen Aktionsradius-Vorschau (siehe
    // isOwnRadiusPreview) IMMER der Fall ist (kein isLocationPublic-Prop dort). Der
    // tatsaechlich eingestellte Radius (10/20/100km, ueber den Slider in
    // OwnerEditForm.jsx) wurde dadurch komplett ignoriert -- der Kreis blieb immer bei
    // 10km stehen, egal welcher Wert eingegeben wurde.
    //
    // isOwnRadiusPreview: der eingestellte Wert gilt exakt, inkl. 0 ("Aus" -> gar kein
    // Kreis) -- kein Privacy-Fallback, es ist ja der Wert, den man gerade konfiguriert.
    // Sonst (Equipment-Anzeige, Privacy-Fall): Math.max(currentRadius, 10) -- ein
    // gesetzter, groesserer Radius wird respektiert, aber es gibt weiterhin eine
    // Mindestgroesse von 10km, wenn keiner gesetzt ist (currentRadius=0) -- sonst waere
    // der zufaellige Versatzpunkt (5-8km, siehe offsetCoordinates oben) nicht zuverlaessig
    // innerhalb des angezeigten Kreises verborgen.
    const displayRadius = isOwnRadiusPreview
      ? currentRadius
      : (effectivelyPublic ? currentRadius : Math.max(currentRadius, 10))
    const circleCenter = (!usePreciseView && offsetCoordinates)
      ? [offsetCoordinates.lat, offsetCoordinates.lon]
      : [coordinates.lat, coordinates.lon]

    // "Deutschlandweit" (Sentinel-Wert, siehe RADIUS_NATIONWIDE in OwnerEditForm.jsx) --
    // statt eines absurden 9999km-Kreises einfach ganz Deutschland zeigen, kein Kreis.
    // 500km als Schwelle statt dem exakten Sentinel-Wert, damit diese generische
    // Karten-Komponente den konkreten Sentinel-Wert des aufrufenden Formulars nicht
    // kennen muss -- ein "echter" Radius > 500km innerhalb Deutschlands ergibt ohnehin
    // keinen Sinn.
    if (displayRadius > 500) {
      mapInstanceRef.current.setView([51.1657, 10.4515], 6)
    } else if (displayRadius > 0) {
      circleRef.current = L.circle(circleCenter, {
        radius: displayRadius * 1000, // km to meters
        color: farbe('fp-cyan'),
        fillColor: farbe('fp-cyan'),
        fillOpacity: 0.15,
        weight: 2,
        dashArray: '5, 10'
      }).addTo(mapInstanceRef.current)

      // Fit map to circle bounds
      mapInstanceRef.current.fitBounds(circleRef.current.getBounds(), { padding: [20, 20] })
    }
  }, [currentRadius, coordinates, effectivelyPublic, offsetCoordinates, isOwnRadiusPreview, usePreciseView])

  // Handle external radius prop changes
  useEffect(() => {
    if (activeRadius !== undefined && activeRadius !== currentRadius) {
      setCurrentRadius(activeRadius)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst NUR auf Aenderungen von aussen reagieren; mit currentRadius spraenge jede Regler-Bewegung auf den alten Wert zurueck
  }, [activeRadius])

  return (
    <div className="relative" style={{ isolation: 'isolate' }}>
      {/* Map Container */}
      <div
        ref={mapRef}
        style={{
          height: userDisplayHeight || '300px',
          width: userDisplayWidth || '100%',
          borderRadius: '8px',
          border: '1px solid rgba(0, 217, 255, 0.3)'
        }}
      />

      {/* Radius Control */}
      {showRadiusControl && (
        <div className="absolute bottom-3 left-3 right-3 bg-fp-dark-50/95 backdrop-blur rounded-lg p-3 border border-fp-cyan/30 z-[1000]">
          <div className="flex items-center justify-between mb-2">
            <span className="text-fp-silver text-sm font-medium">Aktionsradius</span>
            <span className="text-fp-cyan font-bold">
              {currentRadius > 0 ? `${currentRadius} km` : 'Aus'}
            </span>
          </div>
          <input aria-label="Umkreis"
            type="range"
            min="0"
            max="100"
            step="5"
            value={currentRadius}
            onChange={(e) => setCurrentRadius(parseInt(e.target.value))}
            className="w-full h-2 bg-fp-dark-100 rounded-lg appearance-none cursor-pointer accent-fp-cyan"
          />
          <div className="flex justify-between text-xs text-fp-silver/60 mt-1">
            <span>Aus</span>
            <span>25km</span>
            <span>50km</span>
            <span>75km</span>
            <span>100km</span>
          </div>
        </div>
      )}

      {/* Error Message */}
      {mapError && (
        <div className="absolute top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2 bg-fp-dark/95 text-fp-silver px-4 py-2 rounded-lg border border-fp-cyan/30 z-[1000]">
          {mapError}
        </div>
      )}

      {/* Radius Legend (when radius is active) */}
      {currentRadius > 0 && !showRadiusControl && (
        <div className="absolute top-3 right-3 bg-fp-dark-50/95 backdrop-blur rounded-lg px-3 py-2 border border-fp-cyan/30 z-[1000]">
          <div className="flex items-center gap-2 text-sm">
            <div className="w-3 h-3 rounded-full bg-fp-cyan/30 border border-fp-cyan"></div>
            <span className="text-fp-silver">Aktionsradius: <strong className="text-fp-cyan">{currentRadius > 500 ? 'Deutschlandweit' : `${currentRadius} km`}</strong></span>
          </div>
        </div>
      )}

      <style>{`
        /* Karten-Farben: altes Design (klassik) genau wie bisher, Pixel-Design aus den Design-Variablen */
        .leaflet-container {
          --karte-grund: #0A0E27; --karte-feld: #0D1224; --karte-hover: #1a1f3d; --karte-text: #C0C8D8;
          --karte-akzent: #00D9FF; --karte-rand: rgba(0, 217, 255, 0.3); --karte-rand-leise: rgba(0, 217, 255, 0.2); --karte-ecke: 8px;
          background: var(--karte-grund);
          font-family: inherit;
        }
        [data-design="pixel"] .leaflet-container {
          --karte-grund: rgb(var(--fp-dark)); --karte-feld: rgb(var(--fp-dark-50)); --karte-hover: rgb(var(--fp-dark-100)); --karte-text: rgb(var(--fp-silver));
          --karte-akzent: rgb(var(--fp-cyan)); --karte-rand: var(--px-rahmen); --karte-rand-leise: var(--px-rahmen); --karte-ecke: 0;
        }
        .leaflet-popup-content-wrapper {
          background: var(--karte-feld);
          color: var(--karte-text);
          border: 1px solid var(--karte-rand);
          border-radius: var(--karte-ecke);
        }
        .leaflet-popup-tip {
          background: var(--karte-feld);
          border: 1px solid var(--karte-rand);
        }
        .leaflet-control-zoom {
          border: 1px solid var(--karte-rand) !important;
        }
        .leaflet-control-zoom a {
          background: var(--karte-feld) !important;
          color: var(--karte-text) !important;
          border-color: var(--karte-rand-leise) !important;
        }
        .leaflet-control-zoom a:hover {
          background: var(--karte-hover) !important;
          color: var(--karte-akzent) !important;
        }
        /* Quellenangabe: index.css (gilt fuer alle Karten) */
      `}</style>
    </div>
  )
}

export default EquipmentMap
