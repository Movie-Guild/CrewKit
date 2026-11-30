from flask import Flask, jsonify
from flask_bcrypt import Bcrypt
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_restful import Api
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_talisman import Talisman
from sqlalchemy import MetaData
from dotenv import load_dotenv
from flask_jwt_extended import JWTManager
from werkzeug.middleware.proxy_fix import ProxyFix
from datetime import timedelta
import os

app = Flask(__name__)

# Nummern in Adressen (`<int:id>`) nur bis 2**31-1 (core/input_guard.py): groessere liessen SQLite abstuerzen (500). Muss VOR den Routen stehen.
from core.input_guard import SafeInt  # noqa: E402
app.url_map.converters['int'] = SafeInt

# Live steht Nginx (Frontend-Container) vor Flask -- ohne ProxyFix ist request.remote_addr
# fuer JEDE Anfrage die IP des Nginx-Containers. 2026-09-30 gefunden: dadurch teilten sich
# ALLE Besucher die Flask-Limiter-Kontingente (z.B. Login 10/min fuer die ganze Seite --
# 10 falsche Logins eines Angreifers sperrten jeden aus; /users 30/min fuer alle).
# x_for=1: genau EINEN Proxy-Hop vertrauen -- Nginx haengt die echte Client-IP ans Ende von
# X-Forwarded-For ($proxy_add_x_forwarded_for), ProxyFix nimmt genau diesen letzten Wert;
# vom Client selbst mitgeschickte (gefaelschte) Eintraege stehen davor und werden ignoriert.
# Sicher, weil der web-Container seinen Port nicht nach aussen freigibt (docker-compose.yml)
# -- nur Nginx kann Flask erreichen. Die IP wird nirgends gespeichert, nur im Limiter gezaehlt.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)

load_dotenv('../.env.local')   # lokal; auf dem Server setzt docker compose die Variablen selbst
app.secret_key = os.getenv('FLASK_SECRET_KEY')   # erst NACH load_dotenv, sonst lokal immer leer (29.11.2026)
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URI')
import re as _re  # noqa: E402
print("Database URI:", _re.sub(r'://[^@/]*@', '://***@', os.getenv('DATABASE_URI') or ''))   # ohne Zugangsdaten im Log (F149)

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.json.compact = False

metadata = MetaData(naming_convention={
    # "ix" muss explizit mit rein: sobald man EIN eigenes naming_convention-Dict
    # angibt, ersetzt SQLAlchemy damit ALLE eingebauten Konventionen, nicht nur
    # die angegebenen. Ohne "ix" bekommen automatisch erzeugte Indizes (z.B. von
    # unique=True/index=True-Spalten) keinen Namen -> Crash beim allerersten
    # db.create_all() auf einer leeren Datenbank (funktioniert unbemerkt weiter,
    # solange die DB-Datei schon existiert, da create_all() dann nichts mehr tut).
    "ix": "ix_%(column_0_label)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
})
db = SQLAlchemy(metadata=metadata)

db.init_app(app)
# Kein Flask-Migrate/Alembic mehr (2026-10-19): Schema gleicht core/schema.py beim Start an; der alte
# migrations/-Ordner aus der EquipMe-Zeit lief nie im Deploy.

# SQLite schneller und robuster bei gleichzeitigen Zugriffen (2026-10-14, recherche/2026-10-07_Leistung_Server.md):
# WAL = Lesen blockiert nicht mehr beim Schreiben (lokal gemessen ca. 4x mehr Schreib-, 3x mehr Lese-Durchsatz),
# busy_timeout = bis zu 10 s warten statt sofort "database is locked". synchronous=NORMAL ist mit WAL sicher
# (bei Stromausfall gehen hoechstens die letzten Sekunden verloren, die Datei bleibt heil). Auf einem Pi ohne
# USV: SQLITE_SYNCHRONOUS=FULL setzen. Backups laufen ueber sqlite3 .backup (backup.sh), das ist WAL-sicher;
# beim Kopieren von Hand immer app.db, app.db-wal und app.db-shm zusammen kopieren.
import sqlite3 as _sqlite3  # noqa: E402
from sqlalchemy import event as _sa_event  # noqa: E402
from sqlalchemy.engine import Engine as _SaEngine  # noqa: E402

_SQLITE_SYNC = os.getenv('SQLITE_SYNCHRONOUS', 'NORMAL').upper()
if _SQLITE_SYNC not in ('NORMAL', 'FULL'):
    _SQLITE_SYNC = 'NORMAL'

@_sa_event.listens_for(_SaEngine, 'connect')
def _sqlite_pragmas(dbapi_connection, _record):
    if isinstance(dbapi_connection, _sqlite3.Connection):
        cur = dbapi_connection.cursor()
        cur.execute('PRAGMA journal_mode=WAL')
        cur.execute(f'PRAGMA synchronous={_SQLITE_SYNC}')
        cur.execute('PRAGMA busy_timeout=10000')
        cur.close()
        # Suche ohne Umlaut-Sorgen (core/textfold.py): SQL-Funktion fold(spalte)
        from core.textfold import fold as _fold
        dbapi_connection.create_function('fold', 1, lambda value: None if value is None else _fold(value), deterministic=True)
api = Api(app)

bcrypt = Bcrypt(app) # allows for encryption/hashing

#Time to manage cookies, yum.
# locations – A location or list of locations to look for the JWT in this request, for example 'headers' or ['headers', 'cookies']. Defaults to None which indicates that JWTs will be looked for in the locations defined by the JWT_TOKEN_LOCATION configuration option.

#----------- CSRF-----------------
# SOLUTION? https://stackoverflow.com/questions/70071418/flask-jwt-extended-missing-csrf-access-token

# ---------- HTTPS-Schalter (EIN Schalter für alle Transport-/Cookie-Sicherheit) ----------
# Bewusst über eine Umgebungsvariable statt hart im Code: derselbe Code läuft dadurch
# unverändert auf HTTP (lokale Entwicklung, Pi vor der Umstellung) UND auf HTTPS.
# Umgestellt wird ausschließlich in der .env.local -- niemand muss Code anfassen.
#
# ⚠️ ERST auf true stellen, wenn der Server WIRKLICH über https:// erreichbar ist!
# Steht der Schalter auf true, während die Seite nur über http:// läuft, verwirft der
# Browser den Login-Cookie stillschweigend -- die Anmeldung "funktioniert" scheinbar,
# aber beim nächsten Seitenaufruf ist man ausgeloggt. Genau dieser Fehler hat schon
# einmal Stunden gekostet (siehe CREWKIT_CORE.md, Abschnitt Auth-Architektur).
#
# Ausnahme localhost: Browser behandeln localhost auch ohne TLS als sicheren Kontext,
# deshalb stört ein versehentliches true in der lokalen Entwicklung meist nicht --
# auf dem Pi mit echter IP/Domain aber sehr wohl.
USE_HTTPS = os.getenv('USE_HTTPS', 'false').strip().lower() in ('true', '1', 'yes', 'on')

app.config["JWT_COOKIE_SECURE"] = USE_HTTPS
app.config['JWT_SECRET_KEY'] = os.environ['JWT_SECRET_KEY']
app.config['JWT_TOKEN_LOCATION'] = ['cookies']
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=24)
# Absolute Obergrenze fuer eine Sitzung, siehe refresh_expiring_jwts() in app.py:
# JWT_ACCESS_TOKEN_EXPIRES allein bedeutet PRAKTISCH NICHTS, weil jede Anfrage kurz
# vor Ablauf automatisch ein neues 24h-Cookie ausstellt -- wer nur ab und zu aktiv
# ist, bleibt dadurch fuer IMMER eingeloggt, kein echtes Timeout. Gefunden nach
# Nutzer-Meldung 2026-09-29 ("nach einem Tag ohne Nutzung trotzdem noch eingeloggt").
# MAX_SESSION_LIFETIME deckelt das: die Verlaengerung greift nur, solange der
# URSPRUENGLICHE Login (session_start-Claim, wandert bei jeder Verlaengerung unveraendert
# mit) nicht laenger als 14 Tage her ist -- danach muss man sich einmal neu einloggen.
MAX_SESSION_LIFETIME = timedelta(days=14)
# Admins (2026-10-20, Entscheidung Gruender): hoechstens 1 Tag ab Login, keine stille Verlaengerung, nur mit Zwei-Faktor-Code
# (core/two_factor.py). Ein gestohlenes Admin-Cookie ist so hoechstens einen Tag nutzbar.
ADMIN_MAX_SESSION_LIFETIME = timedelta(days=1)
# SameSite=Lax: Cookie wird bei normaler Navigation mitgeschickt, aber nicht bei
# fremden POST-Anfragen -- zusätzliche CSRF-Schutzschicht neben dem X-CSRF-TOKEN-Header.
app.config["JWT_COOKIE_SAMESITE"] = "Lax"

print(f"HTTPS-Modus: {'AN (sichere Cookies, HSTS, HTTP->HTTPS-Umleitung)' if USE_HTTPS else 'AUS (reines HTTP -- nur für lokale Entwicklung/Test)'}")

jwt = JWTManager(app)

# ⚠️ 2026-09-26 KRITISCH gefunden: Flask-RESTful (Api-Objekt oben) patcht beim
# Initialisieren app.handle_user_exception auf seinen EIGENEN error_router um.
# Fuer JEDEN unbehandelten Fehler auf einer per api.add_resource() registrierten
# Route (praktisch jeder Endpoint in dieser App) greift Flask-RESTful zuerst
# zu und wandelt ihn in sein eigenes generisches {"message": "..."} mit 500 um
# -- UNTER UEBERSPRINGUNG aller normalen Flask-error-handler, inklusive der
# @jwt.unauthorized_loader/invalid_token_loader-Handler direkt unten! Das war
# der Grund, warum der 500-statt-401-Fix fuer /check_session lokal (Werkzeug-
# Debugserver, debug=True) korrekt funktionierte, aber auf dem echten Server
# (Gunicorn, kein Debug-Modus) NICHT griff -- lokal wird PROPAGATE_EXCEPTIONS
# durch debug=True automatisch "wahr", in Produktion nicht. Erst live auf
# example.org durch direkten Test im laufenden Container gefunden (siehe
# CREWKIT_CORE.md) -- ein rein lokaler Test haette das NIE aufgedeckt.
# PROPAGATE_EXCEPTIONS=True ist die von Flask-RESTful selbst dokumentierte
# Loesung dafuer: damit reicht Flask-RESTfuls handle_error() jede nicht selbst
# im Endpoint abgefangene Exception an Flask weiter, wo unsere eigenen Handler
# (und die von Flask-JWT-Extended) sie wie vorgesehen verarbeiten koennen.
app.config['PROPAGATE_EXCEPTIONS'] = True

# Ohne diese beiden Handler landete "kein/ungueltiges Login-Cookie" (der ganz
# normale Fall bei jedem @jwt_required()-Endpoint, den ein ausgeloggter Besucher
# aufruft) als unbehandelte Exception bei Flask-RESTful und kam als generischer
# 500 "Internal Server Error" beim Client an, statt als sauberer 401 -- live auf
# example.org gefunden (z.B. /check_session und /admin/users ohne Login).
# Keine Daten wurden dabei preisgegeben (kein Traceback im Response-Body,
# Gunicorn statt Flask-Debugserver), nur der Statuscode war irreführend.
@jwt.unauthorized_loader
def handle_missing_token(reason):
    return jsonify({"error": "Nicht eingeloggt"}), 401

@jwt.invalid_token_loader
def handle_invalid_token(reason):
    return jsonify({"error": "Ungültige oder abgelaufene Sitzung"}), 401

# JWT Identity Serializer - erlaubt Dictionary als Identity
import json

@jwt.user_identity_loader
def user_identity_lookup(identity):
    if isinstance(identity, dict):
        return json.dumps(identity)
    return str(identity)

@jwt.user_lookup_loader
def user_lookup_callback(_jwt_header, jwt_data):
    identity = jwt_data["sub"]
    try:
        return json.loads(identity)
    except (json.JSONDecodeError, TypeError):
        return identity

# ---------- CORS ----------
# 2026-09-21 gefixt: CORS(app, supports_credentials=True) OHNE origins= liess Flask-CORS
# JEDEN anfragenden Origin reflektieren (Access-Control-Allow-Origin: <was auch immer
# der Request als Origin-Header schickte>) UND Access-Control-Allow-Credentials: true
# setzen -- verifiziert per curl mit einem frei erfundenen Origin. Jede beliebige
# Webseite konnte damit im Browser eines eingeloggten Nutzers per fetch(..., {credentials:
# 'include'}) GET-Endpoints (Session-Cookie wird automatisch mitgeschickt) auslesen --
# POST/PATCH/DELETE sind durch das X-CSRF-TOKEN-Muster separat geschuetzt, GET-Requests
# aber nicht. Jetzt auf eine explizite Origin-Liste eingegrenzt: FRONTEND_URL (dieselbe
# Variable, die schon fuer Verifizierungs-/Stripe-Links genutzt wird) plus localhost:3000
# fuer lokale Entwicklung, optional erweiterbar per CORS_EXTRA_ORIGINS (kommagetrennt).
_frontend_url = os.getenv('FRONTEND_URL', 'https://example.org').rstrip('/')
# Entwicklungs-Adressen nur ohne HTTPS-Schalter (lokal): live braucht niemand Cookie-Zugriff von localhost (Audit F127, 29.10.).
# Liste statt Menge: feste Reihenfolge (eine Menge wechselte die Reihenfolge je Prozess).
_cors_origins = [_frontend_url] + ([] if USE_HTTPS else ['http://localhost:3000', 'http://127.0.0.1:3000'])
_extra_origins = os.getenv('CORS_EXTRA_ORIGINS', '')
if _extra_origins:
    _cors_origins += [o.strip().rstrip('/') for o in _extra_origins.split(',') if o.strip() and o.strip().rstrip('/') not in _cors_origins]
CORS(app, supports_credentials=True, origins=_cors_origins, expose_headers=['X-Total-Count'])   # X-Total-Count: GET /equipment (F133)

# ---------- Rate Limiting ----------
# Schützt gegen Brute-Force, Scraping und API-Missbrauch
# Zaehler-Speicher (2026-10-16, CREWKIT_PROJEKTAUFBAU.md 20.2): Auf dem Server ein eigener Valkey-Container
# (docker-compose.yml, Open Source, nur im internen Docker-Netz). Vorher memory:// -- jeder der 2 Gunicorn-Worker
# zaehlte fuer sich (Grenzen real doppelt so hoch), jeder Deploy setzte alles zurueck. Lokal/Tests ohne Variable:
# weiter memory://. Ist Valkey nicht erreichbar, zaehlt jeder Worker wieder selbst (kein Fehler fuer Besucher).
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["300 per minute"],
    storage_uri=os.getenv('RATELIMIT_STORAGE_URI', 'memory://'),
    storage_options={'socket_connect_timeout': 1, 'socket_timeout': 1}
    if os.getenv('RATELIMIT_STORAGE_URI', 'memory://').startswith('redis') else {},
    in_memory_fallback_enabled=True,
    strategy="fixed-window",
)


def account_key():
    """Grenze pro Konto statt pro IP (ein Campus teilt sich oft eine IP); ohne Login: IP. Vorher je eine Kopie
    in routes/orgs.py und routes/misc.py (2026-10-19 zusammengefasst)."""
    from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request
    try:
        verify_jwt_in_request(optional=True)
        ident = get_jwt_identity()
    except Exception:  # noqa: BLE001
        ident = None
    return f'konto:{ident}' if ident else get_remote_address()

# ---------- Security Headers ----------
# Schützt gegen Clickjacking, MIME-Sniffing, XSS
# force_https=False und strict_transport_security=False → True bei Deployment mit HTTPS
Talisman(
    app,
    # CSP bleibt vorerst aus: eine zu strenge Content-Security-Policy blockiert
    # sonst Firebase (Bilder), Leaflet/OpenStreetMap (Karten) und Stripe. Das ist
    # ein eigener, sorgfältig zu testender Schritt NACH der HTTPS-Umstellung --
    # nicht im selben Atemzug ändern (siehe Fahrplan).
    content_security_policy=False,
    # Die drei folgenden hängen alle am EINEN Schalter oben:
    force_https=USE_HTTPS,               # leitet http:// automatisch auf https:// um
    strict_transport_security=USE_HTTPS,  # HSTS: Browser merkt sich "nur noch HTTPS"
    session_cookie_secure=USE_HTTPS,      # Flask-Session-Cookie nur über HTTPS senden
    referrer_policy='strict-origin-when-cross-origin',
    x_content_type_options=True,          # Verhindert MIME-Sniffing
    x_xss_protection=False,              # veraltet (Filter aus allen Browsern entfernt, in alten sogar ein Risiko): Header weglassen (F125)
    frame_options='SAMEORIGIN',           # Verhindert Clickjacking
    session_cookie_http_only=True,
)
