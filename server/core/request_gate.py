"""Wer darf diese Anzeige anfragen? (2026-11-07, Mitbringen + Vertrauen, Paket 2 "Wirksam")

Zwei Regeln, EIN Ort fuer alle Wege, auf denen eine NEUE Leih-Anfrage entsteht (Direktanfrage + Anfrage-Korb in
routes/rentals.request_problem, Korb-Position in routes/cart.AddItemToCart, Projekt-Bedarf in
core/rental_flow.request_project_need):

  1. "Ich bringe es selbst mit" (Equipment.availability_type == 'with_owner', nur Art 'equipment'): wird NICHT
     verliehen. Wer die Person samt Geraet braucht, laedt sie ins Projekt ein (routes/projects.request_bring_along).
     Drehorte und Studios mit "Ich bin vor Ort" bleiben buchbar -- die Person ist dort nur dabei.
  2. Wer darf anfragen (Equipment.who_may_request): 'all' alle Mitglieder | 'verified' Ausweis geprueft |
     'known' Bekannte (bestaetigte Verbindung, gemeinsames Projekt, gleiche Institution, fruehere Ausleihe).

Bestehende Ausleihen bleiben unberuehrt: die Sperre gilt nur beim Anlegen einer Anfrage. Die Oberflaeche zeigt dieselben
Texte (GET /equipment/<id> liefert request_gate); der Server bleibt trotzdem die Stelle, die entscheidet.
"""
from core.collaborators import collaboration_rows, other_party, person_keys, shared_projects
from core.listing_fields import WHO_MAY_REQUEST

BRING_ONLY_TEXT = ('Dieses Gerät wird nicht verliehen: Die Person kommt mit dem Gerät zum Dreh. '
                   'Lade sie dafür in dein Projekt ein.')
VERIFIED_TEXT = 'Diese Anzeige können nur Mitglieder mit geprüftem Ausweis anfragen.'
KNOWN_TEXT = ('Diese Anzeige können nur Bekannte anfragen: bestätigte Verbindung, gemeinsames Projekt, '
              'dieselbe Institution oder frühere Ausleihe.')


def bring_only(equipment):
    """Gerät, das nicht verliehen wird ("Ich bringe es selbst mit")."""
    return (equipment is not None
            and (equipment.listing_type or 'equipment') == 'equipment'
            and equipment.availability_type == 'with_owner'
            and (getattr(equipment, 'intent', None) or 'offer') != 'request')


def mode_of(equipment):
    mode = getattr(equipment, 'who_may_request', None)
    return mode if mode in WHO_MAY_REQUEST else 'all'


def _requester(identity):
    """(Art, Nummer) der anfragenden Person oder None (Gast). Eine Admin-Sitzung zaehlt als Nutzerkonto."""
    if not identity or not identity.get('id') or identity.get('role') not in ('user', 'owner', 'admin'):
        return None
    return ('user' if identity.get('role') == 'admin' else identity.get('role')), identity.get('id')


def _org_ids(keys):
    from models import OrgMember, db
    conds = [db.and_(OrgMember.person_type == kind, OrgMember.person_id == pid) for kind, pid in keys]
    if not conds:
        return set()
    return {m.org_id for m in OrgMember.query.filter(OrgMember.status == 'active', db.or_(*conds)).all()}


def _rented_together(requester_keys, owner_keys):
    from models import RentalAgreement, db
    ru = [i for t, i in requester_keys if t == 'user']
    ro = [i for t, i in requester_keys if t == 'owner']
    ou = [i for t, i in owner_keys if t == 'user']
    oo = [i for t, i in owner_keys if t == 'owner']
    conds = []
    if ru and oo:
        conds.append(db.and_(RentalAgreement.user_id.in_(ru), RentalAgreement.owner_id.in_(oo)))
    if ou and ro:
        conds.append(db.and_(RentalAgreement.user_id.in_(ou), RentalAgreement.owner_id.in_(ro)))
    return bool(conds) and RentalAgreement.query.filter(
        db.or_(*conds), RentalAgreement.agreement_status == 'completed').first() is not None


def known_reasons(requester_keys, owner_keys, equipment=None):
    """Gruende, warum sich die beiden kennen (faul, einer nach dem anderen): bestaetigte Verbindung (egal wer wen gefragt
    hat), gemeinsames Projekt, gleiche Institution (die Anzeige einer Institution zaehlt zu ihr), fruehere abgeschlossene
    Ausleihe. Die Vertrauens-Karte (routes/rentals.PersonTrustCard) zeigt sie, die Sperre braucht nur den ersten."""
    for row in collaboration_rows(requester_keys, statuses=('accepted',)):
        if other_party(row, requester_keys) in owner_keys:
            yield 'Verbindung'
            break
    if shared_projects(requester_keys, owner_keys):
        yield 'gemeinsames Projekt'
    mine = _org_ids(requester_keys)
    if mine:
        theirs = _org_ids(owner_keys)
        if equipment is not None and getattr(equipment, 'org_id', None):
            theirs.add(equipment.org_id)
        if mine & theirs:
            yield 'gleiche Institution'
    if _rented_together(requester_keys, owner_keys):
        yield 'frühere Ausleihe'


def is_known(requester_keys, owner_keys, equipment=None):
    """Kennen sich die beiden? (mindestens ein Grund aus known_reasons)"""
    return next(known_reasons(requester_keys, owner_keys, equipment), None) is not None


def _level_problem(keys, equipment, quantity, trace):
    """Vertrauensleiter (core/trust_level.py, Paket 3): neue Konten duerfen zuerst nur kleine Werte anfragen -- ausser Bekannten der
    Verleih-Seite. trace (dict, optional) bekommt die berechnete Stufe fuer die Oberflaeche."""
    from core import trust_level
    if not trust_level.needs_level(equipment, quantity):
        return None
    level = trust_level.level_for_keys(keys)
    if trace is not None:
        trace['level'] = level
    problem = trust_level.limit_problem(keys, equipment, quantity, level=level)
    if problem and is_known(keys, person_keys('owner', equipment.owner_id), equipment):
        return None
    return problem


def gate_problem(identity, equipment, quantity=1, trace=None):
    """Text, warum DIESE Person die Anzeige nicht anfragen darf -- sonst None. quantity: Anzahl dieser Anfrage (fuer die Wertgrenze)."""
    if bring_only(equipment):
        return BRING_ONLY_TEXT
    who = _requester(identity)
    if who is None or identity.get('role') == 'admin':
        return None   # Gaeste: die Anmeldung prueft der Aufrufer; Admins mieten nicht im Namen anderer
    keys = person_keys(*who)
    if ('owner', equipment.owner_id) in keys:
        return None   # eigene Anzeige: das meldet der Aufrufer selbst
    mode = mode_of(equipment)
    if mode == 'verified':
        from core.verification import current
        if not current(*who):
            return VERIFIED_TEXT
    elif mode == 'known':
        if not is_known(keys, person_keys('owner', equipment.owner_id), equipment):
            return KNOWN_TEXT
    return _level_problem(keys, equipment, quantity, trace)


def gate_info(identity, equipment):
    """Fuer die Oberflaeche: was gilt (oeffentlich) und darf DIESE Person anfragen (nur fuer Angemeldete). reason: bring_only | verified |
    known | level | None; level = Stufe der Person (nur bei Geraeten ueber der kleinsten Wertgrenze)."""
    info = {'bring_only': bring_only(equipment), 'mode': mode_of(equipment), 'allowed': None, 'message': None, 'reason': None}
    if _requester(identity) is None:
        return info
    trace = {}
    problem = gate_problem(identity, equipment, trace=trace)
    info['allowed'] = problem is None
    info['message'] = problem
    if problem:
        info['reason'] = ('bring_only' if problem == BRING_ONLY_TEXT else 'verified' if problem == VERIFIED_TEXT
                          else 'known' if problem == KNOWN_TEXT else 'level')
    if 'level' in trace:
        level = trace['level']
        info['level'] = {'name': level['name'], 'stage': level['stage'], 'limit_eur': level['limit_eur']}
    return info
