import { fold, foldHas } from '../utils/search'
// Hierarchische Equipment/Studio/Location-Taxonomie für CrewKit
// Struktur: Listing-Typ → Hauptkategorie → Sub-Kategorie → Items (Ebene 3, Autocomplete)

export const EQUIPMENT_TAXONOMY = {
    equipment: [
        {
            name: 'Kamera',
            icon: '📹',
            sub_categories: [
                { name: 'Cinema Kamera', items: ['ARRI ALEXA 35', 'ARRI ALEXA Mini LF', 'ARRI AMIRA', 'RED Komodo', 'RED Dragon', 'RED Monstro', 'Blackmagic URSA Mini Pro', 'Blackmagic BMPCC 6K', 'Blackmagic BMPCC 4K', 'Sony Venice 2', 'Sony FX9', 'Sony FX6', 'Canon C70', 'Canon C300 III', 'Canon C500 II', 'Panasonic EVA1', 'Kinefinity Mavo'] },
                { name: 'DSLR / Mirrorless', items: ['Sony A7 IV', 'Sony A7S III', 'Sony FX3', 'Sony ZV-E1', 'Canon EOS R5', 'Canon EOS R5C', 'Canon EOS R6 II', 'Nikon Z8', 'Nikon Z9', 'Panasonic Lumix S5 II', 'Fujifilm X-H2S', 'OM System OM-1'] },
                { name: 'Action Cam', items: ['GoPro Hero 12', 'GoPro Hero 11', 'DJI Osmo Action 4', 'Insta360 X4', 'Insta360 ONE RS'] },
                { name: 'Drohne', items: ['DJI Mavic 3 Pro', 'DJI Mavic 3 Cine', 'DJI Air 3', 'DJI Mini 4 Pro', 'DJI Inspire 3', 'DJI Inspire 2', 'Autel EVO II Pro'] },
                { name: 'Analoge Kamera', items: ['Super 8mm Kamera', '16mm Filmkamera', '35mm Filmkamera', 'Medium Format Analog'] },
                { name: 'PTZ / Broadcast', items: ['PTZ-Kamera (Sony)', 'PTZ-Kamera (Panasonic)', 'Studio-Kamera', 'Broadcast Box Camera'] },
            ],
        },
        {
            name: 'Objektiv',
            icon: '🔍',
            sub_categories: [
                { name: 'Prime Objektiv', items: ['12mm Prime', '14mm Prime', '20mm Prime', '24mm Prime', '28mm Prime', '35mm Prime', '50mm Prime', '85mm Prime', '105mm Prime', '135mm Prime', '200mm Prime'] },
                { name: 'Zoom Objektiv', items: ['12-24mm Zoom', '16-35mm Zoom', '24-70mm Zoom', '24-105mm Zoom', '70-200mm Zoom', '100-400mm Zoom', '150-600mm Zoom'] },
                { name: 'Anamorphotisch', items: ['Anamorphisch 1.33x', 'Anamorphisch 1.5x', 'Anamorphisch 1.8x', 'Anamorphisch 2x'] },
                { name: 'Makro', items: ['Makro 50mm', 'Makro 90mm', 'Makro 100mm', 'Makro 180mm', 'Extension Tubes'] },
                { name: 'Tilt-Shift', items: ['Tilt-Shift 17mm', 'Tilt-Shift 24mm', 'Tilt-Shift 45mm', 'Tilt-Shift 90mm'] },
                { name: 'Vintage / Klassisch', items: ['Carl Zeiss Jena', 'Super Takumar', 'Helios 44', 'Petzval', 'Meyer-Optik', 'Cooke Speed Panchro', 'Leica R Vintage'] },
                { name: 'Zine Optik / Cine Objektiv', items: ['ARRI Master Prime', 'Zeiss Supreme Prime', 'Cooke S4', 'Leica Summilux-C', 'Sigma Cine Prime'] },
            ],
        },
        {
            name: 'Licht',
            icon: '💡',
            sub_categories: [
                { name: 'LED Panel', items: ['Aputure 300d II', 'Aputure 600d Pro', 'Aputure 120d II', 'Nanlite Forza 500', 'Nanlite Forza 300', 'ARRI SkyPanel S60', 'ARRI SkyPanel S30', 'Litepanels Astra', 'GVM LED Panel', 'Amaran LED'] },
                { name: 'RGB LED', items: ['Nanlite Pavotube II', 'Aputure Nova P300c', 'Quasar Science Rainbow 2', 'GVM RGB Tube', 'Godox Knowled MG1200Bi'] },
                { name: 'HMI / Dauerlicht', items: ['ARRI M18 HMI', 'ARRI M8 HMI', 'Joker 800 HMI', 'K5600 HMI', 'Tungsten Fresnel', 'Kino Flo Diva'] },
                { name: 'Blitz / Strobe', items: ['Profoto B10', 'Profoto B1X', 'Elinchrom BRX', 'Godox AD600', 'Broncolor Move 1200L', 'Ringblitz', 'Stroboskop (On-Camera)'] },
                { name: 'Light Shaping', items: ['Softbox (60x90cm)', 'Softbox (90x120cm)', 'Octabox', 'Beauty Dish', 'Schirm (Durchlicht)', 'Schirm (Reflex)', 'Stripbox', 'Parabolic Umbrella'] },
                { name: 'Flaggen & Diffusion', items: ['Flagge (18x24")', 'Flagge (24x36")', 'Scrim (Silber)', 'Diffusionsfolie', 'Cinefoil', 'Bounce Card (Weiß/Gold/Silber)'] },
            ],
        },
        {
            name: 'Audio',
            icon: '🎤',
            sub_categories: [
                { name: 'Richtmikrofon (Shotgun)', items: ['Sennheiser MKH 416', 'Sennheiser MKH 50', 'Rode NTG5', 'Rode NTG3', 'Schoeps CMIT 5U', 'Sanken CS-3e', 'DPA 4017'] },
                { name: 'Lavalier-Mikrofon', items: ['Sennheiser MKE2', 'Sanken COS-11D', 'DPA 4061', 'DPA 4060', 'Rode Lavalier Go', 'Countryman B3'] },
                { name: 'Kondensatormikrofon (Studio)', items: ['Neumann U87', 'Neumann TLM 103', 'AKG C414', 'Audio-Technica AT4050', 'Rode NT1', 'Shure SM7B'] },
                { name: 'Funksystem', items: ['Sennheiser EW 100 G4', 'Sennheiser EW 500', 'Rode Wireless Go II', 'Sony UWP-D', 'Deity Connect', 'Wisycom MCR54'] },
                { name: 'Recorder & Mixer', items: ['Zoom F8n Pro', 'Zoom H6', 'Sound Devices MixPre-3 II', 'Sound Devices 833', 'Tascam DR-60D', 'Sound Devices 702'] },
                { name: 'Monitoring & Zubehör', items: ['Sennheiser HD 25', 'Sony MDR-7506', 'Angelrute/Boom Pole', 'Windschutz (Zottel)', 'Shock Mount', 'XLR-Kabel (diverse Längen)'] },
            ],
        },
        {
            name: 'Grip',
            icon: '🔧',
            sub_categories: [
                { name: 'Stativ', items: ['Sachtler Aktiv 8', 'Sachtler FSB 8', 'Manfrotto 504X', 'Vinten Vision', 'Miller Solo', 'Benro Stativ', 'Lichtstativ (C-Stand)', 'Rollstativ'] },
                { name: 'Slider & Dolly', items: ['Kamera-Slider (60cm)', 'Kamera-Slider (100cm)', 'Kamera-Slider (120cm)', 'Rohrdolly', 'Dana Dolly', 'Skateboard-Dolly', 'Track (1m Schienen-Set)', 'Track (2m Schienen-Set)'] },
                { name: 'Gimbal & Stabilizer', items: ['DJI RS 3 Pro', 'DJI RS 3', 'Zhiyun Crane 4', 'Moza Air 2S', 'Steadicam (leicht)', 'Steadicam (schwer)', 'Glidecam HD-4000'] },
                { name: 'Kran & Jib', items: ['Jib (3m)', 'Jib (6m)', 'Jimmy Jib', 'Kamerakran (groß)', 'Egripment Remote Head'] },
                { name: 'Rigging & Klammern', items: ['C-Clamp', 'Baby Pin Adapter', 'Cardellini Clamp', 'Speed Rail (1m)', 'Kubo/Würfelklemmen', 'Sandsäcke (5kg)', 'Apple Box Set'] },
            ],
        },
        {
            name: 'Support',
            icon: '⚙️',
            sub_categories: [
                { name: 'Rig & Cage', items: ['SmallRig Cage (Sony)', 'SmallRig Cage (Canon)', 'Tilta Cage', 'Schulter-Rig', 'ARRI LMB (Mattebox-Rig)', 'Baseplate', 'Top Handle'] },
                { name: 'Follow Focus & Mattebox', items: ['Preston FI+Z 3', 'ARRI WCU-4', 'Tilta Nucleus-M', 'Wooden Camera FF', 'Mattebox (Matte)', 'Clap/Filmklappe (digital)', 'Clap/Filmklappe (traditionell)'] },
                { name: 'Monitor & Sucher', items: ['Atomos Shinobi 5"', 'SmallHD 703 Bolt', 'TVLogic F-7H', 'Lilliput 7" Monitor', 'Wooden Camera EVF', 'Marshall Sucher'] },
                { name: 'Video-Übertragung', items: ['Teradek Bolt 6 XT', 'Hollyland Mars 4K', 'DJI Transmission', 'SDI zu HDMI Konverter', 'HDMI zu SDI Konverter'] },
            ],
        },
        {
            name: 'Post-Production Hardware',
            icon: '💻',
            sub_categories: [
                { name: 'Referenzmonitor', items: ['Sony BVM-HX310', 'Flanders DM250', 'Canon DP-V2421', 'EIZO ColorEdge CG', 'LG OLED 4K Monitor'] },
                { name: 'Storage & Backup', items: ['Samsung T7 SSD (1TB)', 'G-DRIVE SSD (2TB)', 'LaCie Rugged RAID', 'G-Technology RAID (4TB)', 'Synology NAS', 'CFexpress Kartenlesegerät'] },
                { name: 'Color Grading Hardware', items: ['DaVinci Mini Panel', 'DaVinci Micro Panel', 'Tangent Element', 'Blackmagic Cloud Pod'] },
                { name: 'Workstation / Laptop', items: ['Mac Studio M2 Ultra', 'Mac Pro', 'Dell Precision', 'HP ZBook', 'MacBook Pro M3 Max'] },
            ],
        },
        {
            name: 'Power & Kabel',
            icon: '🔋',
            sub_categories: [
                { name: 'Akkus & Batterien', items: ['V-Mount Akku (195Wh)', 'V-Mount Akku (98Wh)', 'Gold Mount Akku', 'LP-E6NH (Canon)', 'NP-FZ100 (Sony)', 'D-Tap Kabel', 'USB-C Power Delivery'] },
                { name: 'Lader & Verteiler', items: ['V-Mount Dual-Lader', 'Multi-Akku Lader', 'Power Distribution Box', 'Aggregat/Generator (2kW)', 'Aggregat/Generator (5kW)', 'Distro (Stromverteiler)'] },
                { name: 'Kabel & Adapter', items: ['SDI Kabel (3m)', 'SDI Kabel (5m)', 'SDI Kabel (10m)', 'HDMI Kabel (3m)', 'XLR 3-pol (5m)', 'XLR 5-pol (5m)', 'BNC Kabel', 'D-Tap zu P-Tap'] },
            ],
        },
        {
            name: 'Transport & Cases',
            icon: '🚐',
            sub_categories: [
                { name: 'Fahrzeuge', items: ['Transporter (6m³)', 'Transporter (12m³)', 'PKW mit Anhängerkupplung', 'Pickup Truck'] },
                { name: 'Cases & Taschen', items: ['Peli Case 1650 (groß)', 'Peli Case 1510 (mittel)', 'Peli Air 1535', 'Kameratasche (Rucksack)', 'Rollenkoffer (Equipment)', 'Soft Case (Lichtstative)', 'Trolley-Case'] },
            ],
        },
        {
            name: 'Kostüm',
            icon: '👗',
            sub_categories: [
                { name: 'Herrenbekleidung', items: ['Anzug', 'Frack/Smoking', 'Hemd', 'Jacke/Mantel', 'Arbeitskleidung', 'Freizeitkleidung'] },
                { name: 'Damenbekleidung', items: ['Kleid (Abend)', 'Kleid (Alltag)', 'Kostüm/Blazer', 'Rock/Bluse', 'Mantel/Jacke', 'Brautkleid'] },
                { name: 'Kinderbekleidung', items: ['Kinderkostüm (allgemein)', 'Schuluniform', 'Festliche Kinderkleidung'] },
                { name: 'Uniformen & historische Kostüme', items: ['Militäruniform', 'Polizei-/Sicherheitsuniform', 'Arztkittel/Krankenhauskleidung', 'Mittelalter-Kostüm', 'Barock/Rokoko-Kostüm', '20er/50er/70er Jahre Kostüm', 'Fantasy/Sci-Fi Kostüm'] },
                { name: 'Accessoires', items: ['Hut/Kopfbedeckung', 'Schmuck (Kostüm)', 'Tasche/Koffer (Kostüm)', 'Gürtel', 'Krawatte/Schal', 'Handschuhe'] },
                { name: 'Schuhe', items: ['Herrenschuhe', 'Damenschuhe', 'Stiefel', 'Historisches Schuhwerk'] },
                { name: 'Perücken & Haarteile', items: ['Perücke (kurz)', 'Perücke (lang)', 'Bart/Koteletten', 'Haarteil/Extension'] },
            ],
        },
        {
            name: 'Setdesign',
            icon: '🎭',
            sub_categories: [
                { name: 'Möbel', items: ['Sofa/Sessel', 'Tisch (Wohnzimmer)', 'Tisch (Ess-/Konferenz)', 'Stuhl (Set)', 'Bett', 'Schrank/Regal', 'Historisches Möbelstück'] },
                { name: 'Dekoration', items: ['Vorhang/Gardine', 'Teppich', 'Lampe/Leuchte (Deko)', 'Bilderrahmen/Kunst', 'Blumen/Pflanzen (künstlich)', 'Blumen/Pflanzen (echt)', 'Spiegel'] },
                { name: 'Requisite', items: ['Geschirr/Besteck', 'Bücher (Kulisse)', 'Elektronik-Requisite (Fake)', 'Waffen-Requisite (Deko/Film)', 'Geld-Requisite (Fake)', 'Essens-Requisite (Fake Food)', 'Koffer/Taschen (Requisite)'] },
                { name: 'Kulissen & Hintergründe', items: ['Wand-Flat/Kulissenwand', 'Fenster-Attrappe', 'Tür-Attrappe', 'Fototapete/Backdrop', 'Green-/Bluescreen-Stoff', 'Bodenbelag (Kulisse)'] },
            ],
        },
    ],

    studio: [
        {
            name: 'Filmstudio',
            icon: '🎬',
            sub_categories: [
                { name: 'Typ', items: ['Blackbox Studio', 'Cyc-Studio (Ewige Wand)', 'Chroma Key/Green Screen Studio', 'Produktionsstudio (mit Licht)', 'Location Studio (gemischter Zweck)', 'Soundstage (groß)'] },
            ],
        },
        {
            name: 'Tonstudio',
            icon: '🎤',
            sub_categories: [
                { name: 'Typ', items: ['Recording Studio (Band)', 'Podcast-Studio', 'Sprecherkabine/Voice Booth', 'Mixing & Mastering Studio', 'Live Recording Room', 'ADR-Studio'] },
            ],
        },
        {
            name: 'Fotostudio',
            icon: '📷',
            sub_categories: [
                { name: 'Typ', items: ['Fotostudio (Eigene Ausrüstung)', 'Mietstudio All-Inclusive', 'Beauty/Portrait Studio', 'Produktfotografie Studio', 'E-Commerce Studio'] },
            ],
        },
        {
            name: 'Streaming / Online',
            icon: '🖥️',
            sub_categories: [
                { name: 'Typ', items: ['Streaming-Studio', 'Videokonferenz-Setup', 'Online-Kurs Studio', 'Corporate Video Studio', 'Content Creator Studio'] },
            ],
        },
    ],

    location: [
        {
            name: 'Außenbereich',
            icon: '🌿',
            sub_categories: [
                { name: 'Natur', items: ['Wald', 'Mischwälder/Laubwald', 'Nadelwald', 'Wiese/Weide', 'Getreidefeld', 'Strand/Küste (Nordsee)', 'Strand/Küste (Ostsee)', 'Berge/Alpen', 'Mittelgebirge', 'Wüste/Trockengebiet', 'Moor/Sumpf', 'Wasserfall', 'Fluss/Bach', 'See/Teich', 'Höhle'] },
                { name: 'Urban / Stadt', items: ['Altstadt/Innenstadt', 'Rooftop/Dach', 'Brücke', 'Hafen/Pier', 'Grafitti-Wand', 'Parkanlage', 'Sportplatz', 'Baubrache/Leerstand'] },
                { name: 'Ländlich', items: ['Bauernhof', 'Stallgelände', 'Weinberg', 'Obstgarten', 'Reiterhof'] },
                { name: 'Infrastruktur (außen)', items: ['Industriegelände (außen)', 'Hafen/Containerhafen', 'Flughafen-Vorfeld', 'Autobahnbrücke', 'Bahngleise/Bahnhof (außen)'] },
            ],
        },
        {
            name: 'Innenraum',
            icon: '🏠',
            sub_categories: [
                { name: 'Wohnen & Privat', items: ['Wohnzimmer (modern)', 'Wohnzimmer (klassisch)', 'Küche', 'Keller/Weinkeller', 'Dachboden', 'Loft/Atelier', 'Penthouse', 'Herrenhaus/Villa-Innenraum'] },
                { name: 'Gastronomie', items: ['Restaurant (gehobene Küche)', 'Restaurant (rustikal)', 'Bar/Kneipe', 'Cocktailbar', 'Café/Bistro', 'Hotel-Lobby', 'Hotelzimmer', 'Ballsaal/Festsaal'] },
                { name: 'Öffentliche Gebäude', items: ['Kirche/Dom', 'Synagoge', 'Moschee', 'Museum', 'Galerie/Ausstellungsraum', 'Theater/Opernsaal', 'Konzertsaal', 'Bibliothek', 'Gerichtssaal', 'Rathaus/Aula'] },
                { name: 'Bildung & Gesundheit', items: ['Schulklasse/Klassenzimmer', 'Hörsaal/Seminarraum', 'Krankenhausflur', 'Krankenhauszimmer', 'Arztpraxis', 'Labor/Forschungsraum'] },
                { name: 'Büro & Gewerbe', items: ['Büro (Open Space)', 'Büro (klassisch)', 'Konferenzraum', 'Co-Working Space', 'Server-/Technikraum', 'Call Center'] },
                { name: 'Infrastruktur (innen)', items: ['Bahnhof (Innen)', 'U-Bahn-Station', 'Flughafen Terminal', 'Supermarkt/Discounter', 'Shopping Mall', 'Parkhaus', 'Tiefgarage'] },
            ],
        },
        {
            name: 'Industriell',
            icon: '🏭',
            sub_categories: [
                { name: 'Typ', items: ['Fabrik/Werkshalle (aktiv)', 'Fabrik/Werkshalle (leer)', 'Lager/Depot', 'Kraftwerk', 'Baustelle', 'Tunnel', 'Abwasserkanal/Kanalisation', 'Kühlhaus', 'Bergwerk/Mine'] },
            ],
        },
        {
            name: 'Historisch',
            icon: '🏛️',
            sub_categories: [
                { name: 'Typ', items: ['Burg/Schloss (bewohnt)', 'Burg/Schloss (Ruine)', 'Historische Altstadt', 'Jugendstil-Gebäude', 'Art-Déco-Gebäude', 'DDR/Ostmoderne', 'Verlassen (Urbex)', 'Industriedenkmal', 'Bunker'] },
            ],
        },
        {
            name: 'Transport & Fahrzeuge',
            icon: '🚂',
            sub_categories: [
                { name: 'Typ', items: ['PKW/Auto (Innenraum)', 'Oldtimer (Innenraum)', 'Bus/Tram', 'U-Bahn Waggon', 'Historischer Zug/Waggon', 'Schiff/Yacht', 'Boot (klein)', 'Flugzeugkabine (Mockup)', 'Helikopter (Innen)'] },
            ],
        },
    ],
};

// Hilfsfunktion: Items für eine Kategorie + Sub-Kategorie holen
export function getItems(taxonomy, categoryName, subCategoryName) {
    const cat = taxonomy.find(c => c.name === categoryName);
    if (!cat) return [];
    const sub = cat.sub_categories.find(s => s.name === subCategoryName);
    return sub ? sub.items : [];
}

// Hilfsfunktion: Alle Items flach durchsuchen
export function searchEquipmentItems(query, taxonomy) {
    if (!query || query.trim().length < 1) return [];
    const q = fold(query);
    const results = [];
    taxonomy.forEach(cat => {
        cat.sub_categories.forEach(sub => {
            sub.items.forEach(item => {
                if (foldHas(item, q) || foldHas(sub.name, q) || foldHas(cat.name, q)) {
                    results.push({ item, sub_category: sub.name, category: cat.name, icon: cat.icon });
                }
            });
        });
    });
    return results;
}
