"""Zwei-Faktor-Anmeldung eines Kontos zuruecksetzen -- Notfall, wenn Handy UND Wiederherstellungs-Codes weg sind
und kein anderer Super-Admin das im Admin-Bereich tun kann (2026-10-20, core/two_factor.py).

Auf dem Server (im laufenden Container, dort liegt der Schluessel fuer die verschluesselten E-Mails):
  docker compose -f /opt/crewkit/docker-compose.yml exec web python reset_2fa.py deine@adresse.de
Danach beim Login: Passwort eingeben, App neu einrichten (fuer Admins Pflicht). Steht im Server-Log.
"""
import sys

from config import app, db
from encryption import hmac_email
from models import AccountTotp, EquipmentOwner, User

if len(sys.argv) != 2 or '@' not in sys.argv[1]:
    sys.exit('Aufruf: python reset_2fa.py <e-mail-adresse>')

with app.app_context():
    email = sys.argv[1].strip()
    found = 0
    for kind, Model in (('user', User), ('owner', EquipmentOwner)):
        account = Model.query.filter(Model.email_hash == hmac_email(email)).first()
        if account is None:
            continue
        n = AccountTotp.query.filter_by(account_type=kind, account_id=account.id).delete(synchronize_session=False)
        found += n
        print(f'{kind} #{account.id}: {"zurueckgesetzt" if n else "hatte keine Zwei-Faktor-Anmeldung"}')
    db.session.commit()
    app.logger.warning(f'reset_2fa.py: Zwei-Faktor zurueckgesetzt ({found} Eintrag/Eintraege)')
    if not found:
        print('Nichts zurueckgesetzt (Adresse unbekannt oder keine Zwei-Faktor-Anmeldung).')
