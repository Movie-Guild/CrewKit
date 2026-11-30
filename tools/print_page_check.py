#!/usr/bin/env python3
"""Uebergabeprotokoll als Druckseite (client/src/RentalComponents/HandoverProtocol.jsx; 4.11.2026, Fahrplan I24). OHNE Netz, nur Dateien lesen.

Die Seite hat keinen eigenen Server-Weg: Ausleihe aus der Sitzung, Berichte aus GET /rental/agreements/<id>/condition-reports (nur Beteiligte).
Damit ein spaeterer Umbau nichts Privates aufs Papier bringt, prueft diese Reihe den Quelltext:
  - Route nur hinter Anmeldung, Seite wird nachgeladen, der Knopf in der Zustandsdokumentation fuehrt auf genau diesen Pfad
  - Keine E-Mail, Telefonnummer, Strasse, Geburtsdatum, Lieferadresse, E-Mail-Hash auf dem Blatt
  - Voller Name nur fuer die eigene Seite (Verleih-Seite nur wenn side == owner, Miet-Seite nur wenn side == user), die Gegenseite als "Vorname N."
  - Kein HTML-Einschleusen, keine fremden Adressen; Druck-Stil blendet alles ausser dem Blatt aus
  - Der Server-Weg fuer die Berichte prueft weiter die Beteiligten
Aufruf (aus jedem Ordner):  python3 tools/print_page_check.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as handle:
        return handle.read()


page = read('client', 'src', 'RentalComponents', 'HandoverProtocol.jsx')
section = read('client', 'src', 'RentalComponents', 'ConditionReportSection.jsx')
app = read('client', 'src', 'App.jsx')
rentals = read('server', 'routes', 'rentals.py')
deletion = read('server', 'core', 'account_deletion.py')
display = read('client', 'src', 'RentalComponents', 'RentalAgreementDisplay.jsx')

print('\n== Route und Einstieg ==')
route = re.search(r"<Route path='([^']*protokoll)' element=\{(.*?)\} />", app)
check('Route /handle/agreements/:id/protokoll gibt es', bool(route), 'keine Route mit protokoll')
check('… nur hinter RequireLogin', bool(route) and route.group(2).startswith('<RequireLogin>') and 'HandoverProtocol' in route.group(2), route and route.group(2))
check('… Seite wird nachgeladen (lazyPage), nicht in den Haupt-Bundle gezogen', "const HandoverProtocol = lazyPage(() => import('./RentalComponents/HandoverProtocol'))" in app)
check('Knopf in der Zustandsdokumentation fuehrt auf genau diesen Pfad', '`/handle/agreements/${agreement.id}/protokoll`' in section and route and route.group(1) == '/handle/agreements/:rental_agreement_id/protokoll',
      route and route.group(1))
check('Checklisten werden aus der Zustandsdokumentation uebernommen (gleiche Punkte wie im Formular)',
      'export const DEFAULT_CHECKLIST_ITEMS' in section and 'export const PLACE_CHECKLIST_ITEMS' in section
      and "from './ConditionReportSection'" in page)

print('\n== Nichts Privates auf dem Blatt ==')
code = re.sub(r'//.*', '', page)   # Kommentare zaehlen nicht
for label, pattern in {
    'E-Mail': r'\.email\b|email_hash', 'Telefon': r'\.phone\b|phone', 'Strasse/Adresse der Person': r'\.address\b|address_line_2|delivery_address',
    'Geburtsdatum': r'date_of_birth|birth', 'Konto-Nummern der Personen': r'linked_user_id|\bme\.id\b|other\?*\.id\b',
}.items():
    check(f'Kein Zugriff auf: {label}', not re.search(pattern, code), re.search(pattern, code) and re.search(pattern, code).group(0))
full_calls = re.findall(r"(side === '(?:owner|user)') \? fullName\((lender|renter)\) : shortName\(\2\)", code)
all_full = len(re.findall(r'fullName\(', code))   # die Definition (const fullName = ...) zaehlt nicht mit
check('Voller Name nur fuer die eigene Seite: jeder Aufruf ist "Seite == eigene Rolle ? voll : kurz"', len(full_calls) == all_full == 4, (all_full, full_calls))
check('… Verleih-Seite (lender) nur bei side == owner, Miet-Seite (renter) nur bei side == user',
      all((role == 'lender') == (guard == "side === 'owner'") for guard, role in full_calls) and len(full_calls) == 4, full_calls)
names = read('client', 'src', 'utils', 'names.js')
check('Die Gegenseite wird gekuerzt: Vorname + 1. ZEICHEN des Nachnamens (Array.from, kein charAt -- sonst reisst ein Emoji entzwei)',
      'shortPersonName(person.firstName, person.lastName)' in code and 'Array.from(' in names and 'charAt(' not in names, code[:0])
check('Nirgends im Client wird ein Name mit charAt(0) gekuerzt', not any('charAt(0)' in open(f, encoding='utf-8').read() for f in
      [os.path.join(dp, fn) for dp, _, fns in os.walk(os.path.join(ROOT, 'client', 'src')) for fn in fns if fn.endswith(('.jsx', '.js')) and 'quickReplies' not in fn]))

print('\n== Sicherheit der Seite ==')
check('Kein dangerouslySetInnerHTML', 'dangerouslySetInnerHTML' not in code)
check('Keine festen fremden Adressen (http/https) im Quelltext', not re.search(r'https?://', code), re.search(r'https?://\S+', code) and re.search(r'https?://\S+', code).group(0))
check('Berichte nur fuer Beteiligte geholt (Seite fragt erst, wenn die Ausleihe zum eigenen Konto gehoert)', 'if (!sessionFresh || !found) return undefined' in code)
check('Druck-Stil: alles ausser dem Blatt unsichtbar, Knopfleiste (no-print) weg', 'body * { visibility: hidden' in code and '.protokoll .no-print { display: none' in code)
check('Server: Berichte-Abruf prueft die Beteiligten (agreement_parties)',
      re.search(r"class ConditionReportsByAgreementID.*?agreement_parties\(current_user, agreement\)", rentals, re.S) is not None)

print('\n== Randfaelle: geloeschtes Konto, geloeschte Anzeige, aufgeraeumte Berichte, abgeschlossene Ausleihe ==')
server_name = re.search(r"entity\.firstName = '([^']+)'", deletion)
client_name = re.search(r"const DELETED_FIRST_NAME = '([^']+)'", page)
check('Name geloeschter Konten im Client = Name auf dem Server (anonymize_account)', bool(server_name) and bool(client_name) and server_name.group(1) == client_name.group(1),
      (server_name and server_name.group(1), client_name and client_name.group(1)))
check('Geloeschtes oder fehlendes Konto steht als "gelöschtes Konto" da (nie "Gelöschter A."), in der langen und der kurzen Form', page.count("gone(person) ? 'gelöschtes Konto'") == 2)
check('Fehlende Anzeige: "gelöschte Anzeige"', "equipment?.name || 'gelöschte Anzeige'" in page)
check('Nach der Aufbewahrungsfrist (content_purged_at): Hinweis statt "von Hand ausfuellen"', 'agreement.content_purged_at' in page and 'nach der Aufbewahrungsfrist gelöscht' in page)
check('Stand der Ausleihe steht auf dem Blatt (abgesagt/abgelehnt/abgeschlossen sind erkennbar)', 'statusLabel(agreement.agreement_status' in page)
check('Abgeschlossene Ausleihe: Link zum Protokoll auf der Ausleih-Seite (die Zustandsdokumentation ist dann weg)',
      "agreement_status === 'completed'" in display and '/protokoll`' in display)

css = read('client', 'src', 'index.css')
check('Lange Woerter ohne Leerzeichen (Namen, Titel) machen die Seite nicht breiter: overflow-wrap:anywhere fuer Ueberschriften/Absaetze in main und footer',
      re.search(r':where\(main, footer\) :where\([^)]*h1[^)]*p[^)]*\)\s*\{[^}]*overflow-wrap:\s*anywhere', css) is not None)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
