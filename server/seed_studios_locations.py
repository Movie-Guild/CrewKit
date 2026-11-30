"""
Seed script: Add Studios and Drehorte (Locations) to the database.
Creates diverse studios (editing, sound, podcast, etc.) and shooting locations.
Run with: python seed_studios_locations.py
"""

from models import db, Equipment, EquipmentOwner, EquipmentPrice
from app import app
import random

STUDIOS = [
    {
        'name': 'Professionelles Schnitt-Studio',
        'type': 'Schnitt-Studio',
        'listing_type': 'studio',
        'make': 'DaVinci Resolve Studio',
        'model': 'Komplett ausgestattet',
        'description': 'Voll ausgestattetes Editing-Studio mit DaVinci Resolve Studio, Mac Studio M2 Ultra, 32GB RAM, 2x 4K Color-Grading Monitoren. Bequeme Sessel, Klimaanlage, Küche. Perfekt für Color-Grading, Schnitt und Postproduktion.',
    },
    {
        'name': 'Musik-Studio mit Aufnahmeraum',
        'type': 'Musik-Studio',
        'listing_type': 'studio',
        'make': 'Universal Audio Apollo',
        'model': 'Recording & Mixing',
        'description': '30m² schallisolierter Aufnahmeraum + Regie. Universal Audio Apollo Interface, Neumann U87 Mikrofon, SSL Monitoring. Ideal für Sprach-Aufnahmen, ADR, Musikproduktion und Sounddesign.',
    },
    {
        'name': 'Sound-Design Studio',
        'type': 'Sound-Studio',
        'listing_type': 'studio',
        'make': 'Pro Tools Ultimate',
        'model': 'Dolby Atmos fähig',
        'description': 'Professionelles Sound-Design Studio mit Dolby Atmos 7.1.4 Setup. Pro Tools Ultimate, umfangreiche Plugin-Sammlung, Foley-Stage. Perfekt für Filmton, Sounddesign und Mischung.',
    },
    {
        'name': 'Podcast-Studio Duo',
        'type': 'Podcast-Studio',
        'listing_type': 'studio',
        'make': 'Rodecaster Pro II',
        'model': '2-4 Personen',
        'description': 'Gemütliches Podcast-Studio für 2-4 Personen. Rodecaster Pro II, 4x Shure SM7B Mikrofone, Akustikbehandlung, stimmungsvolle Beleuchtung. Ideal für Podcasts, Interviews und YouTube-Content.',
    },
    {
        'name': 'Color-Grading Suite',
        'type': 'Color-Grading-Studio',
        'listing_type': 'studio',
        'make': 'Blackmagic DaVinci',
        'model': 'Advanced Panel',
        'description': 'Dediziertes Color-Grading Studio mit DaVinci Resolve Advanced Panel, Sony BVM-X300 OLED Referenzmonitor, kalibrierter Workflow. Dunkler Raum, ergonomische Einrichtung. Für High-End Color-Grading.',
    },
    {
        'name': 'Mix-Studio 5.1',
        'type': 'Mix-Studio',
        'listing_type': 'studio',
        'make': 'Genelec 8351B',
        'model': '5.1 Surround',
        'description': '5.1 Surround Mix-Studio mit Genelec 8351B Monitoren, akustisch optimierter Raum. Pro Tools HDX, Native Instruments Komplete. Ideal für Filmmischung, TV-Spots und Trailer.',
    },
    {
        'name': 'Schnitt-Suite mit Vorführraum',
        'type': 'Schnitt-Studio',
        'listing_type': 'studio',
        'make': 'Avid Media Composer',
        'model': 'Inklusive Screening Room',
        'description': 'Editing-Suite mit angeschlossenem 20-Platz Vorführraum. Avid Media Composer, Adobe Creative Cloud, 4K Projektor. Perfekt für Schnitt-Sessions mit Regisseur und anschließendem Screening.',
    },
    {
        'name': 'Homestudio für Voice-Over',
        'type': 'Sound-Studio',
        'listing_type': 'studio',
        'make': 'Neumann TLM 103',
        'model': 'Sprachaufnahmen',
        'description': 'Kompaktes aber professionelles Voice-Over Studio. Neumann TLM 103, SSL 2+ Interface, akustisch behandelt. Ideal für Synchron, Hörbücher, Voice-Over und ADR.',
    },
]

LOCATIONS = [
    {
        'name': 'Loft mit Industriecharakter',
        'type': 'Interior',
        'listing_type': 'location',
        'make': 'Backsteinwand',
        'model': '120m² Hauptraum',
        'description': '120m² offener Loft mit hohen Decken (4m), Backsteinwänden, großen Fenstern. Natürliches Tageslicht, Stromanschlüsse überall, Parkplätze vorhanden. Perfekt für Interviews, Musikvideos, Werbung.',
    },
    {
        'name': 'Moderne Wohnung - Penthouse',
        'type': 'Interior',
        'listing_type': 'location',
        'make': 'Minimalistisch',
        'model': 'Dachterrasse 50m²',
        'description': 'Luxuriöses Penthouse mit minimalistischem Design, 3 Zimmer, moderne Küche, Dachterrasse mit Skyline-View. Ideal für Lifestyle-Produktionen, Imagefilme, Fashion-Shoots.',
    },
    {
        'name': 'Alter Industriekomplex',
        'type': 'Exterior',
        'listing_type': 'location',
        'make': 'Lost Place Charakter',
        'model': 'Fabrikhallen & Außenbereich',
        'description': 'Stillgelegte Fabrik mit authentischem Industrie-Look. Große Außenflächen, hohe Hallen, Graffiti-Wände. Perfekt für Musikvideos, Action-Szenen, Dystopian-Settings. Genehmigungen vorhanden.',
    },
    {
        'name': 'Wald & Wiesen-Grundstück',
        'type': 'Exterior',
        'listing_type': 'location',
        'make': 'Natur pur',
        'model': '5000m² Privatgrundstück',
        'description': '5000m² privates Waldgrundstück mit Lichtung, kleinem Bach, altem Baumbestand. Keine Anwohner, kein Straßenlärm. Ideal für Naturszenen, Horror-Drehs, Fantasy-Content.',
    },
    {
        'name': 'Green Screen Cyclorama',
        'type': 'Green Screen',
        'listing_type': 'location',
        'make': '6m x 4m x 3m',
        'model': 'Infinity Cove',
        'description': 'Professioneller Green Screen Raum mit Cyclorama (Infinity Cove). 6m breit, 4m tief, 3m hoch. Gleichmäßige LED-Ausleuchtung für sauberes Keying. Ideal für VFX-Shots, Virtual Production.',
    },
    {
        'name': 'Foto-Studio mit Tageslicht',
        'type': 'Foto-Studio',
        'listing_type': 'location',
        'make': 'Natürliches Licht',
        'model': '80m² mit Hohlkehle',
        'description': '80m² Fotostudio mit riesigen Fenstern und zusätzlicher Hohlkehle (3m breit). Backstage-Bereich, Umkleiden, Küche. Stromanschlüsse 32A. Perfekt für Fashion, Produkt-Fotografie, Video.',
    },
    {
        'name': 'Vintage Café Location',
        'type': 'Interior',
        'listing_type': 'location',
        'make': 'Retro 50er Jahre',
        'model': 'Authentisches Café',
        'description': 'Authentisches 50er Jahre Café mit Original-Möbeln, Theke, Jukebox. Voll funktionsfähig, außerhalb der Öffnungszeiten buchbar. Perfekt für Retro-Spots, Musikvideos, Kurzfilme.',
    },
    {
        'name': 'Dachterrasse mit Skyline-Blick',
        'type': 'Exterior',
        'listing_type': 'location',
        'make': 'Panoramablick',
        'model': '200m² Rooftop',
        'description': '200m² Dachterrasse im 8. Stock mit spektakulärem Skyline-Blick. Sonnenauf- und Sonnenuntergänge möglich. Zugang mit Lastenaufzug. Perfekt für Fashion, Werbung, Musikvideos.',
    },
    {
        'name': 'Schwarzer Hohlkehlen-Studio',
        'type': 'Green Screen',
        'listing_type': 'location',
        'make': 'Blackout Cyclorama',
        'model': '5m x 5m x 3.5m',
        'description': 'Komplett schwarzer Raum mit Hohlkehle. 5x5m Fläche, 3.5m Höhe. Ideal für Low-Key-Lighting, Produktfotografie, Silhouetten-Shots. Deckenschienen für Licht und Rigging.',
    },
]

# German cities (reuse from equipment seed)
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


def seed_studios_locations():
    """Add studios and locations to existing equipment owners."""

    owners = EquipmentOwner.query.all()
    if not owners:
        print("Keine Anbieter-Konten gefunden. Erst seed_complete_profiles.py ausführen.")
        return

    # Combine all items
    all_items = STUDIOS + LOCATIONS
    random.shuffle(all_items)

    total_added = 0
    item_index = 0

    for owner in owners:
        # Give each owner 1-2 studios/locations
        num_items = random.choice([1, 1, 2])
        city_data = random.choice(CITIES)

        for _ in range(num_items):
            item_data = all_items[item_index % len(all_items)]
            item_index += 1

            equipment = Equipment(
                name=item_data['name'],
                type=item_data['type'],
                listing_type=item_data['listing_type'],
                make=item_data['make'],
                model=item_data['model'],
                description=item_data['description'],
                equipment_image='',  # No external images (privacy-first)
                country=city_data['country'],
                state=city_data['state'],
                city=city_data['city'],
                address=f"{random.choice(STREETS)} {random.randint(1, 120)}",
                address_line_2='',
                postal_code=city_data['postal_code'],
                availability='True',
                delivery='False',  # Studios/Locations typically not delivered
                owner_id=owner.id,
            )
            db.session.add(equipment)
            db.session.flush()

            # Add price (daily rate for studio/location rental)
            if item_data['listing_type'] == 'studio':
                # Studios: hourly rates common
                daily = random.choice([80, 100, 120, 150, 200, 250])
                hourly = random.choice([15, 20, 25, 30, 40, 50])
            else:
                # Locations: typically daily/weekly rates
                daily = random.choice([150, 200, 250, 300, 400, 500])
                hourly = None

            price = EquipmentPrice(
                equipment_id=equipment.id,
                hourly_rate=hourly,
                daily_rate=daily,
                weekly_rate=daily * 5 if random.random() > 0.3 else None,
                promo_rate=None,
            )
            db.session.add(price)
            total_added += 1

        item_type = 'Studio/Location' if num_items == 1 else 'Studios/Locations'
        print(f"  Owner #{owner.id} {owner.firstName} {owner.lastName}: {num_items} {item_type}")

    db.session.commit()
    print(f"\nDone! Added {total_added} Studios/Locations to {len(owners)} owners.")


if __name__ == '__main__':
    with app.app_context():
        seed_studios_locations()
