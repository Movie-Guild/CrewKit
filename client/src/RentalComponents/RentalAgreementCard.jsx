import React, {useState} from "react";
import {useNavigate, Link} from 'react-router';
import { equipmentPath, profilePath } from '../utils/links';
import SubmitReview from "../ReviewComponents/SubmitReview";
import ReportModal from "../ReportComponents/ReportModal";
import { Flag } from 'lucide-react';
import { statusLabel } from '../utils/agreementLabels';

function RentalAgreementCard({ equipmentName, rentalId, rentalStart, rentalEnd, renterFirstName, renterLastName, city, state ,address, address_line_2, postal_code, ownerEmail, ownerFirstName, ownerLastName, cartName, quantity, rentalDelivery, rentalDeliveryAddress, rentalRevisions, rentalStatus,rentalCreatedAt, rentalUpdatedAt, setFromOwnerDash, fromOwnerDash, renterId, ownerId, existingReviews, perspective, showPerspectiveBadge, equipmentId, ownerLinkedUserId, compact, ownerDecision, isPlace}) {
    
    const navigate = useNavigate()
    // May be a good idea to draw how exactly status should work, 
    // one side accepted, both, in progress, etc

    const [isModalOpen, setIsModalOpen] = useState(false)
    const [showReportModal, setShowReportModal] = useState(false)

    // Nur vorhandene Teile verbinden -- vorher war die Bedingung verdreht (Adresszusatz wurde
    // genau dann angehaengt, wenn er LEER war) und leere Felder erzeugten ", , Hamburg".
    const rentalAgreementLocation = [
        [address, address_line_2].filter(Boolean).join(', '),
        city,
        [state, postal_code].filter(Boolean).join(' '),
    ].filter(Boolean).join(', ') + (!address && rentalStatus === 'in-progress' && ownerDecision !== 'accept' && perspective !== 'owner' ? ' · genaue Adresse nach der Zusage' : '')
    // ^ Server zeigt die Straße erst nach der Zusage (core/privacy._hide_private_listing_addresses, 2026-10-21)

    // Jede Ausleihe laesst sich oeffnen (2026-10-05: 'active' fehlte -- laufende Ausleihen
    // hatten in der Liste keinen Knopf, die Rueckgabe-Bestaetigung war so nicht erreichbar).
    const showHandleButton = Boolean(rentalStatus)

    const navigateToAgreementHandling = () => {
        setFromOwnerDash(fromOwnerDash)
        navigate(`/handle/agreements/${rentalId}`, { state: { fromOwnerDash: fromOwnerDash} })
    }

    //     // setFromOwnerDash(!fromOwnerDash)

    const toggleReviewModal = () => {
        setIsModalOpen(!isModalOpen)
    }

    //This is used to take the created_at and updated_at to become a more readable time in a users time zone
    // Liste auf dem Handy (2026-10-19, CREWKIT_PROJEKTAUFBAU.md 22): nur Name, Zeitraum, Verleiher, Status.
    // Lieferung, Adresse, E-Mail und Anfragedatum stehen auf der Detailseite (gleiche Karte ohne "compact").
    const detailRow = compact ? 'hidden md:flex' : 'flex'
    const reportable = ['in-progress', 'both-accepted', 'active', 'completed', 'cancelled'].includes(rentalStatus)

    const formatDateToLocalTimezone = (utcDateTimeString) => {
        // Der Server liefert Zeitpunkte seit 2026-10-05 mit "Z" (Weltzeit) -- der Browser
        // rechnet selbst in Ortszeit um. Die fruehere Handrechnung (+ Zeitzonen-Versatz)
        // wuerde jetzt doppelt verschieben.
        const date = new Date(utcDateTimeString)
        if (isNaN(date)) return ''
        return date.toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
      }

    return (
            <div className={`flex flex-col w-full overflow-hidden bg-fp-dark-50 border border-fp-cyan/20 rounded-lg ${compact ? 'md:max-w-sm md:mb-4 md:mt-3 md:mx-2' : 'max-w-sm mb-4 mt-3 mx-2'}`}>
                <div className="flex-grow">
        <div className={`${compact ? 'px-3 py-2 md:px-4 md:py-3' : 'px-4 py-3'} bg-fp-dark-100 flex items-center border-b border-fp-cyan/20`}>
            <svg aria-label="cart icon" xmlns="http://www.w3.org/2000/svg" width="24" height="24" fill="currentColor" className={`bi bi-cart4 ml-0 text-fp-cyan shrink-0${compact ? ' w-5 h-5 md:w-6 md:h-6' : ''}`} viewBox="0 0 16 16">
                <path d="M0 2.5A.5.5 0 0 1 .5 2H2a.5.5 0 0 1 .485.379L2.89 4H14.5a.5.5 0 0 1 .485.621l-1.5 6A.5.5 0 0 1 13 11H4a.5.5 0 0 1-.485-.379L1.61 3H.5a.5.5 0 0 1-.5-.5M3.14 5l.5 2H5V5zM6 5v2h2V5zm3 0v2h2V5zm3 0v2h1.36l.5-2zm1.11 3H12v2h.61zM11 8H9v2h2zM8 8H6v2h2zM5 8H3.89l.5 2H5zm0 5a1 1 0 1 0 0 2 1 1 0 0 0 0-2m-2 1a2 2 0 1 1 4 0 2 2 0 0 1-4 0m9-1a1 1 0 1 0 0 2 1 1 0 0 0 0-2m-2 1a2 2 0 1 1 4 0 2 2 0 0 1-4 0"/>
            </svg>
            <div className="mx-3 min-w-0">
                {/* Sammelbestellung, zu der die Anfrage gehört (2026-10-06) */}
                {cartName && !String(cartName).startsWith('Direktanfrage') && (
                    <p className="text-[11px] text-fp-amber truncate">📁 {cartName}</p>
                )}
                <h2 className={`text-sm font-semibold text-fp-silver${compact ? ' truncate md:whitespace-normal' : ''}`}>
                    {equipmentId ? <Link to={equipmentPath(equipmentId)} className="hover:text-fp-cyan">{equipmentName}</Link> : equipmentName}{quantity > 1 ? ` × ${quantity}` : ''}
                </h2>
            </div>
            {/* Nutzerkonten mit eigenen Anzeigen sehen eigene Ausleihen UND Anfragen fuer die
                eigenen Anzeigen in derselben Liste -- hier kenntlich machen, welche Seite man ist. */}
            {showPerspectiveBadge && (
                <span className={`ml-auto text-[11px] px-2 py-0.5 rounded-full border whitespace-nowrap ${
                    perspective === 'owner'
                        ? 'border-fp-amber/40 text-fp-amber bg-fp-amber/10'
                        : 'border-fp-cyan/40 text-fp-cyan bg-fp-cyan/10'
                }`}>
                    {perspective === 'owner' ? 'Anfrage an dich' : 'Deine Ausleihe'}
                </span>
            )}
        </div>

        <div className={compact ? 'px-3 py-2 md:px-4 md:py-3' : 'px-4 py-3'}>
            <p className={`${compact ? 'text-sm md:text-base' : 'text-base'} font-semibold text-fp-cyan`}>
                {renterId ? <Link to={profilePath('user', renterId)} className="hover:text-fp-amber">{renterFirstName} {renterLastName}</Link> : <>{renterFirstName} {renterLastName}</>}
            </p>
            <p className={`text-sm text-fp-silver/70 ${compact ? 'py-0.5 md:py-1' : 'py-1'}`}>{rentalStart} bis {rentalEnd}</p>

            {/* Drehorte/Studios werden nicht geliefert -> Zeile nur bei Equipment oder echter Lieferung */}
            {(!isPlace || rentalDelivery === true) && <div className={`${detailRow} items-center text-fp-silver/70 my-1.5`}>
                <svg aria-label="Lieferung" xmlns="http://www.w3.org/2000/svg" className="w-5 h-5 fill-current" viewBox="0 0 24 24" >
                    <path d="M19.15 8a2 2 0 0 0-1.72-1H15V5a1 1 0 0 0-1-1H4a2 2 0 0 0-2 2v10a2 2 0 0 0 1 1.73 3.49 3.49 0 0 0 7 .27h3.1a3.48 3.48 0 0 0 6.9 0 2 2 0 0 0 2-2v-3a1.07 1.07 0 0 0-.14-.52zM15 9h2.43l1.8 3H15zM6.5 19A1.5 1.5 0 1 1 8 17.5 1.5 1.5 0 0 1 6.5 19zm10 0a1.5 1.5 0 1 1 1.5-1.5 1.5 1.5 0 0 1-1.5 1.5z"></path>
                </svg>
                <p className="text-xs px-2">{rentalDelivery === true ? `Lieferung: ${rentalDeliveryAddress}` : "Keine Lieferung"}</p>
            </div>}

            <div className={`flex items-center text-fp-silver/70 ${compact ? 'my-0.5 md:my-1.5' : 'my-1.5'}`}>
                <svg aria-label="suitcase icon" className="w-5 h-5 fill-current" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M14 11H10V13H14V11Z"/><path fillRule="evenodd" clipRule="evenodd" d="M7 5V4C7 2.89545 7.89539 2 9 2H15C16.1046 2 17 2.89545 17 4V5H20C21.6569 5 23 6.34314 23 8V18C23 19.6569 21.6569 21 20 21H4C2.34314 21 1 19.6569 1 18V8C1 6.34314 2.34314 5 4 5H7ZM9 4H15V5H9V4ZM4 7C3.44775 7 3 7.44769 3 8V14H21V8C21 7.44769 20.5522 7 20 7H4ZM3 18V16H21V18C21 18.5523 20.5522 19 20 19H4C3.44775 19 3 18.5523 3 18Z"/>
                </svg>
                <p className="text-xs px-2">Verleiht: {ownerId ? <Link to={profilePath('owner', ownerId, ownerLinkedUserId)} className="hover:text-fp-cyan underline decoration-dotted">{ownerFirstName} {ownerLastName}</Link> : <>{ownerFirstName} {ownerLastName}</>}</p>
            </div>

            <div className={`${detailRow} items-center text-fp-silver/70 my-1.5`}>
                <svg aria-label="location pin icon" className="w-5 h-5 fill-current" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                        <path fillRule="evenodd" clipRule="evenodd" d="M16.2721 10.2721C16.2721 12.4813 14.4813 14.2721 12.2721 14.2721C10.063 14.2721 8.27214 12.4813 8.27214 10.2721C8.27214 8.063 10.063 6.27214 12.2721 6.27214C14.4813 6.27214 16.2721 8.063 16.2721 10.2721ZM14.2721 10.2721C14.2721 11.3767 13.3767 12.2721 12.2721 12.2721C11.1676 12.2721 10.2721 11.3767 10.2721 10.2721C10.2721 9.16757 11.1676 8.27214 12.2721 8.27214C13.3767 8.27214 14.2721 9.16757 14.2721 10.2721Z"/><path fillRule="evenodd" clipRule="evenodd" d="M5.79417 16.5183C2.19424 13.0909 2.05438 7.3941 5.48178 3.79418C8.90918 0.194258 14.6059 0.0543983 18.2059 3.48179C21.8058 6.90919 21.9457 12.606 18.5183 16.2059L12.3124 22.7241L5.79417 16.5183ZM17.0698 14.8268L12.243 19.8965L7.17324 15.0698C4.3733 12.404 4.26452 7.9732 6.93028 5.17326C9.59603 2.37332 14.0268 2.26454 16.8268 4.93029C19.6267 7.59604 19.7355 12.0269 17.0698 14.8268Z"/>
                </svg>
                <p className="text-xs px-2">{rentalAgreementLocation}</p>
            </div>

            {/* E-Mail des Anbieters kommt nur noch, wenn dessen Sichtbarkeits-Einstellung es
                erlaubt (seit 2026-09-30 serverseitig durchgesetzt) -- sonst Zeile ausblenden
                statt ein leeres Brief-Symbol zu zeigen. */}
            {ownerEmail && (
                <div className={`${detailRow} items-center text-fp-silver/70 my-1.5`}>
                    <svg aria-label="email icon" className="w-5 h-5 fill-current" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                            <path fillRule="evenodd" clipRule="evenodd" d="M3.00977 5.83789C3.00977 5.28561 3.45748 4.83789 4.00977 4.83789H20C20.5523 4.83789 21 5.28561 21 5.83789V17.1621C21 18.2667 20.1046 19.1621 19 19.1621H5C3.89543 19.1621 3 18.2667 3 17.1621V6.16211C3 6.11449 3.00333 6.06765 3.00977 6.0218V5.83789ZM5 8.06165V17.1621H19V8.06199L14.1215 12.9405C12.9499 14.1121 11.0504 14.1121 9.87885 12.9405L5 8.06165ZM6.57232 6.80554H17.428L12.7073 11.5263C12.3168 11.9168 11.6836 11.9168 11.2931 11.5263L6.57232 6.80554Z"/>
                    </svg>
                    <p className="text-xs px-2">{ownerEmail}</p>
                </div>
            )}

            <div className={`${detailRow} items-center text-fp-silver/70 my-1.5`}>
                <svg xmlns="http://www.w3.org/2000/svg" fill="currentColor" className="w-5 h-5 fill-current" viewBox="0 0 18 18">
                <path d="M9.293 0H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V4.707A1 1 0 0 0 13.707 4L10 .293A1 1 0 0 0 9.293 0M9.5 3.5v-2l3 3h-2a1 1 0 0 1-1-1M8.5 7v1.5H10a.5.5 0 0 1 0 1H8.5V11a.5.5 0 0 1-1 0V9.5H6a.5.5 0 0 1 0-1h1.5V7a.5.5 0 0 1 1 0"/>
                </svg>
                <p className="text-xs px-2">Angefragt am {formatDateToLocalTimezone(rentalCreatedAt)}</p>
            </div>

            <div className={`${compact ? 'hidden md:flex' : 'flex'} items-center my-1.5`}>
                <svg aria-label="person checkmark icon" xmlns="http://www.w3.org/2000/svg" fill="currentColor" className="w-5 h-5 text-fp-amber" viewBox="0 0 18 18">
                    <path d="M12.5 16a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7m1.679-4.493-1.335 2.226a.75.75 0 0 1-1.174.144l-.774-.773a.5.5 0 0 1 .708-.708l.547.548 1.17-1.951a.5.5 0 1 1 .858.514ZM11 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0M8 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4"/>
                    <path d="M8.256 14a4.474 4.474 0 0 1-.229-1.004H3c.001-.246.154-.986.832-1.664C4.484 10.68 5.711 10 8 10c.26 0 .507.009.74.025.226-.341.496-.65.804-.918C9.077 9.038 8.564 9 8 9c-5 0-6 3-6 4s1 1 1 1z"/>
                </svg>
                <p className="text-xs px-2 text-fp-amber">{statusLabel(rentalStatus, ownerDecision)}</p>
            </div>

        </div>
        </div>
        {/* Handy-Liste: Status und "Öffnen" in einer Fusszeile. "Problem melden" steht auf der
            Detailseite (gleiche Karte ohne "compact"), einen Tipp weiter. */}
        {compact && (
          <div className="md:hidden flex items-center justify-between gap-3 px-3 pb-2.5">
            <span className="min-w-0 truncate text-xs font-medium text-fp-amber">{statusLabel(rentalStatus, ownerDecision)}</span>
            {showHandleButton && fromOwnerDash && (
              <button type="button" onClick={navigateToAgreementHandling}
                className="inline-flex h-9 items-center px-5 rounded-lg bg-fp-amber text-fp-dark text-sm font-medium active:bg-fp-cyan">
                Öffnen
              </button>
            )}
          </div>
        )}
        {showHandleButton && fromOwnerDash &&
        <button className={`${compact ? 'hidden md:inline-flex' : 'inline-flex'} w-full h-10 items-center justify-center gap-2 whitespace-nowrap bg-fp-amber text-fp-dark text-sm font-medium transition duration-200 hover:bg-fp-cyan`}  onClick={navigateToAgreementHandling}>
        Öffnen
        </button>}


        {rentalStatus === 'completed' && <SubmitReview toggleReviewModal={toggleReviewModal} isModalOpen={isModalOpen} rentalStatus={rentalStatus} renterId={renterId} ownerId={ownerId} rentalId={rentalId} renterFirstName={renterFirstName} renterLastName={renterLastName} ownerFirstName={ownerFirstName} ownerLastName={ownerLastName} existingReviews={existingReviews} perspective={perspective}/>
        }

        {/* Problem melden - bei aktiven Ausleihen oder abgeschlossenen */}
        {reportable && (
          <>
            <button
              onClick={() => setShowReportModal(true)}
              className={`${compact ? 'hidden md:flex' : 'flex'} items-center gap-1 text-fp-silver/55 hover:text-fp-magenta-50 text-xs transition-colors mt-2 px-3 pb-2 md:px-0 md:pb-0`}
            >
              <Flag className="w-3 h-3" />
              Problem melden
            </button>
            {showReportModal && (
              <ReportModal
                reportType="rental"
                targetId={rentalId}
                targetName={equipmentName || 'Ausleihe'}
                onClose={() => setShowReportModal(false)}
              />
            )}
          </>
        )}
    </div>
        
    )
}

export default RentalAgreementCard;