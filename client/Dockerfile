# CrewKit Frontend -- baut die React-App mit Vite (seit 2026-10-28, vorher Create React App) und liefert sie per Nginx aus.
# Zwei Stufen: 1) Node baut die statischen Dateien nach build/ (Programm-Dateien unter build/static/, vite.config.mjs),
# 2) ein schlankes Nginx-Image liefert nur das fertige Ergebnis aus -- das Node-Image landet nicht im fertigen Container.

# node:24 (2026-10-27, B7): Node 20 bekommt seit April 2026 keine Updates mehr; 24 = aktuelle LTS, lokal ebenfalls 24.
FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
# npm ci: installiert exakt nach package-lock.json (2026-10-28; vorher npm install --legacy-peer-deps wegen react-scripts)
RUN npm ci
COPY . .
# /api/ als Praefix: der App-Code ruft ${VITE_API_URL} auf (import.meta.env), Nginx unten
# reicht alles unter /api/ an den Backend-Container durch (siehe nginx.conf).
ENV VITE_API_URL=/api/
# 2026-09-26: "npm run build" hat auf dem example.org-VPS (2GB RAM, Build
# laeuft NEBEN den bereits aktiven Containern) den gesamten Server per
# Out-of-Memory eingefroren -- nicht nur die Website, auch SSH war tot, nur ein
# Reboot ueber das Kundencenter des Anbieters hat geholfen. Deckel auf Nodes Heap: der
# Build bricht dann im schlimmsten Fall mit einem sauberen "JavaScript heap out
# of memory"-Fehler ab (Docker-Build schlaegt fehl, alte Container laufen
# unveraendert weiter) statt die komplette VM zu ersticken. Zusaetzliche
# Absicherung: ein 2GB-Swapfile ist auf dem Server eingerichtet (siehe
# CREWKIT_CORE.md, Abschnitt EXAMPLE.ORG).
ENV NODE_OPTIONS=--max-old-space-size=768
# Keine Source-Maps (2026-10-14): veroeffentlicht nicht den kompletten Frontend-Code. Seit Vite: build.sourcemap=false
# in vite.config.mjs (die alte Variable GENERATE_SOURCEMAP wirkt nicht mehr).
# Danach Text-Dateien einmal fertig packen (.gz) -- nginx liefert sie per gzip_static ohne CPU-Kosten aus.
RUN npm run build && find build -type f \( -name '*.js' -o -name '*.css' -o -name '*.html' -o -name '*.svg' -o -name '*.json' -o -name '*.txt' \) -size +1k -exec gzip -9 -k {} +

# nginx 1.30 = aktuelle stabile Reihe (2026-10-27, B7). 1.27 bekam seit April 2025 keine Sicherheits-Updates mehr --
# u. a. offen: Pufferueberlauf bei map + Regex (CVE-2026-42533, "major"; unsere map auf den User-Agent) und im
# rewrite-Modul (CVE-2026-9256, CVE-2026-42945; unser /api/-rewrite). Gleiche Version in deploy.yml (check-nginx).
FROM nginx:1.30-alpine
COPY --from=build /app/build /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
# Zwischenspeicher der Karten-Kacheln (nginx.conf, /tiles/): vorab anlegen und dem Nutzer "nginx" geben -- der nginx-Start laeuft mit gedrosselten
# Rechten (docker-compose.yml, cap_drop ALL, kein DAC_OVERRIDE) und koennte den Ordner sonst nicht selbst anlegen.
# NUR dieser eine Ordner gehoert "nginx" -- /var/cache/nginx selbst MUSS root gehoeren: sonst darf der nginx-Start (root ohne DAC_OVERRIDE) dort
# seine Zwischenordner (client_temp ...) nicht anlegen und der Container startet nicht (Ausfall 3.11.2026, Job container-smoke).
RUN mkdir -p /var/cache/nginx/tiles && chown nginx:nginx /var/cache/nginx/tiles
EXPOSE 80
