#!/usr/bin/env python3
"""NUR LOKAL: aktuellen Zwei-Faktor-Code eines lokalen Test-Kontos ausgeben (statt Handy-App), z. B. fuer Browser-Tests
des Admin-Bereichs. Liest das Geheimnis aus der lokalen Datenbank (core/two_factor.py).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/local_totp_code.py admin@admin.example
"""
import os
import sys
import time
sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db') or len(sys.argv) != 2:
    sys.exit('Nur lokal im Ordner EquipMe/server/: python ../tools/local_totp_code.py <e-mail>')
from app import app  # noqa: E402
from config import USE_HTTPS  # noqa: E402
if USE_HTTPS:
    sys.exit('Abbruch: HTTPS-Modus aktiv -- sieht nach Produktion aus.')
from core import two_factor as tf  # noqa: E402
from encryption import hmac_email  # noqa: E402
from models import EquipmentOwner, User  # noqa: E402

with app.app_context():
    for kind, Model in (('user', User), ('owner', EquipmentOwner)):
        account = Model.query.filter(Model.email_hash == hmac_email(sys.argv[1])).first()
        row = tf.row_for(kind, account.id) if account else None
        if row and row.secret:
            print(f'{kind} #{account.id}: {tf.code_at(row.secret, time.time())}  (noch {30 - int(time.time()) % 30} s)')
            break
    else:
        print('Kein Konto mit eingerichteter Zwei-Faktor-Anmeldung gefunden (beim ersten Admin-Login richtet man sie ein).')
