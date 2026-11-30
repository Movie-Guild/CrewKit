import React from 'react'
import { Link } from 'react-router'
import { MapPinned, Users, PencilLine, ShieldCheck } from 'lucide-react'
import ProductCard from '../EquipmentComponents/ProductCard'
import { TravelingAwards } from '../components/CommunityEdits'

// Profil des System-Kontos "CrewKit Community" (2026-10-07, Nutzerbefund: man konnte es als
// Kollaborateur anfragen und sah Abzeichen und Karte). Es ist keine Person: keine Kontakt-,
// Kollaborations-, Bewertungs- oder Abzeichen-Bereiche -- stattdessen eine Uebersicht der
// oeffentlichen Drehorte und wie man mithilft (server/core/system_accounts.py).
export default function CommunityProfile({ owner }) {
  const places = (owner.equipment || []).filter(e => e.is_active !== false)
  const stats = owner.community_stats || {}
  const stat = (Icon, value, label) => (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4 text-center">
      <Icon className="mx-auto h-5 w-5 text-fp-cyan" />
      <p className="mt-1 text-2xl font-semibold">{value ?? 0}</p>
      <p className="text-xs text-fp-silver/60">{label}</p>
    </div>
  )
  return (
    <section className="mx-auto max-w-5xl px-4 py-10 text-fp-silver">
      <p className="text-xs uppercase tracking-wide text-fp-cyan">Gemeinschafts-Konto</p>
      <h1 className="flex items-center gap-2 text-3xl font-semibold"><MapPinned className="h-7 w-7 text-fp-cyan" /> {owner.firstName} {owner.lastName}</h1>
      {owner.bio && <p className="mt-2 max-w-2xl text-sm text-fp-silver/70">{owner.bio}</p>}
      <p className="mt-1 text-xs text-fp-silver/60">Hinter diesem Konto steht keine einzelne Person. Die Orte pflegt die Community gemeinsam.</p>

      <div className="mt-6 grid grid-cols-3 gap-3">
        {stat(MapPinned, stats.places ?? places.length, 'öffentliche Drehorte')}
        {stat(PencilLine, stats.edits, 'übernommene Änderungen')}
        {stat(Users, stats.contributors, 'Menschen haben mitgeholfen')}
      </div>

      <div className="mt-6 rounded-lg border border-fp-amber/30 bg-fp-amber/5 p-5 text-sm">
        <p className="flex items-center gap-2 font-semibold text-fp-amber"><ShieldCheck className="h-4 w-4" /> So hilfst du mit</p>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-fp-silver/80">
          <li>Nach deinem Dreh: Öffne den Ort und tippe auf „Erfahrung hinzufügen“ (Gibt es den Ort noch? War Drehen erlaubt?).</li>
          <li>Etwas stimmt nicht mehr? „Änderung vorschlagen“ in der Anzeige – mit Quelle.</li>
          <li>Ab einem Community-Score von 50 darfst du Vorschläge anderer prüfen und freigeben.</li>
        </ul>
        <Link to="/community/pruefen" className="mt-3 inline-block text-fp-cyan underline">Offene Vorschläge ansehen</Link>
      </div>

      <div className="mt-6"><TravelingAwards /></div>

      <h2 className="ck-pixelschrift mt-8 text-sm uppercase tracking-wide text-fp-silver/60">Alle Community-Drehorte</h2>
      <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {places.map(item => (
          <ProductCard key={item.id} id={item.id} name={item.name} model={item.model} make={item.make} state={item.state} city={item.city}
            address={item.address} address_line_2={item.address_line_2} postal_code={item.postal_code} item={item}
            equipment_image={item.equipment_image} listing_type={item.listing_type} type={item.type} is_community_owned />
        ))}
        {places.length === 0 && <p className="text-sm text-fp-silver/60">Noch keine Orte.</p>}
      </div>
    </section>
  )
}
