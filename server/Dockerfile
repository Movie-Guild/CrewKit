# CrewKit Backend -- Flask + Gunicorn.
#
# Bewusst dieselbe Laufzeit-Architektur wie auf dem Pi (siehe CREWKIT_VOLLSTAENDIGE_DOKU.md,
# "Nginx-Zielkonfiguration"/"Systemd-Service"): Gunicorn bindet lokal, ein vorgeschalteter
# Nginx (hier: der "frontend"-Container aus docker-compose.yml) reicht /api/ dorthin durch.
# Laeuft unveraendert auf einem Raspberry Pi (ARM, via Docker) und auf jedem x86-Server --
# kein Pi-spezifischer Code, nur andere Werte in der .env-Datei.
FROM python:3.11-slim

WORKDIR /app

# Keine Build-Tools (gcc, libpq-dev) mehr (2026-10-17, CREWKIT_PROJEKTAUFBAU.md 20.2): Alle Pakete aus
# requirements.txt gibt es fertig gebaut fuer Python 3.11 (Linux x86_64/aarch64); sqlalchemy-serializer ist reines
# Python und baut ohne Compiler. Kleineres Image, weniger Pakete, die Sicherheits-Updates brauchen.
# Falls spaeter Postgres: psycopg2-binary in requirements.txt aufnehmen (braucht ebenfalls kein gcc).

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# instance/ (SQLite-DB), uploads/ und logs/ werden per Volume von aussen gemountet
# (siehe docker-compose.yml) -- ueberleben damit ein Neubauen/Neustarten des Containers.
RUN mkdir -p instance uploads logs

# Non-root: falls es je eine Code-Execution-Luecke in der App gibt, laueft der
# Angreifer NICHT als Root im Container (Sicherheits-Haertung, 2026-09-25). Eigener
# User statt eines vorhandenen, damit die UID vorhersehbar ist (fuer den chown-Schritt
# beim Deployment auf bereits existierenden Volumes).
RUN groupadd -r appuser && useradd -r -g appuser -d /app appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 5555

# -w 2: zwei Worker-Prozesse, genug fuer die dokumentierte Closed-Beta-Groessenordnung
# (max. 100 gleichzeitige Nutzer) -- bei Bedarf ueber die GUNICORN_WORKERS-Env anpassbar.
# Access-/Error-Log als echte Datei statt "-" (stdout): logs/ ist ein Host-Volume
# (siehe docker-compose.yml) -- logrotate-crewkit.conf loescht sie automatisch
# nach 14 Tagen (Datenschutzerklaerung, Abschnitt 11). Enthaelt IP-Adressen.
CMD gunicorn -w ${GUNICORN_WORKERS:-2} -b 0.0.0.0:5555 --access-logfile logs/access.log --error-logfile logs/error.log app:app
