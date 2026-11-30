"""Admin-Konten pruefen und Admins auf fremden Domains abschalten (2026-10-15).

Hintergrund: Das fruehere Standard-Admin-Postfach admin@admin.example liegt auf einer FREMDEN Domain
(eigener Mailserver eines Dritten). Fuer Adressen auf admin.example gibt es kein Passwort-Zuruecksetzen per
E-Mail (routes/auth.py, RESET_BLOCKED_DOMAINS); trotzdem soll kein Admin-Konto dauerhaft an so eine Adresse
gebunden sein. Das Test-Admin-Konto auf admin.example muss vor dem Ende der Beta umgestellt werden.

Auf dem Server (im laufenden Container, dort liegt der Schluessel fuer die verschluesselten E-Mails):
  docker compose -f /opt/crewkit/docker-compose.yml exec web python admin_accounts.py
      -> zeigt alle Admin-Konten mit E-Mail-Adresse
  docker compose -f /opt/crewkit/docker-compose.yml exec web python admin_accounts.py --fix
      -> nimmt Admin-Konten auf admin.example die Admin-Rechte und setzt ein zufaelliges Passwort.
         Nur, wenn es danach noch mindestens ein Admin-Konto auf einer anderen Domain gibt
         (sonst sperrst du dich aus). Neues Admin-Konto vorher anlegen mit seed_admin.py.
"""
import secrets
import sys

from config import app, db
from models import User

FOREIGN_DOMAINS = ('@admin.example',)


def is_foreign(email):
    return (email or '').strip().lower().endswith(FOREIGN_DOMAINS)


with app.app_context():
    admins = User.query.filter((User.is_admin.is_(True)) | (User.is_super_admin.is_(True))).all()
    if not admins:
        print('Keine Admin-Konten gefunden.')
        sys.exit(0)
    from core.two_factor import is_enabled
    print('Admin-Konten:')
    for u in admins:
        flag = '  <-- FREMDE DOMAIN' if is_foreign(u.email) else ''
        print(f'  id={u.id}  {u.firstName} {u.lastName}  {u.email}  '
              f'admin={u.is_admin} super={u.is_super_admin}  2FA={"an" if is_enabled("user", u.id) else "noch nicht"}{flag}')
    foreign = [u for u in admins if is_foreign(u.email)]
    if '--fix' not in sys.argv:
        print('\nNur angezeigt. Mit --fix werden Admins auf fremden Domains abgeschaltet.' if foreign
              else '\nAlles gut: kein Admin-Konto auf einer fremden Domain.')
        sys.exit(0)
    remaining = [u for u in admins if not is_foreign(u.email)]
    if foreign and not remaining:
        print('\nAbbruch: Danach gaebe es kein Admin-Konto mehr. Lege zuerst ein neues an:\n'
              "  ADMIN_BOOTSTRAP_EMAIL='admin@example.org' ADMIN_BOOTSTRAP_PASSWORD='...' python seed_admin.py")
        sys.exit(1)
    if any(u.is_super_admin for u in foreign) and not any(u.is_super_admin for u in remaining):
        remaining[0].is_super_admin = True   # Super-Admin-Rolle nicht verlieren (zweistufiges Sperrsystem)
        print(f'  id={remaining[0].id}: ist jetzt Super-Admin (uebernommen).')
    for u in foreign:
        u.is_admin = False
        u.is_super_admin = False
        u.password_hash = secrets.token_urlsafe(32)   # niemand kennt es -> Konto praktisch stillgelegt
        print(f'  id={u.id}: Admin-Rechte entfernt, Passwort durch Zufallswert ersetzt.')
    db.session.commit()
    print('Fertig.' if foreign else 'Nichts zu tun.')
