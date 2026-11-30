"""Eine Passwort-Regel fuer alle Wege, auf denen ein Passwort gesetzt wird (2026-10-16, CREWKIT_PROJEKTAUFBAU.md 20.2).

Vorher: Registrierung pruefte nur der Browser (mind. 8), Aendern/Zuruecksetzen erlaubten 6 Zeichen.
Jetzt (Server, nach NIST SP 800-63B): mind. 12 Zeichen, keine Pflicht zu Sonderzeichen (Saetze/Passphrasen
sind erlaubt und gut), aber keine bekannten oder offensichtlichen Passwoerter. Bestehende Passwoerter
bleiben gueltig -- die Regel gilt nur beim Setzen.
bcrypt beachtet nur die ersten 72 Byte -- laengere Passwoerter wuerden still abgeschnitten, darum Grenze.
"""
import re
import unicodedata

MIN_LENGTH = 12
# Was nach dem Entfernen von bekannten Woertern, Reihen und Wiederholungen uebrig bleiben muss (2026-10-16)
MIN_REST = 6
MAX_BYTES = 72

# Haeufige Passwoerter und Grundwoerter (klein geschrieben). Zahlen/Zeichen am Ende werden vor dem
# Vergleich abgeschnitten, damit "Passwort2026!" oder "hallo123456789" auch auffallen.
COMMON = {
    'password', 'passwort', 'kennwort', 'passwd', 'qwerty', 'qwertz', 'asdf', 'asdfgh', 'yxcvbnm', 'abc',
    'abcdef', 'letmein', 'welcome', 'willkommen', 'hallo', 'hello', 'admin', 'administrator', 'root', 'login',
    'master', 'secret', 'geheim', 'iloveyou', 'ichliebedich', 'schatz', 'sonne', 'sunshine', 'monkey',
    'dragon', 'football', 'fussball', 'baseball', 'princess', 'prinzessin', 'superman', 'batman', 'starwars',
    'pokemon', 'whatever', 'freedom', 'trustno', 'shadow', 'michael', 'thomas', 'andreas', 'stefan',
    'daniel', 'jennifer', 'jessica', 'charlie', 'killer', 'hunter', 'ranger', 'soccer', 'hockey', 'computer',
    'internet', 'google', 'facebook', 'instagram', 'samsung', 'apple', 'iphone', 'android', 'windows',
    'mustang', 'ferrari', 'porsche', 'mercedes', 'deutschland', 'germany', 'berlin', 'hamburg', 'muenchen',
    'koeln', 'duesseldorf', 'dusseldorf', 'schalke', 'borussia', 'bayern', 'fortuna', 'crewkit', 'movieguild',
    'movie', 'guild', 'film', 'kamera', 'camera', 'test', 'testtest', 'tester', 'changeme', 'default',
    'guest', 'gast', 'user', 'benutzer', 'zxcvbn', 'zxcvbnm', 'qazwsx', 'passw0rd', 'p@ssw0rd', 'p@ssword',
    'pa55word', 'access', 'flower', 'blume', 'liebe', 'love', 'lovely', 'baby', 'engel', 'angel', 'summer',
    'sommer', 'winter', 'autumn', 'herbst', 'spring', 'fruehling', 'katze', 'hund', 'cat', 'dog', 'maus',
    'snoopy', 'matrix', 'nintendo', 'playstation', 'xbox', 'minecraft', 'fortnite', 'abcd', 'aaaa',
}
# Tastatur- und Zahlenreihen: ein Passwort, das nur aus so einer Reihe besteht, ist zu einfach.
_SEQUENCES = ('0123456789012345678901234567890', '9876543210987654321098765432109',
              'abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyz', 'qwertzuiopasdfghjklyxcvbnm',
              'qwertyuiopasdfghjklzxcvbnm', '1q2w3e4r5t6z7u8i9o0p', '1q2w3e4r5t6y7u8i9o0p')


def _normalize(password):
    """Nur fuer die Pruefung, nie fuer den Hash: Unicode vereinheitlichen (Vollbreite-Zeichen wie normale),
    unsichtbare Zeichen (z. B. U+200B) weg, Leerzeichen-Folgen zu einem Leerzeichen."""
    text = unicodedata.normalize('NFKC', password)
    text = ''.join(ch for ch in text if unicodedata.category(ch) != 'Cf')
    return re.sub(r'\s+', ' ', text).strip()


def _without_runs(text):
    """Entfernt Stuecke ab 4 Zeichen, die Teil einer Tastatur-/Zahlenreihe sind ('1234', 'qwertz', 'abcd')."""
    out, i = [], 0
    while i < len(text):
        best = 0
        for length in range(len(text) - i, 3, -1):
            if any(text[i:i + length] in seq for seq in _SEQUENCES):
                best = length
                break
        if best:
            i += best
        else:
            out.append(text[i])
            i += 1
    return ''.join(out)


_WORDS_LONGEST_FIRST = sorted((w for w in COMMON if len(w) >= 4), key=len, reverse=True)


def _rest(compact):
    """Was uebrig bleibt ohne Zeichen-Wiederholungen ('!!!!'), Reihen und bekannte Woerter."""
    text = re.sub(r'(.)\1{2,}', r'\1', compact)
    text = _without_runs(text)
    for word in _WORDS_LONGEST_FIRST:
        text = text.replace(word, '')
    return text


def password_problem(password, email=None, names=()):
    """Gibt einen verstaendlichen Fehlertext zurueck, oder None, wenn das Passwort passt.
    2026-10-16 (Sicherheits-Review): vorher kamen u. a. 'Passwort Passwort', '2026Passwort!',
    'qwertzqwertz', 'Lisa12345678', 'Kino!!!!!!!!' und Woerter mit unsichtbaren Fuellzeichen durch."""
    if not isinstance(password, str) or not password:
        return 'Bitte gib ein Passwort ein.'
    if len(password.encode('utf-8')) > MAX_BYTES:
        return f'Das Passwort darf höchstens {MAX_BYTES} Byte lang sein (etwa 70 Zeichen).'
    text = _normalize(password)
    if len(text) < MIN_LENGTH:
        return f'Das Passwort braucht mindestens {MIN_LENGTH} Zeichen. Tipp: ein Satz aus 3–4 Wörtern.'
    compact = text.casefold().replace(' ', '')
    if len(set(compact)) <= 3:
        return 'Das Passwort ist zu einfach (fast nur gleiche Zeichen).'
    if any(compact in seq for seq in _SEQUENCES):
        return 'Das Passwort ist zu einfach (nur eine Tastatur- oder Zahlenreihe).'
    letters = re.sub(r'[\d\W_]+', '', compact)
    if re.fullmatch(r'(.+?)\1+', compact) or (len(letters) >= 4 and re.fullmatch(r'(.+?)\1+', letters)):
        return 'Das Passwort ist zu einfach (nur Wiederholungen).'
    if compact in COMMON or letters in COMMON:
        return 'Dieses Passwort ist zu bekannt. Bitte nimm ein anderes, z. B. einen Satz aus mehreren Wörtern.'
    local = (email.split('@')[0] if isinstance(email, str) else '').casefold()   # Zahl/Liste statt Text: keine Adresse (kein AttributeError)
    if len(local) >= 4 and local in compact:
        return 'Das Passwort darf deine E-Mail-Adresse nicht enthalten.'
    for name in names or ():
        n = (name.strip() if isinstance(name, str) else '').casefold()
        if len(n) >= 4 and n in compact:
            return 'Das Passwort darf deinen Namen nicht enthalten.'
    if len(_rest(compact)) < MIN_REST:
        return ('Das Passwort ist zu leicht zu erraten (bekannte Wörter, Reihen oder Wiederholungen). '
                'Tipp: ein Satz aus 3–4 eigenen Wörtern.')
    return None
