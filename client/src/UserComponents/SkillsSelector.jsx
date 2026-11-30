import React, { useState, useEffect, useContext } from 'react';
import { X } from 'lucide-react';
import { toast } from 'react-toastify';
import ApiUrlContext from "../Api";
import { UserSessionContext } from './SessionContext';
import HierarchicalPicker from '../components/HierarchicalPicker';
import { SKILL_TAXONOMY } from '../data/skillTaxonomy';
import { getSkillCategoryColors } from '../utils/skillColors';
import { getCookie } from '../utils/apiRequest';

function SkillsSelector({ userId, role, initialSkills = [], readOnly = false }) {
    const [skillCategories, setSkillCategories] = useState([]);
    const [selectedSkills, setSelectedSkills] = useState(initialSkills);
    const [loading, setLoading] = useState(true);

    // Sync when parent loads profile data asynchronously
    useEffect(() => {
        setSelectedSkills(initialSkills);
    }, [initialSkills]);

    const apiUrl = useContext(ApiUrlContext);
    const { currentUser, role: currentRole } = UserSessionContext();

    const isOwnProfile = currentUser &&
        ((role === 'user' && currentRole === 'user' && currentUser.id === parseInt(userId, 10)) ||
         (role === 'owner' && currentRole === 'owner' && currentUser.id === parseInt(userId, 10)));

    const isReadOnly = readOnly || !isOwnProfile;

    useEffect(() => {
        fetch(`${apiUrl}skill_categories`)
            .then(res => res.json())
            .then(data => { setSkillCategories(data); setLoading(false); })
            .catch(() => setLoading(false));
    }, [apiUrl]);

    // Findet eine Skill-ID anhand des Namens aus den geladenen Kategorien
    const findSkillByName = (name) => {
        const allSkills = skillCategories.flatMap(c => c.skills || []);
        return allSkills.find(s => s.name.toLowerCase() === name.toLowerCase()) || null;
    };

    // Findet die Kategorie-ID anhand des Kategorie-Namens
    const findCategoryId = (categoryName) => {
        const cat = skillCategories.find(c => c.name === categoryName);
        return cat ? cat.id : null;
    };

    // Skill zur Datenbank hinzufügen (oder anlegen falls neu)
    const addSkillToProfile = async (skillId) => {
        const res = await fetch(`${apiUrl}${role}s/${userId}/skills`, {
            method: 'POST',
            credentials: 'include',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-TOKEN': getCookie('csrf_access_token'),
            },
            body: JSON.stringify({ skill_id: skillId, experience_level: 'Beginner' }),
        });
        if (!res.ok) throw new Error('addSkillToProfile failed');
        return res.json();
    };

    // Neuen Skill in Kategorie anlegen, dann zum Profil hinzufügen
    const createAndAddSkill = async (name, categoryName, subCategory) => {
        const categoryId = findCategoryId(categoryName);
        if (!categoryId) return;
        const res = await fetch(`${apiUrl}skill_categories/${categoryId}/skills`, {
            method: 'POST',
            credentials: 'include',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-TOKEN': getCookie('csrf_access_token'),
            },
            body: JSON.stringify({ name, sub_category: subCategory }),
        });
        if (!res.ok) return;
        const newSkill = await res.json();
        // Kategorie-Daten neu laden
        const catRes = await fetch(`${apiUrl}skill_categories`);
        const catData = await catRes.json();
        setSkillCategories(catData);
        return newSkill;
    };

    const handlePickerSelect = async ({ name, category, sub_category }) => {
        // Bereits ausgewählt?
        if (selectedSkills.some(s => s.skill?.name === name || s.name === name)) return;

        // Optimistisch SOFORT anzeigen (Häkchen im Picker + Tag unten), statt auf bis
        // zu zwei Requests nacheinander zu warten (Skill ggf. anlegen + zum Profil
        // hinzufügen) -- genau das fühlte sich laut Nutzerfeedback "behäbig" an, weil
        // nach dem Klick eine Weile gar nichts sichtbar passierte. Schlägt der Request
        // fehl, wird der optimistische Eintrag wieder entfernt (siehe catch unten).
        const tempId = `temp-${Date.now()}`;
        setSelectedSkills(prev => [...prev, { skill_id: tempId, skill: { name } }]);

        try {
            let skill = findSkillByName(name);
            if (!skill) {
                // Skill anlegen — egal ob Custom oder Taxonomie-Item das noch nicht in der DB ist
                skill = await createAndAddSkill(name, category, sub_category);
            }
            if (!skill?.id) throw new Error('Skill konnte nicht angelegt werden');

            const userSkill = await addSkillToProfile(skill.id);
            setSelectedSkills(prev => prev.map(s => s.skill_id === tempId ? { ...userSkill, skill } : s));
        } catch (err) {
            setSelectedSkills(prev => prev.filter(s => s.skill_id !== tempId));
            toast.error(`"${name}" konnte nicht hinzugefügt werden — bitte nochmal versuchen.`);
        }
    };

    const handleRemoveSkill = (skillId) => {
        fetch(`${apiUrl}${role}s/${userId}/skills/${skillId}`, {
            method: 'DELETE',
            headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
            credentials: 'include',
        }).then(() => {
            setSelectedSkills(prev => prev.filter(s => s.skill_id !== skillId));
        });
    };

    // Hilfe: Skill-Name aus UserSkill-Objekt extrahieren
    const getSkillName = (us) => us.skill?.name || us.name || '?';
    const getSkillId = (us) => us.skill_id || us.skill?.id;

    if (loading) return <div className="text-center py-4 text-fp-silver/60 text-sm">Lade Skills...</div>;

    // READ-ONLY: gruppierte Tag-Ansicht
    if (isReadOnly) {
        if (selectedSkills.length === 0) {
            return (
                <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                    <h3 className="text-lg font-semibold text-fp-silver mb-2">Skills</h3>
                    <p className="text-fp-silver/60 text-sm">Keine Skills angegeben</p>
                </div>
            );
        }

        // Gruppierung nach Kategorie (aus sub_category wenn vorhanden, sonst Kategorie-Name).
        // Die Hauptkategorie (cat?.name) wird pro Skill mitgeführt, auch wenn die
        // Gruppierung selbst nach der feineren sub_category erfolgt -- sie steuert die
        // Farbe des Chips (siehe getSkillCategoryColors), unabhängig vom Gruppen-Label.
        const grouped = {};
        selectedSkills.forEach(us => {
            const cat = skillCategories.find(c => c.skills?.some(s => s.id === getSkillId(us)));
            const groupKey = (us.skill?.sub_category) || (cat?.name) || 'Sonstige';
            if (!grouped[groupKey]) grouped[groupKey] = [];
            grouped[groupKey].push({ us, categoryName: cat?.name });
        });

        return (
            <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                <h3 className="text-lg font-semibold text-fp-silver mb-4">Skills</h3>
                {Object.entries(grouped).map(([group, skills]) => (
                    <div key={group} className="mb-3 last:mb-0">
                        <h4 className="text-fp-amber text-xs font-medium mb-2 uppercase tracking-wide">{group}</h4>
                        <div className="flex flex-wrap gap-2">
                            {skills.map(({ us, categoryName }, i) => (
                                <span key={i} className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-sm border ${getSkillCategoryColors(categoryName).chip}`}>
                                    {getSkillName(us)}
                                </span>
                            ))}
                        </div>
                    </div>
                ))}
            </div>
        );
    }

    // EDIT-MODE: Picker + Tags
    return (
        <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
            <h3 className="text-lg font-semibold text-fp-silver mb-1">Deine Skills</h3>
            <p className="text-fp-silver/60 text-sm mb-4">Wähle Kategorie → Bereich → Skill (oder eigene Eingabe)</p>

            <HierarchicalPicker
                taxonomy={SKILL_TAXONOMY}
                mode="skill"
                onSelect={handlePickerSelect}
                placeholder="Skill suchen oder eigene Eingabe..."
                resetAfterSelect={false}
                selectedNames={selectedSkills.map(getSkillName)}
            />

            {/* Ausgewählte Skills als Tags */}
            {selectedSkills.length > 0 && (
                <div className="mt-4 pt-4 border-t border-fp-cyan/10">
                    <h4 className="text-fp-silver/60 text-xs font-medium mb-2 uppercase tracking-wide">
                        Ausgewählt ({selectedSkills.length})
                    </h4>
                    <div className="flex flex-wrap gap-2">
                        {selectedSkills.map((us, i) => {
                            const cat = skillCategories.find(c => c.skills?.some(s => s.id === getSkillId(us)));
                            return (
                                <span
                                    key={i}
                                    className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-sm border ${getSkillCategoryColors(cat?.name).chipStrong}`}
                                >
                                    {getSkillName(us)}
                                    <button aria-label="Fähigkeit entfernen"
                                        type="button"
                                        onClick={() => handleRemoveSkill(getSkillId(us))}
                                        className="hover:text-fp-silver transition-colors ml-0.5"
                                    >
                                        <X className="w-3 h-3" />
                                    </button>
                                </span>
                            );
                        })}
                    </div>
                </div>
            )}
        </div>
    );
}

export default SkillsSelector;
