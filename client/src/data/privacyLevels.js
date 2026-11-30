import { Lock, Users, UserCheck, Globe } from 'lucide-react';

// Einzige Quelle fuer die 4 Sichtbarkeits-Stufen. Optionale Felder projectLabel/
// projectDescription (Projekt-Sichtbarkeit) und personDescription (Kontaktfelder)
// ueberschreiben label/description dort, wo die Stufe etwas anderes bedeutet. -- verwendet fuer Projekte UND
// Profil-Kontaktfelder (address/phone/email_visibility), damit beide nie wieder
// auseinanderdriften (siehe CREWKIT_CORE.md, Privacy-System-Abschnitt).
export const PRIVACY_LEVELS = [
  {
    value: 'private',
    label: 'Privat',
    shortLabel: 'Niemand',
    description: 'Nur für dich sichtbar',
    icon: Lock,
    color: 'fp-silver',
  },
  {
    value: 'collaborators',
    label: 'Nur Kollaborateure',
    shortLabel: 'Kollaborateure',
    description: 'Nur für Projektpartner, mit denen du zusammenarbeitest',
    // Bei PROJEKTEN heisst diese Stufe "nur die Mitglieder dieses Projekts" (is_project_collaborator)
    projectLabel: 'Nur Projektmitglieder',
    projectDescription: 'Nur für Personen, die in diesem Projekt Mitglied sind',
    // Bei KONTAKTDATEN (seit 2026-10-01, Regel in server/core/collaborators.py)
    personDescription: 'Bestätigte Kollaborateure + Leitung (Ersteller:in, Admins, Bearbeiter:innen) deiner laufenden Projekte',
    icon: Users,
    color: 'fp-amber',
  },
  {
    value: 'members',
    label: 'CrewKit-Mitglieder',
    shortLabel: 'Mitglieder',
    description: 'Für alle eingeloggten CrewKit-Nutzer sichtbar',
    icon: UserCheck,
    color: 'fp-cyan',
  },
  {
    value: 'public',
    label: 'Öffentlich',
    shortLabel: 'Alle',
    description: 'Auch für Besucher ohne Konto sichtbar (Name/Foto werden dabei automatisch anonymisiert)',
    icon: Globe,
    color: 'fp-magenta',
  },
];

export const getPrivacyLevel = (value) => PRIVACY_LEVELS.find(l => l.value === value) || PRIVACY_LEVELS[1];
