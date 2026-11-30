import React, {useState, useContext, useEffect} from "react";
import ApiUrlContext from '../Api'
import { UserSessionContext } from "../UserComponents/SessionContext";
import {toast} from 'react-toastify'
import { X, MessageSquare, Lock } from 'lucide-react';
import { getCookie } from '../utils/apiRequest';

const POSITIVE_ATTRIBUTES = [
  { key: 'zuverlaessig', label: 'Zuverlässig' },
  { key: 'freundlich', label: 'Freundlich' },
  { key: 'puenktlich', label: 'Pünktlich' },
  { key: 'professionell', label: 'Professionell' },
  { key: 'gute_kommunikation', label: 'Gute Kommunikation' },
];

// Smiley-Bewertung wie bei Kleinanzeigen (2026-10-06): gut / okay / nicht gut.
// Intern weiter 5 / 3 / 1 Sterne (Bestands-Bewertungen und Durchschnitt bleiben gueltig).
// Kritik bleibt privat: Bei "nicht gut" sehen Begruendung und Kritik-Punkte nur die bewertete
// Person und die Moderation (server/core/ratings.py redact_reviews).
export const SMILEYS = [
  { stars: 5, emoji: '😊', label: 'Gut', tone: 'border-green-500/50 bg-green-500/15 text-green-400' },
  { stars: 3, emoji: '😐', label: 'Okay', tone: 'border-fp-amber/50 bg-fp-amber/15 text-fp-amber' },
  { stars: 1, emoji: '☹️', label: 'Nicht gut', tone: 'border-fp-magenta/50 bg-fp-magenta/15 text-fp-magenta-50' },
];
export const smileyFor = (stars) => (stars >= 4 ? SMILEYS[0] : stars === 3 ? SMILEYS[1] : stars > 0 ? SMILEYS[2] : null);

const NEGATIVE_ATTRIBUTES = [
  { key: 'unzuverlaessig', label: 'Unzuverlässig' },
  { key: 'unfreundlich', label: 'Unfreundlich' },
  { key: 'unpuenktlich', label: 'Unpünktlich' },
  { key: 'unprofessionell', label: 'Unprofessionell' },
  { key: 'schlechte_kommunikation', label: 'Schlechte Kommunikation' },
];

function SubmitReview({toggleReviewModal, isModalOpen, renterId, ownerId, rentalId, renterFirstName, renterLastName, ownerFirstName, ownerLastName, existingReviews, perspective}){
    const apiUrl = useContext(ApiUrlContext)
    const { currentUser, role: loginRole, checkSession } = UserSessionContext()
    // Als welche Seite bewerte ich? Pro Vereinbarung (perspective) statt pauschal ueber die
    // Login-Rolle -- ein Nutzerkonto ist bei Anfragen fuer die eigene Anzeige Anbieter:in
    // (Shadow-Owner, 2026-09-30). reviewerId = die ID auf DIESER Seite der Vereinbarung.
    const role = perspective || loginRole
    const reviewerId = role === 'owner' ? ownerId : renterId

    const [starAmount, setStarAmount] = useState(0)
    const [reviewComment, setReviewComment] = useState('')
    const [selectedAttributes, setSelectedAttributes] = useState([])
    const [eligible, setEligible] = useState(null) // null = loading, true/false
    const [eligibilityReason, setEligibilityReason] = useState('')

    const postedReview = existingReviews?.find((review) => review.reviewer_type === role)

    const targetName = role === 'owner'
      ? `${renterFirstName} ${renterLastName}`
      : `${ownerFirstName} ${ownerLastName}`

    // Check eligibility on mount
    useEffect(() => {
      if (!rentalId || !currentUser?.id) return
      // If already posted a review, they're eligible to edit
      if (postedReview) {
        setEligible(true)
        return
      }
      // Regel seit 2026-10-21: beteiligt + Ausleihe abgeschlossen (server routes/reviews.py ReviewEligibility)
      fetch(`${apiUrl}review/eligibility?agreement_id=${rentalId}`, { credentials: 'include' })
        .then(resp => resp.json())
        .then(data => {
          setEligible(data.eligible)
          setEligibilityReason(data.reason || '')
        })
        .catch(() => {
          setEligible(false)
          setEligibilityReason('Fehler bei der Berechtigungsprüfung')
        })
    }, [rentalId, currentUser?.id, role, reviewerId, apiUrl, postedReview])

    useEffect(() => {
      if (postedReview && postedReview.review_comment !== undefined && postedReview.review_stars !== undefined) {
        setReviewComment(postedReview.review_comment)
        setStarAmount(smileyFor(postedReview.review_stars)?.stars || 0)
        const existingAttrs = postedReview.attributes?.map(a => a.attribute) || []
        setSelectedAttributes(existingAttrs)
      }
    }, [postedReview, toggleReviewModal])

    // Determine which attributes to show based on star rating
    const availableAttributes = starAmount >= 4
      ? POSITIVE_ATTRIBUTES
      : starAmount <= 2 && starAmount > 0
        ? NEGATIVE_ATTRIBUTES
        : []

    const toggleAttribute = (key) => {
      setSelectedAttributes(prev =>
        prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]
      )
    }

    // Reset attributes when star amount changes category
    useEffect(() => {
      if (starAmount === 3 || starAmount === 0) {
        setSelectedAttributes([])
      } else if (starAmount >= 4) {
        setSelectedAttributes(prev => prev.filter(k => POSITIVE_ATTRIBUTES.some(a => a.key === k)))
      } else {
        setSelectedAttributes(prev => prev.filter(k => NEGATIVE_ATTRIBUTES.some(a => a.key === k)))
      }
    }, [starAmount])

    function handleReviewSubmission() {
      if (starAmount === 0) {
        return toast.warn('Bitte wähle einen Smiley.', { autoClose: 2000 })
      }
      if (starAmount <= 2 && reviewComment.trim().length < 10) {
        return toast.warn('Bitte schreib kurz, was nicht gut war (mind. 10 Zeichen). Das sieht nur die bewertete Person und die Moderation.', { autoClose: 4000 })
      }

      let newReview = {
        review_stars: starAmount,
        review_comment: reviewComment,
        reviewer_type: role,
        agreement_id: rentalId,
        user_id: renterId,
        owner_id: ownerId,
        attributes: selectedAttributes
      }

      let reviewMethod = postedReview ? "PATCH" : "POST"
      let patchURLs = role === 'user'
        ? `${apiUrl}user/${reviewerId}/review/${postedReview?.id}/`
        : `${apiUrl}owner/${reviewerId}/review/${postedReview?.id}/`
      let reviewUrl = postedReview ? patchURLs : `${apiUrl}review`

      fetch(reviewUrl, {
        method: reviewMethod,
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-TOKEN": getCookie('csrf_access_token'),
        },
        credentials: 'include',
        body: JSON.stringify(newReview),
      }).then((resp) => {
        if (resp.ok) {
          resp.json().then(() => {
            toast.success(
              postedReview
                ? `Bewertung für ${targetName} aktualisiert!`
                : `Bewertung für ${targetName} abgegeben!`,
              { autoClose: 2000 }
            )
            checkSession()
          })
        } else {
          toast.warn('Doppelte Bewertungen sind nicht erlaubt. Bitte bearbeite oder lösche deine vorherige.', { autoClose: 2000 })
        }
      })
    }

    const handleClose = () => {
      toggleReviewModal()
      setStarAmount(0)
      setReviewComment('')
      setSelectedAttributes([])
    }

    // Not eligible: show disabled button with reason
    if (eligible === false) {
      return (
        <div className="relative group">
          <button
            disabled
            className="px-4 py-2 bg-fp-dark-100 text-fp-silver/55 border border-fp-silver/10 rounded-lg text-sm font-medium cursor-not-allowed flex items-center gap-2"
          >
            <MessageSquare className="w-4 h-4" />
            Bewertung schreiben
          </button>
          <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-3 py-2 bg-fp-dark border border-fp-cyan/30 rounded-lg text-xs text-fp-silver/70 whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-10">
            {eligibilityReason || 'Bewerten geht nach der Rückgabe'}
          </div>
        </div>
      )
    }

    // Still loading eligibility
    if (eligible === null && !postedReview) {
      return (
        <button
          disabled
          className="px-4 py-2 bg-fp-dark-100 text-fp-silver/55 border border-fp-silver/10 rounded-lg text-sm font-medium cursor-wait"
        >
          ...
        </button>
      )
    }

    return(
      <>
        <button
          onClick={toggleReviewModal}
          className="px-4 py-2 bg-fp-cyan/20 text-fp-cyan border border-fp-cyan/30 rounded-lg hover:bg-fp-cyan/30 transition-colors text-sm font-medium"
        >
          {postedReview ? 'Bewertung bearbeiten' : 'Bewertung schreiben'}
        </button>

        {isModalOpen && (
          <div
            className="fixed inset-0 bg-fp-dark/80 z-50 flex items-center justify-center p-4"
            onClick={handleClose}
          >
            <div
              className="bg-fp-dark-50 border border-fp-cyan/30 rounded-lg w-full max-w-lg max-h-[85vh] overflow-y-auto"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Header */}
              <div className="flex items-center justify-between p-5 border-b border-fp-cyan/20">
                <h3 className="text-lg font-semibold text-fp-silver">
                  {postedReview ? 'Bewertung bearbeiten' : `Bewertung für ${targetName}`}
                </h3>
                <button aria-label="Schließen"
                  onClick={handleClose}
                  className="text-fp-silver/60 hover:text-fp-magenta-50 transition-colors"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              {/* Content */}
              <div className="p-5 space-y-5">
                {/* Smiley-Bewertung */}
                <div>
                  <label className="block text-sm font-medium text-fp-silver mb-1">
                    Wie lief es mit {targetName}?
                  </label>
                  <p className="text-xs text-fp-silver/60 mb-3">Bewerte das Verhalten (Absprachen, Pünktlichkeit, Freundlichkeit), nicht das Gerät.</p>
                  <div className="grid grid-cols-3 gap-2">
                    {SMILEYS.map((s) => (
                      <button
                        key={s.stars}
                        type="button"
                        onClick={() => setStarAmount(s.stars)}
                        aria-pressed={starAmount === s.stars}
                        className={`rounded-lg border px-2 py-3 text-center transition-all ${
                          starAmount === s.stars ? s.tone : 'border-fp-silver/20 bg-fp-dark-100 text-fp-silver/60 hover:border-fp-silver/40'
                        }`}
                      >
                        <span className="block text-3xl leading-none">{s.emoji}</span>
                        <span className="mt-1 block text-sm font-medium">{s.label}</span>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Attributes */}
                {availableAttributes.length > 0 && (
                  <div>
                    <label className="block text-sm font-medium text-fp-silver mb-2">
                      {starAmount >= 4 ? 'Was war besonders gut?' : 'Was war nicht gut? (privat)'}
                    </label>
                    <div className="flex flex-wrap gap-2">
                      {availableAttributes.map((attr) => {
                        const isSelected = selectedAttributes.includes(attr.key)
                        return (
                          <button
                            key={attr.key}
                            onClick={() => toggleAttribute(attr.key)}
                            className={`px-3 py-1.5 rounded-full text-sm border transition-all ${
                              isSelected
                                ? starAmount >= 4
                                  ? 'bg-green-500/20 border-green-500/50 text-green-400'
                                  : 'bg-fp-magenta/20 border-fp-magenta/50 text-fp-magenta-50'
                                : 'bg-fp-dark-100 border-fp-silver/20 text-fp-silver/60 hover:border-fp-silver/40'
                            }`}
                          >
                            {attr.label}
                          </button>
                        )
                      })}
                    </div>
                  </div>
                )}

                {/* Comment */}
                <div>
                  <label className="block text-sm font-medium text-fp-silver mb-1">
                    {starAmount > 0 && starAmount <= 2 ? 'Was ist passiert? (Pflicht)' : 'Kommentar (freiwillig)'}
                  </label>
                  <p className="text-xs text-fp-silver/60 mb-2 flex items-start gap-1">
                    {starAmount > 0 && starAmount <= 2
                      ? <><Lock className="w-3.5 h-3.5 mt-0.5 shrink-0" /> Nur {targetName} und die Moderation sehen diesen Text und die Kritik-Punkte. Öffentlich zählt nur der Smiley in der Gesamt-Zufriedenheit.</>
                      : 'Andere Mitglieder sehen diesen Kommentar im Profil.'}
                  </p>
                  <textarea aria-label="Kommentar"
                    value={reviewComment}
                    onChange={(e) => setReviewComment(e.target.value)}
                    rows={4}
                    maxLength={1000}
                    placeholder={starAmount > 0 && starAmount <= 2 ? 'Sachlich beschreiben: Was war vereinbart, was ist passiert?' : 'Beschreibe deine Erfahrung...'}
                    className="w-full bg-fp-dark-100 border border-fp-silver/20 rounded-lg px-3 py-2 text-fp-silver placeholder-fp-silver/55 focus:border-fp-cyan/50 focus:outline-none transition-colors resize-none"
                  />
                </div>

                {/* Submit */}
                <div className="flex gap-3 pt-2">
                  <button
                    onClick={handleClose}
                    className="flex-1 px-4 py-2 bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors"
                  >
                    Abbrechen
                  </button>
                  <button
                    onClick={handleReviewSubmission}
                    className="flex-1 px-4 py-2 bg-fp-cyan text-fp-dark font-semibold rounded-lg hover:bg-fp-cyan/80 transition-colors"
                  >
                    {postedReview ? 'Aktualisieren' : 'Bewertung abgeben'}
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </>
    )
}

export default SubmitReview
