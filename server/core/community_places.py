"""Community-Drehorte deutschlandweit (2026-10-06).

Oeffentlich zugaengliche Orte, fuer die eine OFFIZIELLE Quelle (Betreiber oder Stadt) sagt:
kleine bzw. private Aufnahmen brauchen keine Genehmigung. Die Bedingungen stehen woertlich
zusammengefasst in place_details['permit_rules'], die Quellen in place_details['sources'].
Fotos: nur CC0 (gemeinfrei) von Wikimedia Commons, verkleinert unter
client/public/community-orte/ (Nachweis: QUELLEN.md dort).

Die Orte gehoeren dem System-Konto "CrewKit Community" (kein Login moeglich). Community-Orte
kann man nicht anfragen oder buchen (routes/rentals.py request_problem) -- es gibt niemanden,
der annehmen koennte. In Projekten gelten sie sofort als gesichert.

Genau EIN Server-Prozess legt die Orte an (MaintenanceRun mit eindeutigem Namen). Neue Orte:
neuen Eintrag in PLACES und neuen RUN_NAME (z. B. ..._v2) -- vorhandene Orte (gleicher Name)
werden nicht doppelt angelegt.
"""
import json
import secrets
from datetime import datetime

RUN_NAME = 'community_places_2026_10_19'   # v2: drei Orte mit Wasser/Natur (Berlin, Nürnberg)
COORDS_RUN = 'community_coords_2026_10_07'

# Genaue Pins (2026-10-07, Nutzerwunsch: Community-Drehorte immer mit genauem Pin, kein Radius).
# Quelle: OpenStreetMap/Nominatim, Eingang bzw. Mittelpunkt des Motivs.
COORDS = {
    'Landschaftspark Duisburg-Nord': (51.48032, 6.78082),                    # Emscherstraße 71, Hochofen 5
    'Zollverein Essen – Freiflächen (UNESCO-Welterbe)': (51.48771, 7.04505),  # Gelsenkirchener Straße 181
    'Großer Garten Dresden mit Palais': (51.03785, 13.76285),                 # Palais, Hauptallee
    'Englischer Garten München (Monopteros)': (48.14988, 11.59092),           # Monopteros
    'Fußgängerzone Altstadt München (Kaufingerstraße)': (48.13775, 11.57293),
    'Rotebühlstaffel Stuttgart (Stäffele)': (48.76863, 9.15083),
    'Georgengarten Hannover (Herrenhäuser Gärten)': (52.38482, 9.70840),
    'Britzer Garten Berlin (See und Wiesen)': (52.43378, 13.41728),          # Seemitte (OSM)
    'Großer Tiergarten Berlin – Neuer See': (52.51175, 13.34235),            # Neuer See (OSM)
    'Wöhrder See Nürnberg (Uferwege)': (49.45753, 11.10975),                   # See (OSM)
}
OWNER_NAME = ('CrewKit', 'Community')

DISCLAIMER = (
    '\n\nCommunity-Drehort: öffentlich zugänglich, du brauchst keine Buchung. '
    'Die Regeln können sich ändern – prüfe vor dem Dreh die Quelle unten. Angaben ohne Gewähr. '
    'Recht am eigenen Bild: Filme Passant:innen nicht groß ohne Einwilligung. '
    'Bitte bewerte den Ort nach deinem Dreh („Gibt es noch?“, „Drehen erlaubt?“), damit die Infos aktuell bleiben.'
)

PLACES = [
    {
        'name': 'Landschaftspark Duisburg-Nord',
        'type': 'Historisch', 'sub_type': 'Industriedenkmal',
        'city': 'Duisburg', 'state': 'Nordrhein-Westfalen', 'address': 'Emscherstraße 71', 'postal_code': '47137',
        'image': '/community-orte/landschaftspark-duisburg-nord.jpg',
        'description': 'Ehemaliges Hüttenwerk, heute ein öffentlicher Park: Hochöfen, Gleise, Bunker, Rost und Natur. '
                       'Eine der bekanntesten Industrie-Kulissen Deutschlands. Laut Foto-Community ist der Park rund um die Uhr offen; '
                       'am Wochenende gibt es abends eine Lichtinstallation.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'mittel',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Betreiber: Private Fotos und nicht-kommerzielle Filme brauchen keine Genehmigung. '
                            'Ausdrücklich erlaubt: TfP-/Model-Shootings, Cosplay, Foto-Treffen, Schul- und Uni-Projekte, '
                            'Hochzeits- und Familienfotos.\n'
                            'Genehmigung (kostenpflichtig) nötig: Aufnahmen mit Fahrzeugen, großen Tieren oder technischen Aufbauten im Park.\n'
                            'Verboten: Drohnen, Aktfotos, Holi-Pulver, Waffen-Attrappen, Feuer, Feuerwerk, Trockeneis, Glitzer.',
            'sources': 'https://www.landschaftspark.de/en/event-locations/photo-and-film/\n'
                       'https://www.locationscout.net/germany/15078-landschaftspark-duisburg-nord\n'
                       'https://commons.wikimedia.org/wiki/File:Landschaftspark_Duisburg_2012-08-18-9778.jpg',
            'photo_credit': 'Slick, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
    {
        'name': 'Zollverein Essen – Freiflächen (UNESCO-Welterbe)',
        'type': 'Historisch', 'sub_type': 'Industriedenkmal',
        'city': 'Essen', 'state': 'Nordrhein-Westfalen', 'address': 'Gelsenkirchener Straße 181', 'postal_code': '45309',
        'image': '/community-orte/zollverein-essen.jpg',
        'description': 'Zeche und Kokerei Zollverein: Backstein, rote Stahlrahmen, Bauhaus-Architektur und weite Plätze. '
                       'Gut für Industrie-, Doku- und Musikvideo-Looks.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'mittel',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Stiftung Zollverein: Auf den Freiflächen brauchst du für Aufnahmen zu rein privaten Zwecken '
                            'keine Genehmigung. Es gibt keine Gebühr.\n'
                            'Genehmigung nötig: technisch oder personell aufwendige Drehs. Hochzeits-Shootings nur nach Anmeldung.\n'
                            'Verboten: private Drohnen-Aufnahmen. Fahrzeuge nur auf Straßen und Parkplätzen.\n'
                            'Innenräume nur mit Gästeführung.',
            'sources': 'https://www.zollverein.de/ueber-zollverein/newsroom/fotografier-und-drehgenehmigungen/\n'
                       'https://www.locationscout.net/germany/613-zeche-zollverein-essen\n'
                       'https://commons.wikimedia.org/wiki/File:Zeche_Zollverein_Essen_vom_24_08_2012_Nr_4.JPG',
            'photo_credit': 'Thomas Lang, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
    {
        'name': 'Großer Garten Dresden mit Palais',
        'type': 'Außenbereich', 'sub_type': 'Parkanlage',
        'city': 'Dresden', 'state': 'Sachsen', 'address': 'Hauptallee', 'postal_code': '01219',
        'image': '/community-orte/grosser-garten-dresden.jpg',
        'description': 'Barocker Stadtpark mit dem Palais im Großen Garten: lange Alleen, Wiesen, Teiche und eine '
                       'prachtvolle Fassade. Abends ist das Palais beleuchtet.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'ruhig',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Staatliche Schlösser, Burgen und Gärten Sachsen (Stand 25.11.2021): Aufnahmen in den '
                            'Außenbereichen sind für private Zwecke ohne Zustimmung erlaubt, wenn die Besucherordnung nichts anderes sagt.\n'
                            'Genehmigung nötig: Aufnahmen zu kommerziellen Zwecken und alle Innenaufnahmen.\n'
                            'Verboten: Drohnen (auch privat).',
            'sources': 'https://www.grosser-garten-dresden.de/fileadmin/ort/grgart/pdf/Allg_Bedingungen_fuer_Aufnahmen_bei_SBG.pdf\n'
                       'https://locationscout.net/germany/4755-palais-grosser-garten-eng-grand-garden-dresden\n'
                       'https://commons.wikimedia.org/wiki/File:01219_Dresden,_Gro%C3%9Fer_Garten_Palais_01_2023-06-10.jpg',
            'photo_credit': "Hangman'sDeath, Wikimedia Commons, CC0 (gemeinfrei)",
        },
    },
    {
        'name': 'Englischer Garten München (Monopteros)',
        'type': 'Außenbereich', 'sub_type': 'Parkanlage',
        'city': 'München', 'state': 'Bayern', 'address': 'Englischer Garten', 'postal_code': '80538',
        'image': '/community-orte/englischer-garten-muenchen.jpg',
        'description': 'Einer der größten Stadtparks der Welt: Wiesen, alte Bäume, Bäche und der Monopteros-Tempel '
                       'auf dem Hügel. Gut für ruhige, naturnahe Szenen mitten in der Stadt.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'mittel',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Bayerischer Schlösserverwaltung: Private Aufnahmen in geringem Umfang brauchen keine '
                            'Genehmigung – nur mit üblicher Handkamera, ohne Licht, ohne Stativ, ohne Selfie-Stick. '
                            'Teilen auf privaten (nicht-kommerziellen) Social-Media-Profilen ist erlaubt.\n'
                            'Genehmigung (kostenpflichtig) nötig: Werbung, Veröffentlichung auf Webseiten, Aufnahmen mit Stativ oder Licht.\n'
                            'Hochzeitsfotos: privat erlaubt, aber ohne Drohne, Blitzanlage oder Softbox.',
            'sources': 'https://www.schloss.bayern.de/englisch/service/photo/photo_permit.htm\n'
                       'https://www.locationscout.net/germany/9583-the-english-garden-munich\n'
                       'https://commons.wikimedia.org/wiki/File:November_2007,_Englischer_Garten.jpg',
            'photo_credit': 'Syced, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
    {
        'name': 'Fußgängerzone Altstadt München (Kaufingerstraße)',
        'type': 'Außenbereich', 'sub_type': 'Altstadt/Innenstadt',
        'city': 'München', 'state': 'Bayern', 'address': 'Kaufingerstraße', 'postal_code': '80331',
        'image': '/community-orte/kaufingerstrasse-muenchen.jpg',
        'description': 'Belebte Einkaufsstraße zwischen Karlsplatz und Marienplatz mit historischen Fassaden. '
                       'Gut für Straßenszenen, Vlogs und Doku. Früh am Morgen ist es deutlich ruhiger.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'laut',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Stadt München: Keine Drehgenehmigung nötig, wenn ALLE Punkte erfüllt sind:\n'
                            '• nur auf Gehwegen und in Fußgängerzonen drehen und den Fußverkehr nicht behindern\n'
                            '• nur Handkamera, Schulterkamera, höchstens eine Kamera mit Stativ, Mikrofon, Tonangel, '
                            'kleine Handlampen und Reflektoren\n'
                            '• keine Drohnen, Kabel, Generatoren, Scheinwerfer, Stühle, Rollkoffer o. ä.\n'
                            '• höchstens 5 Personen am Dreh\n'
                            '• keine Szenen mit Gewalt, Extremismus oder Waffen\n'
                            'Die Regel gilt nicht für Grünanlagen.',
            'sources': 'https://stadt.muenchen.de/service/info/drehgenehmigung-offentliche-verkehrsflachen/1072192/\n'
                       'https://commons.wikimedia.org/wiki/File:Muekaufinger0810092021.jpg',
            'photo_credit': 'Fentriss, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
    {
        'name': 'Rotebühlstaffel Stuttgart (Stäffele)',
        'type': 'Außenbereich', 'sub_type': 'Altstadt/Innenstadt',
        'city': 'Stuttgart', 'state': 'Baden-Württemberg', 'address': 'Rotebühlstraße / Reinsburgstraße', 'postal_code': '70197',
        'image': '/community-orte/rotebuehlstaffel-stuttgart.jpg',
        'description': 'Eine der typischen Stuttgarter Stäffele: öffentliche Treppenwege am Hang zwischen Wohnhäusern. '
                       'Gut für Verfolgungen, Dialoge im Gehen und Stadt-Szenen mit Höhe.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'ruhig',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Stadt Stuttgart (Amt für öffentliche Ordnung): Filmaufnahmen auf öffentlichen Flächen sind '
                            'genehmigungsfrei, wenn nur mit Handkamera oder Kamera auf Stativ gefilmt wird und keinerlei '
                            'Behinderung oder Störung entsteht. Leitsatz der Stadt: Solange man euch noch für (gut ausgerüstete) '
                            'Tourist:innen halten könnte, dürft ihr ohne Anfrage filmen.\n'
                            'Die Stadt rät: das Polizeirevier vorher informieren, besonders bei Szenen mit Waffen-Attrappen.\n'
                            'Aufbauten, Licht oder Absperrungen: Genehmigung nötig. Anwohner:innen nicht stören.',
            'sources': 'https://film.region-stuttgart.de/wp-content/uploads/2025/04/Informationen-zu-Film-und-Drehgenehmigungen-in-Stuttgart.pdf\n'
                       'https://commons.wikimedia.org/wiki/File:Roteb%C3%BChlstaffel_in_Stuttgart.jpg',
            'photo_credit': 'Bigbossfarin, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
    {
        'name': 'Georgengarten Hannover (Herrenhäuser Gärten)',
        'type': 'Außenbereich', 'sub_type': 'Parkanlage',
        'city': 'Hannover', 'state': 'Niedersachsen', 'address': 'Georgengarten', 'postal_code': '30167',
        'image': '/community-orte/georgengarten-hannover.jpg',
        'description': 'Englischer Landschaftsgarten mit langen Lindenalleen, Wiesen und Teichen. '
                       'Gut für ruhige Natur-Szenen und Gänge unter Bäumen.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'ruhig',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Herrenhäuser Gärten (Besucherinformation 2024): Privates Fotografieren und Filmen ist in den '
                            'Gärten allen Besucher:innen erlaubt, auch das Teilen auf privaten Social-Media-Profilen.\n'
                            'Genehmigung (kostenpflichtig) nötig: Aufnahmen zu gewerblichen Zwecken.\n'
                            'Verboten: Drohnen, solange der Garten offen ist.',
            'sources': 'https://herrenhaeuser-gaerten.hannover.de/content/download/640480/file/Information%20zum%20Thema%20Fotografieren%20und%20Filmen_2024.pdf\n'
                       'https://commons.wikimedia.org/wiki/File:Hannover,_Georgengarten.jpg',
            'photo_credit': 'Christo, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
    # 2026-10-19 (Wunsch Gruender: Natur, Wasser, keine Naturschutzgebiete). Nur Orte, bei denen der Betreiber oder die
    # Stadt schriftlich sagt, dass kleine bzw. private Aufnahmen genehmigungsfrei sind. Fotos CC0 (Wikimedia), nachgereicht per IMAGES_RUN.
    {
        'name': 'Britzer Garten Berlin (See und Wiesen)',
        'type': 'Außenbereich', 'sub_type': 'Parkanlage',
        'city': 'Berlin', 'state': 'Berlin', 'address': 'Buckower Damm 146', 'postal_code': '12349',
        'image': '/community-orte/britzer-garten-berlin.jpg',
        'description': 'Großer Landschaftspark in Neukölln mit einem zentralen See, Uferwegen, Hügeln, Wiesen, Wasserläufen '
                       'und einer Windmühle. Kein Naturschutzgebiet. Eintritt kostet etwas; Öffnungszeiten beachten.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'ruhig',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Betreiber Grün Berlin: Für private Aufnahmen oder Fotos ist keine Erlaubnis nötig.\n'
                            'Zustimmung nötig: Foto- oder Filmaufnahmen zu gewerblichen Zwecken; jede gewerbliche '
                            'Veröffentlichung braucht die Erlaubnis von Grün Berlin.\n'
                            'Parkordnung und Eintritt beachten.',
            'sources': 'https://www.britzergarten.de/besuch-planen/kontakt-anfragen/film-und-fotoaufnahmen/\n'
                       'https://gruen-berlin.de/en/service/enquiries-and-permits',
            'photo_credit': 'Sebastian Rittau, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
    {
        'name': 'Großer Tiergarten Berlin – Neuer See',
        'type': 'Außenbereich', 'sub_type': 'Parkanlage',
        'city': 'Berlin', 'state': 'Berlin', 'address': 'Lichtensteinallee', 'postal_code': '10787',
        'image': '/community-orte/neuer-see-tiergarten-berlin.jpg',
        'description': 'Waldartiger Park mitten in Berlin: verwinkelte Wege, Brücken, Inseln und der Neue See mit Ruderbooten. '
                       'Wirkt stellenweise wie Wildnis, obwohl das Regierungsviertel nebenan liegt.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'mittel',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Bezirksamt Mitte (Straßen- und Grünflächenamt): Aufnahmen für private Zwecke sind genehmigungsfrei.\n'
                            'Genehmigung nötig: gewerbliche Film- und Fotoaufnahmen; Dreharbeiten in Grünanlagen mit Aufbauten '
                            '(das Amt zählt auch Stative dazu) brauchen eine Ausnahmegenehmigung. Werbeaufnahmen in Grünanlagen sind '
                            'grundsätzlich nicht genehmigungsfähig.',
            'sources': 'https://www.berlin.de/ba-mitte/politik-und-verwaltung/aemter/strassen-und-gruenflaechenamt/strassenverwaltung/film-und-fotoaufnahmen-935041.php',
            'photo_credit': 'Leonhard Lenz, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
    {
        'name': 'Wöhrder See Nürnberg (Uferwege)',
        'type': 'Außenbereich', 'sub_type': 'See/Teich',
        'city': 'Nürnberg', 'state': 'Bayern', 'address': 'Wöhrder See', 'postal_code': '90402',
        'image': '/community-orte/woehrder-see-nuernberg.jpg',
        'description': 'Stadtsee an der Pegnitz, wenige Minuten von der Altstadt: Uferwege, Wiesen, Wasser und Skyline. '
                       'Gut für Spaziergang-Dialoge, Sonnenauf- und -untergänge.',
        'details': {
            'setting': 'außen', 'power': 'kein Strom', 'noise': 'mittel',
            'permit': 'nicht nötig (Bedingungen beachten)',
            'permit_rules': 'Laut Stadt Nürnberg: Aufnahmen mit mobiler Kamera (oder Stativ) sind genehmigungsfrei.\n'
                            'Genehmigung beim Servicebetrieb Öffentlicher Raum (Sör) nötig, wenn öffentliche Flächen oder Grünanlagen '
                            'durch Aufbauten, Sperrungen oder Fahraufnahmen betroffen sind (Antrag mind. 20 Arbeitstage vorher).',
            'sources': 'https://www.nuernberg.de/internet/kommunikation_stadtmarketing/drehgenehmigungen.html',
            'photo_credit': 'Álvaro de la Paz Franco, Wikimedia Commons, CC0 (gemeinfrei)',
        },
    },
]


def community_owner():
    """Das System-Konto, dem die Community-Orte gehoeren. Kein Login moeglich
    (keine E-Mail, Zufalls-Passwort-Hash, der zu keinem Passwort passt)."""
    from config import db
    from models import EquipmentOwner
    owner = EquipmentOwner.query.filter_by(firstName=OWNER_NAME[0], lastName=OWNER_NAME[1], email_hash=None).first()
    if owner:
        return owner
    owner = EquipmentOwner(
        firstName=OWNER_NAME[0], lastName=OWNER_NAME[1], country='Deutschland',
        profession='Öffentliche Community-Drehorte',
        bio='Hier sammelt CrewKit öffentlich zugängliche Drehorte. Bei jedem Ort steht, was ohne Genehmigung erlaubt ist '
            'und woher die Info stammt. Hilf mit: Bewerte Orte nach deinem Dreh.',
        _password_hash='!no-login-' + secrets.token_hex(16),
        last_login_at=datetime.utcnow(),
    )
    db.session.add(owner)
    db.session.flush()
    return owner


def seed_community_places(log=print):
    """Einmalig beim Start: fehlende Community-Orte anlegen. Gibt die Zahl neuer Orte zurueck."""
    from sqlalchemy.exc import IntegrityError
    from config import db
    from core.place_details import validate
    from models import (Equipment, EquipmentImage, EquipmentStateHistory, EquipmentStatus, MaintenanceRun)
    try:
        db.session.add(MaintenanceRun(name=RUN_NAME))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    owner = community_owner()
    created = 0
    now = datetime.utcnow()
    for place in PLACES:
        if Equipment.query.filter_by(name=place['name'], is_community_owned=True).first():
            continue
        details, error = validate('location', place['details'])
        if error:
            log(f'Community-Ort {place["name"]}: {error}')
            continue
        details['address_public'] = True
        eq = Equipment(
            name=place['name'], type=place['type'], sub_type=place.get('sub_type'), listing_type='location',
            make='', model='', equipment_image=place.get('image'), description=place['description'] + DISCLAIMER,
            country='Deutschland', state=place['state'], city=place['city'], address=place['address'],
            postal_code=place['postal_code'], availability='yes', delivery='False', owner_id=owner.id,
            value_mode='standard', value_status='auto_approved', intent='offer', condition_grade=None,
            place_details=json.dumps(details, ensure_ascii=False),
            is_community_owned=True, community_since=now, listed_at=now, is_active=True,
            latitude=COORDS.get(place['name'], (None, None))[0], longitude=COORDS.get(place['name'], (None, None))[1],
        )
        db.session.add(eq)
        db.session.flush()
        if place.get('image'):
            db.session.add(EquipmentImage(equipment_id=eq.id, imageURL=place['image']))
        db.session.add(EquipmentStatus(equipment_id=eq.id, total_quantity=1, available_quantity=1, reserved_quantity=0,
                                       rented_quantity=0, maintenance_quantity=0, transit_quantity=0))
        db.session.add(EquipmentStateHistory(equipment_id=eq.id, total_quantity=1, available_quantity=1,
                                             reserved_quantity=0, rented_quantity=0, maintenance_quantity=0,
                                             transit_quantity=0, damaged_quantity=0, previous_state='non-existing',
                                             new_state='available (Community-Ort)', changed_at=now))
        created += 1
    db.session.commit()
    if created:
        log(f'{created} Community-Drehorte angelegt')
    return created


def fill_community_coords(log=print):
    """Einmalig: bestehende Community-Orte (schon vor 2026-10-07 angelegt) bekommen ihren genauen Pin."""
    from sqlalchemy.exc import IntegrityError
    from config import db
    from models import Equipment, MaintenanceRun
    try:
        db.session.add(MaintenanceRun(name=COORDS_RUN))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    filled = 0
    for name, (lat, lon) in COORDS.items():
        eq = Equipment.query.filter_by(name=name, is_community_owned=True).first()
        if eq and eq.latitude is None:
            eq.latitude, eq.longitude = lat, lon
            filled += 1
    db.session.commit()
    if filled:
        log(f'{filled} Community-Drehorte mit genauem Pin ergaenzt')
    return filled


IMAGES_RUN = 'community_images_2026_10_19'


def fill_community_images(log=print):
    """Einmalig: Orte, die ohne Foto angelegt wurden (v2 vom 2026-10-19), bekommen Bild und Bildnachweis."""
    from sqlalchemy.exc import IntegrityError
    from config import db
    from models import Equipment, EquipmentImage, MaintenanceRun
    try:
        db.session.add(MaintenanceRun(name=IMAGES_RUN))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    filled = 0
    for place in PLACES:
        eq = Equipment.query.filter_by(name=place['name'], is_community_owned=True).first()
        if not eq or not place.get('image') or eq.equipment_image:
            continue
        eq.equipment_image = place['image']
        if not EquipmentImage.query.filter_by(equipment_id=eq.id).first():
            db.session.add(EquipmentImage(equipment_id=eq.id, imageURL=place['image']))
        credit = place['details'].get('photo_credit')
        if credit:
            try:
                details = json.loads(eq.place_details or '{}')
            except ValueError:
                details = {}
            details.setdefault('photo_credit', credit)
            eq.place_details = json.dumps(details, ensure_ascii=False)
        filled += 1
    db.session.commit()
    if filled:
        log(f'{filled} Community-Drehorte mit Foto ergaenzt')
    return filled
