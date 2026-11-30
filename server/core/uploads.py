"""Hochgeladene Bilder: Speicherort, erlaubte Formate/Groessen, HEIC-Umwandlung, Loeschen. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
import io
import os
import re
# --- Ende Importe ---


def _delete_uploaded_file(relative_url):
    """Loescht eine per /upload gespeicherte Datei wieder vom Server, anhand der
    beim Upload zurueckgegebenen relativen URL ('/uploads/<kategorie>/<datei>').
    Ignoriert fehlende Dateien/None -- ist bewusst 'best effort', ein einzelnes
    Bild darf eine Account-Loeschung nicht zum Absturz bringen.
    2026-10-14: loescht auch die WebP-Groessen (<name>_400.webp usw.)."""
    if relative_url and relative_url.startswith('/api/uploads/'):
        relative_url = relative_url[len('/api'):]
    if not relative_url or not relative_url.startswith('/uploads/'):
        return
    target = os.path.abspath(os.path.join(UPLOAD_ROOT, relative_url[len('/uploads/'):]))
    if os.path.commonpath([target, UPLOAD_ROOT]) != UPLOAD_ROOT:
        return  # Pfad-Traversal-Schutz
    stem = os.path.splitext(target)[0]
    for path in [target] + [f'{stem}_{w}.webp' for w in VARIANT_WIDTHS]:
        try:
            os.remove(path)
        except OSError:
            pass

MAX_EQUIPMENT_IMAGES = 5

# -------------------------------------------------------------------------------
# Bild-Uploads -- LOKAL statt Google Firebase.
# Grund: Firebase widerspricht der Privacy-first-Philosophie, ist ein Umzugs-Blocker
# (fremder Account) und war die Ursache fuer die kaputten Uploads + Safari-Bilder.
# Dateien liegen unter server/uploads/<kategorie>/ und werden same-origin ausgeliefert
# (klappt in jedem Browser inkl. Safari, keine externen Dienste).
# ⚠️ Beim Umzug aus app.py (liegt eine Ebene hoeher) angepasst: weiterhin server/uploads,
# NICHT server/core/uploads -- sonst suchte die App Bilder am falschen Ort.
UPLOAD_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'uploads')

# 2026-09-27 gefunden: iPhone-Fotos, die direkt aus der Mediathek hochgeladen werden
# (nicht vorher exportiert/konvertiert), liegen im HEIC/HEIF-Format vor -- das war
# weder im Frontend-Dateiauswahl-Filter noch hier erlaubt ("Nur Bilder erlaubt (png,
# jpg, gif, webp)"). HEIC selbst waere aber auch kein echter Fix: Chrome, Firefox,
# Android & Co koennen .heic gar nicht anzeigen (nur Safari/Apple-Geraete) -- ohne
# Konvertierung haette das nur das naechste "Bild wird nicht angezeigt"-Problem
# erzeugt. Deshalb: HEIC/HEIF wird angenommen, aber IMMER serverseitig zu JPEG
# konvertiert (siehe convert_heic_if_needed unten), alle anderen Formate unveraendert.
ALLOWED_IMAGE_EXT = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'heic', 'heif'}

HEIC_EXTENSIONS = {'heic', 'heif'}

ALLOWED_CATEGORIES = {'profile', 'equipment', 'project', 'damage', 'condition_report', 'org'}   # org: Logo + Titelbild (2026-10-29)

# -------------------------------------------------------------------------------
# Nur eigene Bild-Adressen speichern (2026-10-16, CREWKIT_PROJEKTAUFBAU.md 20.2).
# Vorher nahmen Profil, Anzeige, Galerie, Schadens- und Zustandsfotos JEDE Adresse an. Ein fremdes Bild
# (z. B. https://fremde-seite.de/pixel.gif) laedt der Browser aller Betrachter -- die fremde Seite sieht
# dann deren IP-Adresse (Tracking-Pixel, widerspricht der Datenschutzerklaerung), und der Inhalt laeuft an
# der Upload-Pruefung vorbei. Erlaubt sind darum nur:
#   - was POST /upload liefert: '/uploads/<kategorie>/<datei>' -- der Client speichert es in Prod als
#     '/api/uploads/...' und in Dev als 'http://localhost:5555/uploads/...' (CloudComponents/uploadImage.jsx).
#     Die localhost-Form ist auch live harmlos: sie zeigt auf den Rechner der betrachtenden Person selbst.
#   - die festen Bilder der Community-Drehorte '/community-orte/<datei>' (core/community_places.py)
#   - leer/None = Bild entfernen
# (Alte Daten wurden 2026-10-16 einmalig geprueft: 0 fremde Adressen.)
_OWN_IMAGE_RE = re.compile(
    r'(?:(?:http://(?:localhost|127\.0\.0\.1)(?::\d{1,5})?)?(?:/api)?/uploads/[a-z_]+|/community-orte)'
    r'/[A-Za-z0-9_-]+\.(?:png|jpe?g|gif|webp)')
OWN_IMAGE_ERROR = 'Bilder bitte über „Bild hochladen“ hinzufügen – fremde Bild-Adressen sind nicht erlaubt.'


def is_own_image_url(url):
    if url in (None, ''):
        return True
    return isinstance(url, str) and len(url) <= 300 and bool(_OWN_IMAGE_RE.fullmatch(url))

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB


# -------------------------------------------------------------------------------
# Bilder verarbeiten (2026-10-14, recherche/2026-10-07_Leistung_Server.md):
# 1) Datenschutz: JPG/PNG/WebP wurden bisher Byte fuer Byte gespeichert -- GPS-Koordinaten, Kamera-Modell
#    und Aufnahmezeit waren fuer alle abrufbar (im Test nachgewiesen). Ein Anzeigen-Foto von zu Hause
#    verriet damit, wo teures Equipment liegt. Jetzt: jedes Bild wird neu gespeichert, OHNE Metadaten
#    (nur das Farbprofil bleibt), die Ausrichtung wird vorher angewendet (sonst liegen Hochkant-Fotos quer).
# 2) Leistung: Kacheln luden Originale (z. B. 1179x2556, 384 KB fuer eine 318x192-Kachel). Jetzt zusaetzlich
#    WebP in 400/800/1600 px Breite -- der Browser waehlt die passende (srcset im Client, utils/images.jsx).
# 3) Sicherheit: nur echte Bilder werden angenommen (vorher zaehlte nur die Datei-Endung); sehr grosse
#    Bilder (Pixel-Bomben) werden abgelehnt, damit sie den 2-GB-Server nicht lahmlegen.
MASTER_MAX = 2048
VARIANT_WIDTHS = (400, 800, 1600)
MAX_PIXELS = 50_000_000
# Nur diese Leser von Pillow (2026-10-27, B7): ohne Liste erkennt Image.open jedes Format am Inhalt -- eine als .jpg
# getarnte TIFF-, BMP-, MSP-, Spider- oder JPEG-2000-Datei lief durch Decoder, in denen Pillow 13.0.0 (Okt. 2026)
# 41 Luecken schloss. Passt zu ALLOWED_IMAGE_EXT; HEIF kommt nur bei .heic/.heif dazu (Leser gibt es erst nach
# register_heif_opener). MPO (Mehrbild-JPEG mancher Kameras) kommt ueber den JPEG-Leser und bleibt erlaubt.
OPEN_FORMATS = ('JPEG', 'PNG', 'GIF', 'WEBP')


class ImageError(ValueError):
    pass


def _open_image(stream, ext):
    import warnings
    from PIL import Image
    formats = OPEN_FORMATS
    if ext in HEIC_EXTENSIONS:
        import pillow_heif   # HEIC lesen (2026-10-16, requirements.txt)
        pillow_heif.register_heif_opener()
        formats = OPEN_FORMATS + ('HEIF',)
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        try:
            img = Image.open(stream, formats=formats)
            img.load()
        except (Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise ImageError('Das Bild ist zu groß (zu viele Pixel). Bitte kleiner speichern.')
        except Exception:
            raise ImageError('Die Datei ist kein lesbares Bild.')
    return img


def _flatten(img):
    """Ausrichtung anwenden, erstes Bild bei Animationen, Farbmodus fuer JPEG/PNG. -> (bild, hat_alpha)"""
    from PIL import ImageOps
    img = ImageOps.exif_transpose(img)
    has_alpha = img.mode in ('RGBA', 'LA', 'PA') or (img.mode == 'P' and 'transparency' in img.info)
    return (img.convert('RGBA') if has_alpha else img.convert('RGB')), has_alpha


def _encode(img, fmt, icc):
    buf = io.BytesIO()
    extra = {'icc_profile': icc} if icc else {}
    if fmt == 'JPEG':
        img.save(buf, 'JPEG', quality=85, optimize=True, progressive=True, **extra)
    elif fmt == 'PNG':
        img.save(buf, 'PNG', optimize=True, **extra)
    else:
        img.save(buf, 'WEBP', quality=75, method=4, **extra)
    return buf.getvalue()


def _width_variant(img, width):
    from PIL import Image
    if img.width <= width:
        return img
    return img.resize((width, max(1, round(img.height * width / img.width))), Image.Resampling.LANCZOS)


def process_image(stream, ext, keep_format=None):
    """Bild pruefen, Metadaten entfernen, verkleinern. -> (haupt_bytes, haupt_endung, {breite: webp_bytes}).
    keep_format ('JPEG'|'PNG'|'WEBP'): beim Nachbearbeiten alter Dateien das Format behalten (URL bleibt)."""
    from PIL import Image
    img = _open_image(stream, ext)
    icc = img.info.get('icc_profile')
    img, has_alpha = _flatten(img)
    master = img.copy()
    master.thumbnail((MASTER_MAX, MASTER_MAX), Image.Resampling.LANCZOS)
    fmt = keep_format or ('PNG' if has_alpha else 'JPEG')
    if fmt == 'JPEG' and master.mode != 'RGB':
        master = master.convert('RGB')
    master_ext = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}[fmt]
    variants = {w: _encode(_width_variant(master, w), 'WEBP', icc) for w in VARIANT_WIDTHS}
    return _encode(master, fmt, icc), master_ext, variants


def save_processed(folder, stem, master_bytes, master_ext, variants):
    with open(os.path.join(folder, f'{stem}.{master_ext}'), 'wb') as fh:
        fh.write(master_bytes)
    for w, data in variants.items():
        with open(os.path.join(folder, f'{stem}_{w}.webp'), 'wb') as fh:
            fh.write(data)
    return f'{stem}.{master_ext}'


def backfill_uploads(log=print):
    """Einmalig: vorhandene Uploads ohne Metadaten neu speichern (gleicher Name und gleiches Format, damit
    gespeicherte URLs gueltig bleiben) und fehlende WebP-Groessen anlegen. Gibt die Anzahl zurueck."""
    import re
    done = 0
    if not os.path.isdir(UPLOAD_ROOT):
        return 0
    variant_re = re.compile(r'_(?:%s)\.webp$' % '|'.join(str(w) for w in VARIANT_WIDTHS))
    for category in sorted(os.listdir(UPLOAD_ROOT)):
        folder = os.path.join(UPLOAD_ROOT, category)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            stem, dot, ext = name.rpartition('.')
            ext = ext.lower()
            if not dot or name.startswith('.') or variant_re.search(name) or ext not in {'jpg', 'jpeg', 'png', 'webp'}:
                continue
            path = os.path.join(folder, name)
            try:
                with open(path, 'rb') as fh:
                    fmt = {'jpg': 'JPEG', 'jpeg': 'JPEG', 'png': 'PNG', 'webp': 'WEBP'}[ext]
                    master, _, variants = process_image(fh, ext, keep_format=fmt)
                tmp = path + '.tmp'
                with open(tmp, 'wb') as fh:
                    fh.write(master)
                os.replace(tmp, path)
                for w, data in variants.items():
                    with open(os.path.join(folder, f'{stem}_{w}.webp'), 'wb') as fh:
                        fh.write(data)
                done += 1
            except Exception as exc:  # noqa: BLE001
                log(f'Bild {category}/{name} nicht nachbearbeitet: {exc}')
    if done:
        log(f'{done} hochgeladene Bilder ohne Metadaten neu gespeichert + WebP-Groessen angelegt')
    return done
