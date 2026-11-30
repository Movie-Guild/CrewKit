#!/usr/bin/env python3
"""Bild-Uploads (B5, 2026-10-21): POST /upload und GET /uploads/... mit echten und boesartigen Dateien.
Prueft: nur echte Bilder (HTML/SVG/getarnte Dateien abgelehnt), Pixel-Bomben, Pfad-Tricks in Kategorie und Dateiname,
GPS/EXIF entfernt, Papierkorb nicht auslieferbar, Gast abgelehnt, Datei ohne Endung ueber den Datei-Typ.
Aendert die Datenbank nicht; alle angelegten Bilddateien werden am Ende wieder geloescht.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/upload_check.py
"""
import glob
import io
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')

from app import app  # noqa: E402
from config import limiter  # noqa: E402
from core.uploads import UPLOAD_ROOT  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from PIL import Image  # noqa: E402

limiter.enabled = False
results, created = [], []


def check(label, cond, detail=''):
    results.append(bool(cond))
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))


with app.app_context():
    tok = create_access_token(identity={'id': 2, 'role': 'user', 'is_super_admin': False},
                              additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
    headers = {'X-CSRF-TOKEN': get_csrf_token(tok)}
anna = app.test_client()
anna.set_cookie('access_token_cookie', tok)


def up(name, data, cat='equipment', ct='image/jpeg'):
    r = anna.post('/upload', data={'file': (io.BytesIO(data), name, ct), 'category': cat}, headers=headers,
                  content_type='multipart/form-data')
    url = (r.json or {}).get('url')
    if url:
        created.append(url)
    return r.status_code, url, (r.json or {}).get('error')


def image(fmt='JPEG', size=(64, 64), mode='RGB', **kw):
    buf = io.BytesIO()
    Image.new(mode, size, (200, 10, 10) if mode == 'RGB' else 0).save(buf, fmt, **kw)
    return buf.getvalue()


try:
    print('\n== Gueltige Bilder ==')
    code, url, _ = up('a.jpg', image())
    check('JPEG -> 201, Adresse /uploads/equipment/<uuid>.jpg', code == 201 and url.startswith('/uploads/equipment/') and url.endswith('.jpg'), url)
    check('… WebP-Groessen 400/800/1600 angelegt', all(os.path.exists(os.path.join(UPLOAD_ROOT, url.split('/uploads/', 1)[1].rsplit('.', 1)[0] + f'_{w}.webp')) for w in (400, 800, 1600)))
    code, url, _ = up('t.png', image('PNG', mode='RGBA'))
    check('PNG mit Transparenz bleibt PNG', code == 201 and url.endswith('.png'), url)
    code, url, _ = up('w.webp', image('WEBP'))
    check('WebP -> als JPEG gespeichert', code == 201 and url.endswith('.jpg'), url)
    code, url, _ = up('bild', image())
    check('ohne Endung, Datei-Typ image/jpeg -> 201 (B5)', code == 201, (code, url))
    code, url, _ = up('g.gif', image('GIF', mode='P'), ct='image/gif')
    check('GIF -> 201', code == 201, (code, url))
    exif = Image.Exif()
    exif[0x8825] = {2: (52.0, 31.0, 12.0)}
    exif[0x0110] = 'iPhone Test'
    code, url, _ = up('gps.jpg', image(exif=exif.tobytes()))
    stored = Image.open(os.path.join(UPLOAD_ROOT, url.split('/uploads/', 1)[1]))
    check('GPS und Kamera-Modell entfernt', code == 201 and not dict(stored.getexif()), dict(stored.getexif()))

    print('\n== Boesartige Dateien ==')
    check('HTML als .jpg -> 400', up('x.jpg', b'<html><script>alert(1)</script></html>')[0] == 400)
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    check('SVG -> 400', up('x.svg', svg, ct='image/svg+xml')[0] == 400)
    check('SVG als .png -> 400', up('x.png', svg, ct='image/png')[0] == 400)
    check('GIF/JS-Mischdatei -> 400', up('x.gif', b'GIF89a/*' + b'\x00' * 20 + b'*/=alert(1);', ct='image/gif')[0] == 400)
    check('Text ohne Endung, Typ text/plain -> 400', up('notiz', b'hallo', ct='text/plain')[0] == 400)
    # Nur die Leser JPEG/PNG/GIF/WEBP/HEIF (core/uploads.OPEN_FORMATS, B7): andere Formate erreichen Pillows Decoder nicht
    for fmt, name in (('TIFF', 'x.jpg'), ('BMP', 'x.png'), ('TIFF', 'x.gif')):
        check(f'{fmt} getarnt als {name} -> 400', up(name, image(fmt), ct='image/jpeg')[0] == 400)
    bomb = io.BytesIO()
    Image.new('1', (12000, 12000)).save(bomb, 'PNG')
    check('Pixel-Bombe (144 MP) -> 400', up('big.png', bomb.getvalue(), ct='image/png')[0] == 400)
    code, url, _ = up('a.jpg', image(), cat='../../etc')
    check('Kategorie ../../etc -> landet in project', code == 201 and url.startswith('/uploads/project/'), url)
    code, url, _ = up('../../evil.jpg', image())
    check('Dateiname ../../evil.jpg -> zufaelliger Name', code == 201 and 'evil' not in url, url)
    guest = app.test_client().post('/upload', data={'file': (io.BytesIO(image()), 'a.jpg')}, content_type='multipart/form-data')
    check('Gast -> 401', guest.status_code == 401, guest.status_code)

    print('\n== Ausliefern ==')
    r = app.test_client().get(created[0])
    check('Bild oeffentlich, image/jpeg, nosniff', r.status_code == 200 and r.headers.get('Content-Type') == 'image/jpeg'
          and r.headers.get('X-Content-Type-Options') == 'nosniff', dict(r.headers))
    check('Papierkorb nicht auslieferbar -> 404', app.test_client().get('/uploads/.papierkorb/equipment/x.jpg').status_code == 404)
    check('Pfad-Traversal -> 404', app.test_client().get('/uploads/equipment/../../app.py').status_code == 404)
finally:
    for url in created:
        path = os.path.join(UPLOAD_ROOT, url.split('/uploads/', 1)[1])
        for f in [path] + glob.glob(os.path.splitext(path)[0] + '_*.webp'):
            try:
                os.remove(f)
            except OSError:
                pass

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
