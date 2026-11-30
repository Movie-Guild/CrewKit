// Karten-Kacheln (Audit I9, 30.10.2026): im Betrieb ueber den eigenen Server (nginx /tiles/z/x/y.png holt sie bei tile.openstreetmap.de und
// merkt sie sich) -- die IP-Adresse der Besucher geht so nie an den Kartendienst. In der Entwicklung (Vite, kein nginx) direkt.
export const TILE_URL = import.meta.env.DEV ? 'https://tile.openstreetmap.de/{z}/{x}/{y}.png' : '/tiles/{z}/{x}/{y}.png'
export const TILE_ATTRIBUTION = '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-Mitwirkende · Kacheln: <a href="https://www.fossgis.de/">FOSSGIS e.V.</a>'
