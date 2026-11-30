#!/bin/bash
# Alle Pruefreihen nacheinander (Audit I28, 29.10.2026) -- ein Befehl, eine Tabelle, ein Exit-Code.
#
#   tools/run_all.sh            alle *_check.py (ohne refactor_check.py: braucht Argumente)
#   tools/run_all.sh --sonden   zusaetzlich Lecksonde, Schreibsonde, CSRF-Sonde, Offenlegungs-Sonde (je ca. 5-30 s)
#   tools/run_all.sh --nur-sonden   NUR diese vier Sonden (fuer den naechtlichen Angriffstest, .github/workflows/security-watch.yml)
#   tools/run_all.sh --robust       zusaetzlich die Randfall-Sonde (fuzz_probe: boese Werte an JEDE Route, ca. 5 Min.) und die NULL-Sonde (null_probe: leere
#                                   Altbestands-Felder, ca. 1 Min.) und die Feld-Sonde (field_probe: gueltige Anfragen, je ein Feld verfaelscht, prueft auch
#                                   gespeicherten Unsinn, ca. 12 Min., 99 Wege) -- Exit 1 bei jedem Fund. Nach Aenderungen an Routen/Eingaben laufen lassen.
#   CREWKIT_PY=./venv311/bin/python tools/run_all.sh   mit dem Python 3.11 des Servers (gleiche Pillow/pillow-heif wie live)
#
# Jede Reihe sichert und stellt die lokale Datenbank selbst wieder her. Das Backend (Port 5555) vorher stoppen.
# Ergebnis: Tabelle (Faelle, Dauer, ok), Exit 1 bei einem Fehler, Zahlen in tools/last_run.json (liest tools/doc_check.py).
# Ausfuehrliche Ausgabe je Reihe: tools/.run_all_logs/<name>.txt
cd "$(dirname "$0")/../server" || exit 2
PY=${CREWKIT_PY:-./venv/bin/python}   # anderer Python moeglich, z. B. CREWKIT_PY=./venv311/bin/python tools/run_all.sh
SONDEN=0; SERIEN=1; ROBUST=0
[ "${1:-}" = "--robust" ] && ROBUST=1
[ "${1:-}" = "--sonden" ] && SONDEN=1
[ "${1:-}" = "--nur-sonden" ] && SONDEN=1 && SERIEN=0
LOGS=../tools/.run_all_logs; mkdir -p "$LOGS"
if command -v lsof >/dev/null 2>&1 && [ -n "$(lsof -tiTCP:5555 -sTCP:LISTEN 2>/dev/null)" ]; then
  echo "Hinweis: Das Backend laeuft (Port 5555). Die Reihen setzen die Datenbank zurueck -- besser vorher stoppen." >&2
fi
printf '%-26s %7s %7s  %s\n' "Reihe" "Faelle" "Dauer" "Ergebnis"
START=$(date +%s); FAILED=0; TOTAL=0; N=0; JSON=""

run() {   # $1 = Skript, $2 = Anzeigename
  local name="$2" t0 t1 code cases passed total ok=true shown="ok"
  t0=$(date +%s)
  $PY "$1" > "$LOGS/$name.txt" 2>&1; code=$?
  t1=$(date +%s)
  cases=$(grep -Eo '[0-9]+/[0-9]+' "$LOGS/$name.txt" | tail -1)   # letzte Zeile "N/M ..." der Reihe
  passed=${cases%/*}; total=${cases#*/}
  [ "$code" -ne 0 ] && ok=false
  [ -n "$cases" ] && [ "$passed" != "$total" ] && ok=false
  if [ "$ok" = false ]; then shown="FEHLER (Log: tools/.run_all_logs/$name.txt)"; FAILED=$((FAILED+1))
    FAILS="$FAILS\n== $name ==\n$(grep -E 'FAIL|Traceback|Error' "$LOGS/$name.txt" | head -6 | cut -c1-300)"; fi
  printf '%-26s %7s %6ss  %s\n' "$name" "${passed:--}" "$((t1-t0))" "$shown"
  TOTAL=$((TOTAL + ${passed:-0})); N=$((N+1))
  JSON="$JSON\"$name\": {\"faelle\": ${passed:-null}, \"ok\": $ok, \"sekunden\": $((t1-t0))}, "
}

for t in ../tools/*_check.py; do
  [ "$SERIEN" = 0 ] && break
  name=$(basename "$t" .py)
  [ "$name" = "refactor_check" ] && continue   # braucht Argumente
  [ "$name" = "doc_check" ] && continue        # laeuft am Ende, gegen die frisch gemessenen Zahlen
  run "$t" "$name"
done

if [ "$SONDEN" = 1 ]; then
  $PY ../tools/leak_probe.py > "$LOGS/leak_probe.txt" 2>&1; code=$?
  if [ "$code" -eq 0 ] && grep -q "Keine Lecks gefunden" "$LOGS/leak_probe.txt"; then
    printf '%-26s %7s %7s  %s\n' "leak_probe" "-" "-" "ok $(grep -Eo '[0-9]+ Aufrufe' "$LOGS/leak_probe.txt" | tail -1), keine Lecks"
  else FAILED=$((FAILED+1)); printf '%-26s %7s %7s  %s\n' "leak_probe" "-" "-" "FEHLER (Log: tools/.run_all_logs/leak_probe.txt)"; fi
  $PY ../tools/write_probe.py > "$LOGS/write_probe.txt" 2>&1; code=$?
  if [ "$code" -eq 0 ]; then
    printf '%-26s %7s %7s  %s\n' "write_probe" "-" "-" "ok (2xx-Liste von Hand ansehen: tools/.run_all_logs/write_probe.txt)"
  else FAILED=$((FAILED+1)); printf '%-26s %7s %7s  %s\n' "write_probe" "-" "-" "FEHLER (Log: tools/.run_all_logs/write_probe.txt)"; fi
  # Audit Runde 2 (29.10.2026): Angriffs-Sonden, die auch der naechtliche GitHub-Lauf nutzt (.github/workflows/security-watch.yml)
  for probe in csrf_probe exposure_probe; do
    $PY ../tools/$probe.py > "$LOGS/$probe.txt" 2>&1; code=$?
    if [ "$code" -eq 0 ]; then
      printf '%-26s %7s %7s  %s\n' "$probe" "-" "-" "ok $(grep -Eo '[0-9]+ (Routen-Methoden|Aufrufe)' "$LOGS/$probe.txt" | head -1), keine Luecke"
    else FAILED=$((FAILED+1)); printf '%-26s %7s %7s  %s\n' "$probe" "-" "-" "FEHLER (Log: tools/.run_all_logs/$probe.txt)"; fi
  done
fi

if [ "$ROBUST" = 1 ]; then
  for probe in fuzz_probe null_probe field_probe; do
    $PY ../tools/$probe.py > "$LOGS/$probe.txt" 2>&1; code=$?
    if [ "$code" -eq 0 ]; then
      printf '%-26s %7s %7s  %s\n' "$probe" "-" "-" "ok $(grep -Eo '[0-9]+ Aufrufe' "$LOGS/$probe.txt" | head -1), keine Funde"
    else FAILED=$((FAILED+1)); printf '%-26s %7s %7s  %s\n' "$probe" "-" "-" "FEHLER (Log: tools/.run_all_logs/$probe.txt)"
      FAILS="$FAILS\n== $probe ==\n$(grep -E 'AUSNAHME|^  500|GROSS|Fehlerarten|ABSTURZ|UNSINN' "$LOGS/$probe.txt" | head -8 | cut -c1-200)"; fi
  done
fi

END=$(date +%s)
[ "$SERIEN" = 1 ] && printf '{"datum": "%s", "reihen": {%s"_": null}}\n' "$(date +%Y-%m-%dT%H:%M:%S)" "$JSON" > ../tools/last_run.json
# Doku-Waechter gegen die eben gemessenen Zahlen (ueberspringt sich selbst, wenn der Doku-Ordner fehlt)
python3 ../tools/doc_check.py > "$LOGS/doc_check.txt" 2>&1; code=$?
if [ "$code" -eq 0 ]; then printf '%-26s %7s %7s  %s\n' "doc_check" "-" "-" "ok $(tail -1 "$LOGS/doc_check.txt" | cut -c1-60)"
else FAILED=$((FAILED+1)); printf '%-26s %7s %7s  %s\n' "doc_check" "-" "-" "FEHLER (tools/.run_all_logs/doc_check.txt)"; cat "$LOGS/doc_check.txt" | head -12; fi
echo "----"
[ -n "${FAILS:-}" ] && printf '%b\n----\n' "$FAILS"   # Fehlerzeilen direkt anzeigen (auf GitHub gibt es die Log-Dateien nicht)
if [ "$FAILED" -eq 0 ]; then echo "Summe: $N Reihen, $TOTAL Faelle, $((END-START)) s -- alles gruen"; exit 0
else echo "Summe: $N Reihen, $FAILED mit Fehler, $((END-START)) s"; exit 1; fi
