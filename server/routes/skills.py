"""Skill-Kategorien und -Suche, regionale Rankings. Aus app.py ausgelagert (CREWKIT_PROJEKTAUFBAU.md Abschnitt 7)."""
# --- Importe (beim Verschieben aus app.py automatisch erzeugt) ---
from config import account_key, api, db, limiter
from core.restrictions import require_active_permission
from core.textfold import contains
from flask import make_response, request
from flask_jwt_extended import jwt_required
from flask_restful import Resource
from models import RegionalRanking, Skill, SkillCategory
# --- Ende Importe ---


# Skills Endpoints
class SkillCategories(Resource):
    def get(self):
        """Get all skill categories with their skills.
        WICHTIG: '-skills.user_skills' zusaetzlich ausschliessen -- ohne das wird pro
        Skill JEDE Person, die den Skill je gewaehlt hat, MIT ALLEN verschachtelten
        Daten (Vertraege, Warenkorb, Projekte, ...) mitgeliefert. Fuehrte zu ~6s
        Ladezeit fuer eine reine Kategorie-Liste (die noch nichtmal die zurueckgegebenen
        user_skills nutzt -- SkillsSelector/PeopleList lesen nur name/id/icon der Skills)."""
        cats = SkillCategory.query.order_by(SkillCategory.order).all()
        return [c.to_dict(rules=('-skills.user_skills',)) for c in cats], 200

api.add_resource(SkillCategories, '/skill_categories')

class SkillSearch(Resource):
    def get(self):
        """Search skills by name: GET /skills/search?q=flö"""
        q = request.args.get('q', '').strip()
        if not q:
            return [], 200
        skills = Skill.query.join(SkillCategory, Skill.skill_category_id == SkillCategory.id).filter(
            contains(Skill.name, q)
        ).limit(20).all()
        return [{
            'id': s.id,
            'name': s.name,
            'sub_category': s.sub_category,
            'category_id': s.skill_category_id,
            'category_name': s.skill_category.name if s.skill_category else None
        } for s in skills], 200

api.add_resource(SkillSearch, '/skills/search')

class SkillCategorySkillsResource(Resource):
    decorators = [limiter.limit("20 per day", key_func=account_key)]   # neue Skills sieht jede Person in der Auswahl

    @jwt_required()
    @require_active_permission()
    def post(self, category_id):
        """Neuen Skill in einer Kategorie anlegen (oder vorhandenen gleichen Namens liefern): POST /skill_categories/<id>/skills"""
        from core.skills import create_skill
        data = request.get_json(silent=True) or {}
        skill, status = create_skill(category_id, data.get('name'), data.get('sub_category'))
        if skill is None:
            return {'error': status[0]}, status[1]
        return skill.to_dict(rules=('-user_skills', '-skill_category.skills')), status

api.add_resource(SkillCategorySkillsResource, '/skill_categories/<int:category_id>/skills')

class RegionalRankingsResource(Resource):
    """Ranglisten je Person und Region (2026-10-28, Entscheidung Gruender: Anreiz zum Verleihen und fuer gute Beitraege,
    nur fuer Angemeldete). Berechnung nachts: core/maintenance.regional_rankings_rows. Personen mit Schalter
    awards_opt_out fehlen sofort (auch vor der naechsten Berechnung). ?region_type=city|state&region_name=..."""
    @jwt_required()
    def get(self):
        from sqlalchemy import func
        from core.collaborators import canonical_key, person_keys
        from core.community import opted_out_keys
        from core.identity import get_current_user_identity
        from models import EquipmentOwner, User
        identity = get_current_user_identity()
        role = 'user' if identity.get('role') == 'admin' else identity.get('role')
        me_keys = person_keys(role, identity.get('id'))
        me_acc = (User if role == 'user' else EquipmentOwner).query.get(identity.get('id'))
        region_type = request.args.get('region_type', 'city')
        if region_type not in ('city', 'state'):
            return make_response({'error': 'region_type: city oder state'}, 400)
        region_name = (request.args.get('region_name') or '').strip()[:80] or \
            ((getattr(me_acc, region_type, None) or '').strip() if me_acc else '')
        regions = {rt: [{'name': n, 'count': c} for n, c in db.session.query(RegionalRanking.region_name, func.count(RegionalRanking.id))
                        .filter(RegionalRanking.region_type == rt).group_by(RegionalRanking.region_name)
                        .order_by(func.count(RegionalRanking.id).desc(), RegionalRanking.region_name).limit(200).all()]
                   for rt in ('city', 'state')}
        hidden = opted_out_keys()
        rows, me = [], None
        if region_name:
            q = (RegionalRanking.query.filter_by(region_type=region_type, region_name=region_name)
                 .order_by(RegionalRanking.rank.asc()).limit(300).all())
            rank = 0
            for r in q:
                kind, pid = ('user', r.user_id) if r.user_id else ('owner', r.owner_id)
                if canonical_key(kind, pid) in hidden:
                    continue
                person = (User if kind == 'user' else EquipmentOwner).query.get(pid)
                if person is None or person.anonymized_at:
                    continue
                rank += 1
                mine = bool(me_keys & person_keys(kind, pid))
                row = {'rank': rank, 'score': r.app_score, 'is_me': mine,
                       'person': {'type': kind, 'id': pid, 'firstName': person.firstName, 'lastName': person.lastName,
                                  'profileImage': person.profileImage}}
                if mine:
                    me = {'rank': rank, 'score': r.app_score}
                if rank <= 50 or mine:
                    rows.append(row)
        return make_response({'region_type': region_type, 'region_name': region_name, 'regions': regions, 'rows': rows,
                              'me': me, 'opted_out': bool(me_acc and me_acc.awards_opt_out)}, 200)

api.add_resource(RegionalRankingsResource, '/rankings')
