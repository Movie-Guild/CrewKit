import React, { useEffect, useRef } from "react";
import ReactPaginate from "react-paginate";

// Blaetter-Leiste fuer Anzeigen-Listen. 2026-10-19 (CREWKIT_PROJEKTAUFBAU.md 22): deutsche Texte und
// CrewKit-Farben statt der alten EquipMe-Leiste ("previous/next", Smaragd/Slate); bei nur einer Seite
// gar keine Leiste; Seitenzahlen auch auf dem Handy (vorher dort versteckt), Tippflaeche 40 px.
// forcePage: Seite von aussen setzen (Filterwechsel -> Seite 1); vorher blieb die alte Seite markiert (B6)
// B15 (2026-10-28): Vorlese-Texte deutsch (vorher "Page 2", "Next page"). react-paginate setzt fest
// role="navigation" auf die <ul> -- dann ist sie keine Liste mehr; deshalb <nav> aussen und die Rolle entfernen.
function Pagination({ paginate, pageCount, forcePage }) {
    const navRef = useRef(null)
    useEffect(() => {
        const ul = navRef.current?.querySelector('ul')
        if (ul) { ul.removeAttribute('role'); ul.removeAttribute('aria-label') }
    })
    if (!pageCount || pageCount <= 1) return null

    const cell = "flex h-10 min-w-[40px] items-center justify-center px-2 md:px-3 cursor-pointer select-none"
    return (
        <nav ref={navRef} aria-label="Seiten">
        <ReactPaginate
            onPageChange={paginate}
            pageCount={pageCount}
            {...(forcePage != null ? { forcePage: Math.min(forcePage, pageCount - 1) } : {})}
            pageRangeDisplayed={2}
            marginPagesDisplayed={1}
            previousLabel="‹ Zurück"
            nextLabel="Weiter ›"
            breakLabel="…"
            containerClassName="flex list-none items-center justify-center gap-1 mt-6 md:mt-10 text-sm text-fp-silver/70"
            pageLinkClassName={`${cell} rounded-lg hover:bg-fp-dark-100 hover:text-fp-cyan`}
            previousLinkClassName={`${cell} rounded-lg hover:text-fp-cyan`}
            nextLinkClassName={`${cell} rounded-lg hover:text-fp-cyan`}
            breakLinkClassName={cell}
            activeLinkClassName="bg-fp-cyan/20 text-fp-cyan font-semibold"
            disabledClassName="opacity-30 pointer-events-none"
            previousAriaLabel="Zurück zur vorherigen Seite"
            nextAriaLabel="Weiter zur nächsten Seite"
            breakAriaLabels={{ forward: 'Seiten vorwärts springen', backward: 'Seiten zurück springen' }}
            ariaLabelBuilder={(page, selected) => selected ? `Seite ${page}, aktuelle Seite` : `Seite ${page}`}
        />
        </nav>
    );
}

export default Pagination;
