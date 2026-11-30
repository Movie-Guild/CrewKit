"""
Seed script: Adds 4 diverse Drehort (filming location) listings.
Listings use listing_type='location' and location-specific categories.
Run with: python seed_more_locations.py
"""

from app import app
from models import db, Equipment, EquipmentOwner, EquipmentPrice

LOCATIONS = [
    {
        'name': 'Altes Fabrikgelände Ruhr',
        'type': 'Industriell',
        'sub_type': 'Fabrik/Werkshalle (leer)',
        'make': 'Industriedenkmal',
        'model': 'Gemischte Hallen',
        'description': 'Authentisches Industriedenkmal mit Backsteingebäuden, rostigen Maschinen und weiten Außenflächen. Ideal für dystopische und post-apokalyptische Szenen. Ca. 2000 qm Innen- und Außenfläche. Einzigartiger Charakter, wenig Publikumsverkehr. Strom verfügbar.',
        'city': 'Duisburg',
        'state': 'Nordrhein-Westfalen',
        'postal_code': '47059',
        'address': 'Innenhafen',
        'listing_type': 'location',
        'availability_type': 'appointment_based',
        'daily_rate': 350,
        'weekly_rate': 1800,
    },
    {
        'name': 'Sandstrand & Dünen Ostseeküste',
        'type': 'Außenbereich',
        'sub_type': 'Strand/Küste (Ostsee)',
        'make': 'Naturdrehort',
        'model': 'Strand & Dünen',
        'description': 'Naturbelassener Sandstrand mit Dünen, Schilf und Blick aufs offene Meer. Kein touristischer Betrieb, lange Strandabschnitte für ungestörte Produktionen. Sonnenaufgang und Sonnenuntergang sind filmisch besonders eindrucksvoll. Parkplatz direkt am Strand.',
        'city': 'Stralsund',
        'state': 'Mecklenburg-Vorpommern',
        'postal_code': '18439',
        'address': 'Nordstrand',
        'listing_type': 'location',
        'availability_type': 'freely_rentable',
        'daily_rate': 200,
        'weekly_rate': 1000,
    },
    {
        'name': 'Altbau-Loft mit Industriecharme',
        'type': 'Innenraum',
        'sub_type': 'Loft/Atelier',
        'make': 'Stadtloft',
        'model': 'Gründerzeit',
        'description': 'Helles 300 qm Loft im Gründerzeitgebäude mit hohen Decken (4,5m), Originalparkettboden und großen Sprossenfenstern. Ruhige Innenstadtlage, exzellentes natürliches Licht. Geeignet für Werbung, Fotoproduktionen und narrative Innenszenen. Küche, Garderobe und Toiletten vorhanden.',
        'city': 'Berlin',
        'state': 'Berlin',
        'postal_code': '10115',
        'address': 'Mitte',
        'listing_type': 'location',
        'availability_type': 'appointment_based',
        'daily_rate': 500,
        'weekly_rate': 2800,
    },
    {
        'name': 'Urban Street-Art Gelände Hamburg',
        'type': 'Außenbereich',
        'sub_type': 'Grafitti-Wand',
        'make': 'Urbaner Drehort',
        'model': 'Graffiti & Street Art',
        'description': 'Großes urban geprägtes Gelände mit legendären Graffiti-Wänden, Betonböden, verlassenen Lagerhallen und Laderampen. Authentisches urbanes Flair für Musikvideos, Modeshootings und Urban-Drama-Produktionen. Mehrere verschiedene Hintergründe auf einem Areal.',
        'city': 'Hamburg',
        'state': 'Hamburg',
        'postal_code': '20095',
        'address': 'Karoviertel',
        'listing_type': 'location',
        'availability_type': 'freely_rentable',
        'daily_rate': 280,
        'weekly_rate': 1400,
    },
]

def seed_locations():
    with app.app_context():
        # Use first owner for all locations (Mark Davis)
        owner = EquipmentOwner.query.first()
        if not owner:
            print("Kein Owner gefunden. Bitte zuerst Seeds ausführen.")
            return

        print(f"Erstelle Drehorte für Owner: {owner.firstName} {owner.lastName}")

        created = 0
        for loc in LOCATIONS:
            equipment = Equipment(
                name=loc['name'],
                type=loc['type'],
                sub_type=loc.get('sub_type'),
                make=loc['make'],
                model=loc['model'],
                description=loc['description'],
                city=loc['city'],
                state=loc['state'],
                postal_code=loc['postal_code'],
                address=loc['address'],
                country='Deutschland',
                listing_type=loc['listing_type'],
                availability='yes',
                availability_type=loc['availability_type'],
                delivery='False',
                owner_id=owner.id,
            )
            db.session.add(equipment)
            db.session.flush()

            daily = loc.get('daily_rate', 200)
            price = EquipmentPrice(
                equipment_id=equipment.id,
                hourly_rate=daily // 8,
                daily_rate=daily,
                weekly_rate=loc.get('weekly_rate', 1000),
                promo_rate=int(daily * 0.8),
            )
            db.session.add(price)
            created += 1
            print(f"  ✓ {loc['name']} ({loc['type']})")

        db.session.commit()
        print(f"\n{created} Drehorte erfolgreich erstellt.")

if __name__ == '__main__':
    seed_locations()
