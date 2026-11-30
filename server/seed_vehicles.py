"""
Seed script: Add Fahrzeuge (Vehicles) as Equipment to the database.
Creates diverse vehicles useful for film production.
Run with: python seed_vehicles.py
"""

from models import db, Equipment, EquipmentOwner, EquipmentPrice
from app import app
import random

VEHICLES = [
    {
        'name': 'VW T6 California',
        'type': 'Campingbus',
        'listing_type': 'equipment',
        'make': 'Volkswagen',
        'model': 'T6 California Ocean',
        'description': 'Perfekt als mobile Basis für Drehs: Campingbus mit Schlafmöglichkeit, Küche, Strom. Platz für Equipment-Transport. Ideal für Outdoor-Drehs und längere Produktionen. Kofferraum-Ausbau für sicheren Equipment-Transport.',
    },
    {
        'name': 'Mercedes Sprinter',
        'type': 'Transporter',
        'listing_type': 'equipment',
        'make': 'Mercedes-Benz',
        'model': 'Sprinter 316 CDI Lang/Hoch',
        'description': 'Geräumiger Transporter für große Equipment-Mengen. 12m³ Laderaum, 3,5t zGG. Perfekt für Umbauten zu Kamera-Truck oder Mobile Production Unit. Innenausbau mit Regalen vorhanden.',
    },
    {
        'name': 'Ford Transit Custom',
        'type': 'Transporter',
        'listing_type': 'equipment',
        'make': 'Ford',
        'model': 'Transit Custom L2H1',
        'description': 'Kompakter Transporter mit 6m³ Laderaum. Ideal für kleinere Crew + Equipment. Rückfahrkamera, Klimaanlage. Doppelkabine: 6 Sitzplätze. Perfekt für City-Drehs und kleinere Produktionen.',
    },
    {
        'name': 'Opel Vivaro Kombi',
        'type': 'Kastenwagen',
        'listing_type': 'equipment',
        'make': 'Opel',
        'model': 'Vivaro Combi L2',
        'description': 'Flexibler Kastenwagen: 9-Sitzer oder mit umgeklappten Sitzen viel Stauraum. Ideal für kleinere Crews mit Equipment. Schiebetüren beidseitig, Klimaanlage.',
    },
    {
        'name': 'BMW 5er Touring',
        'type': 'PKW',
        'listing_type': 'equipment',
        'make': 'BMW',
        'model': '520d Touring',
        'description': 'Kombi-Fahrzeug für kleinere Equipment-Transporte oder als Picture Car. Gepflegt, sauber, unauffällig. Kofferraum: 570L. Gut geeignet für Establishing-Shots oder als Crew-Fahrzeug.',
    },
    {
        'name': 'VW Caddy Maxi',
        'type': 'Hochdachkombi',
        'listing_type': 'equipment',
        'make': 'Volkswagen',
        'model': 'Caddy Maxi Kasten',
        'description': 'Wendiger Hochdachkombi für Stadt-Drehs. 4,2m³ Laderaum, kompakte Außenmaße. Perfekt für Run-and-Gun-Drehs in engen Innenstädten. Equipment passt gut rein, trotzdem parkplatzfreundlich.',
    },
    {
        'name': 'Oldtimer: Mercedes W123',
        'type': 'PKW (Picture Car)',
        'listing_type': 'equipment',
        'make': 'Mercedes-Benz',
        'model': '230 E (W123, Bj. 1982)',
        'description': 'Authentischer 80er-Jahre Mercedes in gutem Zustand. Beige Metallic, braune Velours-Sitze. Perfekt für Retro-Settings, Periode-Filme (70er-90er). Fahrbereit, TÜV neu.',
    },
    {
        'name': 'Oldtimer: VW Käfer',
        'type': 'PKW (Picture Car)',
        'listing_type': 'equipment',
        'make': 'Volkswagen',
        'model': '1303 (Bj. 1973)',
        'description': 'Kultiger VW Käfer in Rallye-Orange. Vintage-Charme für 60er-80er Settings. Gut erhalten, fahrbereit. Beliebtes Motiv für Musikvideos, Retro-Spots und nostalgische Szenen.',
    },
    {
        'name': 'Pickup: Ford Ranger',
        'type': 'Pickup',
        'listing_type': 'equipment',
        'make': 'Ford',
        'model': 'Ranger Wildtrak 3.2',
        'description': 'Robuster Pickup für Off-Road-Drehs. Ladefläche für Equipment, Allradantrieb. Ideal für Outdoor-Produktionen, Natur-Drehs, Action-Szenen. Kann auch als Picture Car (Abenteuer, Western-Look) dienen.',
    },
    {
        'name': 'Dolly/Kamera-Wagen (PKW-montiert)',
        'type': 'Fahrzeug-Zubehör',
        'listing_type': 'equipment',
        'make': 'Matthews',
        'model': 'Doorway Dolly + Suction Mount',
        'description': 'Kompaktes Dolly-System inkl. Saugnapf-Montage für PKW-Aufnahmen. Perfekt für Driving-Shots, Car-Rigs. Schneller Aufbau, sicher bis 80 km/h. Kamera-Plattform für DSLR/Cinema-Kameras bis 5kg.',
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


def seed_vehicles():
    """Add vehicles to existing equipment owners."""

    owners = EquipmentOwner.query.all()
    if not owners:
        print("Keine Anbieter-Konten gefunden. Erst seed_complete_profiles.py ausführen.")
        return

    vehicles_list = list(VEHICLES)
    random.shuffle(vehicles_list)

    total_added = 0
    vehicle_index = 0

    for owner in owners:
        # Give each owner 0-1 vehicles (not everyone has a vehicle)
        num_vehicles = random.choice([0, 0, 1])
        if num_vehicles == 0:
            continue

        city_data = random.choice(CITIES)

        for _ in range(num_vehicles):
            vehicle_data = vehicles_list[vehicle_index % len(vehicles_list)]
            vehicle_index += 1

            equipment = Equipment(
                name=vehicle_data['name'],
                type=vehicle_data['type'],
                listing_type=vehicle_data['listing_type'],
                make=vehicle_data['make'],
                model=vehicle_data['model'],
                description=vehicle_data['description'],
                equipment_image='',  # No external images (privacy-first)
                country=city_data['country'],
                state=city_data['state'],
                city=city_data['city'],
                address=f"{random.choice(STREETS)} {random.randint(1, 120)}",
                address_line_2='',
                postal_code=city_data['postal_code'],
                availability='True',
                delivery='False',  # Vehicles typically not delivered
                owner_id=owner.id,
            )
            db.session.add(equipment)
            db.session.flush()

            # Add price (daily rate for vehicle rental)
            # Vehicles: typically daily rates
            if 'Oldtimer' in vehicle_data['name'] or 'Picture Car' in vehicle_data['type']:
                daily = random.choice([80, 100, 120, 150])
            elif 'Pickup' in vehicle_data['type'] or 'Sprinter' in vehicle_data['name']:
                daily = random.choice([70, 80, 90, 100])
            else:
                daily = random.choice([50, 60, 70, 80])

            price = EquipmentPrice(
                equipment_id=equipment.id,
                hourly_rate=None,  # Vehicles typically not rented hourly
                daily_rate=daily,
                weekly_rate=daily * 5 if random.random() > 0.3 else None,
                promo_rate=None,
            )
            db.session.add(price)
            total_added += 1

        print(f"  Owner #{owner.id} {owner.firstName} {owner.lastName}: {num_vehicles} Fahrzeug(e)")

    db.session.commit()
    print(f"\nDone! Added {total_added} Fahrzeuge to {len(owners)} owners.")


if __name__ == '__main__':
    with app.app_context():
        seed_vehicles()
