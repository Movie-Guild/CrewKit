#!/usr/bin/env python3
"""
CrewKit Smoke Test -- nur Python-Standardbibliothek, kein pip noetig.

Prueft in ~20 Sekunden, ob die wichtigsten Funktionen UND die Sicherheits-Fixes vom
2026-09-30 noch greifen (damit sie nie unbemerkt zurueckkommen).

Verwendung (im Ordner EquipMe/):
  python3 tools/smoke_test.py          gegen den lokalen Backend-Server (localhost:5555),
                                       inkl. Login-Tests mit den lokalen Test-Konten
  python3 tools/smoke_test.py --live   gegen example.org -- NUR anonyme, lesende Checks
                                       (live gibt es die Test-Konten nicht)
  python3 tools/smoke_test.py --base http://127.0.0.1:5577   gegen einen anderen lokalen Server

Scheitern die Login-Tests lokal, sind meist nur die Test-Konten "weggedriftet":
  cd server && ./venv/bin/python reset_local_test_accounts.py
"""
import sys
import json
import urllib.request
import urllib.error
import http.cookiejar

LIVE = "--live" in sys.argv
BASE_URL = "https://example.org/api" if LIVE else "http://localhost:5555"
if "--base" in sys.argv:  # z.B. --base http://127.0.0.1:5577 (eigener Test-Server)
    BASE_URL = sys.argv[sys.argv.index("--base") + 1].rstrip("/")

OWNER_EMAIL, OWNER_PASS = "max@test.example", "nur-lokal-123"   # nur lokal, siehe CREWKIT_CORE.md
USER_EMAIL, USER_PASS = "anna@test.example", "nur-lokal-123"

OK, FAIL = "\033[92m✓\033[0m", "\033[91m✗\033[0m"
HEAD, END = "\033[1;96m", "\033[0m"
results = {"passed": 0, "failed": 0}


def check(label, condition, detail=""):
    if condition:
        print(f"  {OK}  {label}")
        results["passed"] += 1
    else:
        print(f"  {FAIL}  {label}" + (f"  →  {detail}" if detail else ""))
        results["failed"] += 1


def section(title):
    print(f"\n{HEAD}── {title} ──{END}")


def make_opener():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(opener, method, path, data=None, timeout=10):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(f"{BASE_URL}{path}", data=body, method=method,
                                 headers={"Content-Type": "application/json", "User-Agent": "crewkit-smoke-test"})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="ignore")
    except Exception as e:
        return 0, str(e)


def parse(body):
    try:
        return json.loads(body)
    except Exception:
        return None


# Felder, die in Antworten fuer FREMDE nie auftauchen duerfen (siehe
# sanitize_person_data_in_response in server/app.py).
PRIVATE_KEYS = {"date_of_birth", "email_hash", "_password_hash", "stripe_id", "user_inboxes",
                "owner_inboxes", "cart", "agreements", "orders", "payment_record"}


def private_leaks(node, path="", is_self=lambda person: False):
    """Liefert Pfade zu nicht-leeren privaten Feldern in Personen-Objekten -- ausser in
    der eigenen Person (is_self), die ihre eigenen Daten natuerlich sehen darf."""
    found = []
    if isinstance(node, dict):
        if "firstName" in node and not is_self(node):
            found += [f"{path}.{k}" for k in PRIVATE_KEYS if node.get(k) not in (None, "", [], {})]
            for field, vis in (("phone", "phone_visibility"), ("address", "address_visibility")):
                if node.get(field) and node.get(vis) != "public":
                    found.append(f"{path}.{field} (Sichtbarkeit {node.get(vis)})")
        for k, v in node.items():
            found += private_leaks(v, f"{path}.{k}", is_self)
    elif isinstance(node, list):
        for v in node[:200]:
            found += private_leaks(v, f"{path}[]", is_self)
    return found


print(f"\n{HEAD}CrewKit Smoke Test{END}  →  {BASE_URL}{'  (nur anonyme Checks)' if LIVE else ''}\n")
anon = make_opener()

section("Verbindung")
code, body = request(anon, "GET", "/equipment", timeout=8)
if code == 0:
    check("Server erreichbar", False, body)
    print("  Server nicht erreichbar. Abbruch.")
    sys.exit(1)
check("Server erreichbar", code < 500, f"HTTP {code}")

section("Öffentliche Seiten")
public = {}
for path in ("/equipment", "/projects", "/skills/search?q=Kamera"):
    code, body = request(anon, "GET", path)
    check(f"GET {path}  (200)", code == 200, f"HTTP {code}")
    public[path] = parse(body)
# Alt-Wege: Mitglieder-Liste in einem Abruf nur mit Login (F132, 29.10.) -- Gaeste nutzen /people
for path in ("/users", "/equipment_owners", "/people"):
    code, body = request(anon, "GET", path)
    check(f"GET {path}  (401, nur mit Login)", code == 401, f"HTTP {code}")

section("Datenschutz: keine privaten Daten fremder Personen (ohne Login)")
for path, data in public.items():
    leaks = private_leaks(data)
    check(f"{path}  ohne private Felder", not leaks, ", ".join(leaks[:3]))
listings = public.get("/equipment") if isinstance(public.get("/equipment"), list) else []
# Community-Drehorte sind oeffentliche Orte: Adresse + Pin fuer alle (2026-10-07)
check("Anzeigen-Strasse fuer Gaeste ausgeblendet (ausser Community-Drehorte)",
      all(not item.get("address") for item in listings if not item.get("is_community_owned")), "address sichtbar")
check("Keine unveroeffentlichten Anzeigen in der oeffentlichen Liste",
      all(item.get("is_active") is not False for item in listings))

section("Bilder und Stadt-Seiten (2026-10-14: Umleitungs-Schleife bei Bildern)")
ORIGIN = BASE_URL[:-len("/api")] if BASE_URL.endswith("/api") else BASE_URL


def fetch_raw(url, timeout=15):
    """GET ohne JSON; folgt Umleitungen (eine Schleife endet als Fehler)."""
    req = urllib.request.Request(url, headers={"User-Agent": "crewkit-smoke-test"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", "") if e.headers else "", b""
    except Exception as e:
        return 0, str(e), b""


images = [item.get("equipment_image") for item in listings if item.get("equipment_image")][:3]
check("Mindestens eine Anzeige mit Bild gefunden", bool(images) or not LIVE, "keine Bilder in /equipment")
for img in images:
    # Bilder ohne /api/ (z. B. /community-orte/*.jpg) liegen im React-Ordner public/: live liefert sie Nginx,
    # lokal der Frontend-Server auf :3000 (nicht Flask auf :5555).
    if img.startswith("http"):
        url = img
    elif img.startswith("/api/"):
        url = ORIGIN + img if LIVE else BASE_URL + img[len("/api"):]
    else:
        url = (ORIGIN if LIVE else "http://localhost:3000") + img
    code, ctype, data = fetch_raw(url)
    check(f"Bild lädt: {img[-24:]}  (200, image/*)", code == 200 and ctype.startswith("image/") and len(data) > 100, f"HTTP {code} {ctype}")
    stem, dot, ext = url.rpartition(".")
    if dot and len(stem.rsplit("/", 1)[-1]) == 32:
        code, ctype, _ = fetch_raw(f"{stem}_400.webp")
        check(f"WebP-Variante lädt als image/webp: …{stem[-8:]}_400.webp", code == 200 and ctype.startswith("image/webp"), f"HTTP {code} {ctype}")
if LIVE:
    for path, want in (("/leihen", "text/html"), ("/leihen/duesseldorf", "text/html"), ("/sitemap.xml", "xml"), ("/robots.txt", "text/plain")):
        code, ctype, _ = fetch_raw(ORIGIN + path)
        check(f"GET {path}  (200, {want})", code == 200 and want in ctype, f"HTTP {code} {ctype}")
    # CSP (2026-10-17 Beobachtung, seit 2026-10-29 scharf, GESAMTPRUEFUNG F72): der scharfe Header muss da sein
    try:
        with urllib.request.urlopen(urllib.request.Request(ORIGIN + "/", headers={"User-Agent": "crewkit-smoke-test"}), timeout=15) as r:
            csp = r.headers.get("Content-Security-Policy") or ""
    except Exception as e:  # noqa: BLE001
        csp = f"Fehler: {e}"
    check("Startseite: CSP scharf, mit report-uri, Bilder nur eigene + Kartenkacheln",
          "report-uri /api/csp-report" in csp and "img-src 'self' data: blob: https://tile.openstreetmap.de;" in csp, csp[:120])

section("Datenschutz: einzelne Profile (ohne Login)")
_owners = {(e.get("owner") or {}).get("id"): (e.get("owner") or {}) for e in (public.get("/equipment") or []) if isinstance(e, dict) and e.get("owner")} \
    if isinstance(public.get("/equipment"), list) else {}
owners = [oid for oid in _owners if oid][:3]
people = [o.get("linked_user_id") for o in list(_owners.values())[:6] if o.get("linked_user_id")][:3]
for uid in people:
    code, body = request(anon, "GET", f"/user/{uid}")
    if code == 200:
        leaks = private_leaks(parse(body))
        check(f"GET /user/{uid}  ohne private Felder (z.B. Nachrichten)", not leaks, ", ".join(leaks[:3]))
for oid in owners:
    code, body = request(anon, "GET", f"/equipment_owner/{oid}")
    if code == 200:
        data = parse(body) or {}
        leaks = private_leaks(data)
        check(f"GET /equipment_owner/{oid}  ohne private Felder", not leaks, ", ".join(leaks[:3]))
        check(f"GET /equipment_owner/{oid}  ohne versteckte Anzeigen",
              all(eq.get("is_active") is not False for eq in data.get("equipment") or []))

section("Gesperrt ohne Login (401) bzw. entfernt (404)")
for path in ("/rental/agreements/1", "/summarize/9/2026/1", "/my/equipment", "/my/notifications", "/check_session",
             "/my/collaborations"):
    code, _ = request(anon, "GET", path)
    check(f"GET {path}  → 401", code == 401, f"HTTP {code}")
for path in ("/sse/endpoint", "/equipment/location/10115", "/all_equipment/1", "/equipment/images",
             "/user/order/history/1", "/owner/order/history/1"):   # Bestell-Historie: EquipMe-Rest, entfernt 2026-10-28
    code, _ = request(anon, "GET", path, timeout=5)
    check(f"GET {path}  → 404 (entfernt)", code == 404, f"HTTP {code}")
# 2026-10-20: GET-Listen aller Ausleihen bzw. Warenkoerbe entfernt (POST bleibt) -> 405 statt Daten
for path in ("/carts", "/rental/agreements"):
    code, _ = request(anon, "GET", path, timeout=5)
    check(f"GET {path}  → 405 (Liste entfernt)", code == 405, f"HTTP {code}")

if not LIVE:
    section(f"Anbieter-Login  ({OWNER_EMAIL})")
    s_owner = make_opener()
    code, body = request(s_owner, "POST", "/login", {"email": OWNER_EMAIL, "password": OWNER_PASS})
    check(f"POST /login  ({code})", code == 200, body[:90])
    if code == 200:
        data = parse(request(s_owner, "GET", "/check_session")[1]) or {}
        check("GET /check_session  → role='owner'", data.get("role") == "owner", f"role={data.get('role')}")
        check("eigene Daten vollstaendig (E-Mail sichtbar)", bool((data.get("details") or {}).get("email")))
        for path in ("/my/equipment", "/my/notifications"):
            code, _ = request(s_owner, "GET", path)
            check(f"GET {path}  (200)", code == 200, f"HTTP {code}")
        request(s_owner, "DELETE", "/logout")

    section(f"Nutzer-Login  ({USER_EMAIL})")
    s_user = make_opener()
    code, body = request(s_user, "POST", "/login", {"email": USER_EMAIL, "password": USER_PASS})
    check(f"POST /login  ({code})", code == 200, body[:90])
    if code == 200:
        data = parse(request(s_user, "GET", "/check_session")[1]) or {}
        details = data.get("details") or {}
        check("GET /check_session  → role='user'", data.get("role") == "user", f"role={data.get('role')}")
        check("eigene Daten vollstaendig (Warenkorb sichtbar)", "cart" in details)
        # Nutzer-Objekte erkennt man an 'is_admin' (Anbieter-Objekte haben das Feld nicht)
        def me(person):
            return person.get("id") == details.get("id") and "is_admin" in person
        leaks = private_leaks(details, "", me)
        check("fremde Personen in der eigenen Session ohne private Felder", not leaks, ", ".join(leaks[:3]))
        # Eigenes Profil wird NICHT geschwaerzt (Entscheidung 2026-09-30) -- auch Felder, die
        # auf "privat" stehen, muss man selbst sehen (UserProfile.jsx zeigt dazu "wer sieht was?").
        own = parse(request(s_user, "GET", f"/user/{details.get('id')}")[1]) or {}
        check("eigenes Profil ungeschwaerzt (E-Mail/Telefon/Adresse wie in der Session)",
              all(own.get(k) == details.get(k) for k in ("email", "phone", "address")),
              {k: own.get(k) for k in ("email", "phone", "address")})
        # Kollaborateure (2026-10-01): Profil-Statistik + eigene Verbindungen + Beziehung zu anderen
        check("Profil liefert work_stats (Projekte/Drehtage/Leute)", isinstance(own.get("work_stats"), dict),
              own.get("work_stats"))
        code, body = request(s_user, "GET", "/my/collaborations")
        check(f"GET /my/collaborations  (200)", code == 200 and set(parse(body) or {}) >= {"accepted", "incoming", "outgoing"},
              f"HTTP {code}")
        other = next((u for u in people if u != details.get("id")), None)
        if other:
            code, body = request(s_user, "GET", f"/collaboration/with/user/{other}")
            check(f"GET /collaboration/with/user/{other}  (Status + gemeinsame Projekte)",
                  code == 200 and "status" in (parse(body) or {}), f"HTTP {code}")
        for path in ("/my/collaborators", "/my/notifications"):
            code, _ = request(s_user, "GET", path)
            check(f"GET {path}  (200)", code == 200, f"HTTP {code}")
        request(s_user, "DELETE", "/logout")

total = results["passed"] + results["failed"]
color = "\033[92m" if results["failed"] == 0 else "\033[91m"
print(f"\n{color}{'─' * 46}")
print(f"  {results['passed']}/{total} Tests bestanden", end="")
print(f"  ({results['failed']} Fehler)" if results["failed"] else "  — alles OK ✓")
print(f"{'─' * 46}\033[0m\n")
sys.exit(0 if results["failed"] == 0 else 1)
