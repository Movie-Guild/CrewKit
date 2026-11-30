import React, {useState, Fragment } from 'react';
import { statusLabel, decisionLabel } from '../../utils/agreementLabels';
import { PixelBild } from '../../design/PixelIcon';

function AgreementFiltering({currentUser, role}) {

    const [agreementFiltering, setAgreementFiltering] = useState('newest')

    // Set variable for date sorting for the OWNER roles
    let agreementsForDateSorting = Array.isArray(currentUser?.agreements) ? [...currentUser.agreements] : []

    // Same variable as above, but it's for date sorting for the USER roles
    let userAgreementsForDateSorting = []
    
    if (role === 'user'){
     const flatMappedUserAgreement = currentUser?.cart?.flatMap(item => {
        return item.cart_item?.map(cartItem  => {
            // Geloeschtes Equipment -> Position ueberspringen statt auf .owner von null zuzugreifen.
            if (!cartItem?.equipment) return []
            return (cartItem.agreements || []).map(agreement => {
            return {
                id : agreement.id,
                agreement_status: agreement.agreement_status,
                user_decision: agreement.user_decision,
                owner_decision: agreement.owner_decision,
                created_at: agreement.created_at,
                ownerFirstName: cartItem.equipment.owner?.firstName,
                ownerLastName:  cartItem.equipment.owner?.lastName,
            }
            })
        })
    }) || []

    userAgreementsForDateSorting = flatMappedUserAgreement.flatMap(item => item)
}

    // Jeder Eintrag bekommt den Namen der GEGENSEITE (counterpartName). 2026-09-30: bei
    // Nutzerkonten mit eigenen Anzeigen (Shadow-Owner) zusaetzlich die eingehenden Anfragen
    // (currentUser.incoming_agreements, siehe /check_session) -- vorher stand hier fuer sie
    // immer "Noch keine Vereinbarungen", obwohl Anfragen fuer die eigene Anzeige liefen.
    const renterName = (agreement) =>
        `${agreement?.cart_item?.cart?.user?.firstName ?? ''} ${agreement?.cart_item?.cart?.user?.lastName ?? ''}`.trim()
    const incomingForUser = role === 'user'
        ? (currentUser?.incoming_agreements ?? []).map(agreement => ({ ...agreement, counterpartName: renterName(agreement) }))
        : []
    const conditionalAgreementData = role === 'owner'
        ? agreementsForDateSorting.map(agreement => ({ ...agreement, counterpartName: renterName(agreement) }))
        : [
            ...userAgreementsForDateSorting.map(agreement => ({
                ...agreement,
                counterpartName: `${agreement.ownerFirstName ?? ''} ${agreement.ownerLastName ?? ''}`.trim(),
            })),
            ...incomingForUser,
        ]

        // return {
        //     agreements: itemsInCart.agreements,
        //     agreement_status: itemsInCart.agreements.agreement_status,
        //     ownerFirstName: itemsInCart?.equipment.owner?.firstName,
        //     ownerLastName:  itemsInCart?.equipment.owner?.firstName

    const formatDateToLocalTimezone = (utcDateTimeString) => {
        // Der Server liefert Zeitpunkte seit 2026-10-05 mit "Z" (Weltzeit) -- der Browser
        // rechnet selbst in Ortszeit um. Die fruehere Handrechnung (+ Zeitzonen-Versatz)
        // wuerde jetzt doppelt verschieben.
        const date = new Date(utcDateTimeString)
        if (isNaN(date)) return ''
        return date.toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
      }

      const handleAgreementSelection = (event) => {
        setAgreementFiltering(event.target.value)
    }

    let sortedAscendingAgreements = conditionalAgreementData
    .sort((a, b) => new Date(a.created_at) - new Date(b.created_at))
    .map((agreement) => (
        <Fragment key={agreement.id}>
            <div className="w-full rounded-lg overflow-hidden border border-fp-cyan/20 bg-fp-dark-100 text-fp-silver mb-2">
            <div className="px-4 py-3">

                <div className="font-bold text-base mb-2 text-fp-cyan">
                {agreement.counterpartName}
                </div>
                <p className="text-fp-silver/70 text-sm">
                <span className="font-semibold text-fp-silver">Erstellt:</span> {formatDateToLocalTimezone(agreement.created_at)}
                </p>
                <p className="text-fp-silver/70 text-sm">
                <span className="font-semibold text-fp-silver">Status:</span> {statusLabel(agreement.agreement_status, agreement.owner_decision)}
                </p>
                <p className="text-fp-silver/70 text-sm">
                <span className="font-semibold text-fp-silver">Mieter:in:</span> {decisionLabel(agreement.user_decision)}
                {' · '}<span className="font-semibold text-fp-silver">Verleiher:in:</span> {decisionLabel(agreement.owner_decision)}
                </p>
            </div>
        </div>
        </Fragment>
    ))

    let sortedDescendingAgreements = conditionalAgreementData
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
    .map((agreement) => (
        <Fragment key={agreement.id}>
        <div className="w-full rounded-lg overflow-hidden border border-fp-cyan/20 bg-fp-dark-100 text-fp-silver mb-2">
            <div className="px-4 py-3">
                <div className="font-bold text-base mb-2 text-fp-cyan">
                {agreement.counterpartName}
                </div>
                <p className="text-fp-silver/70 text-sm">
                <span className="font-semibold text-fp-silver">Erstellt:</span> {formatDateToLocalTimezone(agreement.created_at)}
                </p>
                <p className="text-fp-silver/70 text-sm">
                <span className="font-semibold text-fp-silver">Status:</span> {statusLabel(agreement.agreement_status, agreement.owner_decision)}
                </p>
                <p className="text-fp-silver/70 text-sm">
                <span className="font-semibold text-fp-silver">Mieter:in:</span> {decisionLabel(agreement.user_decision)}
                {' · '}<span className="font-semibold text-fp-silver">Verleiher:in:</span> {decisionLabel(agreement.owner_decision)}
                </p>
            </div>
        </div>
    </Fragment>
    ))

    // .sort((a, b) => new Date(a.created_at) - new Date(b.created_at))

    // .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
    
    if (sortedDescendingAgreements.length === 0 || sortedAscendingAgreements.length === 0){
        return (
            <div className="flex flex-col items-center justify-center gap-3 h-full text-center text-fp-silver p-4">
                <PixelBild name="koffer" scale={4} />
                <p className="text-base font-medium">Noch keine Vereinbarungen</p>
            </div>
        )
    }

    return(
        <>
            <div className="mb-3 px-2 pt-2">
            <select aria-label="Anfragen filtern"
                className="block appearance-none w-full bg-fp-dark-100 border border-fp-cyan/30 text-fp-silver py-2 px-3 rounded-lg text-sm focus:outline-none focus:border-fp-cyan"
                value={agreementFiltering}
                onChange={handleAgreementSelection}
            >
                <option value="newest">Neueste zuerst</option>
                <option value="oldest">Älteste zuerst</option>
            </select>
            </div>

            {agreementFiltering === 'newest' ? (
            sortedDescendingAgreements
            ) : (
            sortedAscendingAgreements
            )}

        </>
    )
}

export default AgreementFiltering