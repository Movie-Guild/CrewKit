"""Erzeugt den privaten VAPID-Schluessel fuer Web-Push (core/push.py) und gibt die Zeile fuer .env.local aus.

Auf dem Server (im Ordner /opt/crewkit):
    docker compose exec -T web python make_vapid_key.py >> .env.local && docker compose up -d web
Lokal (im Ordner EquipMe/server/):
    ./venv/bin/python make_vapid_key.py

Den Schluessel nur EINMAL erzeugen und nie aendern: alle Abos der Geraete haengen an ihm (nach einem Wechsel muss jede Person Hinweise neu einschalten).
Er gehoert wie JWT_SECRET_KEY in die Sicherung, aber nie ins Repo. Der oeffentliche Teil wird beim Start daraus berechnet.
"""
from core.push import generate_private_key

# fuehrender Zeilenumbruch: .env.local endet nicht immer mit einem
print(f'\nVAPID_PRIVATE_KEY={generate_private_key()}')
