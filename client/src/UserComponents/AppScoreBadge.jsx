import React, { useState, useEffect, useContext } from 'react';
import ApiUrlContext from "../Api";
import { KategorieSymbol } from '../design/PixelIcon';

function AppScoreBadge({ userId, role }) {
    const [appScore, setAppScore] = useState(null);
    const apiUrl = useContext(ApiUrlContext);

    useEffect(() => {
        if (!userId || !role) return;

        fetch(`${apiUrl}${role}s/${userId}/app_score`, {
            credentials: 'include'
        })
            .then(res => res.json())
            .then(data => setAppScore(data))
            .catch(() => {});
    }, [userId, role, apiUrl]);

    if (!appScore || !appScore.total_score) return null;

    const generosityCount = appScore.community_contributions || 0;

    return (
        // CrewKit-Farben statt EquipMe-Orangeverlauf (2026-10-21)
        <div className="inline-flex items-center gap-2 rounded-full border border-fp-amber/40 bg-fp-amber/10 px-4 py-2 text-fp-silver">
            <KategorieSymbol emoji="🏆" scale={2} className="text-xl" />
            <div>
                <div className="font-bold text-lg">{appScore.total_score}</div>
                <div className="text-xs text-fp-silver/70">Community-Punkte</div>
            </div>
            {generosityCount > 0 && (
                <div className="pl-2 ml-1 border-l border-fp-amber/30 text-xs text-fp-silver/80">
                    💚 {generosityCount}x kostenlos geteilt
                </div>
            )}
        </div>
    );
}

export default AppScoreBadge;
