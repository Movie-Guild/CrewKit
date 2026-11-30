import React from 'react'
import { useNavigate } from "react-router"
import { User } from 'lucide-react'
import ContactModal from '../MessagingComponents/ContactModal'
import { imgProps, SIZES } from '../utils/images'
import { addressLine } from '../utils/address'
import { PixelBild } from '../design/PixelIcon';

function UserCard({ id, email, firstName, lastName, phone, profileImage, item, profession, fromOwnerDash, address, address_line_2, city, state, postal_code }) {

    const navigate = useNavigate()

    function handleClick(e) {
        navigate(`/user/profile/${id}`)
    }
    const userLocation = addressLine({ address, address_line_2, postal_code, city, state })
//--------------------------------------------------------------------------- This handles opening the modal to contact the individual (user)---------------------------------
    
    return (
        <div className="flex items-center">
                <div className="container mx-auto p-4 bg-fp-dark-50 max-w-sm rounded-xl border border-fp-cyan/20 overflow-hidden hover:border-fp-cyan/40 transition duration-300">
                {profileImage ? (
                  <img className="w-full h-48 rounded-lg bg-fp-dark-100 mb-3 shrink-0 object-cover" {...imgProps(profileImage, SIZES.card)} alt={`${firstName} ${lastName}`} onError={(e) => { e.target.style.display = 'none' }} />
                ) : (
                  <div className="w-full h-48 rounded-lg bg-fp-dark-100 mb-3 flex items-center justify-center">
                    <PixelBild name="crew" scale={5} klassik={<User className="w-16 h-16 text-fp-cyan/30" />} />
                  </div>
                )}
                <div className="flex flex-col justify-between items-start">
                    <div>
                        <h1 className="text-lg font-semibold text-fp-silver">{firstName} {lastName}</h1>
                        <p className="text-sm text-fp-silver/70 mt-1">{email}</p>
                        <p className="text-sm text-fp-silver/70">{phone}</p>
                        <p className="text-sm text-fp-silver/60">{userLocation}</p>
                    </div>
                        <div className="flex flex-row w-full mt-3 justify-end gap-2">
                        <button className="text-fp-silver bg-fp-dark-100 hover:bg-fp-cyan hover:text-fp-dark font-medium rounded-lg text-sm px-4 py-2 transition-colors" onClick={handleClick}>Mehr Info</button>
                        <ContactModal recipientID={id} recipientType="user" firstName={firstName} lastName={lastName} source="profile"/>
                        </div>
                </div>
            </div>
        </div>
    )
}

export default UserCard;