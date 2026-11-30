import { fold, foldHas } from '../utils/search'
// Hierarchische Skill-Taxonomie für CrewKit
// Struktur: Hauptkategorie → Sub-Kategorien → einzelne Skills
// Muss mit den SkillCategory-Namen in der DB übereinstimmen

export const SKILL_TAXONOMY = [
    {
        category: 'Vor der Kamera/Mikro',
        icon: '🎭',
        sub_categories: [
            {
                name: 'Schauspiel & Darstellung',
                skills: ['Filmschauspiel', 'Theaterschauspiel', 'Komödie', 'Drama', 'Musical', 'Comedy/Stand-up', 'Kinderschauspiel', 'Improvisationstheater'],
            },
            {
                name: 'Synchron & Voice',
                skills: ['Synchronsprechen', 'Voice-Over', 'Hörbuch-Sprecher*in', 'Werbesprecher*in', 'Podcast-Host', 'ASMR'],
            },
            {
                name: 'Gesang',
                skills: ['Klassischer Gesang', 'Pop/Rock Gesang', 'Jazz-Gesang', 'Oper/Operngesang', 'Rap/Hip-Hop', 'R&B/Soul', 'A cappella', 'Chorgesang'],
            },
            {
                name: 'Instrumente — Streich',
                skills: ['Geige (Violine)', 'Viola', 'Cello', 'Kontrabass', 'Harfe', 'Hurdy-Gurdy'],
            },
            {
                name: 'Instrumente — Zupf',
                skills: ['Gitarre (Akustik)', 'E-Gitarre', 'Bass (E-Bass)', 'Ukulele', 'Banjo', 'Mandoline', 'Laute', 'Sitar', 'Harfengitarre'],
            },
            {
                name: 'Instrumente — Tasten',
                skills: ['Klavier', 'Keyboard/Synthesizer', 'Orgel (Kirchenorgel)', 'Hammond-Orgel', 'Cembalo', 'Akkordeon', 'Konzertina'],
            },
            {
                name: 'Instrumente — Holzbläser',
                skills: ['Querflöte', 'Piccolo Flöte', 'Bassflöte', 'Blockflöte', 'Klarinette', 'Bassklarinette', 'Oboe', 'Englischhorn', 'Fagott', 'Kontrafagott', 'Saxofon (Alt)', 'Saxofon (Tenor)', 'Saxofon (Sopran)', 'Saxofon (Bariton)'],
            },
            {
                name: 'Instrumente — Blechbläser',
                skills: ['Trompete', 'Flügelhorn', 'Posaune', 'Bassposaune', 'Tuba', 'French Horn', 'Euphonium', 'Kornett'],
            },
            {
                name: 'Instrumente — Schlag',
                skills: ['Schlagzeug (akustisch)', 'E-Drums', 'Cajon', 'Perkussion (allgemein)', 'Marimba', 'Xylofon', 'Vibrafon', 'Handpan', 'Steel Drum', 'Tabla'],
            },
            {
                name: 'Weltmusik-Instrumente',
                skills: ['Djembe', 'Didgeridoo', 'Kalimba', 'Duduk', 'Balalaika', 'Erhu', 'Kora', 'Bouzouki', 'Oud', 'Sonstige Weltmusik-Instrumente'],
            },
            {
                name: 'DJ & Elektronisch',
                skills: ['DJ (Vinyl/CDJ)', 'DJ (Controller)', 'Ableton Live', 'Modular Synthesizer', 'Beatboxing', 'Electronic Music Production', 'Turntablism'],
            },
            {
                name: 'Moderation & Präsentation',
                skills: ['TV-Moderation', 'Event-Moderation', 'Podcast-Moderation', 'Nachrichtensprecher*in', 'Teleshopping-Moderator*in', 'Interviewer*in', 'Konferenz-Moderator*in'],
            },
            {
                name: 'Tanz & Bewegung',
                skills: ['Klassisches Ballett', 'Zeitgenössischer Tanz', 'Streetdance/Hip-Hop', 'Breaking', 'Gesellschaftstanz', 'Salsa/Latin', 'Flamenco', 'Volkstanz', 'Stepptanz', 'Akrobatik', 'Artistik', 'Pantomime', 'Physical Theatre'],
            },
            {
                name: 'Stunt & Action',
                skills: ['Stunt-Koordination', 'Kaskadeur*in', 'Kampfchoreografie', 'Reiten (Stunts)', 'Feuer-Stunt', 'Wasserszenen', 'Autofahrt-Stunt', 'Martial Arts (Film)'],
            },
        ],
    },
    {
        category: 'Hinter der Kamera/Mikro',
        icon: '🎬',
        sub_categories: [
            {
                name: 'Regie & Produktion',
                skills: ['Regisseur*in', 'Produzent*in', 'Koproduzent*in', 'Line Producer', 'Aufnahmeleitung (1st AD)', '2nd AD', 'Produktionsassistenz (PA)', 'Produktionskoordination'],
            },
            {
                name: 'Drehbuch & Konzept',
                skills: ['Drehbuchautorin', 'Kurzfilm-Drehbuch', 'Dokumentarfilm-Konzept', 'Exposé/Treatment', 'Storyboard', 'Continuity/Script Supervisor'],
            },
            {
                name: 'Kamera & Bild',
                skills: ['DOP (Director of Photography)', 'Kameramann/-frau', 'Focus Puller (1st AC)', 'Kameraassistenz (2nd AC)', 'Steadicam-Operator', 'Drohnen-Pilot (A2 Zertifikat)', 'Unterwasser-Kameramann', 'Data Wrangler/DIT'],
            },
            {
                name: 'Licht',
                skills: ['Gaffer (Chef-Beleuchter)', 'Beleuchter*in', 'Best Boy Electric', 'Lichtdesigner*in', 'Rigging Electric', 'Lichttechniker*in (Bühne)'],
            },
            {
                name: 'Grip',
                skills: ['Key Grip', 'Grip-Assistent*in', 'Dolly Grip', 'Crane/Jib Operator', 'Rigging Grip'],
            },
            {
                name: 'Ton am Set',
                skills: ['Tonmeister*in (Production Sound Mixer)', 'Boom-Operator', 'Ton-Assistent*in', 'Playback-Operator'],
            },
            {
                name: 'Kostüm & Styling',
                skills: ['Kostümdesigner*in', 'Gewandmeister*in', 'Kostümassistenz', 'Make-up Artist', 'SFX Make-up (Prosthetics)', 'Hair-Stylist*in', 'Body Painting'],
            },
            {
                name: 'Setdesign & Ausstattung',
                skills: ['Production Designer/Szenenbildner*in', 'Art Director', 'Set Decorator', 'Requisiteur*in', 'Szenenbauer*in', 'Greensman/Gartengestaltung'],
            },
            {
                name: 'Catering & Logistik',
                skills: ['Catering/Verpflegung', 'Transport/Fahrer*in', 'Runner/Botendienst', 'Location Scout', 'Permit Coordinator', 'Production Coordinator'],
            },
        ],
    },
    {
        category: 'Postproduktion',
        icon: '✂️',
        sub_categories: [
            {
                name: 'Schnitt & Editing',
                skills: ['Cutter*in (Premiere Pro)', 'Cutter*in (DaVinci Resolve)', 'Cutter*in (Final Cut Pro)', 'Cutter*in (Avid)', 'Trailer-Editor*in', 'Social Media Cutter*in', 'Dokumentarfilm-Schnitt'],
            },
            {
                name: 'VFX & Motion',
                skills: ['VFX Artist', 'Compositing (After Effects)', 'Compositing (Nuke)', '3D Animation (Cinema 4D)', '3D Animation (Blender)', 'Motion Graphics', 'Rotoscoping', 'Tracking/Matchmove', 'Particle FX'],
            },
            {
                name: 'Colorgrading',
                skills: ['Colorist (DaVinci Resolve)', 'LUT-Erstellung', 'Color Science', 'HDR Grading', 'Filmemulation/Film Look'],
            },
            {
                name: 'Sound Post',
                skills: ['Dialog-Edit', 'Sound Design', 'Foley Artist', 'Audiomixer/Re-Recording Mixer', 'Filmtonmeister*in', 'ADR-Koordination'],
            },
            {
                name: 'Musikproduktion',
                skills: ['Musikproduktion (DAW)', 'Filmmusik-Komposition', 'Orchestrierung', 'Sound Branding/Jingles', 'Audioproduktion/Mastering', 'Mixing (Musik)'],
            },
            {
                name: 'Delivery & Distribution',
                skills: ['DCP-Erstellung', 'Deliverables-Techniker*in', 'Untertitelung/Subtitling', 'Closed Captions', 'Synchronisation/Dubbing', 'Archivierung/Digitalisierung'],
            },
        ],
    },
];

// Hilfsfunktion: Alle Skills flach auflisten mit Kategorie-Info
export function getAllSkillsFlat(taxonomy = SKILL_TAXONOMY) {
    const result = [];
    taxonomy.forEach(cat => {
        cat.sub_categories.forEach(sub => {
            sub.skills.forEach(skillName => {
                result.push({
                    name: skillName,
                    category: cat.category,
                    sub_category: sub.name,
                });
            });
        });
    });
    return result;
}

// Hilfsfunktion: Skills nach Suchbegriff filtern
export function searchSkills(query, taxonomy = SKILL_TAXONOMY) {
    if (!query || query.trim().length < 1) return [];
    const q = fold(query);
    return getAllSkillsFlat(taxonomy).filter(s =>
        foldHas(s.name, q) ||
        foldHas(s.sub_category, q)
    );
}
