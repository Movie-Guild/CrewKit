"""Kosten im Projekt teilen (2026-10-20, Vorbild Splitwise/Tricount): wer hat was ausgelegt, wer schuldet wem.
Nur fuer das Team. Kein Geld fliesst ueber CrewKit -- "Ausgleich" haelt nur fest, dass jemand bezahlt hat."""
import json

from models import EquipmentOwner, ProjectExpense, User
from core.project_access import member_is_active

MAX_CENTS = 1_000_000   # 10.000 EUR je Eintrag


def key_of(kind, pid):
    return f'{kind}:{pid}'


def team_people(project):
    """{schluessel: name} aller aktiven Mitglieder (Nutzer- oder Anbieter-Konto der Mitgliedschaft)."""
    out = {}
    for m in project.members:
        if not member_is_active(m):
            continue
        kind, pid = ('user', m.user_id) if m.user_id else ('owner', m.owner_id)
        person = (User if kind == 'user' else EquipmentOwner).query.get(pid) if pid else None
        if person:
            out[key_of(kind, pid)] = f'{person.firstName or ""} {person.lastName or ""}'.strip() or 'Mitglied'
    return out


def my_key(project, identity):
    """Schluessel der eingeloggten Person im Team (beide Konten einer Person beruecksichtigt)."""
    from core.project_access import viewer_membership
    m = viewer_membership(project, identity.get('id'), identity.get('role'))
    if not m or not member_is_active(m):
        return None
    return key_of('user', m.user_id) if m.user_id else key_of('owner', m.owner_id)


def balances(expenses):
    """{schluessel: saldo in Cent}; positiv = bekommt Geld, negativ = schuldet."""
    bal = {}
    for e in expenses:
        among = json.loads(e.split_among or '[]')
        if not among:
            continue
        bal[e.paid_by] = bal.get(e.paid_by, 0) + e.amount_cents
        share, rest = divmod(e.amount_cents, len(among))
        for i, k in enumerate(sorted(among)):
            bal[k] = bal.get(k, 0) - share - (1 if i < rest else 0)   # Rest-Cent fair verteilen
    return {k: v for k, v in bal.items() if v}


def settle_up(bal):
    """Wenige Ueberweisungen statt vieler (gierig: groesste Schuld an groesstes Guthaben)."""
    debtors = sorted(([k, -v] for k, v in bal.items() if v < 0), key=lambda t: -t[1])
    creditors = sorted(([k, v] for k, v in bal.items() if v > 0), key=lambda t: -t[1])
    out, i, j = [], 0, 0
    while i < len(debtors) and j < len(creditors):
        amount = min(debtors[i][1], creditors[j][1])
        out.append({'from': debtors[i][0], 'to': creditors[j][0], 'amount_cents': amount})
        debtors[i][1] -= amount
        creditors[j][1] -= amount
        if debtors[i][1] == 0:
            i += 1
        if creditors[j][1] == 0:
            j += 1
    return out


def overview(project, identity):
    people = team_people(project)
    rows = ProjectExpense.query.filter_by(project_id=project.id).order_by(ProjectExpense.created_at.desc(), ProjectExpense.id.desc()).all()
    known = dict(people)
    for e in rows:   # ehemalige Mitglieder bleiben in alten Eintraegen sichtbar
        for k in [e.paid_by, *json.loads(e.split_among or '[]')]:
            known.setdefault(k, 'Ehemaliges Mitglied')
    bal = balances(rows)
    me = my_key(project, identity)
    return {
        'me': me, 'people': [{'key': k, 'name': v} for k, v in people.items()], 'names': known,
        'expenses': [{'id': e.id, 'kind': e.kind, 'title': e.title, 'amount_cents': e.amount_cents, 'paid_by': e.paid_by,
                      'split_among': json.loads(e.split_among or '[]'), 'created_by': e.created_by,
                      'created_at': e.created_at.isoformat() + 'Z'} for e in rows],
        'balances': [{'key': k, 'cents': v} for k, v in sorted(bal.items(), key=lambda t: t[1])],
        'settle': settle_up(bal),
        'total_cents': sum(e.amount_cents for e in rows if e.kind == 'expense'),
    }
