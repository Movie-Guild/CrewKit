"""CrewKit-Backend -- Einstiegspunkt.

Diese Datei enthaelt bewusst KEINE Endpoints und keine Geschaeftslogik mehr (bis
2026-09-30 waren es ~10 000 Zeilen in dieser einen Datei). Sie laedt nur alles in der
richtigen Reihenfolge und startet den Zeitplaner:

  config.py   Flask-App, Datenbank, API, Login-Cookies, Anfrage-Grenzen, Sicherheits-Header
  core/       gemeinsame Hilfsfunktionen (Identitaet, Privatsphaere, Mail, Sperren, ...)
              + core/session_hooks.py: laeuft bei JEDER Anfrage (Token, Sperren, Schutzschicht)
  routes/     alle Endpoints, nach Thema (auth, users, owners, equipment, rentals, ...)

Wo was liegt: CREWKIT_PROJEKTAUFBAU.md (Abschnitt 3 und 7).

Gestartet wird die App
  - in Produktion von Gunicorn:  gunicorn app:app   (siehe server/Dockerfile)
  - lokal mit:                   ./venv/bin/python app.py   -> http://localhost:5555
Hilfsskripte importieren weiterhin "from app import app, db".
"""
import models  # noqa: F401  (wie vor dem Umbau zuerst: Datenmodell + config laden)
from config import app, db, api  # noqa: F401  (app/db werden von Hilfsskripten importiert)

# Reihenfolge wie vor dem Umbau: erst die Hilfsmodule, dann die Anfrage-Hooks
# (before/after_request werden beim Import registriert -- ihre Reihenfolge bestimmt die
# Ausfuehrungsreihenfolge), dann die Endpoints.
import core.identity  # noqa: F401,E402
import core.uploads  # noqa: F401,E402
import core.mail  # noqa: F401,E402
import core.notifications  # noqa: F401,E402
import core.restrictions  # noqa: F401,E402
import core.account_deletion  # noqa: F401,E402
import core.privacy  # noqa: F401,E402
import core.project_access  # noqa: F401,E402
import core.ratings  # noqa: F401,E402
import core.rentals  # noqa: F401,E402
from core.maintenance import start_scheduler  # noqa: E402
import core.session_hooks  # noqa: F401,E402  (registriert die Anfrage-Hooks)
import core.input_guard  # noqa: F401,E402
core.input_guard.install(app)   # Eingabe-Waechter (NACH den Sitzungs-Hooks, damit deren 413/401 zuerst greifen): JSON-Grenzen, Zahl zu gross/falscher Typ an der DB -> 400 statt 500 (2026-11-04)
import core.booking_lock  # noqa: F401,E402
core.booking_lock.install(app)   # Ausleih-Schreibzugriffe nacheinander (Doppelklick/zwei Personen im selben Moment, 2026-11-04)

import routes.auth  # noqa: F401,E402  (jede routes-Datei registriert ihre Endpoints beim Import)
import routes.users  # noqa: F401,E402
import routes.owners  # noqa: F401,E402
import routes.people  # noqa: F401,E402  (Personen-Liste mit Suche und Seiten, seit 2026-10-29)
import routes.skills  # noqa: F401,E402
import routes.equipment  # noqa: F401,E402
import routes.rentals  # noqa: F401,E402
import routes.cart  # noqa: F401,E402
import routes.payments  # noqa: F401,E402
import routes.reviews  # noqa: F401,E402
import routes.favorites  # noqa: F401,E402
import routes.data_export  # noqa: F401,E402  (Meine Daten herunterladen, seit 2026-10-30)
import routes.calendar_feed  # noqa: F401,E402  (Kalender-Abo "Meine Drehtage", seit 2026-11-04)
import routes.push  # noqa: F401,E402  (Web-Push, freiwillig, seit 2026-11-21)
import routes.community_preview  # noqa: F401,E402  (Gaeste-Vorschau "Wer ist schon dabei?", seit 2026-10-30)
import routes.messaging  # noqa: F401,E402
import routes.projects  # noqa: F401,E402
import routes.project_chat  # noqa: F401,E402  (Team-Chat, seit 2026-10-05)
import routes.collaborations  # noqa: F401,E402  (Kollaborateure, seit 2026-10-01)
import routes.reports  # noqa: F401,E402
import routes.admin  # noqa: F401,E402
import routes.discounts  # noqa: F401,E402  (Rabatte, seit 2026-10-06)
import routes.damages  # noqa: F401,E402  (dokumentierte Schaeden, seit 2026-10-06)
import routes.community  # noqa: F401,E402  (Community-Orte pflegen, Wanderpokale, seit 2026-10-06)
import routes.saved_searches  # noqa: F401,E402  (gespeicherte Suchen, seit 2026-10-06)
import routes.responsibility  # noqa: F401,E402  (Verantwortung in Projekt-Ausleihen, seit 2026-10-06)
import routes.parental  # noqa: F401,E402  (Zustimmung der Eltern, seit 2026-10-06)
import routes.verification  # noqa: F401,E402  (Ausweis-Pruefung, seit 2026-10-06)
import routes.listing_extras  # noqa: F401,E402  (iCal, Wartungs-Heft, Set, Einladen, seit 2026-10-06)
import routes.orgs  # noqa: F401,E402  (Institutionen: Hochschulen/Vereine, seit 2026-10-06)
import routes.seo  # noqa: F401,E402  (Stadt-Seiten fuer Suchmaschinen, seit 2026-10-14)
import routes.cases  # noqa: F401,E402  (Fall-Verlauf + offene Aufgaben im Admin-Bereich, seit 2026-10-20)
import routes.two_factor  # noqa: F401,E402  (Zwei-Faktor-Anmeldung, seit 2026-10-20)
import routes.announcements  # noqa: F401,E402  (Ankuendigungen fuer alle, seit 2026-10-20)
import routes.geo  # noqa: F401,E402  (Ortssuche ueber den eigenen Server, seit 2026-10-29)
import routes.misc  # noqa: F401,E402

# Fehlende Tabellen UND Spalten ergaenzen (der Live-Deploy fuehrt kein Migrations-Skript
# aus) -- nur ergaenzen, nie aendern/loeschen. Details: core/schema.py.
from core.schema import ensure_schema  # noqa: E402
ensure_schema(app, db)

# Alte, nach dem frueheren Ablauf haengengebliebene Zusagen nachtragen (core/rental_flow.py)
from core.rental_flow import backfill_confirmed_at, promote_stuck_agreements  # noqa: E402
with app.app_context():
    try:
        promote_stuck_agreements(log=app.logger.warning)
        backfill_confirmed_at(log=app.logger.warning)
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        app.logger.warning(f'Haengende Ausleihen nachtragen: {exc}')

# Ein Chat pro Personen-Paar (2026-10-05): doppelte Chats einmalig zusammenlegen
from core.thread_access import merge_pair_threads  # noqa: E402
with app.app_context():
    try:
        merge_pair_threads(log=app.logger.warning)
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        app.logger.warning(f'Chats zusammenlegen: {exc}')

# Community-Drehorte deutschlandweit (2026-10-06): einmalig anlegen (core/community_places.py)
from core.community_places import fill_community_coords, fill_community_images, seed_community_places  # noqa: E402
with app.app_context():
    try:
        seed_community_places(log=app.logger.warning)
        fill_community_coords(log=app.logger.warning)
        fill_community_images(log=app.logger.warning)
        from core.cases import fix_old_admin_links   # alte Admin-Glocken -> Fall (2026-10-20)
        fix_old_admin_links(log=app.logger.warning)
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        app.logger.warning(f'Community-Drehorte anlegen: {exc}')

# Einmalig (2026-10-21): Anzeigen ohne Einstell-Datum (core/listing_removal.py, F60)
with app.app_context():
    try:
        from core.listing_removal import backfill_listed_at
        backfill_listed_at(log=app.logger.warning)
        from core.listing_promo import migrate_old_features   # alte Selbst-"Featured" -> Anheftung (2026-10-22)
        migrate_old_features(log=app.logger.warning)
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        app.logger.warning(f'Einstell-Datum nachtragen: {exc}')

# Vorhandene Uploads einmalig ohne Metadaten (GPS!) neu speichern + WebP-Groessen (2026-10-14, core/uploads.py).
# MaintenanceRun sorgt dafuer, dass nur EIN Worker das macht.
from core.uploads import backfill_uploads  # noqa: E402
with app.app_context():
    try:
        from sqlalchemy.exc import IntegrityError as _IntegrityError
        from models import MaintenanceRun as _MaintenanceRun
        db.session.add(_MaintenanceRun(name='uploads_clean_webp_2026_10_14'))
        db.session.commit()
        backfill_uploads(log=app.logger.warning)
    except _IntegrityError:
        db.session.rollback()
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        app.logger.warning(f'Uploads nachbearbeiten: {exc}')

# Einmalig (2026-10-15): geheime Link-Teile in alten Statistik-Eintraegen unkenntlich machen
# (Regel wie in routes/misc.py, _TOKEN_SEGMENT). MaintenanceRun sorgt dafuer, dass es nur einmal laeuft.
with app.app_context():
    try:
        from sqlalchemy.exc import IntegrityError as _IntegrityError2
        from models import AnalyticsEvent as _AE, MaintenanceRun as _MaintenanceRun2
        from routes.misc import _TOKEN_SEGMENT as _TS
        db.session.add(_MaintenanceRun2(name='analytics_mask_tokens_2026_10_15'))
        db.session.flush()
        _n = 0
        for _ev in _AE.query.filter(_AE.event_data.isnot(None)).all():
            _masked = _TS.sub('/:token', _ev.event_data)
            if _masked != _ev.event_data:
                _ev.event_data = _masked
                _n += 1
        db.session.commit()
        if _n:
            app.logger.warning(f'Statistik: {_n} Eintraege mit geheimen Link-Teilen unkenntlich gemacht')
    except _IntegrityError2:
        db.session.rollback()
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        app.logger.warning(f'Statistik bereinigen: {exc}')

# Einmalig (2026-10-21, GESAMTPRUEFUNG F26): Anbieter-Konten (Shadow-Owner) auf den Stand des Nutzerprofils bringen --
# vorher Kopien vom Zeitpunkt der ersten Anzeige (alter Name, Telefon-Sichtbarkeit, Foto, Urlaub).
with app.app_context():
    try:
        from sqlalchemy.exc import IntegrityError as _IntegrityError3
        from models import MaintenanceRun as _MaintenanceRun3, User as _User3
        from core.sessions import sync_person as _sync_person
        db.session.add(_MaintenanceRun3(name='person_sync_2026_10_21'))
        db.session.flush()
        for _u in _User3.query.filter(_User3.email_hash.isnot(None), _User3.anonymized_at.is_(None)).all():
            _sync_person(_u)
        db.session.commit()
    except _IntegrityError3:
        db.session.rollback()
    except Exception as exc:  # noqa: BLE001
        db.session.rollback()
        app.logger.warning(f'Profile abgleichen: {exc}')

# Naechtliche Wartungs-/Statistik-Jobs (Uhrzeiten siehe core/maintenance.py).
start_scheduler()


if __name__ == '__main__':
    app.run(port=5555, debug=True)
