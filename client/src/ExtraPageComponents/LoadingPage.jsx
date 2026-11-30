import React from 'react';
import { SkeletonCards, SkeletonDetail, SkeletonRows } from '../components/Skeleton';

// Seite lädt: Platzhalter in Form der Seite statt Kreisel (2026-10-20). variant: detail (Standard) | cards | rows
const LoadingPage = ({ loadDetails, variant = 'detail' }) => {
    const label = `${loadDetails ? `${loadDetails} wird` : 'Seite wird'} geladen`
    return (
        <div className="min-h-[60vh] bg-fp-dark">
            {variant === 'cards' ? <div className="p-3 md:p-4"><SkeletonCards label={label} /></div>
                : variant === 'rows' ? <div className="mx-auto max-w-3xl p-3 md:p-4"><SkeletonRows label={label} /></div>
                : <SkeletonDetail label={label} />}
        </div>
    );
};

export default LoadingPage;
