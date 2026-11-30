import React from "react";
import { KitContentsEditor, textToKit } from '../components/ListingExtras';
import { useContext, useState, useEffect, useRef } from 'react'
import { useNavigate, useLocation } from "react-router";
import {useFormik} from "formik"
import { object, string, number} from 'yup'
import { UserSessionContext } from "../UserComponents/SessionContext";
import ApiUrlContext from "../Api";
import { Camera, MapPin, Package, Euro, UserCheck, X } from 'lucide-react';
import HierarchicalPicker from '../components/HierarchicalPicker';
import { EQUIPMENT_TAXONOMY } from '../data/equipmentTaxonomy';
import AddressFields from '../components/AddressFields';
import MobileSection from '../components/MobileSection';
import { isPlaceType, PlaceDetailsFields } from '../components/PlaceDetails';
import { DraftDamages, postDraftDamages } from '../components/DamageDocs';
import LendOrBringPicker from './LendOrBringPicker';

//----------------------------IMAGE UPLOAD----------------------------
import { uploadImage } from "../CloudComponents/uploadImage";
//--------------------------------------------------------------------

import {toast} from 'react-toastify'
import { useConfirm } from '../components/ConfirmDialog'
import { unusualListingText } from '../utils/rentalPolicy'
import { apiRequest, errorText, getCookie } from '../utils/apiRequest'
import { loginState } from '../utils/links'
import { imgProps, SIZES } from '../utils/images';
import { PixelBild } from '../design/PixelIcon';

// Auf Modul-Ebene definiert (NICHT innerhalb von ProductForm) -- 2026-09-27
// gefunden: als lokale Funktion INNERHALB von ProductForm bekam InputField bei
// JEDEM Tastendruck (Formik loest bei jeder Eingabe ein Re-Render aus) eine neue
// Funktionsreferenz. React haelt das dann fuer eine ANDERE Komponente und baut
// das <input>-DOM-Element komplett neu auf -- der Fokus ging verloren, auf dem
// Handy schloss sich dadurch nach JEDEM Buchstaben die Tastatur, man musste das
// Feld erneut antippen. Jetzt stabil ausserhalb definiert, formik wird explizit
// als Prop uebergeben statt per Closure eingefangen.
function InputField({ label, name, type = "text", formik, ...props }) {
  return (
    <div>
      <label htmlFor={name} className="mb-2 inline-block text-sm text-fp-silver sm:text-base">
        {label}
      </label>
      <input id={name}
        type={type}
        name={name}
        value={formik.values[name]}
        onChange={formik.handleChange}
        className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition duration-200 focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan"
        {...props}
      />
    </div>
  )
}

function ProductForm({ addEquipment }){
    const [error, setError] = useState()
    const [hasSubmitted, setHasSubmitted] = useState(false)
    const [hasMultipleUnits, setHasMultipleUnits] = useState(false)
    const [featureEquipment, setFeatureEquipment] = useState(false)
    const [isFreeListing, setIsFreeListing] = useState(false)
    const navigate = useNavigate()
    const location = useLocation()
    const { currentUser, role, checkSession } = UserSessionContext()
    const apiUrl = useContext(ApiUrlContext)

    // Helper function to get CSRF token from cookies

//----------------------------IMAGE UPLOAD----------------------------
    // Bilder werden direkt auf den eigenen Server hochgeladen (nicht mehr Firebase,
    // und nicht mehr per externer URL-Eingabe). Erstes Bild landet in equipment_image
    // (Titelbild), weitere (bis MAX_IMAGES) in extraImages -- werden erst nach dem
    // Anlegen der Anzeige als EquipmentImage-Zeilen nachgereicht (siehe onSubmit).
    const [imageUploading, setImageUploading] = useState(false)
    const [extraImages, setExtraImages] = useState([])
    const [draftDamages, setDraftDamages] = useState([])
    // Institution (2026-10-06): als Manager:in für eine Institution einstellen (?org=<id>)
    const [myOrgs, setMyOrgs] = useState([])
    const [orgId, setOrgId] = useState(new URLSearchParams(location.search).get('org') || '')
    const [orgVisibility, setOrgVisibility] = useState('internal')
    useEffect(() => {
        if (!currentUser) return
        fetch(`${apiUrl}my/orgs`, { credentials: 'include' }).then(r => (r.ok ? r.json() : [])).then(list =>
            setMyOrgs((list || []).filter(o => ['owner', 'admin', 'manager'].includes(o.my_role)))).catch(() => {})
    }, [apiUrl, currentUser])
    const [kitText, setKitText] = useState('')   // Set-Inhalt (components/ListingExtras.jsx)
    const MAX_IMAGES = 5
//--------------------------------------------------------------------

    const formSchema = object({
        name: string().required('Bitte gib einen Namen ein'),
        type: string().required('Bitte wähle eine Kategorie'),
        postal_code: string().required('Bitte gib eine PLZ ein'),
        city: string().required('Bitte gib eine Stadt ein'),
        // Pflichtwahl ohne Vorauswahl (2026-11-07): niemand soll aus Versehen verleihen. Nur Equipment-Angebote; Orte/Gesuche haben einen Standard.
        availability_type: string().when(['listing_type', 'intent'], ([listingType, intent], schema) =>
            (listingType === 'equipment' && intent === 'offer') ? schema.required('Bitte wähle: Ich verleihe es oder Ich bringe es selbst mit') : schema),
        totalQuantity: number().positive().required('Mindestens 1 Stück erforderlich'),
        // .min(0) statt .positive(): 0 ist erlaubt -- das ist die kostenlose Pro-Bono-Ausleihe
        hourly_rate: number().min(0, 'Darf nicht negativ sein').required('Bitte Preis angeben (0 für kostenlos)'),
        daily_rate: number().min(0, 'Darf nicht negativ sein').required('Bitte Preis angeben (0 für kostenlos)'),
        weekly_rate: number().min(0, 'Darf nicht negativ sein').required('Bitte Preis angeben (0 für kostenlos)'),
        promo_rate: number().min(0, 'Darf nicht negativ sein').required('Bitte Preis angeben (0 für kostenlos)'),
    })

  useEffect(() => {
      // setFieldValue statt setValues: setValues ERSETZT das komplette values-Objekt
      // statt nur ein Feld zu mergen -- damit gingen bisher ALLE Default-Werte
      // (country, availability, delivery, availability_type, condition_grade, ...)
      // verloren, sobald currentUser geladen war, und jede Anzeige (nicht nur
      // Gesuche) crashte beim Absenden mit KeyError: 'country' auf dem Server.
      if (role === 'owner' && currentUser.id){
          formik.setFieldValue('owner_id', currentUser.id)
      } else if (role === 'user' && currentUser.id) {
          // Shadow-Owner erstellen/abrufen damit User Equipment listen kann
          fetch(`${apiUrl}user/become_owner`, {
              method: "POST",
              headers: {
                  "Content-Type": "application/json",
                  "X-CSRF-TOKEN": getCookie('csrf_access_token')
              },
              credentials: 'include',
              body: JSON.stringify({ user_id: currentUser.id })
          })
          .then(r => r.json())
          .then(data => {
              if (data.owner_id) {
                  formik.setFieldValue('owner_id', data.owner_id)
              }
          })
          .catch(err => console.error('Shadow-Owner Fehler:', err));
      }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur bei Personenwechsel; formik aendert sich bei jeder Eingabe (als Abhaengigkeit: Endlosschleife)
    }, [currentUser])

    const [confirmDialog, ask] = useConfirm()
    const formik = useFormik({
        initialValues: {
            name: '',
            type: '',
            make: '',
            model: '',
            country:'Deutschland',
            state:'',
            city:'',
            postal_code: '',
            address:'',
            address_line_2:'',
            availability: 'yes',
            availability_type: '',   // keine Vorauswahl (Pflicht bei Equipment-Angeboten, s. formSchema)
            who_may_request: 'all',
            delivery: 'False',
            totalQuantity: '1',
            availableQuantity: '1',
            owner_id: '',
            equipment_image: '',
            description: '',
            imageURL: '',
            hourly_rate : '',
            daily_rate : '',
            weekly_rate : '',
            promo_rate : '',
            listing_type: 'equipment',
            intent: 'offer',
            sub_type: '',
            purchase_price: '',
            purchase_year: '',
            condition_grade: 'B',
            serial_number: '',
            place_details: {},
        },
        validationSchema: formSchema,
        onSubmit: async (values) => {
            // Ungewöhnlich viele Stück für den Wert? Einmal nachfragen (utils/rentalPolicy.js)
            if ((values.listing_type || 'equipment') === 'equipment') {
                const unusual = unusualListingText({ name: values.name, unitValue: values.purchase_price, quantity: values.totalQuantity })
                if (unusual && !(await ask({ title: 'Stimmt die Anzahl?', text: unusual, confirmLabel: 'Ja, so viele habe ich' }))) return
            }
            // Nacheinander mit await (B6 2026-10-21): vorher lief alles in verschachtelten .then ohne Ende -- das Formular
            // blieb nach dem Anlegen offen (nochmal klicken = zweite Anzeige), ein Server-Fehler legte die Seite lahm
            // (Objekt statt Text angezeigt) und ein Fehler beim Preis blieb unbemerkt.
            setError(null)
            const send = (path, body, method = 'POST') => apiRequest(apiUrl, path, method, body)
            const created = await send('equipment', { ...values, kit_contents: textToKit(kitText), ...(orgId ? { org_id: Number(orgId), org_visibility: orgVisibility } : {}) })
            if (!created.ok) {
                setError(errorText(created.data, 'Die Anzeige konnte nicht gespeichert werden.'))
                errorBoxRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                return
            }
            const equipment = created.data.equipment
            addEquipment?.(equipment)
            // Beim Einstellen dokumentierte Schäden und weitere Bilder (2.-5.) brauchen die neue Nummer
            if (draftDamages.length && values.intent !== 'request') {
                const failed = await postDraftDamages(apiUrl, equipment.id, draftDamages)
                if (failed) toast.warn(`${failed} Schaden-Eintrag/Einträge konnten nicht gespeichert werden. Trag sie bitte in der Anzeige nach.`, { autoClose: 6000 })
            }
            for (const image_url of extraImages) await send(`equipment/${equipment.id}/images`, { image_url })
            const price = await send('equipment/price', {
                equipment_id: equipment.id, hourly_rate: values.hourly_rate, daily_rate: values.daily_rate,
                weekly_rate: values.weekly_rate, promo_rate: values.promo_rate,
            })
            if (!price.ok) toast.warn(`Anzeige gespeichert, aber der Preis nicht: ${errorText(price.data)} Bitte unter „Bearbeiten“ nachtragen.`, { autoClose: 8000 })
            if (featureEquipment === true) await send(`equipment/${equipment.id}/pin`, {})   // im Profil ganz oben
            toast.success(`🎬 „${equipment.name}“ ist online!`, { autoClose: 2500 })
            checkSession()
            navigate(`/equipment/${equipment.id}`)
        }
    })

    // Nach einem Sende-Versuch mit Fehlern zur Fehlerliste springen (2026-10-17): die Liste steht oben, der
    // Knopf unten -- auf dem Handy sah man nach dem Tippen gar nichts passieren.
    const errorBoxRef = useRef(null)
    useEffect(() => {
        if (formik.submitCount > 0 && Object.keys(formik.errors).length > 0) {
            errorBoxRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
        }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- nur bei einem neuen Sende-Versuch
    }, [formik.submitCount])

    // "Anzeige duplizieren" (Nutzerfeedback 2026-09-29, von ProductDisplay.jsx aus):
    // uebernimmt die Werte einer bestehenden eigenen Anzeige als Ausgangspunkt fuer
    // eine neue -- einmalig beim Laden, nicht bei jedem Re-Render (sonst wuerde jede
    // eigene Tastatureingabe wieder ueberschrieben).
    // "+" -> "Gesuch aufgeben" (Tab-Leiste, 2026-10-19): Gesuch direkt vorwaehlen
    useEffect(() => {
        if (location.state?.intent === 'request') handleIntentChange('request')
    // eslint-disable-next-line react-hooks/exhaustive-deps -- einmalig beim Oeffnen
    }, [])

    useEffect(() => {
        const dup = location.state?.duplicateFrom
        if (!dup) return
        formik.setValues({
            ...formik.values,
            name: dup.name ? `${dup.name} (Kopie)` : '',
            type: dup.type || '',
            sub_type: dup.sub_type || '',
            make: dup.make || '',
            model: dup.model || '',
            country: dup.country || 'Deutschland',
            state: dup.state || '',
            city: dup.city || '',
            postal_code: dup.postal_code || '',
            address: dup.address || '',
            address_line_2: dup.address_line_2 || '',
            equipment_image: dup.equipment_image || '',
            description: dup.description || '',
            listing_type: dup.listing_type || 'equipment',
            intent: dup.intent || 'offer',
            purchase_price: dup.purchase_price || '',
            purchase_year: dup.purchase_year || '',
            condition_grade: dup.condition_grade || 'B',
            serial_number: '',   // Vorlage: jedes Gerät hat seine eigene Nummer
            availability_type: ['freely_rentable', 'with_owner'].includes(dup.availability_type) ? dup.availability_type
                : (isPlaceType(dup.listing_type) ? 'freely_rentable' : ''),
            who_may_request: ['all', 'verified', 'known'].includes(dup.who_may_request) ? dup.who_may_request : 'all',
            hourly_rate: (dup.equipment_price?.[0]?.hourly_rate || 0) / 100,
            daily_rate: (dup.equipment_price?.[0]?.daily_rate || 0) / 100,
            weekly_rate: (dup.equipment_price?.[0]?.weekly_rate || 0) / 100,
            promo_rate: (dup.equipment_price?.[0]?.promo_rate || 0) / 100,
        })
        if (dup.images?.length) {
            setExtraImages(dup.images.map(img => img.imageURL))
        }
        toast.success('Anzeige als Vorlage übernommen — bitte prüfen und anpassen.')
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])

    // Equipment-Bilder auf den eigenen Server hochladen -- bis zu MAX_IMAGES Stueck
    // (Nutzerfeedback 2026-09-29: vorher nur EIN Bild moeglich). Das erste landet
    // weiterhin in equipment_image (Titelbild, wird an vielen Stellen wie
    // ProductCard.jsx gelesen), alle weiteren in extraImages -- werden erst NACH dem
    // Anlegen der Anzeige als eigene EquipmentImage-Zeilen nachgereicht (siehe
    // onSubmit), weil sie eine equipment_id brauchen, die es vorher noch nicht gibt.
    const handleEquipmentImageUpload = async (e) => {
      const files = Array.from(e.target.files || [])
      if (!files.length) return
      const usedSlots = (formik.values.equipment_image ? 1 : 0) + extraImages.length
      const freeSlots = MAX_IMAGES - usedSlots
      if (freeSlots <= 0) {
        toast.warn(`Maximal ${MAX_IMAGES} Bilder pro Anzeige`)
        e.target.value = ''
        return
      }
      const toUpload = files.slice(0, freeSlots)
      if (files.length > toUpload.length) {
        toast.warn(`Nur die ersten ${toUpload.length} von ${files.length} Bildern passen noch (max. ${MAX_IMAGES}).`)
      }
      setImageUploading(true)
      // Lokale Kopie statt formik.values.equipment_image im Loop zu lesen -- State-
      // Updates sind async, beim schnellen Hintereinander-Hochladen mehrerer Bilder
      // wuerden sonst ALLE Bilder das leere equipment_image sehen und ums Titelbild
      // konkurrieren statt korrekt aufzuteilen.
      let coverFilled = !!formik.values.equipment_image
      try {
        for (const file of toUpload) {
          const url = await uploadImage(apiUrl, file, 'equipment')
          if (!coverFilled) {
            formik.setFieldValue('equipment_image', url)
            coverFilled = true
          } else {
            setExtraImages(prev => [...prev, url])
          }
        }
        toast.success(toUpload.length > 1 ? `${toUpload.length} Bilder hochgeladen` : 'Bild hochgeladen')
      } catch (err) {
        toast.error(err.message || 'Fehler beim Hochladen')
      }
      setImageUploading(false)
      e.target.value = ''
    }

    const handleToggleFreeListing = (e) => {
      const checked = e.target.checked
      setIsFreeListing(checked)
      if (checked) {
        formik.setFieldValue('hourly_rate', 0)
        formik.setFieldValue('daily_rate', 0)
        formik.setFieldValue('weekly_rate', 0)
        formik.setFieldValue('promo_rate', 0)
      }
    }

    // Gesuch = "ich suche X" statt "ich biete X an". Technisch dieselbe Equipment-
    // Zeile (siehe models.py), nur ohne Preis/Verfügbarkeit -- die Felder dafür
    // bleiben also ausgeblendet, aber Preise auf 0 gesetzt, damit die Validierung
    // (die einen Preis verlangt, und sei es 0) trotzdem durchläuft.
    const handleIntentChange = (intent) => {
      formik.setFieldValue('intent', intent)
      // Verleih-Wahl nur bei Equipment-Angeboten; Gesuche brauchen nur einen gueltigen Standardwert (2026-11-07)
      if (intent === 'request') formik.setFieldValue('availability_type', 'freely_rentable')
      else if (formik.values.listing_type === 'equipment' && formik.values.intent === 'request') formik.setFieldValue('availability_type', '')
      if (intent === 'request') {
        setIsFreeListing(true)
        formik.setFieldValue('hourly_rate', 0)
        formik.setFieldValue('daily_rate', 0)
        formik.setFieldValue('weekly_rate', 0)
        formik.setFieldValue('promo_rate', 0)
        // Verfügbarkeit-Feld ist bei einem Gesuch ausgeblendet -- Pflichtwert trotzdem setzen
        formik.setFieldValue('totalQuantity', 1)
        formik.setFieldValue('availableQuantity', 1)
      }
    }

    // „Ich bringe es selbst mit“ (28.11.2026): keine Leihe -> Wert, Seriennummer, Lieferung und Preise entfallen (dienen nur dem Verleih).
    const bring = formik.values.intent === 'offer' && formik.values.listing_type === 'equipment' && formik.values.availability_type === 'with_owner'

    let ownerView =
    <div className="min-h-screen bg-fp-dark py-8 sm:py-12">
      <div className="mx-auto max-w-2xl px-4 md:px-8">

        {/* Header */}
        <div className="mb-10 text-center">
          <h1 className="mb-4 text-3xl font-bold text-fp-silver flex items-center justify-center gap-3">
            <Camera className="w-8 h-8 text-fp-amber" />
            Anzeige aufgeben
          </h1>
          <p className="text-fp-silver/70">
            Zeig, was du hast. Du entscheidest, ob du es verleihst oder selbst mitbringst.
          </p>
        </div>

        <form onSubmit={formik.handleSubmit} className="space-y-8">
          {confirmDialog}

          {/* Errors -- erst nach einem Sende-Versuch zeigen (hasSubmitted), nicht
          schon beim ersten Laden des leeren Formulars (gleiches Muster wie in
          UserForm.jsx bei der Registrierung). */}
          {hasSubmitted && (formik.errors && Object.keys(formik.errors).length > 0) && (
            <div ref={errorBoxRef} className="bg-fp-magenta/20 border border-fp-magenta/50 rounded-lg p-4 scroll-mt-20">
              {Object.entries(formik.errors).map(([field, error]) => (
                <p key={field + error} className="text-fp-magenta-50 text-sm">{error}</p>
              ))}
            </div>
          )}
          {error && (
            <div ref={formik.errors && Object.keys(formik.errors).length ? undefined : errorBoxRef} role="alert" className="bg-fp-magenta/20 border border-fp-magenta/50 rounded-lg p-4 scroll-mt-20">
              <p className="text-fp-magenta-50 text-sm">{typeof error === 'string' ? error : errorText(error)}</p>
            </div>
          )}

          {/* Basic Info Section */}
          <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 space-y-4">
            <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2 mb-4">
              <Package className="w-5 h-5" />
              Equipment Details
            </h2>

            <div>
              <label className="mb-2 inline-block text-sm text-fp-silver sm:text-base">
                Was möchtest du tun? *
              </label>
              <div className="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => handleIntentChange('offer')}
                  className={`rounded-lg border p-3 text-left transition-colors ${
                    formik.values.intent === 'offer'
                      ? 'border-fp-cyan bg-fp-cyan/10 text-fp-cyan'
                      : 'border-fp-cyan/30 text-fp-silver hover:bg-fp-dark-100'
                  }`}
                >
                  <div className="font-medium">Ich biete an</div>
                  <div className="text-xs text-fp-silver/60">Equipment, Studio oder Drehort anbieten</div>
                </button>
                <button
                  type="button"
                  onClick={() => handleIntentChange('request')}
                  className={`rounded-lg border p-3 text-left transition-colors ${
                    formik.values.intent === 'request'
                      ? 'border-fp-amber bg-fp-amber/10 text-fp-amber'
                      : 'border-fp-cyan/30 text-fp-silver hover:bg-fp-dark-100'
                  }`}
                >
                  <div className="font-medium">Ich suche (Gesuch)</div>
                  <div className="text-xs text-fp-silver/60">Andere können anbieten oder vorschlagen</div>
                </button>
              </div>
            </div>

            {/* Erste Frage bei Equipment (2026-11-07): verleihen ODER selbst mitbringen. Keine Vorauswahl, damit niemand aus Versehen verleiht. */}
            {formik.values.intent === 'offer' && formik.values.listing_type === 'equipment' && (
              <LendOrBringPicker
                availabilityType={formik.values.availability_type}
                onAvailabilityChange={(value) => {
                  formik.setFieldValue('availability_type', value)
                  // Mitbringen hat keine Preise (Feld versteckt, aber Pflicht im Schema): leere Felder auf 0 wie bei Gesuchen
                  if (value === 'with_owner') ['hourly_rate', 'daily_rate', 'weekly_rate', 'promo_rate'].forEach((f) => { if (formik.values[f] === '') formik.setFieldValue(f, 0) })
                }}
                whoMayRequest={formik.values.who_may_request}
                onWhoChange={(value) => formik.setFieldValue('who_may_request', value)}
                valueEur={formik.values.purchase_price}
              />
            )}

            <InputField formik={formik}
              label="Name *"
              name="name"
              placeholder={formik.values.intent === 'request' ? 'z.B. Suche: Almhütte in Bayern' : 'z.B. Sony A7 III / Altes Fabrikgelände'}
            />

            <div>
              <label className="mb-2 inline-block text-sm text-fp-silver sm:text-base">
                Art der Anzeige *
              </label>
              <select aria-label="Art der Anzeige"
                name="listing_type"
                value={formik.values.listing_type}
                onChange={(e) => {
                  formik.handleChange(e);
                  formik.setFieldValue('type', '');
                  formik.setFieldValue('sub_type', '');
                  // Orte und Gesuche haben einen Standard; bei Equipment wird neu gewählt (2026-11-07)
                  formik.setFieldValue('availability_type', (isPlaceType(e.target.value) || formik.values.intent === 'request') ? 'freely_rentable' : '');
                }}
                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3 text-fp-silver outline-none transition duration-200 focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan"
              >
                <option value="equipment">🎬 Filmequipment</option>
                <option value="studio">🏢 Studio</option>
                <option value="location">📍 Drehort</option>
              </select>
            </div>

            <div>
              <label className="mb-2 inline-block text-sm text-fp-silver sm:text-base">
                Kategorie *
              </label>
              {formik.values.type ? (
                <div className="flex items-center gap-3 p-3 rounded-lg border border-fp-cyan/30 bg-fp-dark-100">
                  <div className="flex-1 min-w-0">
                    <span className="text-fp-cyan text-sm font-medium">{formik.values.type}</span>
                    {formik.values.sub_type && (
                      <span className="text-fp-silver/60 text-sm"> › {formik.values.sub_type}</span>
                    )}
                  </div>
                  <button aria-label="Kategorie zurücksetzen"
                    type="button"
                    onClick={() => { formik.setFieldValue('type', ''); formik.setFieldValue('sub_type', ''); }}
                    className="text-fp-silver/55 hover:text-fp-magenta-50 transition-colors flex-shrink-0"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              ) : (
                <HierarchicalPicker
                  taxonomy={EQUIPMENT_TAXONOMY[formik.values.listing_type] || EQUIPMENT_TAXONOMY.equipment}
                  mode="equipment"
                  onSelect={({ name, category }) => {
                    formik.setFieldValue('type', category);
                    formik.setFieldValue('sub_type', name);
                  }}
                  placeholder="Kategorie wählen..."
                />
              )}
            </div>

            {/* Hersteller/Modell nur für Equipment -- bei Drehorten/Studios unpassend (2026-10-06) */}
            {!isPlaceType(formik.values.listing_type) && (
            <div className="grid grid-cols-2 gap-4">
              <InputField formik={formik} label="Hersteller" name="make" placeholder="z.B. Sony" />
              <InputField formik={formik} label="Modell" name="model" placeholder="z.B. A7 III" />
            </div>
            )}

            <div>
              <label className="mb-2 inline-block text-sm text-fp-silver sm:text-base">
                Beschreibung
              </label>
              <textarea aria-label="Beschreibung"
                name="description"
                value={formik.values.description}
                onChange={formik.handleChange}
                rows={4}
                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition duration-200 focus:border-fp-cyan focus:ring-1 focus:ring-fp-cyan"
                placeholder="Beschreibe dein Equipment, Zustand, Zubehör..."
              />
            </div>

            {/* Bild-Upload (statt externer URL) -- landet auf dem eigenen Server.
                Bis zu MAX_IMAGES Bilder, Mehrfachauswahl in einem Dialog moeglich. */}
            <div>
              <label className="mb-2 inline-block text-sm text-fp-silver sm:text-base">
                Bilder ({(formik.values.equipment_image ? 1 : 0) + extraImages.length}/{MAX_IMAGES})
              </label>
              <div className="flex flex-wrap items-center gap-3">
                <div className="w-24 h-24 rounded-lg overflow-hidden bg-fp-dark-100 border border-fp-cyan/20 flex items-center justify-center flex-shrink-0 relative">
                  {formik.values.equipment_image ? (
                    <>
                      <img {...imgProps(formik.values.equipment_image, SIZES.thumb)} alt="" className="w-full h-full object-cover" />
                      <button
                        type="button"
                        onClick={() => formik.setFieldValue('equipment_image', '')}
                        className="absolute top-1 right-1 bg-fp-dark/80 rounded-full p-0.5 text-fp-silver hover:text-fp-magenta-50"
                        title="Titelbild entfernen"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    </>
                  ) : (
                    <Camera className="w-8 h-8 text-fp-silver/30" />
                  )}
                </div>
                {extraImages.map((url, i) => (
                  <div key={url + i} className="w-24 h-24 rounded-lg overflow-hidden bg-fp-dark-100 border border-fp-cyan/20 flex-shrink-0 relative">
                    <img {...imgProps(url, SIZES.thumb)} alt="" className="w-full h-full object-cover" />
                    <button
                      type="button"
                      onClick={() => setExtraImages(prev => prev.filter((_, idx) => idx !== i))}
                      className="absolute top-1 right-1 bg-fp-dark/80 rounded-full p-0.5 text-fp-silver hover:text-fp-magenta-50"
                      title="Bild entfernen"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
                {(formik.values.equipment_image ? 1 : 0) + extraImages.length < MAX_IMAGES && (
                  <label className={`w-24 h-24 rounded-lg border border-dashed flex flex-col items-center justify-center text-center gap-1 cursor-pointer transition-colors ${imageUploading ? 'opacity-50 pointer-events-none' : 'border-fp-cyan/40 hover:bg-fp-cyan/5'}`}>
                    <Camera className="w-5 h-5 text-fp-cyan" />
                    <span className="text-[11px] text-fp-cyan px-1">{imageUploading ? 'Lädt…' : 'Hinzufügen'}</span>
                    <input type="file" accept="image/*" multiple onChange={handleEquipmentImageUpload} disabled={imageUploading} className="hidden" />
                  </label>
                )}
              </div>
              <p className="text-xs text-fp-silver/55 mt-2">JPG, PNG, GIF oder WebP · max. 8 MB pro Bild · bis zu {MAX_IMAGES} Bilder, erstes Bild ist das Titelbild</p>
            </div>
          </div>

          {/* Angaben zum Ort -- statt Wert/Stückzahl (2026-10-06) */}
          {isPlaceType(formik.values.listing_type) && (
          <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 space-y-4">
            <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2 mb-1">
              <MapPin className="w-5 h-5" />
              {formik.values.listing_type === 'studio' ? 'Angaben zum Studio' : 'Angaben zum Drehort'}
            </h2>
            <p className="text-xs text-fp-silver/60 mb-2">Alles optional – je mehr, desto weniger Rückfragen.</p>
            <PlaceDetailsFields listingType={formik.values.listing_type} value={formik.values.place_details}
              onChange={(next) => formik.setFieldValue('place_details', next)} />
          </div>
          )}

          {/* Wert-Angaben (frueher "Versicherungswert" -- irrefuehrend, es gibt keine Versicherung; 2026-10-15) */}
          {!isPlaceType(formik.values.listing_type) && (
          <MobileSection title={bring ? 'Zustand' : 'Wert des Equipments'} summary={bring ? formik.values.condition_grade : formik.values.purchase_price ? `${formik.values.purchase_price} € · Wertklasse` : 'optional · für die Wertklasse'} className="">
          <div className="bg-fp-dark-50 border border-fp-amber/20 rounded-xl p-4 md:p-6 space-y-4">
            <h2 className="hidden md:flex text-lg font-semibold text-fp-amber items-center gap-2 mb-1">
              {!bring && <Euro className="w-5 h-5" />}
              {bring ? 'Zustand' : 'Wert des Equipments'}
            </h2>
            {!bring && (<>
            <p className="text-xs text-fp-silver/60 mb-4">
              Optional — daraus berechnen wir die Wertklasse (T1–T4). Das ist keine Versicherung.
            </p>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="mb-2 inline-block text-sm text-fp-silver">Kaufpreis (€)</label>
                <input aria-label="Kaufpreis (€)"
                  type="number"
                  name="purchase_price"
                  value={formik.values.purchase_price}
                  onChange={formik.handleChange}
                  min="0"
                  step="0.01"
                  placeholder="z.B. 2500"
                  className="w-full rounded-lg border border-fp-amber/30 bg-fp-dark-100 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition duration-200 focus:border-fp-amber focus:ring-1 focus:ring-fp-amber"
                />
              </div>
              <div>
                <label className="mb-2 inline-block text-sm text-fp-silver">Kaufjahr</label>
                <select aria-label="Kaufjahr"
                  name="purchase_year"
                  value={formik.values.purchase_year}
                  onChange={formik.handleChange}
                  className="w-full rounded-lg border border-fp-amber/30 bg-fp-dark-100 px-4 py-3 text-fp-silver outline-none transition duration-200 focus:border-fp-amber focus:ring-1 focus:ring-fp-amber"
                >
                  <option value="">Jahr wählen...</option>
                  {Array.from({ length: 35 }, (_, i) => new Date().getFullYear() - i).map(y => (
                    <option key={y} value={y}>{y}</option>
                  ))}
                </select>
              </div>
            </div>
            </>)}

            <div>
              <label className="mb-2 inline-block text-sm text-fp-silver">Zustand</label>
              <select aria-label="Zustand"
                name="condition_grade"
                value={formik.values.condition_grade}
                onChange={formik.handleChange}
                className="w-full rounded-lg border border-fp-amber/30 bg-fp-dark-100 px-4 py-3 text-fp-silver outline-none transition duration-200 focus:border-fp-amber focus:ring-1 focus:ring-fp-amber"
              >
                <option value="A+">A+ — Neuwertig (unbenutzt, Originalverpackung)</option>
                <option value="A">A — Sehr gut (1-3x benutzt, kein Verschleiß)</option>
                <option value="B">B — Gut (regelmäßig benutzt, minimale Kratzer)</option>
                <option value="C">C — Akzeptabel (sichtbarer Verschleiß, funktionsfähig)</option>
                <option value="D">D — Defekt / Für Teile (nicht voll funktionsfähig)</option>
              </select>
            </div>

            {!bring && (
            <div>
              <label className="mb-2 inline-block text-sm text-fp-silver">Seriennummer <span className="text-fp-silver/60">(optional)</span></label>
              <input aria-label="Seriennummer (optional)"
                type="text"
                name="serial_number"
                value={formik.values.serial_number}
                onChange={formik.handleChange}
                maxLength={120}
                autoComplete="off"
                placeholder="z. B. 0123456789"
                className="w-full rounded-lg border border-fp-amber/30 bg-fp-dark-100 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition duration-200 focus:border-fp-amber focus:ring-1 focus:ring-fp-amber"
              />
              <p className="mt-1 text-xs text-fp-silver/60">Optional. Wird verschlüsselt gespeichert; nur du und Personen, deren Anfrage du angenommen hast, sehen sie. Hilft, das Gerät bei Übergabe und Schäden eindeutig zu erkennen.</p>
            </div>
            )}
          </div>
          </MobileSection>
          )}

          {myOrgs.length > 0 && (
            <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 space-y-2">
              <label className="block text-sm text-fp-silver">Einstellen für
                <select value={orgId} onChange={(e) => setOrgId(e.target.value)} className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan">
                  <option value="">Mich selbst</option>
                  {myOrgs.map(o => <option key={o.id} value={o.id}>{o.name} (Institution)</option>)}
                </select>
              </label>
              {orgId && (
                <label className="block text-sm text-fp-silver">Wer sieht die Anzeige?
                  <select value={orgVisibility} onChange={(e) => setOrgVisibility(e.target.value)} className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan">
                    <option value="internal">Nur Mitglieder der Institution</option>
                    <option value="public">Alle (öffentlich)</option>
                  </select>
                </label>
              )}
            </div>
          )}

          {/* Set/Kit (2026-10-06): mehrere Teile als EINE Anzeige */}
          {formik.values.intent !== 'request' && !isPlaceType(formik.values.listing_type) && (
            <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6">
              <KitContentsEditor value={kitText} onChange={setKitText} />
            </div>
          )}

          {/* Vorhandene Schäden (2026-10-06, Vorbild MILES) -- eigener Abschnitt, bewusst ermutigend */}
          {formik.values.intent !== 'request' && formik.values.listing_type !== 'location' && (
            <DraftDamages value={draftDamages} onChange={setDraftDamages} quantity={Number(formik.values.totalQuantity) || 1} bring={bring} />
          )}

          {/* Location Section */}
          <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 space-y-4">
            <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2 mb-4">
              <MapPin className="w-5 h-5" />
              Standort
            </h2>

            <AddressFields formik={formik} streetPlaceholder={bring ? "" : undefined} />
          </div>

          {/* Availability Section -- bei einem Gesuch irrelevant (kein eigener Bestand) */}
          {formik.values.intent !== 'request' && (
          <MobileSection title="Verfügbarkeit" summary={`${formik.values.totalQuantity || 1} Stück · ${formik.values.availability === 'no' ? 'gerade nicht verfügbar' : 'verfügbar'}`} defaultOpen={Boolean(hasSubmitted && (formik.errors.totalQuantity || formik.errors.availableQuantity))} className="">
          <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 space-y-4">
            <h2 className="ck-pixelschrift hidden md:flex text-lg font-semibold text-fp-cyan items-center gap-2 mb-4">
              Verfügbarkeit
            </h2>

            {/* 2026-09-27: vorher waren Gesamtanzahl/Verfuegbar IMMER frei editierbar,
                auch fuer Anzeigen mit nur einem Stueck -- dadurch tauchte z.B. beim
                Anfragen ueberall ein Mengen-Waehler auf, obwohl es nur 1 Stueck gibt.
                Jetzt muss man explizit angeben, dass man mehrere Stueck hat. */}
            {!isPlaceType(formik.values.listing_type) && (<>
            <label className="flex items-center gap-3 cursor-pointer">
              <input
                type="checkbox"
                checked={hasMultipleUnits}
                onChange={(e) => {
                  const checked = e.target.checked
                  setHasMultipleUnits(checked)
                  if (!checked) {
                    formik.setFieldValue('totalQuantity', 1)
                    formik.setFieldValue('availableQuantity', 1)
                  }
                }}
                className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-fp-cyan focus:ring-2"
              />
              <span className="text-fp-silver text-sm">Ich habe mehrere Stück davon</span>
            </label>

            {hasMultipleUnits ? (
              <div className="grid grid-cols-2 gap-4">
                <InputField formik={formik} label="Gesamtanzahl" name="totalQuantity" type="number" min="1" />
                <InputField formik={formik} label="Verfügbar" name="availableQuantity" type="number" min="0" />
              </div>
            ) : (
              <p className="text-fp-silver/60 text-sm">1 Stück verfügbar</p>
            )}
            </>)}

            <div className="flex gap-8">
              <div>
                <label className="mb-2 block text-sm text-fp-silver">Sofort verfügbar?</label>
                <div className="flex gap-4">
                  <label className="flex items-center gap-2 text-fp-silver cursor-pointer">
                    <input
                      type="radio"
                      name="availability"
                      value="yes"
                      checked={formik.values.availability === 'yes'}
                      onChange={formik.handleChange}
                      className="accent-fp-cyan"
                    />
                    Ja
                  </label>
                  <label className="flex items-center gap-2 text-fp-silver cursor-pointer">
                    <input
                      type="radio"
                      name="availability"
                      value="no"
                      checked={formik.values.availability === 'no'}
                      onChange={formik.handleChange}
                      className="accent-fp-cyan"
                    />
                    Nein
                  </label>
                </div>
              </div>

              {!isPlaceType(formik.values.listing_type) && !bring && (
              <div>
                <label className="mb-2 block text-sm text-fp-silver">Lieferung möglich?</label>
                <div className="flex gap-4">
                  <label className="flex items-center gap-2 text-fp-silver cursor-pointer">
                    <input
                      type="radio"
                      name="delivery"
                      value="True"
                      checked={formik.values.delivery === 'True'}
                      onChange={formik.handleChange}
                      className="accent-fp-cyan"
                    />
                    Ja
                  </label>
                  <label className="flex items-center gap-2 text-fp-silver cursor-pointer">
                    <input
                      type="radio"
                      name="delivery"
                      value="False"
                      checked={formik.values.delivery === 'False'}
                      onChange={formik.handleChange}
                      className="accent-fp-cyan"
                    />
                    Nein
                  </label>
                </div>
              </div>
              )}
            </div>

            {/* Verfügbarkeitstyp NUR für Studios/Drehorte (Schlüsselübergabe vs. ich bin vor Ort); bei Equipment stehen die Karten ganz oben (2026-11-07) */}
            {isPlaceType(formik.values.listing_type) && (
            <div className="pt-4 border-t border-fp-cyan/20">
              <label className="mb-3 block text-sm text-fp-silver font-medium">
                {isPlaceType(formik.values.listing_type) ? 'Bist du beim Dreh dabei?' : 'Wie kann das Equipment genutzt werden?'}
              </label>
              <div className="space-y-3">
                <label className="flex items-start gap-3 p-3 rounded-lg border border-fp-cyan/30 cursor-pointer hover:bg-fp-dark-100 transition-colors">
                  <input
                    type="radio"
                    name="availability_type"
                    value="freely_rentable"
                    checked={formik.values.availability_type === 'freely_rentable'}
                    onChange={formik.handleChange}
                    className="accent-fp-cyan mt-1"
                  />
                  <div className="flex-1">
                    <div className="flex items-center gap-2 text-fp-silver font-medium mb-1">
                      <Package className="w-4 h-4 text-fp-cyan" />
                      {isPlaceType(formik.values.listing_type) ? 'Schlüsselübergabe' : 'Frei verleihbar'}
                    </div>
                    <p className="text-sm text-fp-silver/60">
                      {isPlaceType(formik.values.listing_type) ? 'Die Crew nutzt den Ort ohne mich (Schlüssel/Zugang wird übergeben)' : 'Andere können das Equipment selbstständig ausleihen und nutzen'}
                    </p>
                  </div>
                </label>
                <label className="flex items-start gap-3 p-3 rounded-lg border border-fp-amber/30 cursor-pointer hover:bg-fp-dark-100 transition-colors">
                  <input
                    type="radio"
                    name="availability_type"
                    value="with_owner"
                    checked={formik.values.availability_type === 'with_owner'}
                    onChange={formik.handleChange}
                    className="accent-fp-amber mt-1"
                  />
                  <div className="flex-1">
                    <div className="flex items-center gap-2 text-fp-silver font-medium mb-1">
                      <UserCheck className="w-4 h-4 text-fp-amber" />
                      {isPlaceType(formik.values.listing_type) ? 'Ich bin vor Ort' : 'Nur mit mir'}
                    </div>
                    <p className="text-sm text-fp-silver/60">
                      {isPlaceType(formik.values.listing_type) ? 'Ich bin beim Dreh da und öffne/betreue den Ort' : 'Ich nehme das Equipment gerne zu Drehs mit, denen ich zusage'}
                    </p>
                  </div>
                </label>
              </div>
            </div>
            )}
          </div>
          </MobileSection>
          )}

          {/* Pricing Section -- bei einem Gesuch und beim Mitbringen irrelevant (kein Verleih), Preise bleiben, wie sie sind */}
          {formik.values.intent !== 'request' && !bring && (
          <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6 space-y-4">
            <h2 className="text-lg font-semibold text-fp-cyan flex items-center gap-2 mb-4">
              <Euro className="w-5 h-5" />
              Preise
            </h2>

            <label className="flex items-start gap-3 rounded-lg border border-fp-amber/30 bg-fp-amber/10 p-4 cursor-pointer">
              <input
                type="checkbox"
                checked={isFreeListing}
                onChange={handleToggleFreeListing}
                className="mt-1 h-4 w-4"
              />
              <span className="text-sm text-fp-silver">
                <span className="font-semibold text-fp-amber">Kostenlos verleihen</span><br />
                Eine Kaution könnt ihr trotzdem vereinbaren.
              </span>
            </label>

            <div className="grid grid-cols-2 gap-4">
              <InputField formik={formik} label="Stunde (€)" name="hourly_rate" type="number" step="0.01" placeholder="0.00" disabled={isFreeListing} />
              <InputField formik={formik} label="Tag (€)" name="daily_rate" type="number" step="0.01" placeholder="0.00" disabled={isFreeListing} />
              <InputField formik={formik} label="Woche (€)" name="weekly_rate" type="number" step="0.01" placeholder="0.00" disabled={isFreeListing} />
              <InputField formik={formik} label="Promo (€)" name="promo_rate" type="number" step="0.01" placeholder="0.00" disabled={isFreeListing} />
            </div>

            {/* Betreiber-Entscheidung 2026-09-29: CrewKit wickelt noch keine Zahlung
                ab (Stripe nicht konfiguriert) -- wer einen Preis eintraegt, soll das
                klar wissen, statt sich auf eine Kartenzahlung ueber die Plattform zu
                verlassen. */}
            {!isFreeListing && (
              <p className="text-xs text-fp-silver/60 bg-fp-dark-100 border border-fp-cyan/10 rounded-lg px-3 py-2">
                CrewKit wickelt keine Zahlung ab. Die Bezahlung klärst du direkt mit der Mieter:in.
              </p>
            )}
          </div>
          )}

          {/* Hervorheben = im eigenen Profil ganz oben anheften (eine je Profil, wie „Creator's Pick“; 2026-10-22).
              Vorher „Featured Equipment“ aus EquipMe ohne sichtbare Wirkung. */}
          <MobileSection title="Hervorheben" summary="optional" className="">
          <div className="bg-fp-dark-50 border border-fp-cyan/20 rounded-xl p-4 md:p-6">
            <label className="flex items-start gap-2 cursor-pointer text-fp-silver">
              <input type="checkbox" className="mt-1 h-4 w-4 accent-fp-cyan" checked={featureEquipment === true}
                onChange={(e) => setFeatureEquipment(e.target.checked)} />
              <span><strong>📌 In meinem Profil ganz oben anheften</strong>
                <span className="block text-xs text-fp-silver/60">Eine Anzeige je Profil. In Entdecken kannst du die Anzeige später einmal pro Woche hochschieben.</span></span>
            </label>
          </div>
          </MobileSection>


          {/* Submit */}
          {/* Handy (2026-10-17): Knoepfe untereinander, "Veroeffentlichen" oben -- vorher ragte die Zeile 40 px ueber den Rand */}
          <div className="flex flex-col-reverse gap-3 pt-4 sm:flex-row sm:items-center sm:justify-between">
            <span className="text-sm text-fp-silver/60">* Pflichtfelder</span>
            <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center">
              {/* Nutzerfeedback 2026-09-30: fehlte komplett -- z.B. nach "Duplizieren"
                  landet man hier vorausgefuellt, wollte den Klon dann aber doch nicht
                  anlegen. navigate(-1) statt fest verdrahtetem Ziel, damit's unabhaengig
                  davon passt, von wo man hierher kam. */}
              <button
                type="button"
                onClick={() => navigate(-1)}
                className="px-6 py-3 text-fp-silver/70 hover:text-fp-silver border border-fp-cyan/20 hover:border-fp-cyan/40 rounded-lg transition-colors"
              >
                Abbrechen
              </button>
              <button
                type="submit"
                onClick={() => setHasSubmitted(true)}
                disabled={formik.isSubmitting || imageUploading}
                className="px-8 py-3 bg-fp-amber text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white hover:shadow-[0_0_15px_rgba(255,0,110,0.5)] transition-all duration-300 disabled:opacity-50 disabled:cursor-wait"
              >
                {formik.isSubmitting ? 'Wird gespeichert …' : imageUploading ? 'Bild lädt …' : 'Anzeige veröffentlichen'}
              </button>
            </div>
          </div>
        </form>

      </div>
    </div>

  let notOwnerView =
  <div className="min-h-screen bg-fp-dark flex items-center justify-center">
    <div className="text-center p-8 bg-fp-dark-50 border border-fp-cyan/20 rounded-xl max-w-md">
      <PixelBild name="kamera" scale={5} className="mb-4" klassik={<Camera className="w-16 h-16 text-fp-cyan/30 mx-auto mb-4" />} />
      <h2 className="ck-pixelschrift text-xl font-semibold text-fp-silver mb-2">Zugriff eingeschränkt</h2>
      <p className="text-fp-silver/70 mb-4">
        Du musst als Anbieter registriert sein, um Equipment einzustellen.
      </p>
      <button
        onClick={() => navigate('/login', { state: loginState() })}
        className="px-6 py-2 bg-fp-cyan text-fp-dark font-semibold rounded-lg hover:bg-fp-magenta-200 hover:text-white transition-all"
      >
        Anmelden
      </button>
    </div>
  </div>


    return (
        <>
        { (role === "owner" || (role === "user" && currentUser?.id)) ? ownerView : notOwnerView}
        </>
    )
}

export default ProductForm;
