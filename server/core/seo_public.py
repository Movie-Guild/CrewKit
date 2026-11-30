"""Freiwillige Seiten fuer Suchmaschinen (2026-10-28, Entscheidung Gruender: Vorschlag E aus
recherche/2026-10-28_SEO_und_Wachstum.md, CREWKIT_PROJEKTAUFBAU.md 28.25).

Standard ist AUS. Nur wer zustimmt, erscheint -- und nie mit Personen:
- Institution `/institution/<slug>`: Name, Art, Stadt, Beschreibung, Webseite, grobe Anzahl Geraete je
  Kategorie. Keine Mitglieder, keine einzelnen Anzeigen. Schalter `Organization.search_visible`, nur die
  Leitung (ADMIN_ROLES) kann ihn setzen (PATCH /orgs/<slug>).
- Film `/film/<id>-<titel>`: Titel, Kurzzeile, Genre, Text zum Ergebnis, Link zum Film, Jahr, Teamgroesse.
  Keine Personen-Namen. Schalter `Project.search_visible`, nur Projekt-Admins, mit Bestaetigung
  "alle Abgebildeten volljaehrig und einverstanden" (POST /projects/<id>/search).

Jede Bedingung wird bei JEDEM Abruf neu geprueft (Moderation, Sperre, Minderjaehrige im Team, Sichtbarkeit).
Faellt eine weg, gibt es 404 -- gleiche Antwort wie fuer "gibt es nicht" (verraet nichts).
"""
import re
from html import escape

from core.seo_pages import CATEGORIES, amount_text, category_of, page

_UMLAUTE = str.maketrans({'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss', 'Ä': 'ae', 'Ö': 'oe', 'Ü': 'ue'})


def title_slug(text):
    s = re.sub(r'[^a-z0-9]+', '-', (text or '').translate(_UMLAUTE).lower()).strip('-')
    return s[:60].rstrip('-') or 'film'


# ---------------------------------------------------------------------------------------------
# Institutionen
# ---------------------------------------------------------------------------------------------

def visible_org(slug):
    from core.orgs import visibility_of
    from models import Organization
    org = Organization.query.filter_by(slug=slug, status='active').first()
    # Sichtbarkeit (2026-10-29): nur Institutionen, die auch Gaeste in der App sehen duerfen
    return org if org and org.search_visible and visibility_of(org) == 'public' else None


def visible_orgs():
    from core.orgs import visibility_of
    from models import Organization
    rows = Organization.query.filter_by(status='active', search_visible=True).order_by(Organization.name).all()
    return [o for o in rows if visibility_of(o) == 'public']


def _org_counts(org):
    """{kategorie-name: anzahl} -- nur aktive Angebote der Institution (keine Gesuche)."""
    from models import Equipment
    rows = (Equipment.query.with_entities(Equipment.listing_type, Equipment.type)
            .filter(Equipment.org_id == org.id, Equipment.is_active.is_(True), Equipment.intent == 'offer').all())
    counts = {}
    for listing_type, eq_type in rows:
        slug = category_of(listing_type, eq_type)
        name = CATEGORIES[slug]['name'] if slug else 'Weiteres'
        counts[name] = counts.get(name, 0) + 1
    return counts


def render_org(org):
    from core.orgs import KINDS, LINK_TYPES, org_links
    from core.uploads import is_own_image_url
    kind = KINDS.get(org.kind, 'Institution')
    where = f' in {org.city}' if org.city else ''
    counts = _org_counts(org)
    # Grobe Stufen wie bei den Stadt-Seiten (Diebstahl-Schutz): "einzelne" statt 1 oder 2
    items = ''.join(f'<li>{escape(name)}<small>{escape(amount_text(n) or "einzelne")}</small></li>'
                    for name, n in sorted(counts.items()))
    equipment = (f'<h2>Technik zum Ausleihen</h2><ul class="grid">{items}</ul>'
                 '<p>Ausleihen können Mitglieder der Institution. Die Regeln legt die Institution selbst fest.</p>'
                 if items else '')
    desc = ''.join(f'<p>{escape(p)}</p>' for p in (org.description or '').split('\n') if p.strip())
    links = []
    if org.website and re.match(r'^https?://', org.website):
        links.append(f'<a href="{escape(org.website)}" rel="nofollow noopener" target="_blank">Webseite der Institution</a>')
    links += [f'<a href="{escape(link["url"])}" rel="nofollow noopener ugc" target="_blank">{escape(LINK_TYPES[link["type"]])}</a>'
              for link in org_links(org)]
    website = f'<p class="links">{" · ".join(links)}</p>' if links else ''
    # Erscheinungsbild (2026-10-29): Titelbild, Logo, Kurzzeile, Ausgabe-Zeiten -- nur eigene Uploads
    cover = (f'<img class="cover" src="{escape(org.cover_image)}" alt="">'
             if org.cover_image and is_own_image_url(org.cover_image) else '')
    logo = (f'<img class="logo" src="{escape(org.logo_url)}" alt="Logo {escape(org.name)}" width="72" height="72">'
            if org.logo_url and is_own_image_url(org.logo_url) else '')
    tagline = f'<p class="lead">{escape(org.tagline)}</p>' if org.tagline else ''
    pickup = f'<p class="pickup"><strong>Ausgabe:</strong> {escape(org.pickup_info)}</p>' if org.pickup_info else ''
    body = (f'{cover}<div class="org-head">{logo}<h1>{escape(org.name)}</h1></div>{tagline}'
            f'<p>{escape(kind)}{escape(where)} · organisiert den Technik-Verleih über CrewKit</p>'
            f'{desc}{pickup}{website}{equipment}'
            f'<p><a class="btn" href="/org/{escape(org.slug)}" rel="nofollow">Zur Institution in der App</a>'
            f'<a class="btn alt" href="/institutionen" rel="nofollow">Alle Institutionen</a></p>'
            '<h2>Was ist CrewKit?</h2><p>Eine Plattform für Leute, die Filme machen: Technik leihen, Crew finden, '
            'Projekte planen. Schulen, Hochschulen und Vereine verwalten hier ihren Technik-Verleih – mit '
            'Anfragen, Übergabe-Fotos und eigenen Regeln.</p>')
    summary = (org.tagline or org.description or '').strip().replace('\n', ' ')
    description = (summary[:150] + '…') if len(summary) > 150 else (summary or f'{org.name}: {kind}{where} auf CrewKit.')
    return page(f'{org.name} – {kind}{where} | CrewKit', description, f'/institution/{org.slug}', True, body,
                [('CrewKit', '/'), ('Institutionen', None)])


# ---------------------------------------------------------------------------------------------
# Filme
# ---------------------------------------------------------------------------------------------

def _active_people(project):
    """Personen-Objekte des Teams (aktive Mitglieder + Ersteller:in)."""
    from models import EquipmentOwner, User
    people = []
    for m in project.members or []:
        if (m.status or 'active') != 'active':
            continue
        if m.user_id:
            people.append(User.query.get(m.user_id))
        if m.owner_id:
            people.append(EquipmentOwner.query.get(m.owner_id))
    if project.user_id:
        people.append(User.query.get(project.user_id))
    if project.owner_id:
        people.append(EquipmentOwner.query.get(project.owner_id))
    return [p for p in people if p is not None]


def film_problem(project):
    """Warum dieser Film (gerade) nicht in Suchmaschinen darf -- Text fuer die Oberflaeche, sonst None."""
    from core.age import band
    from core.privacy import viewer_privacy_clearance
    from core.project_access import is_published
    from core.project_fields import valid_link_url
    if project is None or project.status == 'deleted':
        return 'Projekt nicht gefunden'
    if project.status != 'completed':
        return 'Erst wenn das Projekt auf „Fertig“ steht.'
    if not valid_link_url(project.result_video_url or ''):
        return 'Erst den Link zum fertigen Film eintragen.'
    if project.moderation_hidden_at:
        return 'Die Moderation hat das Projekt verborgen.'
    if not is_published(project) or not viewer_privacy_clearance(project.privacy, is_authenticated=False,
                                                                 is_collaborator=False):
        return 'Das Projekt muss veröffentlicht und für alle sichtbar sein.'
    if any(band(p) is not None for p in _active_people(project)):
        return 'Im Team ist jemand unter 18. Solche Filme erscheinen nicht in Suchmaschinen.'
    return None


def visible_film(pid):
    from models import Project
    project = Project.query.get(pid)
    return project if project and project.search_visible and film_problem(project) is None else None


def visible_films():
    from models import Project
    rows = (Project.query.filter(Project.search_visible.is_(True), Project.status == 'completed')
            .order_by(Project.updated_at.desc()).limit(200).all())
    return [p for p in rows if film_problem(p) is None]


def film_path(project):
    return f'/film/{project.id}-{title_slug(project.title)}'


def render_film(project):
    from urllib.parse import urlparse
    from core.uploads import is_own_image_url
    team = sum(1 for m in project.members or [] if (m.status or 'active') == 'active')
    year = project.updated_at.year if project.updated_at else None
    host = (urlparse(project.result_video_url).hostname or '').removeprefix('www.')
    facts = ' · '.join(x for x in (project.genre or '', str(year) if year else '',
                                   f'Team aus {team} Leuten' if team > 1 else '') if x)
    cover = ''
    if project.cover_image and is_own_image_url(project.cover_image):
        cover = f'<img class="cover" src="{escape(project.cover_image)}" alt="Standbild aus {escape(project.title)}">'
    text = ''.join(f'<p>{escape(p)}</p>' for p in (project.result_description or project.description or '')[:1500]
                   .split('\n') if p.strip())
    body = (f'<h1>{escape(project.title)}</h1>'
            + (f'<p class="lead">{escape(project.tagline)}</p>' if project.tagline else '')
            + (f'<p class="count">{escape(facts)}</p>' if facts else '')
            + cover + text
            + f'<p><a class="btn" href="{escape(project.result_video_url)}" rel="nofollow noopener" target="_blank">'
              f'Film ansehen{escape(" auf " + host) if host else ""}</a>'
              f'<a class="btn alt" href="/gedreht" rel="nofollow">Mehr Filme aus der Community</a></p>'
            + '<h2>Gedreht mit CrewKit</h2><p>Das Team hat diesen Film über CrewKit geplant – mit Drehtagen, Crew '
              'und Technik aus der Community. Wer im Team war, steht hier bewusst nicht: Namen zeigen wir nur '
              'angemeldeten Leuten in der App.</p>')
    summary = (project.tagline or project.result_description or project.description or '').strip().replace('\n', ' ')
    description = (summary[:150] + '…') if len(summary) > 150 else (summary or f'{project.title} – gedreht mit CrewKit.')
    return page(f'{project.title} – {project.genre or "Film"} | Gedreht mit CrewKit', description, film_path(project),
                True, body, [('CrewKit', '/'), ('Gedreht mit CrewKit', None)])


def hub_html():
    """Abschnitte fuer /leihen: freigegebene Institutionen und Filme (leer, wenn keine)."""
    out = ''
    orgs = visible_orgs()
    if orgs:
        lis = ''.join(f'<li><a href="/institution/{escape(o.slug)}">{escape(o.name)}</a>'
                      f'<small>{escape(o.city or "")}</small></li>' for o in orgs[:60])
        out += f'<h2>Institutionen auf CrewKit</h2><ul class="grid">{lis}</ul>'
    films = visible_films()
    if films:
        lis = ''.join(f'<li><a href="{escape(film_path(p))}">{escape(p.title)}</a>'
                      f'<small>{escape(p.genre or "")}</small></li>' for p in films[:60])
        out += f'<h2>Gedreht mit CrewKit</h2><ul class="grid">{lis}</ul>'
    return out


def sitemap_paths():
    return [f'/institution/{o.slug}' for o in visible_orgs()] + [film_path(p) for p in visible_films()]

