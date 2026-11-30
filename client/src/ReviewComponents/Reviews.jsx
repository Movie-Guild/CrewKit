import React, { useState, useContext } from 'react';
import ApiUrlContext from '../Api';
import {toast} from 'react-toastify'
import { UserSessionContext } from '../UserComponents/SessionContext';
import { X } from 'lucide-react';
import { smileyFor } from './SubmitReview';
import { getCookie } from '../utils/apiRequest';
import ReportLink from '../ReportComponents/ReportLink';
import { imgProps, SIZES } from '../utils/images';

function Reviews({stars, comment, commentPrivate = false, image, firstName, lastName, profession, reviewId, onDelete, itemUserId, itemOwnerId}){

  const { currentUser, role, setCurrentUser, checkSession} = UserSessionContext()
  const apiUrl = useContext(ApiUrlContext)
  const [toggleDelete, setToggleDelete] = useState(false)

  // Smiley statt Sterne (2026-10-06): 5 = gut, 3 = okay, 1 = nicht gut (alte 2/4 gerundet)
  const smiley = smileyFor(stars)

  const handleDeleteReview = async (inReviewId) => {
    try {
      const response = await fetch(`${apiUrl}review/${inReviewId}/${role}`, {
        method: 'DELETE',
        headers: { "X-CSRF-TOKEN": getCookie('csrf_access_token') },
        credentials: 'include',
      })

      if (response.ok) {
        onDelete(inReviewId)
        const updatedReivews = currentUser.review.filter(item => item.id !== inReviewId)
        setCurrentUser(prevUser => ({
          ...prevUser,
          review: updatedReivews
        }))
        setToggleDelete(!toggleDelete)
        checkSession()
        toast.success(`Bewertung gelöscht!`, {
          "autoClose": 2000
      })
      } else {
        console.log("Error in the fetch!")
      }
    } catch (error) {
      // Handle fetch errors
    }
  }

  const handleToggleDelete = () => {
    setToggleDelete(!toggleDelete)
  }

    return(
<div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg p-6 hover:border-fp-cyan/40 transition-colors">
  <div className="flex justify-between mb-4">
    {smiley && (
      <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-sm ${smiley.tone}`}>
        <span className="text-lg leading-none">{smiley.emoji}</span> {smiley.label}
      </span>
    )}

    {((role === 'user' && currentUser?.id === itemUserId) || (role === 'owner' && currentUser?.id === itemOwnerId)) &&
    <button aria-label="Schließen"
      onClick={handleToggleDelete}
      className="text-fp-silver/60 hover:text-fp-magenta-50 transition-colors"
    >
      <X className="w-5 h-5" />
    </button>
    }
  </div>

  {commentPrivate
    ? <p className="text-sm text-fp-silver/60 italic">🔒 Die Begründung ist privat. Nur die bewertete Person und die Moderation sehen sie.</p>
    : comment ? <p className="text-fp-silver/80 leading-relaxed">{comment}</p> : null}

  <div className="flex mt-4 pt-4 border-t border-fp-cyan/10">
    <img {...imgProps(image, SIZES.avatar)} alt="" className="mr-4 h-12 w-12 rounded-full object-cover" />
    <div className="flex flex-col justify-center">
      <h6 className="font-semibold text-fp-silver">{firstName} {lastName}</h6>
      <p className="text-sm text-fp-silver/60">{profession}</p>
    </div>
    {/* Bewertungen melden (2026-10-20): Beleidigung, Rache-Bewertung -- nicht die eigene */}
    {reviewId && !((role === 'user' && currentUser?.id === itemUserId) || (role === 'owner' && currentUser?.id === itemOwnerId)) && (
      <ReportLink reportType="review" targetId={reviewId} targetName="Bewertung" className="ml-auto self-end" />
    )}
  </div>


  {toggleDelete && (
    <div
      className="fixed inset-0 bg-fp-dark/80 z-50 flex items-center justify-center p-4"
      onClick={() => setToggleDelete(false)}
    >
      <div
        className="bg-fp-dark-50 border border-fp-cyan/30 rounded-lg p-6 max-w-sm w-full"
        onClick={e => e.stopPropagation()}
      >
        <h3 className="text-lg font-semibold text-fp-silver mb-4">
          Bewertung löschen?
        </h3>
        <p className="text-fp-silver/70 mb-6">
          Diese Aktion kann nicht rückgängig gemacht werden.
        </p>
        <div className="flex gap-3">
          <button
            onClick={handleToggleDelete}
            className="flex-1 px-4 py-2 bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors"
          >
            Abbrechen
          </button>
          <button
            onClick={() => handleDeleteReview(reviewId)}
            className="flex-1 px-4 py-2 bg-fp-magenta-200 text-white rounded-lg hover:bg-fp-magenta/80 transition-colors"
          >
            Löschen
          </button>
        </div>
      </div>
    </div>
  )}
</div>

    )
}

export default Reviews;
