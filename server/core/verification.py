"""Ausweis-Pruefung (2026-10-06). Konzept: CREWKIT_PROJEKTAUFBAU.md Abschnitt 16.

Datensparsam: CrewKit speichert nur das ERGEBNIS (geprueft ja/nein, Methode, wann, bis wann,
Name passt, Geburtsdatum fuer die Altersregeln) -- nie Ausweis-Bilder oder -Nummern.
Methoden:
  eid        -- Online-Ausweisfunktion (Personalausweis + PIN, nur ausgewaehlte Daten) -- braucht
                ein Berechtigungszertifikat (BVA) bzw. einen eID-Service; noch nicht angebunden
  eudi       -- EUDI-Wallet (ab 02.01.2027 in Deutschland), selektive Offenlegung -- spaeter
  provider   -- Foto/Video-Ident-Anbieter (Fallback ohne deutschen Ausweis) -- spaeter, nur mit AVV
  in_person  -- Moderation hat den Ausweis vor Ort gesehen (z. B. Hochschule/Verein), keine Kopie
Gueltigkeit: bis zum Ablauf des Ausweises, hoechstens VALID_YEARS Jahre; neu pruefen bei
Namensaenderung oder Verdacht auf Konto-Uebernahme (Moderation: widerrufen).
"""
from datetime import datetime, timedelta

from core.collaborators import canonical_key

VALID_YEARS = 5
METHODS = {'eid': 'Online-Ausweisfunktion', 'eudi': 'EUDI-Wallet', 'provider': 'Ausweis-Prüfdienst',
           'in_person': 'Ausweis vor Ort gezeigt'}
AVAILABLE = ('in_person',)   # eid/eudi/provider erst nach Anbindung


def current(kind, pid):
    from models import IdentityVerification
    if not kind or not pid:
        return None
    t, i = canonical_key(kind, pid)
    row = (IdentityVerification.query.filter_by(person_type=t, person_id=i, status='verified')
           .order_by(IdentityVerification.verified_at.desc()).first())
    if row and row.expires_at > datetime.utcnow():
        return row
    return None


def badge(kind, pid):
    """Oeffentliche Kurzinfo (fuer Profile/Anzeigen): nur ob und bis wann, keine Daten."""
    row = current(kind, pid)
    if not row:
        return {'verified': False}
    return {'verified': True, 'method': row.method, 'method_text': METHODS.get(row.method, row.method),
            'since': row.verified_at.date().isoformat(), 'until': row.expires_at.date().isoformat()}


def expiry_for(document_valid_until=None, now=None):
    now = now or datetime.utcnow()
    cap = now + timedelta(days=365 * VALID_YEARS)
    if document_valid_until:
        doc = datetime.combine(document_valid_until, datetime.min.time())
        return min(doc, cap)
    return cap
