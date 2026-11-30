"""Uebergabe-Code (2026-11-07, Paket 3, B6).

Die Mieter:in zeigt bei der Uebergabe einen 6-stelligen Code, die Verleih-Seite gibt ihn ein: So ist klar, dass die richtige Person da ist
(dazu der Tipp „Ausweis zeigen lassen“). Der Code wird NICHT gespeichert, sondern aus Ausleih-Nummer, Beteiligten und Anlegezeit mit dem
geheimen Schluessel des Servers berechnet (HMAC); nur die Mieter:in sieht ihn (GET /rental/agreements/<id>/handover-code). Falsche Eingaben
zaehlt RentalAgreement.handover_code_tries; nach MAX_TRIES Fehlversuchen geht nur noch die Bestaetigung ohne Code. Der Code ist freiwillig
(Handy leer, kein Netz): ohne Code bleibt die Uebergabe moeglich, nur `handover_verified` bleibt leer.
"""
import hashlib
import hmac

from flask import current_app

DIGITS = 6
MAX_TRIES = 5


def code_for(agreement):
    secret = current_app.config.get('JWT_SECRET_KEY') or current_app.secret_key
    if not secret:   # nie mit leerem Schluessel: der Code waere aus dem offenen Quellcode vorhersagbar
        raise RuntimeError('Kein Server-Schluessel fuer den Uebergabe-Code')
    key = secret.encode()
    created = agreement.created_at.isoformat() if agreement.created_at else ''
    message = f'handover:{agreement.id}:{agreement.user_id}:{agreement.owner_id}:{created}'.encode()
    number = int.from_bytes(hmac.new(key, message, hashlib.sha256).digest()[:8], 'big') % 10 ** DIGITS
    return f'{number:0{DIGITS}d}'


def scan_url(agreement):
    """Adresse im QR-Code (2026-11-21): die Ausleih-Seite mit dem Code im Fragment (#code=...). Ein Fragment geht nie an den Server
    (kein Zugriffsprotokoll, kein Referer); die Seite liest es selbst und raeumt es aus der Adresszeile. Die Verleih-Seite
    scannt mit der Handy-Kamera, sieht den Code vorausgefuellt und bestaetigt die Uebergabe selbst."""
    from payments.stripe_provider import FRONTEND_URL   # dieselbe Adresse wie in allen Mails
    return f'{FRONTEND_URL}/handle/agreements/{agreement.id}#code={code_for(agreement)}'


def qr_rows(agreement):
    """QR-Code als Zeilen aus "0"/"1" (segno, wie beim Zwei-Faktor-QR in core/two_factor.py). Die Oberflaeche zeichnet ihn selbst als SVG:
    keine data:-Bilder, keine Aenderung an der CSP, keine zusaetzliche npm-Bibliothek."""
    import segno
    return [''.join('1' if cell else '0' for cell in row) for row in segno.make(scan_url(agreement), error='m', micro=False).matrix]


def normalize(given):
    """Nur die Ziffern aus Text oder Zahl („483 129“, 483129); alles andere -> ''."""
    if isinstance(given, bool) or not isinstance(given, (str, int)):
        return ''
    if isinstance(given, int):
        return f'{given:0{DIGITS}d}' if 0 <= given < 10 ** DIGITS else ''
    return ''.join(ch for ch in given if ch in '0123456789')


def code_matches(agreement, given):   # nicht `matches`: den Namen hat schon core/org_domains (der Text-Scan sucht Funktionen nach Namen)
    if isinstance(given, bool) or not isinstance(given, (str, int)):   # Liste/Objekt/true aus einem Skript: kein Treffer
        return False
    return hmac.compare_digest(code_for(agreement).encode(), normalize(given).encode())


def tries_left(agreement):
    return max(0, MAX_TRIES - (agreement.handover_code_tries or 0))
