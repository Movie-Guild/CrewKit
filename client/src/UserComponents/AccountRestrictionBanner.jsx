import React from 'react';
import { UserSessionContext } from './SessionContext';
import { Lock, ShieldAlert } from 'lucide-react';

// Zeigt Admin-Sperren (Etappe: Sperrsystem, 2026-09-24) global an, solange sie
// aktiv sind. Bewusst getrennt von EmailVerificationBanner -- hier geht es um
// eine ADMIN-Entscheidung, nicht um eine Selbstbedienungs-Erinnerung. Die
// eigentliche Durchsetzung passiert serverseitig (enforce_account_lock() in
// app.py bzw. @require_active_permission() an einzelnen Endpoints) -- das hier
// ist nur die sichtbare Erklaerung, damit ein gesperrter Account nicht einfach
// "kaputt" wirkt, sondern versteht was passiert ist und warum.
function formatUntil(dateStr) {
    if (!dateStr) return 'unbefristet';
    return `bis ${new Date(dateStr).toLocaleDateString('de-DE')}`;
}

function isRestrictionActive(flag, until) {
    if (!flag) return false;
    if (!until) return true;
    return new Date(until) > new Date();
}

function AccountRestrictionBanner() {
    const { currentUser, role } = UserSessionContext();

    if (!currentUser?.id || role === 'admin') {
        return null;
    }

    const locked = isRestrictionActive(currentUser.is_account_locked, currentUser.account_locked_until);
    const restricted = !locked && isRestrictionActive(currentUser.is_activity_restricted, currentUser.activity_restricted_until);

    if (!locked && !restricted) {
        return null;
    }

    if (locked) {
        return (
            <div className="bg-fp-dark border-b-2 border-fp-magenta px-4 py-3 text-sm text-fp-silver flex items-center justify-center gap-3 flex-wrap text-center">
                <Lock className="w-4 h-4 text-fp-magenta-50 flex-shrink-0" />
                <span>
                    <strong className="text-fp-magenta-50">Dein Konto wurde von einem Admin gesperrt</strong>
                    {currentUser.account_locked_reason && <> — Grund: {currentUser.account_locked_reason}</>}
                    {' '}({formatUntil(currentUser.account_locked_until)}).
                    {' '}Solange die Sperre aktiv ist, sind keine Aktionen auf der Plattform möglich.
                </span>
            </div>
        );
    }

    return (
        <div className="bg-fp-dark border-b-2 border-fp-amber px-4 py-2.5 text-sm text-fp-silver flex items-center justify-center gap-3 flex-wrap text-center">
            <ShieldAlert className="w-4 h-4 text-fp-amber flex-shrink-0" />
            <span>
                <strong className="text-fp-amber">Dein Konto ist aktuell eingeschränkt</strong>
                {currentUser.activity_restricted_reason && <> — Grund: {currentUser.activity_restricted_reason}</>}
                {' '}({formatUntil(currentUser.activity_restricted_until)}).
                {' '}Neue Anzeigen, Anfragen und Buchungen sind vorübergehend nicht möglich. Nachrichten, Suche und Projekt-Teilnahme funktionieren weiterhin.
            </span>
        </div>
    );
}

export default AccountRestrictionBanner;
