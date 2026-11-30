import React from "react";
import { KitContentsEditor, kitToText, textToKit } from '../components/ListingExtras';
import { useContext, useState, useEffect } from 'react'
import { useNavigate, useLocation, useParams } from "react-router";
import {useFormik} from "formik"
import { object, string, number} from 'yup'
import ApiUrlContext from "../Api";
import { UserSessionContext } from "../UserComponents/SessionContext";
import {toast} from 'react-toastify'
import { useConfirm } from '../components/ConfirmDialog'
import { unusualListingText } from '../utils/rentalPolicy'
import { X, Camera } from 'lucide-react';
import HierarchicalPicker from '../components/HierarchicalPicker';
import { EQUIPMENT_TAXONOMY } from '../data/equipmentTaxonomy';
import { uploadImage } from "../CloudComponents/uploadImage";
import AddressFields from '../components/AddressFields';
import AddressSyncPrompt from '../components/AddressSyncPrompt';
import BlockedDatesManager from '../components/BlockedDatesManager';
import { isPlaceType, PlaceDetailsFields } from '../components/PlaceDetails';
import DiscountRulesManager from '../components/DiscountRulesManager';
import LendOrBringPicker from './LendOrBringPicker';
import { apiRequest, errorText, getCookie } from '../utils/apiRequest';
import { imgProps, SIZES } from '../utils/images';

function ProductEditForm(){

    const [featureEquipment, setFeatureEquipment] = useState(null)
    const [isFreeListing, setIsFreeListing] = useState(false)
    const [hasSubmitted, setHasSubmitted] = useState(false)
    const [error, setError] = useState()
    const [equipmentData, setEquipmentData] = useState(null)
    const [dataLoading, setDataLoading] = useState(true)
    const navigate = useNavigate()
    const location = useLocation()
    const { id } = useParams()
    const apiUrl = useContext(ApiUrlContext)
    const { currentUser, checkSession } = UserSessionContext()
    const [toggleDelete, setToggleDelete] = useState(false)
    const [showAddressSync, setShowAddressSync] = useState(false)
    const [imageUploading, setImageUploading] = useState(false)
    // Zusaetzliche Bilder (2.-5.): {id, url}. id gesetzt = existiert schon als
    // EquipmentImage in der DB (siehe extraImagesLoaded unten), id === null = gerade
    // erst hochgeladen, wird erst beim Speichern per POST nachgereicht. Entfernte
    // bestehende Bilder landen in removedImageIds, werden beim Speichern per DELETE
    // entfernt -- alles erst beim tatsaechlichen Speichern synchronisiert, nicht
    // sofort bei jedem Klick (gleiches Muster wie equipment_image selbst).
    const [extraImages, setExtraImages] = useState([])
    const [removedImageIds, setRemovedImageIds] = useState([])
    const [extraImagesLoaded, setExtraImagesLoaded] = useState(false)
    const MAX_IMAGES = 5

    // Equipment-Bilder auf den eigenen Server hochladen -- bis zu MAX_IMAGES Stueck,
    // Mehrfachauswahl in einem Dialog moeglich (Nutzerfeedback 2026-09-29).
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
      let coverFilled = !!formik.values.equipment_image
      try {
        for (const file of toUpload) {
          const url = await uploadImage(apiUrl, file, 'equipment')
          if (!coverFilled) {
            formik.setFieldValue('equipment_image', url)
            coverFilled = true
          } else {
            setExtraImages(prev => [...prev, { id: null, url }])
          }
        }
        toast.success(toUpload.length > 1 ? `${toUpload.length} Bilder hochgeladen` : 'Bild hochgeladen')
      } catch (err) {
        toast.error(err.message || 'Fehler beim Hochladen')
      }
      setImageUploading(false)
      e.target.value = ''
    }

    const handleRemoveExtraImage = (img) => {
      setExtraImages(prev => prev.filter(i => i !== img))
      if (img.id != null) {
        setRemovedImageIds(prev => [...prev, img.id])
      }
    }

    // Helper function to get CSRF token from cookies

    // Use navigation state (fast path from ProductDisplay) or self-fetch by ID
    useEffect(() => {
        const stateEquipment = location.state?.oneEquipment
        if (stateEquipment) {
            setEquipmentData(stateEquipment)
            setDataLoading(false)
        } else if (id) {
            // Mit Anmeldung (B6): ohne Cookie kam die GAST-Ansicht -- unveroeffentlicht = "nicht gefunden", verborgene
            // Adresse leer (Speichern haette die echte Adresse geloescht)
            fetch(`${apiUrl}equipment/${id}`, { credentials: 'include' })
                .then(r => r.ok ? r.json() : null)
                .then(data => { setEquipmentData(data); setDataLoading(false) })
                .catch(() => setDataLoading(false))
        }
    }, [apiUrl, id, location.state])

    const oneEquipment = equipmentData || {}

    // Bereits vorhandene Zusatzbilder einmalig als Startzustand uebernehmen, sobald
    // die Equipment-Daten da sind (nicht bei jedem Re-Render, sonst ueberschreibt das
    // gerade lokal Hinzugefuegte/Entfernte wieder).
    useEffect(() => {
        if (!extraImagesLoaded && equipmentData) {
            setExtraImages((equipmentData.images || []).map(img => ({ id: img.id, url: img.imageURL })))
            setExtraImagesLoaded(true)
        }
    }, [equipmentData, extraImagesLoaded])

    const formSchema = object({
        name: string().required('Please enter a name'),
        type: string().required('Bitte wähle eine Kategorie'),
        postal_code: string().required('Bitte gib eine PLZ ein'),
        city: string().required('Bitte gib eine Stadt ein'),
        totalQuantity: number()
        .positive('Total Quantity must be a positive number.')
        .required('Total Quantity is required. You cannot list less than 0 items.'),
        // .min(0) statt .positive(): 0 ist erlaubt -- das ist die kostenlose Pro-Bono-Ausleihe
        hourly_rate: number().min(0, 'Darf nicht negativ sein').required('Bitte Preis angeben (0 für kostenlos)'),
        daily_rate: number().min(0, 'Darf nicht negativ sein').required('Bitte Preis angeben (0 für kostenlos)'),
        weekly_rate: number().min(0, 'Darf nicht negativ sein').required('Bitte Preis angeben (0 für kostenlos)'),
        promo_rate: number().min(0, 'Darf nicht negativ sein').required('Bitte Preis angeben (0 für kostenlos)'),
    })

    const [confirmDialog, ask] = useConfirm()
    // Aktueller Bestand: stock_total vom Server, sonst der NEUESTE Bestands-Eintrag
    // (status[0] war der älteste -- nach einer Änderung stand im Formular der alte Wert)
    const latestStatus = [...(oneEquipment.status || [])].sort((a, b) => (b.id || 0) - (a.id || 0))[0]
    const initialStock = oneEquipment.stock_total || latestStatus?.total_quantity || 1
    const placeMode = isPlaceType(oneEquipment.listing_type)
    const formik = useFormik({
        enableReinitialize: true,
        initialValues: {
            name: oneEquipment.name || '',
            type: oneEquipment.type || '',
            make: oneEquipment.make || '',
            model: oneEquipment.model || '',
            country: oneEquipment.country || '',
            state: oneEquipment.state || '',
            city: oneEquipment.city || '',
            postal_code: oneEquipment.postal_code || '',
            address: oneEquipment.address || '',
            address_line_2: oneEquipment.address_line_2 || '',
            availability: oneEquipment.availability || '',
            // Verleih oder selbst mitbringen (2026-11-07): vorher liess sich das nach dem Anlegen nicht mehr aendern
            availability_type: placeMode ? (oneEquipment.availability_type || 'freely_rentable')   // Orte: Altwert nicht anfassen
                : (['freely_rentable', 'with_owner'].includes(oneEquipment.availability_type) ? oneEquipment.availability_type : 'freely_rentable'),
            who_may_request: ['all', 'verified', 'known'].includes(oneEquipment.who_may_request) ? oneEquipment.who_may_request : 'all',
            delivery: oneEquipment.delivery === 'True' || oneEquipment.delivery === true ? 'True' : 'False',
            totalQuantity: initialStock,
            availableQuantity: latestStatus?.available_quantity ?? initialStock,
            owner_id: currentUser?.id,
            equipment_image: oneEquipment.equipment_image || '',
            description: oneEquipment.description || '',
            imageURL: oneEquipment.imageURL || '',
            hourly_rate: (oneEquipment.equipment_price?.[0]?.hourly_rate || 0) / 100,
            daily_rate: (oneEquipment.equipment_price?.[0]?.daily_rate || 0) / 100,
            weekly_rate: (oneEquipment.equipment_price?.[0]?.weekly_rate || 0) / 100,
            promo_rate: (oneEquipment.equipment_price?.[0]?.promo_rate || 0) / 100,
            equipment_id: oneEquipment.id || null,
            listing_type: oneEquipment.listing_type || 'equipment',
            sub_type: oneEquipment.sub_type || '',
            purchase_price: oneEquipment.purchase_price || '',
            purchase_year: oneEquipment.purchase_year || '',
            condition_grade: oneEquipment.condition_grade || 'B',
            serial_number: oneEquipment.serial_number || '',
            place_details: oneEquipment.place_details || {},
            kit_text: kitToText(oneEquipment.kit_contents),
        },
        validationSchema: formSchema,
        onSubmit: async (values) => {
          // Ungewöhnlich viele Stück für den Wert? Einmal nachfragen (utils/rentalPolicy.js)
          if ((values.listing_type || 'equipment') === 'equipment' && Number(values.totalQuantity) !== Number(initialStock)) {
              const unusual = unusualListingText({ name: values.name, unitValue: values.purchase_price, quantity: values.totalQuantity })
              if (unusual && !(await ask({ title: 'Stimmt die Anzahl?', text: unusual, confirmLabel: 'Ja, so viele habe ich' }))) return
          }
          try{
            const patchResponse = await fetch(`${apiUrl}equipment/${oneEquipment.id}` , {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-TOKEN": getCookie('csrf_access_token')
                },
                credentials: 'include',
                body: JSON.stringify({ ...values, kit_contents: textToKit(values.kit_text), kit_text: undefined })
            })

            if (!patchResponse.ok){
              const patchError = await patchResponse.json().catch(() => ({}))
              setError(errorText(patchError, 'Speichern hat nicht geklappt.'))
              return
            }
            setError(null)
            const equipment = await patchResponse.json()

            // Zusatzbilder synchronisieren: entfernte loeschen, neu hochgeladene nachreichen.
            removedImageIds.forEach(image_id => {
              fetch(`${apiUrl}equipment/${oneEquipment.id}/image/${image_id}`, {
                method: "DELETE",
                headers: { "X-CSRF-TOKEN": getCookie('csrf_access_token') },
                credentials: 'include',
              }).catch(() => {})
            })
            extraImages.filter(img => img.id == null).forEach(img => {
              fetch(`${apiUrl}equipment/${oneEquipment.id}/images`, {
                method: "POST",
                headers: {
                  "Content-Type": "application/json",
                  "X-CSRF-TOKEN": getCookie('csrf_access_token')
                },
                credentials: 'include',
                body: JSON.stringify({ image_url: img.url })
              }).catch(() => {})
            })

            const pricingData = {
              hourly_rate: values.hourly_rate,
              daily_rate: values.daily_rate,
              weekly_rate: values.weekly_rate,
              promo_rate: values.promo_rate,
            }

            const priceResponse = await fetch(`${apiUrl}equipment/${oneEquipment.id}/price`, {
              method: "PATCH",
              headers: {
                  "Content-Type": "application/json",
                  "X-CSRF-TOKEN": getCookie('csrf_access_token')
              },
              credentials: 'include',
              body: JSON.stringify(pricingData)
            })

            if (!priceResponse.ok) {
              const priceError = await priceResponse.json().catch(() => ({}))
              setError(errorText(priceError, 'Der Preis konnte nicht gespeichert werden.'))
              return
            }
            // Anheften im Profil (core/listing_promo.py) -- ersetzt das alte "Featured" ohne Wirkung
            if (featureEquipment !== null && featureEquipment !== !!oneEquipment.pinned_at) {
              const pinRes = await apiRequest(apiUrl, `equipment/${oneEquipment.id}/pin`, featureEquipment ? 'POST' : 'DELETE')
              if (!pinRes.ok) { setError(errorText(pinRes.data)); return }
            }
            toast.success(`„${equipment.name || values.name}“ gespeichert.`, { autoClose: 2000 })

            checkSession();
            // Adresse geaendert? Dann fragen, ob das auch fuer die anderen eigenen
            // Anzeigen uebernommen werden soll (Nutzerfeedback 2026-09-29).
            const addressChanged = ['postal_code', 'city', 'state', 'address', 'address_line_2'].some(
              f => (values[f] || '') !== (oneEquipment[f] || '')
            )
            if (addressChanged) setShowAddressSync(true)
            else navigate(`/equipment/${oneEquipment.id}`)   // zurück zur Anzeige (vorher blieb man im Formular)
        } catch (error) {
            setError("Keine Verbindung – bitte erneut versuchen.")
          }
      }
  })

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

  // Toggle for delete button
  const handleToggleDelete = () => {
    setToggleDelete(!toggleDelete)
  }

  // Löschen (B6 2026-10-21): vorher lud es danach alle 300 Anzeigen nur zum Weiterleiten, meldete "gelöscht" auch,
  // wenn der Server wegen laufender Ausleihen nur archiviert hat, und zeigte englische Fehlertexte.
  const handleDeleteEquipment = async () => {
    const { ok, data } = await apiRequest(apiUrl, `equipment/${oneEquipment.id}`, 'DELETE')
    setToggleDelete(false)
    if (!ok) return toast.error(errorText(data, 'Löschen hat nicht geklappt – bitte erneut versuchen.'))
    toast.success(data?.archived ? data.message : 'Anzeige gelöscht', { autoClose: data?.archived ? 7000 : 2500 })
    checkSession()
    navigate('/dashboard')
  }

    if (dataLoading) {
        return (
            <div className="min-h-screen bg-fp-dark flex items-center justify-center">
                <p className="text-fp-silver/70">Wird geladen...</p>
            </div>
        )
    }

    if (!equipmentData) {
        return (
            <div className="min-h-screen bg-fp-dark flex items-center justify-center">
                <p className="text-fp-magenta-50">Anzeige nicht gefunden.</p>
            </div>
        )
    }

    // „Ich bringe es selbst mit“ (28.11.2026): keine Leihe -> Wert, Seriennummer, Lieferung und Preise entfallen (dienen nur dem Verleih).
    const bring = !placeMode && oneEquipment.intent !== 'request' && formik.values.availability_type === 'with_owner'

    return (
        <div className="bg-fp-dark py-6 sm:py-8 lg:py-12 min-h-screen">
    <div className="mx-auto max-w-screen-2xl px-4 md:px-8">
 
      <div className="mb-10 md:mb-16">
        <h2 className="ck-pixelschrift mb-4 text-center text-2xl font-bold text-fp-silver md:mb-6 lg:text-3xl">Anzeige bearbeiten</h2>

        <p className="mx-auto max-w-screen-md text-center text-fp-silver/70 md:text-lg">Ändere die Angaben zu deiner Anzeige</p>
      </div>
      <div className="mx-auto max-w-screen-md px-4 md:px-8"> 
      <form onSubmit={formik.handleSubmit} className="mx-auto grid grid-cols-1 max-w-screen-md gap-4 sm:grid-cols-2">
        {confirmDialog}
         
          <div className="sm:col-span-2">
            {/* display errors from formik/yup -- erst nach Sende-Versuch (hasSubmitted) */}
            {hasSubmitted && formik.errors && Object.entries(formik.errors).map(([field, error]) => <p key={field + error} className="text-sm text-fp-magenta-50">{error}</p>)}
            {/* Fehler vom Server -- vorher error.message (Server schickt "error") und daher nie sichtbar */}
            {error && <p role="alert" className="rounded-lg border border-fp-magenta/50 bg-fp-magenta/20 p-3 text-sm text-fp-magenta-50">{typeof error === 'string' ? error : errorText(error)}</p>}
          </div>
       
        {!placeMode && oneEquipment.intent !== 'request' && (
        <div className="sm:col-span-2">
          <LendOrBringPicker
            availabilityType={formik.values.availability_type}
            onAvailabilityChange={(value) => formik.setFieldValue('availability_type', value)}
            whoMayRequest={formik.values.who_may_request}
            onWhoChange={(value) => formik.setFieldValue('who_may_request', value)}
            valueEur={formik.values.purchase_price}
            hasOpenRequests
          />
        </div>
        )}

        <div>
          <label htmlFor="name" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Name</label>
          <input id="name" type="text" name="name" value={formik.values.name} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>
 
        <div className="sm:col-span-2">
          <p className="mb-2 text-sm text-fp-silver sm:text-base">Kategorie</p>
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
 
        {!placeMode && (<>
        <div className="sm:col-span-2">
          <label htmlFor="make" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Hersteller</label>
          <input id="make" type="text" name="make" value={formik.values.make} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>
 
        <div className="sm:col-span-2">
          <label htmlFor="model" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Modell</label>
          <input id="model" type="text" name="model" value={formik.values.model} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>
        </>)}

        <div className="sm:col-span-2">
          <label htmlFor="description" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Beschreibung</label>
          <textarea id="description" type="text" name="description" value={formik.values.description} onChange={formik.handleChange} className="w-full h-48  rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" 
          > </textarea>
        </div>

        <div className="sm:col-span-2">
          <label className="mb-2 inline-block text-sm text-fp-silver sm:text-base">
            Bilder ({(formik.values.equipment_image ? 1 : 0) + extraImages.length}/{MAX_IMAGES})
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <div className="w-24 h-24 rounded-lg overflow-hidden bg-fp-dark-100 border border-fp-cyan/20 flex items-center justify-center flex-shrink-0 relative">
              {formik.values.equipment_image ? (
                <>
                  <img {...imgProps(formik.values.equipment_image, SIZES.thumb)} alt="" className="w-full h-full object-cover" />
                  <button type="button" onClick={() => formik.setFieldValue('equipment_image', '')} className="absolute top-1 right-1 bg-fp-dark/80 rounded-full p-0.5 text-fp-silver hover:text-fp-magenta-50" title="Titelbild entfernen">
                    <X className="w-3.5 h-3.5" />
                  </button>
                </>
              ) : (
                <Camera className="w-8 h-8 text-fp-silver/30" />
              )}
            </div>
            {extraImages.map((img, i) => (
              <div key={(img.id ?? 'new') + '-' + i} className="w-24 h-24 rounded-lg overflow-hidden bg-fp-dark-100 border border-fp-cyan/20 flex-shrink-0 relative">
                <img {...imgProps(img.url, SIZES.thumb)} alt="" className="w-full h-full object-cover" />
                <button type="button" onClick={() => handleRemoveExtraImage(img)} className="absolute top-1 right-1 bg-fp-dark/80 rounded-full p-0.5 text-fp-silver hover:text-fp-magenta-50" title="Bild entfernen">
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

        {/* Angaben zum Ort statt Wert (Drehorte/Studios, 2026-10-06) */}
        {placeMode && (
        <div className="sm:col-span-2 border border-fp-cyan/20 rounded-xl p-4 space-y-3 bg-fp-dark">
          <h3 className="text-sm font-semibold text-fp-cyan">{formik.values.listing_type === 'studio' ? 'Angaben zum Studio' : 'Angaben zum Drehort'}</h3>
          <PlaceDetailsFields listingType={formik.values.listing_type} value={formik.values.place_details}
            onChange={(next) => formik.setFieldValue('place_details', next)} />
        </div>
        )}

        {/* Wert des Equipments (frueher "Versicherungswert", 2026-10-15); beim Mitbringen nur der Zustand */}
        {!placeMode && (
        <div className="sm:col-span-2 border border-fp-amber/20 rounded-xl p-4 space-y-3 bg-fp-dark">
          <h3 className="text-sm font-semibold text-fp-amber">{bring ? 'Zustand' : <>Wert des Equipments <span className="font-normal text-fp-silver/60">(für die Wertklasse, keine Versicherung)</span></>}</h3>
          {!bring && (
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs text-fp-silver">Kaufpreis (€)</label>
              <input aria-label="Kaufpreis (€)" type="number" name="purchase_price" value={formik.values.purchase_price} onChange={formik.handleChange} min="0" step="0.01" placeholder="z.B. 2500" className="w-full rounded-lg border border-fp-amber/30 bg-fp-dark-100 px-3 py-2 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-amber transition duration-100" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-fp-silver">Kaufjahr</label>
              <select aria-label="Kaufjahr" name="purchase_year" value={formik.values.purchase_year} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-amber/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-amber transition duration-100">
                <option value="">Jahr wählen...</option>
                {Array.from({ length: 35 }, (_, i) => new Date().getFullYear() - i).map(y => (
                  <option key={y} value={y}>{y}</option>
                ))}
              </select>
            </div>
          </div>
          )}
          <div>
            <label className="mb-1 block text-xs text-fp-silver">Zustand</label>
            <select aria-label="Zustand" name="condition_grade" value={formik.values.condition_grade} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-amber/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-amber transition duration-100">
              <option value="A+">A+ — Neuwertig</option>
              <option value="A">A — Sehr gut</option>
              <option value="B">B — Gut</option>
              <option value="C">C — Akzeptabel</option>
              <option value="D">D — Defekt / Für Teile</option>
            </select>
          </div>
          {!bring && (
          <div>
            <label className="mb-1 block text-xs text-fp-silver">Seriennummer <span className="text-fp-silver/60">(optional)</span></label>
            <input aria-label="Seriennummer (optional)" type="text" name="serial_number" value={formik.values.serial_number} onChange={formik.handleChange} maxLength={120} autoComplete="off" placeholder="z. B. 0123456789" className="w-full rounded-lg border border-fp-amber/30 bg-fp-dark-100 px-3 py-2 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-amber transition duration-100" />
            <p className="mt-1 text-xs text-fp-silver/60">Optional. Wird verschlüsselt gespeichert; nur du und Personen, deren Anfrage du angenommen hast, sehen sie. Hilft, das Gerät bei Übergabe und Schäden eindeutig zu erkennen.</p>
          </div>
          )}
          <div className="sm:col-span-2">
            <KitContentsEditor value={formik.values.kit_text} onChange={(v) => formik.setFieldValue('kit_text', v)} />
          </div>
        </div>
        )}

        <div className="sm:col-span-2">
        <label htmlFor="country" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Land</label>
        <input id="country" type="text" name="country" value={formik.values.country} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>

        <div className="sm:col-span-2 space-y-4">
          <AddressFields formik={formik} streetPlaceholder={bring ? "" : undefined} />
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="address_line_2" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Adresszusatz</label>
          <input id="address_line_2" type="text" name="address_line_2" value={formik.values.address_line_2} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="availability" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Verfügbarkeit (Freitext)</label>
          <input id="availability" type="text" name="availability" value={formik.values.availability} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>
 
        {!placeMode && (<>
        {/* Ja/Nein wie beim Anlegen -- vorher Freitext, in dem "False" stand (EquipMe-Rest, B6) */}
        {!placeMode && !bring && (
        <fieldset className="sm:col-span-2">
          <legend className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Lieferung möglich?</legend>
          <div className="flex gap-6">
            {[['True', 'Ja'], ['False', 'Nein']].map(([value, label]) => (
              <label key={value} className="flex items-center gap-2 text-fp-silver cursor-pointer">
                <input type="radio" name="delivery" value={value} checked={(formik.values.delivery === 'True' || formik.values.delivery === true ? 'True' : 'False') === value}
                  onChange={formik.handleChange} className="accent-fp-cyan" />
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        )}
 
        <div className="sm:col-span-2">
          <label htmlFor="totalQuantity" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Gesamtmenge</label>
          <input id="totalQuantity" type="number" name="totalQuantity" value={formik.values.totalQuantity} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="availableQuantity" className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Verfügbare Menge</label>
          <input id="availableQuantity" type="number" name="availableQuantity" value={formik.values.availableQuantity} onChange={formik.handleChange} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>
        </>)}


        {!bring && (<>
        <div className="sm:col-span-2">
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
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="hourly_rate" className="mb-2 inline-block text-sm text-fp-silver sm:text-base"> Stunde (€)</label>
          <input id="hourly_rate" type="number" name="hourly_rate" value={formik.values.hourly_rate} onChange={formik.handleChange} disabled={isFreeListing} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="daily_rate" className="mb-2 inline-block text-sm text-fp-silver sm:text-base"> Tag (€)</label>
          <input id="daily_rate" type="number" name="daily_rate" value={formik.values.daily_rate} onChange={formik.handleChange} disabled={isFreeListing} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="weekly_rate" className="mb-2 inline-block text-sm text-fp-silver sm:text-base"> Woche (€)</label>
          <input id="weekly_rate" type="number" name="weekly_rate" value={formik.values.weekly_rate} onChange={formik.handleChange} disabled={isFreeListing} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>

        <div className="sm:col-span-2">
          <label htmlFor="promo_rate" className="mb-2 inline-block text-sm text-fp-silver sm:text-base"> Promo (€)</label>
          <input id="promo_rate" type="number" name="promo_rate" value={formik.values.promo_rate} onChange={formik.handleChange} disabled={isFreeListing} className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition duration-100" />
        </div>

        {/* Betreiber-Entscheidung 2026-09-29: CrewKit wickelt noch keine Zahlung ab
            (Stripe nicht konfiguriert) -- siehe gleiche Notiz in ProductForm.jsx. */}
        {!isFreeListing && (
          <div className="sm:col-span-2">
            <p className="text-xs text-fp-silver/60 bg-fp-dark-100 border border-fp-cyan/10 rounded-lg px-3 py-2">
              CrewKit wickelt keine Zahlung ab. Die Bezahlung klärst du direkt mit der Mieter:in.
            </p>
          </div>
        )}
        </>)}


            <div className="mt-6 sm:col-span-2 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-3">
            {/* Hervorheben = im eigenen Profil ganz oben (eine Anzeige je Profil, wie „Creator's Pick“) */}
            <label className="flex items-start gap-2 cursor-pointer text-fp-silver">
              <input type="checkbox" className="mt-1 h-4 w-4 accent-fp-cyan"
                checked={featureEquipment ?? !!oneEquipment.pinned_at}
                onChange={(e) => setFeatureEquipment(e.target.checked)} />
              <span><strong>📌 In meinem Profil ganz oben anheften</strong>
                <span className="block text-xs text-fp-silver/60">Eine Anzeige je Profil – eine andere angeheftete wird dabei gelöst. „Hochschieben“ in Entdecken findest du auf der Anzeige.</span></span>
            </label>
            </div>

        <div className="flex items-center justify-between sm:col-span-2 mt-4">

          {/* NEED TO CHANGE COLOR */}
          <span className="text-sm text-fp-silver/70">*Pflichtfeld</span>
          <div className="flex items-center gap-3">
            {/* Nutzerfeedback 2026-09-30: kein Weg, Aenderungen zu verwerfen und
                zurueckzugehen, ohne zu speichern. */}
            <button
              type="button"
              onClick={() => navigate(-1)}
              className="px-6 py-3 text-fp-silver/70 hover:text-fp-silver border border-fp-cyan/20 hover:border-fp-cyan/40 rounded-lg transition-colors"
            >
              Abbrechen
            </button>
            <button type="submit" onClick={() => setHasSubmitted(true)} className="inline-block rounded-lg bg-fp-amber px-8 py-3 text-center text-sm font-semibold text-fp-dark transition-colors hover:bg-fp-amber-200 md:text-base">Speichern</button>
          </div>

        </div>
      </form>

      <div className="mt-6">
        <BlockedDatesManager equipmentId={oneEquipment.id} />
      </div>

      <div className="mt-6">
        <DiscountRulesManager equipmentId={oneEquipment.id} equipmentName={oneEquipment.name} />
      </div>

      <div className="flex justify-end items-center mt-4 mb-2">
      {!toggleDelete ? (
                <button
                    onClick={handleToggleDelete}
                    className="rounded-lg border border-fp-magenta/40 px-4 py-2 text-sm text-fp-magenta-50 hover:bg-fp-magenta/10 mb-2"
                >
                    Anzeige löschen
                </button>
            ) : (
                <>
                    <button
                        onClick={handleDeleteEquipment}
                        className="rounded-lg bg-fp-magenta-200 px-4 py-2 text-sm font-semibold text-white hover:bg-fp-magenta/80 ml-4 mb-2"
                    >
                        Ja, sicher
                    </button>
                    <button
                        onClick={handleToggleDelete}
                        className="rounded-lg border border-fp-cyan/20 px-4 py-2 text-sm text-fp-silver/70 hover:text-fp-silver hover:border-fp-cyan/40 ml-4 mb-2"
                    >
                        Nein, abbrechen
                    </button>
                </>
          )}
          </div>
          </div>
    </div>
    {showAddressSync && (
      <AddressSyncPrompt
        sourceEquipmentId={oneEquipment.id}
        addressFields={{
          postal_code: formik.values.postal_code,
          city: formik.values.city,
          state: formik.values.state,
          address: formik.values.address,
          address_line_2: formik.values.address_line_2,
        }}
        onDone={() => setShowAddressSync(false)}
      />
    )}
  </div>
    )

}

export default ProductEditForm;