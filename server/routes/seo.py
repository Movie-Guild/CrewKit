"""Seiten fuer Suchmaschinen ohne App: /leihen (Stadt-Seiten), /ratgeber, /institution/<slug>, /film/<id>,
/sitemap.xml.

Nur eigene Texte + grobe Anzahl, keine Inhalte der Nutzer:innen (Begruendung: core/seo_pages.py,
CREWKIT_PROJEKTAUFBAU.md 19.5); Institutionen und Filme nur mit Zustimmung (core/seo_public.py, 28.25).
nginx leitet diese Pfade ohne /api-Praefix hierher.
"""
import re

from flask import make_response, redirect, request

from config import app, limiter
from core import design, guides, seo_public
from core.seo_pages import (CATEGORIES, CITIES, collect_counts, render_category, render_city, render_hub,
                            render_not_found, render_sitemap)

# Statische Seiten ohne Skripte: strenge CSP (nur eigenes Inline-CSS und Favicon)
# font-src 'self': eigene Pixel-Schrift der Wortmarke (/fonts/crewkit-pixel.woff, Design "Pixelkiste", 28.11.2026)
_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; font-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'self'")


def _html(body, status=200):
    resp = make_response(body, status)
    resp.headers['Content-Type'] = 'text/html; charset=utf-8'
    resp.headers['Content-Security-Policy'] = _CSP
    # Zahlen aendern sich langsam: 15 Minuten im Browser/Zwischenspeicher reichen
    resp.headers['Cache-Control'] = 'public, max-age=900' if status == 200 else 'no-store'
    resp.headers['X-Robots-Tag'] = 'noarchive' if status == 200 else 'noindex'
    return resp


@app.route('/leihen', methods=['GET'])
@limiter.limit('120 per minute')
def seo_hub():
    return _html(render_hub(collect_counts(), seo_public.hub_html()))


@app.route('/leihen/<city>', methods=['GET'])
@limiter.limit('120 per minute')
def seo_city(city):
    if city not in CITIES:
        return _html(render_not_found(), 404)
    return _html(render_city(city, collect_counts()))


@app.route('/leihen/<city>/<category>', methods=['GET'])
@limiter.limit('120 per minute')
def seo_category(city, category):
    if city not in CITIES or category not in CATEGORIES:
        return _html(render_not_found(), 404)
    return _html(render_category(city, category, collect_counts()))


@app.route('/sitemap.xml', methods=['GET'])
@limiter.limit('60 per minute')
def seo_sitemap():
    extra = ['/'] + (['/ratgeber'] + [f'/ratgeber/{g["slug"]}' for g in guides.released()] if guides.released() else [])
    resp = make_response(render_sitemap(collect_counts(), extra + seo_public.sitemap_paths()), 200)
    resp.headers['Content-Type'] = 'application/xml; charset=utf-8'
    resp.headers['Cache-Control'] = 'public, max-age=3600'
    return resp


# --- Ratgeber (core/guides.py) -------------------------------------------------------------------

@app.route('/ratgeber', methods=['GET'])
@limiter.limit('120 per minute')
def guide_index():
    return _html(guides.render_index())


@app.route('/ratgeber/<slug>', methods=['GET'])
@limiter.limit('120 per minute')
def guide_page(slug):
    guide = guides.find(slug)
    if not guide:
        return _html(render_not_found(), 404)
    resp = _html(guides.render_guide(guide, request.args.get('niveau')))
    if not guide['released']:
        resp.headers['X-Robots-Tag'] = 'noindex, noarchive'   # Entwurf: lesbar per Link, nie im Suchindex
    return resp


@app.route('/ratgeber/bilder/<name>', methods=['GET'])
@limiter.limit('240 per minute')
def guide_image(name):
    path = guides.image_path(name)
    if not path:
        return _html(render_not_found(), 404)
    # Design-Schalter (core/design.py): Neon-Farben der Zeichnung beim Ausliefern auf das aktuelle Design umsetzen
    with open(path, encoding='utf-8') as f:
        resp = make_response(design.farben(f.read()))
    resp.headers['Content-Type'] = 'image/svg+xml'
    resp.headers['Cache-Control'] = 'public, max-age=86400'
    # SVG nie als Dokument mit Skripten ausfuehren (falls jemand die Datei direkt oeffnet)
    resp.headers['Content-Security-Policy'] = "default-src 'none'; style-src 'unsafe-inline'"
    resp.headers['X-Robots-Tag'] = 'noarchive'
    return resp


# --- Freiwillige Seiten: Institutionen und Filme (core/seo_public.py) ------------------------------

@app.route('/institution/<slug>', methods=['GET'])
@limiter.limit('120 per minute')
def public_org(slug):
    org = seo_public.visible_org(slug)
    if not org:
        return _html(render_not_found(), 404)
    return _html(seo_public.render_org(org))


@app.route('/film/<key>', methods=['GET'])
@limiter.limit('120 per minute')
def public_film(key):
    m = re.match(r'^(\d{1,9})(?:-[a-z0-9-]*)?$', key)
    project = seo_public.visible_film(int(m.group(1))) if m else None
    if not project:
        return _html(render_not_found(), 404)
    canonical = seo_public.film_path(project)
    if request.path != canonical:   # alter Titel in der Adresse -> dauerhaft auf die aktuelle
        return redirect(canonical, 301)
    return _html(seo_public.render_film(project))
