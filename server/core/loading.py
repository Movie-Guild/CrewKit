"""Vorab laden (selectinload) fuer Antworten, die ganze Beziehungs-Graphen ausgeben (Audit F141, 30.10.2026).

Die Modelle geben ihre Beziehungen per sqlalchemy-serializer aus (`to_dict`): Jede Beziehung, die in den `serialize_rules` nicht
ausgeschlossen ist, wird beim Ausgeben EINZELN nachgeladen -- eine Abfrage je Zeile (N+1). Bei 10 Anfragen in der Sitzung sind das
140 Abfragen fuer jeden Seitenaufruf, bei einer Institution mit 100 Geraeten rund 900. Die Optionen hier laden dieselben Beziehungen
je Ebene in EINER Abfrage (`IN (...)`) vor.

Die Optionen aendern NICHTS an der Ausgabe, nur an der Zahl der Abfragen (tools/query_check.py vergleicht beides). Eine Beziehung,
die hier fehlt, wird weiter einzeln nachgeladen -- also unvollstaendig, aber nie falsch. Nur Beziehungen laden, die die
serialize_rules der jeweiligen Antwort auch ausgeben (sonst werden Zeilen unnoetig gelesen), z. B. NICHT den Zustands-Verlauf
einer fremden Anzeige in der Sitzung (`-cart.cart_item.equipment.state_history` in User.serialize_rules).
Die Funktionen liefern jedes Mal NEUE Option-Objekte (geteilte Objekte in mehreren Ketten sind in SQLAlchemy eine Fehlerquelle).
"""
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from models import (AppScore, Cart, CartItem, ConditionReport, DamageClaim, Equipment, EquipmentOwner, Project, ProjectEquipment,
                    RentalAgreement, User)


def _agreement_children():
    """Was eine Vereinbarung (RentalAgreement) ausgibt: Kommentare, Bewertungen, Aenderungen, Schaeden, Zustandsberichte (+ Fotos)."""
    return [selectinload(RentalAgreement.comment), selectinload(RentalAgreement.review), selectinload(RentalAgreement.changes),
            selectinload(RentalAgreement.damage_claims).selectinload(DamageClaim.photos),
            selectinload(RentalAgreement.condition_reports).selectinload(ConditionReport.photos)]


def _owner_public():
    """Anbieter-Profil, wie es in einer Anzeige steckt (Faehigkeiten, Rangliste, Rueckmeldungen)."""
    return [selectinload(EquipmentOwner.rankings), selectinload(EquipmentOwner.owner_skills), selectinload(EquipmentOwner.feedback_submissions)]


def _equipment_basic():
    return [selectinload(Equipment.images), selectinload(Equipment.status), selectinload(Equipment.equipment_price),
            selectinload(Equipment.blocked_dates)]


def _equipment_history():
    return [selectinload(Equipment.state_history), selectinload(Equipment.equipment_state_summary),
            selectinload(Equipment.featured_equipment), selectinload(Equipment.user_favorite)]


def _user_profile():
    """Bewertungen, Merkliste, Faehigkeiten, Rangliste, Zahlungen, Rueckmeldungen, Punktestand (+ Verlauf) einer Person."""
    return [selectinload(User.review), selectinload(User.user_favorite), selectinload(User.user_skills), selectinload(User.rankings),
            selectinload(User.payment_record), selectinload(User.feedback_submissions),
            selectinload(User.app_score).selectinload(AppScore.score_history)]


def user_session_options():
    """Nutzerkonto fuer /check_session und Login (core/loading.load_user_session)."""
    return _user_profile() + [
        selectinload(User.cart).selectinload(Cart.cart_item).options(
            selectinload(CartItem.agreements).options(*_agreement_children()),
            selectinload(CartItem.equipment).options(*_equipment_basic(), selectinload(Equipment.owner).options(*_owner_public()))),
    ]


def owner_session_options():
    """Anbieter-Konto fuer /check_session und Login."""
    return [selectinload(EquipmentOwner.owner_skills), selectinload(EquipmentOwner.review), selectinload(EquipmentOwner.owner_favorite),
            selectinload(EquipmentOwner.user_favorite), selectinload(EquipmentOwner.rankings),
            selectinload(EquipmentOwner.feedback_submissions),
            selectinload(EquipmentOwner.app_score).selectinload(AppScore.score_history),
            selectinload(EquipmentOwner.equipment).options(*_equipment_basic(), *_equipment_history(), selectinload(Equipment.cart_item)),
            # Die Mieter:innen (Cart.user) NICHT hier in die Kette: ab 6 Ebenen warnt SQLAlchemy ("Loader depth ... excessively deep")
            # und schaltet den Abfrage-Zwischenspeicher ab. load_owner_session() laedt sie flach nach (preload_people).
            selectinload(EquipmentOwner.agreements).options(*_agreement_children(), selectinload(RentalAgreement.cart_item).selectinload(CartItem.cart))]


def cart_options():
    """Koerbe einer Person (GET /user/<id>/cart): Positionen mit Vereinbarungen und der Anzeige samt Zustands-Verlauf."""
    return [selectinload(Cart.cart_item).options(
        selectinload(CartItem.agreements).options(*_agreement_children()),
        selectinload(CartItem.equipment).options(*_equipment_basic(), *_equipment_history(),
                                                 selectinload(Equipment.owner).options(*_owner_public()))),
        selectinload(Cart.user).options(*_user_profile())]


def incoming_agreement_options():
    """Anfragen an die eigenen Anzeigen (Sitzung, `_INCOMING_TRIM`): Vereinbarung mit Anzeige, Korb und Mieter:in."""
    return [*_agreement_children(),
            selectinload(RentalAgreement.cart_item).options(
                selectinload(CartItem.equipment).options(*_equipment_basic(), selectinload(Equipment.owner).options(*_owner_public())),
                selectinload(CartItem.cart).selectinload(Cart.user).options(*_user_profile()))]


def load_with(session, model, ident, options):
    """Konto mit vorgeladenen Beziehungen. Auch wenn die Zeile schon in der Sitzung steckt, fuellt SQLAlchemy die noch nicht
    geladenen Beziehungen mit diesen Optionen (nichts wird ueberschrieben, es gibt keine Aenderungen im Lese-Aufruf)."""
    return session.execute(select(model).where(model.id == ident).options(*options)).scalar_one_or_none()


def preload_people(session, user_ids):
    """Profil-Beziehungen vieler Nutzerkonten in je EINER Abfrage laden, flach (Wurzel = Nutzerkonto). Die Konten stecken danach in der
    Sitzung; Verweise wie `cart.user` finden sie dort, ohne neue Abfrage."""
    ids = {i for i in user_ids if i}
    if ids:
        rows = session.execute(select(User).where(User.id.in_(ids)).options(*_user_profile())).scalars().all()
        # Die Sitzung haelt ihre Objekte nur ueber schwache Verweise: ohne eigenen Verweis waeren die Konten sofort wieder
        # weg und `cart.user` muesste sie einzeln (und mit tiefem Ladepfad) neu laden. Die Liste lebt so lange wie die Sitzung.
        session.info.setdefault('vorgeladene_personen', []).append(rows)


def load_owner_session(session, owner_id):
    """Anbieter-Konto fuer /check_session und Login mit allem, was die Antwort ausgibt (siehe owner_session_options)."""
    owner = load_with(session, EquipmentOwner, owner_id, owner_session_options())
    if owner is not None:
        preload_people(session, [agreement.cart_item.cart.user_id for agreement in owner.agreements
                                 if agreement.cart_item is not None and agreement.cart_item.cart is not None])
    return owner


def preload_owners(session, owner_ids):
    """Wie preload_people, fuer Anbieter-Konten (flach, Wurzel = Anbieter-Konto)."""
    ids = {i for i in owner_ids if i}
    if ids:
        rows = session.execute(select(EquipmentOwner).where(EquipmentOwner.id.in_(ids)).options(*_owner_public())).scalars().all()
        session.info.setdefault('vorgeladene_personen', []).append(rows)


def preload_projects(session, projects):
    """Beziehungen der schon geladenen Projekte vorladen (die Liste haelt die Objekte; SQLAlchemy fuellt nur noch nicht geladene
    Beziehungen): Termine, Orte, Bilder, Links, Aufgaben, Team, Crew-Bedarf, Equipment-Bedarf. Die Personen dahinter (Ersteller:in,
    Mitglieder, Crew, Anbieter der Geraete) kommen FLACH danach (preload_people/-owners), nicht ueber die Projekt-Kette: Objekte
    behalten den Ladepfad, mit dem sie geladen wurden, und tiefe Pfade loesen die SQLAlchemy-Warnung aus (siehe oben).
    Nur fuer die Projekte rufen, die gleich ausgegeben werden -- nicht fuer die ganze Kandidaten-Liste.
    Gibt den Seiten-Zwischenspeicher fuer die Konto-Verknuepfung zurueck (serialize_project_for_viewer(..., link_cache=...))."""
    ids = [project.id for project in projects]
    if not ids:
        return {}
    session.execute(select(Project).where(Project.id.in_(ids)).options(
        selectinload(Project.dates), selectinload(Project.locations), selectinload(Project.images), selectinload(Project.links),
        selectinload(Project.tasks), selectinload(Project.members), selectinload(Project.crew_needs),
        selectinload(Project.equipment_needs).selectinload(ProjectEquipment.equipment).options(*_equipment_basic()))).scalars().all()
    users, owners = set(), set()
    for project in projects:
        users.add(project.user_id)
        owners.add(project.owner_id)
        for row in list(project.members) + list(project.crew_needs):
            users.add(row.user_id)
            owners.add(row.owner_id)
        for need in project.equipment_needs:
            if need.equipment is not None:
                owners.add(need.equipment.owner_id)
    preload_people(session, users)
    preload_owners(session, owners)
    from core.privacy import linked_account_ids
    cache = {(False, i): v for i, v in linked_account_ids(users, source_is_owner=False).items()}
    cache.update({(True, i): v for i, v in linked_account_ids(owners, source_is_owner=True).items()})
    return cache
