"""
Seed script: Delete all equipment and re-add 2-3 fully filled items per owner.
Equipment has no external image URLs (privacy-first).
Run with: python seed_fresh_equipment.py
"""

from models import db, Equipment, EquipmentOwner, EquipmentPrice
from app import app
import random

EQUIPMENT_CATALOG = [
    # Kamera
    {
        'name': 'BMPCC 6K Pro',
        'type': 'Kamera',
        'sub_type': 'Blackmagic BMPCC 6K',
        'make': 'Blackmagic Design',
        'model': 'Pocket Cinema Camera 6K Pro',
        'description': 'Professionelle Kinokamera mit 6K Super 35 Sensor. Ideal für Kurzfilme, Musikvideos und Dokumentationen. Inkl. Tilta Cage, Griff und 2x NP-F970 Akkus. EF-Mount, internes ProRes/BRAW Recording.',
    },
    {
        'name': 'Sony A7S III',
        'type': 'Kamera',
        'sub_type': 'Sony A7S III',
        'make': 'Sony',
        'model': 'Alpha 7S III',
        'description': 'Vollformat-Kamera mit exzellenter Low-Light-Performance. 4K 120fps, 10-bit 4:2:2 intern. Perfekt für Event- und Dokumentarfilme. Inkl. 2 Akkus, Ladegerät und Schulterriemen.',
    },
    {
        'name': 'Canon C70',
        'type': 'Kamera',
        'sub_type': 'Canon C70',
        'make': 'Canon',
        'model': 'EOS C70',
        'description': 'Kompakte Cinema-Kamera im RF-Mount. Super 35 DGO Sensor, Cinema RAW Light intern. Robust und zuverlässig für jeden Dreh. Inkl. Top-Handle und BP-A60 Akku.',
    },
    {
        'name': 'Sony FX6',
        'type': 'Kamera',
        'sub_type': 'Sony FX6',
        'make': 'Sony',
        'model': 'FX6 Cinema Line',
        'description': 'Vollformat Cinema-Kamera, E-Mount. 4K 120fps, S-Cinetone, Dual Base ISO. Variable ND Filter eingebaut. Perfekt für Run-and-Gun und Doku-Drehs.',
    },
    # Objektiv
    {
        'name': 'Sigma Art 18-35mm f/1.8',
        'type': 'Objektiv',
        'sub_type': '16-35mm Zoom',
        'make': 'Sigma',
        'model': 'Art 18-35mm f/1.8 DC HSM',
        'description': 'Das legendäre Cine-Zoom. Konstante f/1.8 über den gesamten Brennweitenbereich. EF-Mount, extrem scharf. Ein Must-Have für jeden Filmer. Inkl. UV-Filter und Objektivtasche.',
    },
    {
        'name': 'Samyang Cine Lens Set',
        'type': 'Objektiv',
        'sub_type': '50mm Prime',
        'make': 'Samyang',
        'model': 'VDSLR MK2 Set (24/35/50/85mm)',
        'description': 'Komplettes Cine Prime Set mit einheitlichen Fokus- und Blenden-Ringen. T1.5, identische Frontdurchmesser (77mm). EF-Mount. Inkl. gepolstertem Hardcase.',
    },
    {
        'name': 'Canon RF 24-70mm f/2.8',
        'type': 'Objektiv',
        'sub_type': '24-70mm Zoom',
        'make': 'Canon',
        'model': 'RF 24-70mm f/2.8L IS USM',
        'description': 'Professionelles Standardzoom mit Bildstabilisator. Wettergeschützt, extrem schneller Autofokus. Ideal für Events, Interviews und Allround-Einsatz.',
    },
    # Audio
    {
        'name': 'Zoom F6 Fieldrecorder',
        'type': 'Audio',
        'sub_type': 'Zoom F8n Pro',
        'make': 'Zoom',
        'model': 'F6',
        'description': '32-bit Float Recording – nie wieder Übersteuerung! 6 Eingänge, Timecode, kompakt und leicht. Der beste Fieldrecorder seiner Klasse. Inkl. Speicherkarte und Windschutz.',
    },
    {
        'name': 'Sennheiser MKH 416',
        'type': 'Audio',
        'sub_type': 'Sennheiser MKH 416',
        'make': 'Sennheiser',
        'model': 'MKH 416-P48U3',
        'description': 'Das Industrie-Standard Richtmikrofon für Film- und TV-Produktion. Perfekt für Dialoge und Atmo. Inkl. Rycote Super-Shield Windschutz, Boompole (3m) und XLR-Kabel.',
    },
    {
        'name': 'Rode Wireless GO II',
        'type': 'Audio',
        'sub_type': 'Rode Wireless Go II',
        'make': 'Rode',
        'model': 'Wireless GO II',
        'description': 'Dual-Kanal Funkmikrofon-System. Kompakt, zuverlässig, internes Recording als Backup. Inkl. 2x Lavalier-Mikrofone und Windschutz-Set.',
    },
    {
        'name': 'DPA 4060 Lavalier Set',
        'type': 'Audio',
        'sub_type': 'DPA 4060',
        'make': 'DPA',
        'model': '4060 Core Stereo Kit',
        'description': 'Broadcast-Qualität Lavalier-Mikrofon. Omnidirektional, extrem natürlicher Klang. 2 Stück im Set mit diversen Clips und Concealern.',
    },
    # Licht
    {
        'name': 'Aputure 600d Pro',
        'type': 'Licht',
        'sub_type': 'Aputure 600d Pro',
        'make': 'Aputure',
        'model': 'LS 600d Pro',
        'description': 'Kraftvolles LED-Tageslicht, 600W Äquivalent, Bowens-Mount. App-steuerbar, leise Lüftung. Inkl. Lightdome II 90cm Softbox, Stativ und Stromkabel.',
    },
    {
        'name': 'Nanlite Forza 300B',
        'type': 'Licht',
        'sub_type': 'Nanlite Forza 300',
        'make': 'Nanlite',
        'model': 'Forza 300B Bi-Color',
        'description': 'Bi-Color LED-Licht, 300W. Variable Farbtemperatur 2700K-6500K. Leise Lüftung, ideal für Interviews und Studio. Inkl. Reflektor und V-Mount Adapter.',
    },
    {
        'name': 'Aputure MC 4-Light Kit',
        'type': 'Licht',
        'sub_type': 'Nanlite Pavotube II',
        'make': 'Aputure',
        'model': 'MC 4-Light Travel Kit',
        'description': '4x kompakte RGBWW LED-Panels. App-gesteuert, magnetisch, USB-C ladbar. Perfekt für kreative Akzente und Praktikals. Inkl. Ladekoffer.',
    },
    {
        'name': '3er Stativ-Licht-Set',
        'type': 'Licht',
        'sub_type': 'Softbox (60x90cm)',
        'make': 'Godox',
        'model': 'SL-60W Dreierpack',
        'description': 'Drei LED-Dauerlicht mit Softboxen und Stativen. 60W pro Lampe, 5600K Tageslicht. Ideal für 3-Punkt-Ausleuchtung bei Interviews. Komplett einsatzbereit.',
    },
    # Grip
    {
        'name': 'DJI RS 3 Pro Gimbal',
        'type': 'Grip',
        'sub_type': 'DJI RS 3 Pro',
        'make': 'DJI',
        'model': 'RS 3 Pro',
        'description': 'Professioneller 3-Achsen-Gimbal für Kameras bis 4,5kg. Lidar-Fokus, Touchscreen, Auto-Kalibrierung. Inkl. Focus Motor und Tasche.',
    },
    {
        'name': 'Manfrotto 504X Stativ',
        'type': 'Grip',
        'sub_type': 'Sachtler FSB 8',
        'make': 'Manfrotto',
        'model': '504X + 635 Carbon FST',
        'description': 'Fluid-Videokopf mit Carbon-Stativ. Butterweiche Schwenks und Tilts, 12kg Kapazität. Der zuverlässige Allrounder. Inkl. Spreader und Stativtasche.',
    },
    {
        'name': 'Rhino Arc II Slider',
        'type': 'Grip',
        'sub_type': 'Kamera-Slider (100cm)',
        'make': 'Rhino',
        'model': 'Arc II 100cm',
        'description': '100cm Carbon-Slider mit curved/straight Optionen. Flüsterleise, butterweiche Bewegungen. Inkl. Stativadapter und Tasche. Trägt bis 11kg.',
    },
    # Support
    {
        'name': 'Atomos Ninja V+',
        'type': 'Support',
        'sub_type': 'Atomos Shinobi 5"',
        'make': 'Atomos',
        'model': 'Ninja V+',
        'description': '5" HDR Monitor mit 8K ProRes RAW Recording über HDMI. 1000nit Display, Touchscreen, LUT-Vorschau. Inkl. Akku, Sonnenschutz und HDMI-Kabel.',
    },
    {
        'name': 'SmallHD Focus 7',
        'type': 'Support',
        'sub_type': 'SmallHD 703 Bolt',
        'make': 'SmallHD',
        'model': 'Focus 7',
        'description': '7" Daylight-sichtbarer Touchscreen-Monitor. 1000nit, Full HD. Peaking, Waveform, False Color. Inkl. Sonnenschutz, Akku und Gelenkarm.',
    },
    # Kamera (Drohne ist Sub-Kategorie unter Kamera)
    {
        'name': 'DJI Mavic 3 Cine',
        'type': 'Kamera',
        'sub_type': 'DJI Mavic 3 Cine',
        'make': 'DJI',
        'model': 'Mavic 3 Cine Premium Combo',
        'description': 'Hasselblad Kamera, ProRes Recording, 46min Flugzeit. 5.1K Video, 20MP Fotos. Inkl. Smart Controller, 3 Akkus, Ladestation und Transportkoffer. EU-Drohnenführerschein erforderlich!',
    },
    # Support (Filmklappe zählt zu Follow Focus & Zubehör)
    {
        'name': 'Filmklappe (Clapperboard)',
        'type': 'Support',
        'sub_type': 'Clap/Filmklappe (traditionell)',
        'make': 'Neewer',
        'model': 'Profi-Filmklappe Acryl',
        'description': 'Professionelle Filmklappe aus Acryl mit trocken-abwischbaren Feldern. Für Szenen- und Take-Markierung. Auch als lustiges Requisit nutzbar!',
    },
    # Power & Kabel
    {
        'name': 'V-Mount Akku Set',
        'type': 'Power & Kabel',
        'sub_type': 'V-Mount Akku (195Wh)',
        'make': 'Swit',
        'model': 'S-8183S (4er Set)',
        'description': '4x V-Mount Akkus à 240Wh mit D-Tap und USB-Ausgang. Inkl. Dual-Ladegerät. Genug Strom für einen ganzen Drehtag mit großen LED-Scheinwerfern.',
    },
]

# German cities
CITIES = [
    {'city': 'Berlin', 'state': 'Berlin', 'postal_code': '10115', 'country': 'Deutschland'},
    {'city': 'München', 'state': 'Bayern', 'postal_code': '80331', 'country': 'Deutschland'},
    {'city': 'Hamburg', 'state': 'Hamburg', 'postal_code': '20095', 'country': 'Deutschland'},
    {'city': 'Köln', 'state': 'Nordrhein-Westfalen', 'postal_code': '50667', 'country': 'Deutschland'},
    {'city': 'Frankfurt am Main', 'state': 'Hessen', 'postal_code': '60311', 'country': 'Deutschland'},
    {'city': 'Stuttgart', 'state': 'Baden-Württemberg', 'postal_code': '70173', 'country': 'Deutschland'},
    {'city': 'Düsseldorf', 'state': 'Nordrhein-Westfalen', 'postal_code': '40213', 'country': 'Deutschland'},
    {'city': 'Leipzig', 'state': 'Sachsen', 'postal_code': '04109', 'country': 'Deutschland'},
    {'city': 'Dresden', 'state': 'Sachsen', 'postal_code': '01067', 'country': 'Deutschland'},
    {'city': 'Hannover', 'state': 'Niedersachsen', 'postal_code': '30159', 'country': 'Deutschland'},
]

STREETS = [
    'Hauptstraße', 'Berliner Straße', 'Schillerstraße', 'Goethestraße',
    'Gartenstraße', 'Parkstraße', 'Lindenstraße', 'Friedrichstraße',
    'Studioweg', 'Kreativplatz', 'Medienallee', 'Filmstraße'
]


def seed_fresh_equipment():
    """Delete all equipment and add 2-3 fully filled items per owner."""

    # Altes Equipment loeschen. WICHTIG: pro Objekt ueber die Session loeschen, NICHT
    # per Equipment.query.delete() -- ein Bulk-Delete umgeht die ORM-Cascades komplett
    # und liess frueher verwaiste cart_items (equipment=null) zurueck, die dann das
    # Dashboard und den Warenkorb der Mieter zum Absturz brachten.
    # So feuern die in models.py definierten Cascades (cart_item -> agreements, prices,
    # images, favorites, status, ...) korrekt.
    old_equipment = Equipment.query.all()
    old_count = len(old_equipment)
    for eq in old_equipment:
        db.session.delete(eq)
    db.session.commit()
    print(f"Deleted {old_count} old equipment items (inkl. abhaengiger Daten).")

    owners = EquipmentOwner.query.all()
    if not owners:
        print("Keine Anbieter-Konten gefunden. Erst seed_complete_profiles.py ausführen.")
        return

    # Shuffle catalog and distribute
    catalog = list(EQUIPMENT_CATALOG)
    random.shuffle(catalog)
    catalog_index = 0
    total_added = 0

    for owner in owners:
        num_items = random.choice([2, 2, 3])  # 2-3 items per owner
        city_data = random.choice(CITIES)

        for _ in range(num_items):
            eq_data = catalog[catalog_index % len(catalog)]
            catalog_index += 1

            equipment = Equipment(
                name=eq_data['name'],
                type=eq_data['type'],
                sub_type=eq_data.get('sub_type'),
                make=eq_data['make'],
                model=eq_data['model'],
                description=eq_data['description'],
                equipment_image='',  # No external images (privacy-first)
                country=city_data['country'],
                state=city_data['state'],
                city=city_data['city'],
                address=f"{random.choice(STREETS)} {random.randint(1, 120)}",
                address_line_2='',
                postal_code=city_data['postal_code'],
                availability='True',
                delivery=random.choice(['True', 'False']),
                owner_id=owner.id,
            )
            db.session.add(equipment)
            db.session.flush()  # Get equipment.id for price

            # Add price (daily rate always, hourly and weekly optional)
            daily = random.choice([15, 20, 25, 30, 35, 40, 50, 60, 75, 100])
            price = EquipmentPrice(
                equipment_id=equipment.id,
                hourly_rate=random.choice([None, 5, 8, 10, 15, 20]),
                daily_rate=daily,
                weekly_rate=random.choice([None, daily * 5, daily * 4, daily * 6]),
                promo_rate=None,
            )
            db.session.add(price)
            total_added += 1

        print(f"  Owner #{owner.id} {owner.firstName} {owner.lastName}: {num_items} items")

    db.session.commit()
    print(f"\nDone! Added {total_added} equipment items to {len(owners)} owners.")


if __name__ == '__main__':
    with app.app_context():
        seed_fresh_equipment()
