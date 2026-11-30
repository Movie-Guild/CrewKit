import React from 'react';
import { PROJECT_STAGES } from '../data/projectStatus';

// Stand des Projekts als Ablauf (2026-10-28): Planung → Dreh → Post → Fertig. Vorher stand der Status nur als Abzeichen auf dem
// Titelbild und war versteckt unter „Bearbeiten → Status & Sichtbarkeit“ zu ändern (Gründer: „finde nirgends, wo man das umstellt“).
// Wer bearbeiten darf, tippt einen Schritt an; alle anderen sehen nur den Stand. „Abgesagt“ bleibt im Bearbeiten-Formular.
function ProjectStage({ status, canEdit, busy, onChange }) {
    const current = status || 'planning';
    const idx = PROJECT_STAGES.findIndex(s => s.value === current);
    const base = 'block w-full rounded-md border px-1 py-2 text-center text-xs md:text-sm font-medium';
    const look = (i) => (i === idx ? 'bg-fp-cyan text-fp-dark border-fp-cyan'
        : idx >= 0 && i < idx ? 'bg-fp-cyan/15 text-fp-cyan border-fp-cyan/40'
            : 'bg-fp-dark-100 text-fp-silver/70 border-fp-cyan/20');
    return (
        <div className="mb-5">
            <p id="projekt-stand" className="mb-1.5 text-xs text-fp-silver/70">
                Stand des Projekts{canEdit ? ' – zum Ändern antippen' : ''}
                {current === 'cancelled' && <span className="ml-2 font-semibold text-red-400">· Abgesagt</span>}
            </p>
            <ol aria-labelledby="projekt-stand" className="grid grid-cols-4 gap-1">
                {PROJECT_STAGES.map((s, i) => (
                    <li key={s.value}>
                        {canEdit ? (
                            <button type="button" disabled={busy || i === idx} onClick={() => onChange(s.value)}
                                aria-current={i === idx ? 'step' : undefined}
                                // Name enthält den sichtbaren Kurztext (axe): „Dreh – Am Drehen“, „Fertig“
                                aria-label={s.label.split(' ').includes(s.short) ? s.label : `${s.short} – ${s.label}`}
                                className={`${base} ${look(i)} hover:border-fp-cyan disabled:cursor-default`}>
                                <span className="md:hidden">{s.short}</span><span className="hidden md:inline">{s.label}</span>
                            </button>
                        ) : (
                            <span aria-current={i === idx ? 'step' : undefined} className={`${base} ${look(i)}`}>
                                <span className="md:hidden">{s.short}</span><span className="hidden md:inline">{s.label}</span>
                            </span>
                        )}
                    </li>
                ))}
            </ol>
        </div>
    );
}

export default ProjectStage;
