// Karte fuer gemerkte Anbieter:innen (Favoriten). Kontaktdaten und Anschrift gibt der Server anderen nur frei, wenn die
// Person das erlaubt (server/core/privacy.py) -- leere Felder werden weggelassen (29.11.2026: vorher stand "null, null").
import { Link } from 'react-router'
import { imgProps, SIZES } from '../utils/images'
import { addressLine } from '../utils/address'

function OwnerCard({ id, firstName, lastName, address, address_line_2, postal_code, city, state, email, phone, profileImage }) {
    const name = [firstName, lastName].filter(Boolean).join(' ')
    const place = addressLine({ address, address_line_2, postal_code, city, state })

    return (
        <article className="mx-4 mt-4 w-full max-w-sm overflow-hidden md:w-72 rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-4 transition duration-300 hover:border-fp-cyan/40">
            <img className="mb-3 h-48 w-full rounded-lg bg-fp-dark-100 object-cover" {...imgProps(profileImage, SIZES.card)} alt={name} />
            <h2 className="text-lg font-semibold text-fp-silver">{name}</h2>
            {[email, phone, place].filter(Boolean).map(line => <p key={line} className="text-sm text-fp-silver/70">{line}</p>)}
            <div className="mt-3 text-right">
                <Link to={`/equipment_owner/${id}`} className="inline-block rounded-lg bg-fp-dark-100 px-4 py-2 text-sm font-medium text-fp-silver transition-colors hover:bg-fp-cyan hover:text-fp-dark">
                    Mehr Info
                </Link>
            </div>
        </article>
    )
}

export default OwnerCard
