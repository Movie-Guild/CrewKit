# CrewKit

Plattform für Amateur-Filmschaffende (Schule, Uni, Hobby): Equipment, Studios und Drehorte leihen, Crew finden,
Projekte im Team planen. Beta-Betrieb: https://movie-guild.org. Die Oberfläche ist Deutsch.

## Funktionen

- Verleihen und Leihen mit Anfragen, Verfügbarkeit, Übergabe-Code und Übergabe-Protokoll mit Fotos
- Personen-Profile, Projekte mit Rollen und Drehplan
- Organisationen (z. B. Schulen und Vereine) und Einwilligung der Eltern für Minderjährige
- Verschlüsselte Felder für Kontakt- und Anschrift-Daten, Zwei-Faktor-Anmeldung

Technik: React (Vite) und Tailwind CSS · Flask, SQLAlchemy und SQLite · Docker mit Nginx und Valkey.

## Lokal starten

Du brauchst Python (der Server läuft mit 3.11) und Node.js 24.

Einstellungen anlegen (die Dateien bleiben auf deinem Rechner):

```bash
cp env.example .env.local && cp client/env.example client/.env
```

Server einrichten:

```bash
cd server && python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
```

Eigene Schlüssel erzeugen und in `.env.local` eintragen. Der erste Befehl liefert `FIELD_ENCRYPTION_KEY`, den
zweiten führst du zweimal aus (`JWT_SECRET_KEY` und `FLASK_SECRET_KEY`):

```bash
./venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

```bash
./venv/bin/python -c "import secrets; print(secrets.token_hex(32))"
```

Datenbank anlegen und Server starten (http://localhost:5555):

```bash
./venv/bin/python seed_skills_only.py && ./venv/bin/python app.py
```

Oberfläche in einem zweiten Fenster starten (http://localhost:3000):

```bash
cd client && npm ci && npm start
```

Beispiel-Konten für lokale Versuche: im Ordner `server/` `seed_complete_profiles.py` und danach
`reset_local_test_accounts.py` ausführen. Diese Konten nie auf einem öffentlich erreichbaren Server anlegen.

## Prüfen

```bash
cd client && npm run lint && npm run build
```

Unter `tools/` liegen die Prüfreihen des Projekts (`tools/run_all.sh`). Die meisten erwarten unsere
Entwicklungs-Datenbank und schlagen auf einer frischen Installation noch fehl.

## Selbst betreiben

1. `.env.local` ausfüllen, `USE_HTTPS=true` und `FRONTEND_URL` auf deine Adresse setzen.
2. `example.org` überall durch deine Domain ersetzen. Die Stellen zeigt `grep -rn example.org client server`
   (vor allem `client/nginx.conf`). Zertifikate unter `/etc/letsencrypt`.
3. `client/src/ExtraPageComponents/operator.js`: deine Betreiber-Angaben eintragen. In der Datenschutz-Seite deinen
   Server-Anbieter nennen. Impressum, Datenschutz und Nutzungsbedingungen an deinen Betrieb anpassen.
4. `docker compose up -d --build`

Zahlungen über die Plattform sind ausgeschaltet.

## Lizenz

[EUPL-1.2](LICENSE). Das Grundgerüst steht unter MIT-Lizenz ([Hinweis](LICENSES/MIT-original-scaffold.txt)).
Fremd-Bausteine: [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES). Name und Logo: [TRADEMARKS.md](TRADEMARKS.md).

Mitmachen: [CONTRIBUTING.md](CONTRIBUTING.md) · Sicherheitslücken: [SECURITY.md](SECURITY.md)
