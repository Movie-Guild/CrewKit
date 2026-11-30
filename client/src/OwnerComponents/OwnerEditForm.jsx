import React, { useContext, useState, useEffect, useRef } from 'react'
import { IdentityBox, InviteBox } from '../components/ListingExtras'
import RatingBadge from '../ReviewComponents/RatingBadge'
import { useNavigate, Link } from "react-router"
import WorkStats from '../UserComponents/WorkStats'
import GuildBadges from '../UserComponents/GuildBadges'
import ReliabilityChips from '../RentalComponents/ReliabilityChips'
import { useFormik } from "formik"
import { object, string } from 'yup'
import ApiUrlContext from "../Api"
import { UserSessionContext } from "../UserComponents/SessionContext"
import { toast } from 'react-toastify'
import EquipmentMap from '../MapComponents/EquipmentMap'
import Avatar from '../components/Avatar'
import { uploadImage } from "../CloudComponents/uploadImage"
import {
    Eye, Users, Globe, Lock, MapPin, Phone, Mail, User, Camera,
    FileText, Calendar, Briefcase, Home, Upload, Loader2, Target,
    Download, Copy, CalendarDays
} from 'lucide-react'
import SessionLogger from '../utils/SessionLogger'
import SkillsSelector from '../UserComponents/SkillsSelector'
import PrivacyIconSelect from '../components/PrivacyIconSelect'
import AddressSyncPrompt from '../components/AddressSyncPrompt'
import MobileSection from '../components/MobileSection'
import TrustLevelBox from './TrustLevelBox'
import TwoFactorSettings from '../components/TwoFactor'
import DataExport from '../components/DataExport'
import CalendarFeed from '../components/CalendarFeed'
import PushSettings from '../components/PushSettings'
import { getCookie } from '../utils/apiRequest'
import { WEEKDAYS, parseDays } from '../data/availability'

// Sentinel-Wert fuer "deutschlandweit" im Aktionsradius (Nutzerfeedback 2026-09-30) --
// dieselbe Zahl muss auf active_radius im Backend landen, kein eigenes Feld noetig.
const RADIUS_NATIONWIDE = 9999

function OwnerEditForm() {
    const [error, setError] = useState()
    const [hasSubmitted, setHasSubmitted] = useState(false)
    const [toggleDelete, setToggleDelete] = useState(false)
    const [showAddressSync, setShowAddressSync] = useState(false)
    const [activeTab, setActiveTab] = useState('edit')
    const [isUploading, setIsUploading] = useState(false)
    const [uploadProgress, setUploadProgress] = useState('')
    const fileInputRef = useRef(null)

    // Password change state
    const [passwordData, setPasswordData] = useState({
        oldPassword: '',
        newPassword: '',
        confirmPassword: ''
    })
    const [passwordChanging, setPasswordChanging] = useState(false)
    // E-Mail aendern (2026-10-16): nur mit aktuellem Passwort, gilt erst nach Klick auf den Link in der
    // Mail an die neue Adresse (server/core/email_change.py).
    const [emailPassword, setEmailPassword] = useState('')
    const [pendingEmail, setPendingEmail] = useState('')

    const navigate = useNavigate()
    const apiUrl = useContext(ApiUrlContext)
    const { currentUser, role, checkSession } = UserSessionContext()

    // Urlaubsmodus: eigener, sofort speichernder Schalter -- nutzt die bereits
    // vorhandenen dedizierten Endpoints (/user/<id>/vacation, /owner/<id>/vacation),
    // NICHT den allgemeinen Profil-PATCH (der speichert erst beim Formular-Submit).
    const [onVacation, setOnVacation] = useState(currentUser?.on_vacation || false)
    // Öffentliche Profildaten für die Vorschau (2026-10-06): Abzeichen, Statistik, Bewertungen,
    // Skills -- vorher zeigte die Vorschau nur einen nachgebauten Ausschnitt ohne diese Teile.
    const [publicProfile, setPublicProfile] = useState(null)
    const publicPath = role === 'owner' ? `/equipment_owner/${currentUser?.id}` : `/user/profile/${currentUser?.id}`
    useEffect(() => {
        if (!currentUser?.id) return
        const url = role === 'owner' ? `${apiUrl}equipment_owner/${currentUser.id}` : `${apiUrl}user/${currentUser.id}`
        fetch(url, { credentials: 'include' })
            .then(r => (r.ok ? r.json() : null))
            .then(d => setPublicProfile(d))
            .catch(() => {})
    }, [apiUrl, currentUser?.id, role])
    const [vacationSaving, setVacationSaving] = useState(false)

    useEffect(() => {
        setOnVacation(currentUser?.on_vacation || false)
    }, [currentUser?.on_vacation])

    const handleVacationToggle = async () => {
        const next = !onVacation
        setVacationSaving(true)
        try {
            const endpoint = role === 'owner' ? 'owner' : 'user'
            const res = await fetch(`${apiUrl}${endpoint}/${currentUser.id}/vacation`, {
                method: 'PATCH',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRF-TOKEN': getCookie('csrf_access_token')
                },
                credentials: 'include',
                body: JSON.stringify({ on_vacation: next })
            })
            if (!res.ok) throw new Error('Speichern fehlgeschlagen')
            setOnVacation(next)
            await checkSession()
            toast.success(next
                ? '🌴 Urlaubsmodus an -- deine Anzeigen zeigen jetzt "nicht verfügbar"'
                : 'Urlaubsmodus aus -- deine Anzeigen sind wieder normal verfügbar')
        } catch (err) {
            toast.error('Urlaubsmodus konnte nicht geändert werden')
        } finally {
            setVacationSaving(false)
        }
    }

    const formSchema = object({
        firstName: string().required('Bitte gib einen Vornamen ein'),
        email: string().required('Bitte gib eine E-Mail-Adresse ein')
    })

    // Helper function to get CSRF token from cookies

    // Handle password change
    const handlePasswordChange = async () => {
        // Validate fields
        if (!passwordData.oldPassword) {
            toast.error('Bitte gib dein aktuelles Passwort ein')
            return
        }
        if (!passwordData.newPassword) {
            toast.error('Bitte gib ein neues Passwort ein')
            return
        }
        if (passwordData.newPassword.length < 12) {
            toast.error('Das neue Passwort braucht mindestens 12 Zeichen. Tipp: ein Satz aus 3–4 Wörtern.')
            return
        }
        if (passwordData.newPassword !== passwordData.confirmPassword) {
            toast.error('Die Passwörter stimmen nicht überein')
            return
        }

        setPasswordChanging(true)
        try {
            const endpoint = role === 'owner'
                ? `${apiUrl}owner/${currentUser.id}/change_password`
                : `${apiUrl}user/${currentUser.id}/change_password`

            const response = await fetch(endpoint, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRF-TOKEN': getCookie('csrf_access_token')
                },
                credentials: 'include',
                body: JSON.stringify({
                    old_password: passwordData.oldPassword,
                    new_password: passwordData.newPassword
                })
            })

            const data = await response.json()

            if (!response.ok) {
                throw new Error(data.error || 'Passwort konnte nicht geändert werden')
            }

            toast.success(data.message || 'Passwort geändert')
            setPasswordData({ oldPassword: '', newPassword: '', confirmPassword: '' })
        } catch (error) {
            toast.error(error.message)
        } finally {
            setPasswordChanging(false)
        }
    }

    // Auf allen anderen Geräten abmelden (2026-10-21, server routes/auth.py LogoutOtherDevices) – diese Sitzung bleibt
    const logoutOthers = async () => {
        if (!window.confirm('Auf allen anderen Geräten abmelden? Dieses Gerät bleibt angemeldet.')) return
        const res = await fetch(`${apiUrl}logout/others`, { method: 'POST', credentials: 'include', headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') } })
        const data = await res.json().catch(() => ({}))
        if (res.ok) toast.success(data.message || 'Andere Geräte abgemeldet')
        else toast.error(data.error || 'Hat nicht geklappt')
    }
    // Enter in den Passwort-Feldern: Passwort ändern statt das ganze Profil-Formular abzuschicken (Fund 2026-10-21)
    const passwordEnter = (e) => { if (e.key === 'Enter') { e.preventDefault(); handlePasswordChange() } }

    const formik = useFormik({
        initialValues: {
            firstName: currentUser?.firstName || '',
            lastName: currentUser?.lastName || '',
            country: currentUser?.country || '',
            state: currentUser?.state || '',
            city: currentUser?.city || '',
            postal_code: currentUser?.postal_code || '',
            address: currentUser?.address || '',
            address_line_2: currentUser?.address_line_2 || '',
            date_of_birth: currentUser?.date_of_birth || '',
            profession: currentUser?.profession || '',
            bio: currentUser?.bio || '',
            phone: currentUser?.phone || '',
            email: currentUser?.email || '',
            profileImage: currentUser?.profileImage || '',
            website: currentUser?.website || '',
            instagram: currentUser?.instagram || '',
            address_visibility: currentUser?.address_visibility || 'collaborators',
            phone_visibility: currentUser?.phone_visibility || 'collaborators',
            email_visibility: currentUser?.email_visibility || 'collaborators',
            active_radius: currentUser?.active_radius || 0,
            available_abroad: currentUser?.available_abroad || false,
            location_public: currentUser?.location_public || false,
            has_car: currentUser?.has_car || false,
            has_drivers_license: currentUser?.has_drivers_license || false,
            mobility_visibility: currentUser?.mobility_visibility || 'collaborators',
            available_days: currentUser?.available_days || '',
            available_from: currentUser?.available_from || '',
            available_note: currentUser?.available_note || '',
            notify_new_request_email: currentUser?.notify_new_request_email !== false,
            awards_opt_out: currentUser?.awards_opt_out === true,
            guest_preview_opt_in: currentUser?.guest_preview_opt_in === true
        },
        validationSchema: formSchema,
        enableReinitialize: true,
        onSubmit: async (values, { setFieldValue }) => {
            if (emailChanged && !emailPassword) {
                toast.error('Bitte gib zum Ändern der E-Mail dein aktuelles Passwort ein.')
                return
            }
            try {
                // Update profile
                const profileRes = await fetch(
                    `${apiUrl}${role === 'owner' ? 'equipment_owner/' : 'user/'}${currentUser.id}`,
                    {
                        method: "PATCH",
                        headers: {
                            "Content-Type": "application/json",
                            "X-CSRF-TOKEN": getCookie('csrf_access_token')
                        },
                        credentials: 'include',
                        body: JSON.stringify(emailChanged ? { ...values, current_password: emailPassword } : values)
                    }
                )

                if (profileRes.ok) {
                    const saved = await profileRes.json().catch(() => ({}))
                    if (saved.email_change_pending) {
                        setPendingEmail(saved.email_change_pending)
                        setEmailPassword('')
                        // Bis zum Klick auf den Link gilt die alte Adresse -- Feld zeigt sie wieder, darunter der Hinweis.
                        setFieldValue('email', currentUser?.email || '')
                        toast.info(`Fast fertig: Öffne den Link in der Mail an ${saved.email_change_pending}. Bis dahin gilt deine bisherige Adresse.`, { autoClose: 10000 })
                    }
                    toast.success('Profil erfolgreich aktualisiert', { autoClose: 2000 })
                    // Adresse geaendert? Dann fragen, ob das auch fuer eigene Anzeigen
                    // uebernommen werden soll (Nutzerfeedback 2026-09-29). Vergleich VOR
                    // checkSession(), da enableReinitialize currentUser sonst schon
                    // aktualisiert haette.
                    const addressChanged = ['postal_code', 'city', 'state', 'address', 'address_line_2'].some(
                      f => (values[f] || '') !== (currentUser?.[f] || '')
                    )
                    if (addressChanged) setShowAddressSync(true)
                    try { await checkSession() } catch(e) { console.error('Session refresh failed', e) }
                } else {
                    const errorData = await profileRes.json().catch(() => ({}))
                    setError(errorData)
                    toast.error(errorData.error || 'Fehler beim Speichern')
                }
            } catch (err) {
                console.error('Save error:', err)
                toast.error('Fehler beim Speichern')
            }
        }
    })

    const emailChanged = (formik.values.email || '').trim().toLowerCase() !== (currentUser?.email || '').trim().toLowerCase()

    const handlePrivacyChange = (field, value) => {
        formik.setFieldValue(field, value)
    }

    const handleToggleDelete = () => setToggleDelete(!toggleDelete)

    // Konto löschen nur mit Passwort (+ Code, falls Zwei-Faktor an) – Server: core/sessions.confirm_identity (2026-10-21)
    const [deletePw, setDeletePw] = useState('')
    const [deleteCode, setDeleteCode] = useState('')
    const [deleteNeedsCode, setDeleteNeedsCode] = useState(false)
    const handleDeleteUser = async () => {
        try {
            const response = await fetch(
                `${apiUrl}${role === 'owner' ? 'equipment_owner/' : 'user/'}${currentUser.id}`,
                {
                    method: 'DELETE',
                    headers: {
                        "X-CSRF-TOKEN": getCookie('csrf_access_token'),
                        "Content-Type": "application/json",
                    },
                    credentials: 'include',
                    body: JSON.stringify({ password: deletePw, code: deleteCode || undefined }),
                }
            )
            const data = await response.json().catch(() => ({}))
            if (data.needs_code) setDeleteNeedsCode(true)
            if (response.ok) {
                // Zwei moegliche Ergebnisse (siehe request_account_deletion() im Backend):
                // sofort endgueltig geloescht, ODER wegen offener Vorgaenge (z.B. laufende
                // Ausleihe) nur versteckt, bis diese abgeschlossen sind.
                toast.success(data.message || 'Account erfolgreich gelöscht', { autoClose: data.hidden ? 8000 : 2000 })
                await fetch(`${apiUrl}logout`, { method: 'DELETE', credentials: 'include' }).catch(() => {})
                await checkSession()
                navigate('/')
                window.scrollTo(0, 0)
            } else {
                toast.error(data.error || 'Löschung fehlgeschlagen, bitte später erneut versuchen')
            }
        } catch (err) {
            console.error('Delete error:', err)
            toast.error('Netzwerkfehler bei der Löschung')
        }
    }

    // Profile Image Upload
    const handleImageUpload = async (event) => {
        const file = event.target.files[0]
        if (!file) return

        // Validate file
        // 2026-09-27 gefunden: iPhone-Fotos direkt aus der Mediathek (nicht vorher
        // exportiert) liegen im HEIC/HEIF-Format vor -- file.type meldet dafuer je
        // nach Browser/iOS-Version 'image/heic', 'image/heif' ODER manchmal gar
        // nichts (leerer String, wenn das Betriebssystem den Typ nicht kennt).
        // Deshalb zusaetzlich ueber die Dateiendung pruefen, nicht nur file.type.
        // Server konvertiert HEIC automatisch zu JPEG (siehe convert_heic_to_jpeg).
        const allowedTypes = ['image/jpeg', 'image/png', 'image/webp', 'image/heic', 'image/heif']
        const allowedExtensions = ['jpg', 'jpeg', 'png', 'webp', 'heic', 'heif']
        const fileExt = file.name.split('.').pop()?.toLowerCase()

        if (!allowedTypes.includes(file.type) && !allowedExtensions.includes(fileExt)) {
            toast.error('Nur JPG, PNG, WebP oder HEIC (iPhone-Fotos) erlaubt')
            return
        }

        // Größe prüft uploadImage NACH dem Verkleinern im Browser (große Handy-Fotos gehen so trotzdem, B5)

        setIsUploading(true)
        setUploadProgress('Wird hochgeladen...')

        try {
            const url = await uploadImage(apiUrl, file, 'profile')

            formik.setFieldValue('profileImage', url)
            setUploadProgress('Hochgeladen!')
            toast.success('Profilbild hochgeladen')
        } catch (err) {
            console.error('Upload error:', err)
            toast.error(err.message || 'Fehler beim Hochladen')
            setUploadProgress('')
        } finally {
            setIsUploading(false)
            setTimeout(() => setUploadProgress(''), 2000)
        }
    }

    // Create location string for map
    const profileLocation = `${formik.values.city || ''}, ${formik.values.state || ''} ${formik.values.postal_code || ''}`

    // Preview Component
    const ProfilePreview = () => (
        <div className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
            <div className="flex items-center gap-2 mb-6 pb-4 border-b border-fp-cyan/20">
                <Eye className="w-5 h-5 text-fp-cyan" />
                <h3 className="text-lg font-semibold text-fp-silver">Öffentliche Profilvorschau</h3>
                <span className="text-fp-silver/60 text-sm ml-2">So sehen andere dein Profil</span>
            </div>

            <div className="flex flex-col lg:flex-row gap-6">
                {/* Left side - Avatar & Basic Info */}
                <div className="flex flex-col items-center lg:w-1/3">
                    <Avatar src={formik.values.profileImage} className="mb-4" />
                    <h2 className="text-xl font-bold text-fp-silver text-center">
                        {formik.values.firstName} {formik.values.lastName}
                    </h2>
                    <p className="text-fp-cyan">{formik.values.profession || 'Keine Rolle angegeben'}</p>

                    {/* Contact Info */}
                    <div className="mt-4 space-y-2 w-full text-sm">
                        <div className="flex items-center gap-2">
                            <Phone className="w-4 h-4 text-fp-silver/60" />
                            {formik.values.phone_visibility === 'private' ? (
                                <span className="text-fp-silver/55 italic flex items-center gap-1">
                                    <Lock className="w-3 h-3" /> Versteckt
                                </span>
                            ) : formik.values.phone_visibility === 'collaborators' ? (
                                <span className="text-fp-amber flex items-center gap-1">
                                    <Users className="w-3 h-3" /> Nur Kollaborateure
                                </span>
                            ) : formik.values.phone_visibility === 'members' ? (
                                <span className="text-fp-cyan flex items-center gap-1">
                                    <Users className="w-3 h-3" /> Nur CrewKit-Mitglieder
                                </span>
                            ) : (
                                <span className="text-fp-silver">{formik.values.phone || '-'}</span>
                            )}
                        </div>
                        <div className="flex items-center gap-2">
                            <Mail className="w-4 h-4 text-fp-silver/60" />
                            {formik.values.email_visibility === 'private' ? (
                                <span className="text-fp-silver/55 italic flex items-center gap-1">
                                    <Lock className="w-3 h-3" /> Versteckt
                                </span>
                            ) : formik.values.email_visibility === 'collaborators' ? (
                                <span className="text-fp-amber flex items-center gap-1">
                                    <Users className="w-3 h-3" /> Nur Kollaborateure
                                </span>
                            ) : formik.values.email_visibility === 'members' ? (
                                <span className="text-fp-cyan flex items-center gap-1">
                                    <Users className="w-3 h-3" /> Nur CrewKit-Mitglieder
                                </span>
                            ) : (
                                <span className="text-fp-silver">{formik.values.email}</span>
                            )}
                        </div>
                        <div className="flex items-center gap-2">
                            <MapPin className="w-4 h-4 text-fp-silver/60" />
                            {formik.values.address_visibility === 'private' ? (
                                <span className="text-fp-silver/55 italic flex items-center gap-1">
                                    <Lock className="w-3 h-3" /> Versteckt
                                </span>
                            ) : formik.values.address_visibility === 'collaborators' ? (
                                <span className="text-fp-amber flex items-center gap-1">
                                    <Users className="w-3 h-3" /> Nur Kollaborateure
                                </span>
                            ) : formik.values.address_visibility === 'members' ? (
                                <span className="text-fp-cyan flex items-center gap-1">
                                    <Users className="w-3 h-3" /> Nur CrewKit-Mitglieder
                                </span>
                            ) : (
                                <span className="text-fp-silver">{formik.values.city}, {formik.values.state}</span>
                            )}
                        </div>
                    </div>
                </div>

                {/* Right side - Bio & Map */}
                <div className="lg:w-2/3 space-y-4">
                    <div>
                        <h4 className="text-fp-silver/70 font-semibold mb-2">Über mich</h4>
                        <p className="text-fp-silver">{formik.values.bio || 'Keine Beschreibung angegeben'}</p>
                    </div>

                    {publicProfile && (() => {
                        const skills = publicProfile.user_skills || publicProfile.owner_skills || []
                        return (
                            <div className="space-y-4">
                                <WorkStats stats={publicProfile.work_stats} isOwn={false} />
                                <div>
                                    <h4 className="text-fp-silver/70 font-semibold mb-2">Bewertungen</h4>
                                    {/* Gleiche Anzeige wie im echten Profil: Gesamt-Zufriedenheit (Smileys) */}
                                    <RatingBadge targetId={currentUser?.id} targetRole={role === 'owner' ? 'owner' : 'user'} />
                                </div>
                                {skills.length > 0 && (
                                    <div>
                                        <h4 className="text-fp-silver/70 font-semibold mb-2">Skills</h4>
                                        <div className="flex flex-wrap gap-1.5">
                                            {skills.slice(0, 12).map((sk, i) => (
                                                <span key={sk.id || i} className="px-2 py-0.5 rounded-full text-xs border border-fp-cyan/30 text-fp-cyan">{sk.skill?.name || sk.name || sk.skill_name || 'Skill'}</span>
                                            ))}
                                        </div>
                                    </div>
                                )}
                                <GuildBadges guild={publicProfile.guild} isOwn={false} name={formik.values.firstName} />
                                <ReliabilityChips kind={role === 'owner' ? 'owner' : 'user'} id={currentUser?.id} as="both" />
                            </div>
                        )
                    })()}
                    <Link to={publicPath} className="inline-block text-sm text-fp-cyan hover:text-fp-amber">Echtes Profil öffnen (so sehen es andere Mitglieder) →</Link>

                    {formik.values.address_visibility !== 'private' && formik.values.city && (
                        <div>
                            <h4 className="text-fp-silver/70 font-semibold mb-2">Standort & Aktionsradius</h4>
                            <div className="rounded-lg overflow-hidden">
                                <EquipmentMap
                                    location={profileLocation}
                                    userDisplayHeight={200}
                                    userDisplayZoom={10}
                                    activeRadius={formik.values.active_radius}
                                    isOwnRadiusPreview
                                />
                            </div>
                        </div>
                    )}
                </div>
            </div>
        </div>
    )

    return (
        <div className="bg-fp-dark py-6 sm:py-8 lg:py-12 min-h-screen">
            <div className="mx-auto max-w-screen-xl px-4 md:px-8">
                {/* Header */}
                <div className="mb-6 md:mb-8">
                    <h2 className="ck-pixelschrift mb-2 text-center text-2xl font-bold text-fp-silver md:mb-4 lg:text-3xl">
                        Mein Profil
                    </h2>
                    <p className="text-center text-fp-silver/70">
                        Bearbeite dein Profil und bestimme, was andere sehen können
                    </p>
                </div>

                {/* Ausweis-Prüfung + Einladen (2026-10-06, components/ListingExtras.jsx) */}
                <div className="mb-6 grid grid-cols-1 gap-2 md:gap-4 md:grid-cols-2">
                    {/* Handy: beide Kaesten eingeklappt (zusammen ~400 px vor dem Formular) */}
                    <MobileSection title="Ausweis-Prüfung" summary="Abzeichen „Ausweis geprüft“ · Sofort buchen" className="">
                        <IdentityBox />
                    </MobileSection>
                    <MobileSection title="Leute einladen" summary="Einladungs-Link kopieren" className="">
                        <InviteBox />
                    </MobileSection>
                </div>

                {/* Vertrauensstufe (Paket 3, B8, 2026-11-07): was das Konto anfragen darf und wie es wächst */}
                <MobileSection title="Dein Vertrauen" summary="Stufe · bis zu welchem Gerätewert du anfragen kannst" className="mb-6">
                    <TrustLevelBox />
                </MobileSection>

                {/* Urlaubsmodus -- eigener Schalter, speichert sofort (kein Formular-Submit noetig) */}
                <div className={`mb-6 p-4 rounded-lg border flex items-center justify-between gap-4 transition-colors ${
                    onVacation ? 'bg-fp-amber/10 border-fp-amber/40' : 'bg-fp-dark-50 border-fp-cyan/10'
                }`}>
                    <div>
                        <span className="text-fp-silver font-medium flex items-center gap-2">
                            🌴 Urlaubsmodus
                        </span>
                        <span className="text-fp-silver/60 text-sm">
                            {onVacation
                                ? 'Aktiv -- alle deine Anzeigen sind für andere als "nicht verfügbar" markiert.'
                                : 'Gerade keine Zeit für Projekte? Schalte deine Anzeigen vorübergehend auf "nicht verfügbar".'}
                        </span>
                    </div>
                    <button
                        type="button"
                        onClick={handleVacationToggle}
                        disabled={vacationSaving}
                        className={`shrink-0 relative w-14 h-8 rounded-full transition-colors disabled:opacity-50 ${
                            onVacation ? 'bg-fp-amber' : 'bg-fp-dark-100 border border-fp-cyan/30'
                        }`}
                        aria-label="Urlaubsmodus umschalten"
                    >
                        <span className={`absolute top-1 w-6 h-6 rounded-full bg-fp-dark shadow transition-transform ${
                            onVacation ? 'translate-x-7' : 'translate-x-1'
                        }`} />
                    </button>
                </div>

                {/* Tab Navigation */}
                <div className="flex justify-center mb-8">
                    <div className="bg-fp-dark-50 p-1 rounded-lg flex gap-1">
                        <button
                            onClick={() => setActiveTab('edit')}
                            className={`px-6 py-2 rounded-md font-medium transition-all flex items-center gap-2 ${
                                activeTab === 'edit'
                                    ? 'bg-fp-cyan text-fp-dark'
                                    : 'text-fp-silver hover:text-fp-cyan'
                            }`}
                        >
                            <FileText className="w-4 h-4" />
                            Bearbeiten
                        </button>
                        <button
                            onClick={() => setActiveTab('preview')}
                            className={`px-6 py-2 rounded-md font-medium transition-all flex items-center gap-2 ${
                                activeTab === 'preview'
                                    ? 'bg-fp-cyan text-fp-dark'
                                    : 'text-fp-silver hover:text-fp-cyan'
                            }`}
                        >
                            <Eye className="w-4 h-4" />
                            Vorschau
                        </button>
                    </div>
                </div>

                {activeTab === 'preview' && <ProfilePreview />}

                {activeTab === 'edit' && (
                    <div className="bg-fp-dark-50 rounded-lg p-6 border border-fp-cyan/20">
                        {/* Error Messages -- erst nach einem Sende-Versuch zeigen (hasSubmitted),
                        nicht schon beim Oeffnen des Formulars (gleiches Muster wie UserForm.jsx). */}
                        <div className="mb-6">
                            {hasSubmitted && formik.errors && Object.entries(formik.errors).map(([field, err]) => (
                                <p key={field} className="text-fp-magenta-50 text-sm">{err}</p>
                            ))}
                            {error && <p className="text-fp-magenta-50 text-sm">{error.message || 'Ein Fehler ist aufgetreten'}</p>}
                        </div>

                        <form onSubmit={formik.handleSubmit} className="space-y-3 md:space-y-8">
                            {/* Section: Profilbild */}
                            <MobileSection title="Profilbild" summary="Bild hochladen oder ändern" className="">
                            <div className="border-b border-fp-cyan/20 pb-6">
                                <h3 className="hidden md:flex items-center gap-2 text-lg font-semibold text-fp-silver mb-4">
                                    <Camera className="w-5 h-5 text-fp-cyan" />
                                    Profilbild
                                </h3>
                                <div className="flex flex-col sm:flex-row items-center sm:items-start gap-6">
                                    {/* Profile Image */}
                                    <div className="relative flex-shrink-0">
                                        <Avatar src={formik.values.profileImage} />
                                        {isUploading && (
                                            <div className="absolute inset-0 flex items-center justify-center bg-fp-dark/80 rounded-full">
                                                <Loader2 className="w-8 h-8 text-fp-cyan animate-spin" />
                                            </div>
                                        )}
                                    </div>

                                    {/* Upload Controls */}
                                    <div className="flex-1 w-full space-y-3">
                                        <input
                                            type="file"
                                            ref={fileInputRef}
                                            onChange={handleImageUpload}
                                            accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif"
                                            className="hidden"
                                        />
                                        <div className="flex flex-wrap items-center gap-3">
                                            <button
                                                type="button"
                                                onClick={() => fileInputRef.current?.click()}
                                                disabled={isUploading}
                                                className="inline-flex items-center gap-2 px-4 py-2 bg-fp-dark-100 border border-fp-cyan/30 rounded-lg text-fp-silver hover:border-fp-cyan transition disabled:opacity-50"
                                            >
                                                <Upload className="w-4 h-4" />
                                                Bild hochladen
                                            </button>
                                            {uploadProgress && (
                                                <span className="text-fp-cyan text-sm">{uploadProgress}</span>
                                            )}
                                        </div>
                                        <p className="text-fp-silver/60 text-xs">JPG, PNG, WebP oder iPhone-Foto (HEIC), max. 8 MB</p>
                                        {/* Feld "Oder Bild-URL eingeben" entfernt (2026-10-16): fremde Bild-Adressen speichert
                                            der Server nicht mehr (Tracking-Pixel, server/core/uploads.py is_own_image_url). */}
                                    </div>
                                </div>
                            </div>
                            </MobileSection>

                            {/* Section: Persönliche Daten */}
                            <MobileSection title="Persönliche Daten" summary={[formik.values.firstName, formik.values.lastName].filter(Boolean).join(' ') + (formik.values.profession ? ` · ${formik.values.profession}` : '')} defaultOpen={Boolean(formik.submitCount && formik.errors.firstName)} className="">
                            <div className="border-b border-fp-cyan/20 pb-6">
                                <h3 className="hidden md:flex items-center gap-2 text-lg font-semibold text-fp-silver mb-4">
                                    <User className="w-5 h-5 text-fp-cyan" />
                                    Persönliche Daten
                                </h3>
                                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                    <div>
                                        <label className="text-sm text-fp-silver/70 mb-1 block">Vorname *</label>
                                        <input aria-label="Vorname" autoComplete="given-name"
                                            type="text"
                                            name="firstName"
                                            value={formik.values.firstName}
                                            onChange={formik.handleChange}
                                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                        />
                                    </div>
                                    <div>
                                        <label className="text-sm text-fp-silver/70 mb-1 block">Nachname</label>
                                        <input aria-label="Nachname" autoComplete="family-name"
                                            type="text"
                                            name="lastName"
                                            value={formik.values.lastName}
                                            onChange={formik.handleChange}
                                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                        />
                                    </div>
                                    <div>
                                        <label className="text-sm text-fp-silver/70 mb-1 block flex items-center gap-1">
                                            <Calendar className="w-4 h-4" /> Geburtsdatum
                                        </label>
                                        <input aria-label="Geburtsdatum"
                                            type="date"
                                            name="date_of_birth"
                                            value={formik.values.date_of_birth}
                                            onChange={formik.handleChange}
                                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                        />
                                    </div>
                                    <div>
                                        <label className="text-sm text-fp-silver/70 mb-1 block flex items-center gap-1">
                                            <Briefcase className="w-4 h-4" /> Beruf / Rolle
                                        </label>
                                        <input aria-label="Beruf / Rolle"
                                            type="text"
                                            name="profession"
                                            value={formik.values.profession}
                                            onChange={formik.handleChange}
                                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                        />
                                    </div>
                                </div>
                                <div className="mt-4">
                                    <label className="text-sm text-fp-silver/70 mb-1 block">Über mich</label>
                                    <textarea aria-label="Über mich"
                                        name="bio"
                                        value={formik.values.bio || ''}
                                        onChange={formik.handleChange}
                                        rows={4}
                                        placeholder="Erzähle anderen etwas über dich..."
                                        className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition resize-none"
                                    />
                                </div>
                            </div>
                            </MobileSection>

                            {/* Section: Skills */}
                            <MobileSection title="Skills" summary="Was du kannst – für die Personen-Suche" className="">
                            <div className="border-b border-fp-cyan/20 pb-6">
                                <SkillsSelector
                                    userId={currentUser?.id}
                                    role={role}
                                    initialSkills={currentUser?.user_skills || currentUser?.owner_skills || []}
                                />
                            </div>
                            </MobileSection>

                            {/* Section: Kontaktdaten */}
                            <MobileSection title="Kontaktdaten" summary={[formik.values.email, formik.values.phone].filter(Boolean).join(' · ') + (pendingEmail ? ' · neue E-Mail wartet' : '')} defaultOpen={Boolean(formik.submitCount && formik.errors.email) || emailChanged} className="">
                            <div className="border-b border-fp-cyan/20 pb-6">
                                <h3 className="hidden md:flex items-center gap-2 text-lg font-semibold text-fp-silver mb-4">
                                    <Mail className="w-5 h-5 text-fp-cyan" />
                                    Kontaktdaten
                                    <span className="text-xs text-fp-silver/60 font-normal ml-2">— bestimme wer diese sehen kann</span>
                                </h3>

                                <div className="space-y-4">
                                    <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                        <div className="flex items-start justify-between gap-4">
                                            <div className="flex-1">
                                                <label className="text-sm text-fp-silver/70 mb-1 block flex items-center gap-1">
                                                    <Phone className="w-4 h-4" /> Telefon
                                                </label>
                                                <input aria-label="Telefon" autoComplete="tel"
                                                    type="text"
                                                    name="phone"
                                                    value={formik.values.phone}
                                                    onChange={formik.handleChange}
                                                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                                />
                                            </div>
                                            <div className="pt-6">
                                                <PrivacyIconSelect
                                                    value={formik.values.phone_visibility}
                                                    onChange={handlePrivacyChange}
                                                    fieldName="phone_visibility"
                                                />
                                            </div>
                                        </div>
                                    </div>

                                    <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                        <div className="flex items-start justify-between gap-4">
                                            <div className="flex-1">
                                                <label className="text-sm text-fp-silver/70 mb-1 block flex items-center gap-1">
                                                    <Mail className="w-4 h-4" /> E-Mail *
                                                </label>
                                                <input aria-label="E-Mail" autoComplete="email"
                                                    type="email"
                                                    name="email"
                                                    value={formik.values.email}
                                                    onChange={formik.handleChange}
                                                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                                />
                                                {emailChanged && (
                                                    <div className="mt-2">
                                                        <label className="text-xs text-fp-silver/70 mb-1 block" htmlFor="email-change-password">
                                                            Aktuelles Passwort (zur Bestätigung)
                                                        </label>
                                                        <input
                                                            id="email-change-password"
                                                            type="password"
                                                            autoComplete="current-password"
                                                            value={emailPassword}
                                                            onChange={(e) => setEmailPassword(e.target.value)}
                                                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                                        />
                                                        <p className="text-xs text-fp-silver/60 mt-1">
                                                            Wir schicken einen Link an die neue Adresse. Erst nach dem Klick gilt sie.
                                                        </p>
                                                    </div>
                                                )}
                                                {pendingEmail && !emailChanged && (
                                                    <p className="text-xs text-fp-cyan mt-2">
                                                        Wartet auf Bestätigung: {pendingEmail} (Link in der Mail öffnen)
                                                    </p>
                                                )}
                                            </div>
                                            <div className="pt-6">
                                                <PrivacyIconSelect
                                                    value={formik.values.email_visibility}
                                                    onChange={handlePrivacyChange}
                                                    fieldName="email_visibility"
                                                />
                                            </div>
                                        </div>
                                    </div>
                                </div>
                            </div>
                            </MobileSection>

                            {/* Section: Adresse & Aktionsradius */}
                            <MobileSection title="Adresse, Radius & Verfügbarkeit" summary={[formik.values.postal_code, formik.values.city].filter(Boolean).join(' ') || 'noch keine Adresse'} className="">
                            <div className="border-b border-fp-cyan/20 pb-6">
                                <h3 className="hidden md:flex items-center gap-2 text-lg font-semibold text-fp-silver mb-4">
                                    <Home className="w-5 h-5 text-fp-cyan" />
                                    Adresse & Aktionsradius
                                </h3>

                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10 mb-4">
                                    <div className="flex items-start justify-between gap-4 mb-4">
                                        <span className="text-fp-silver/70 text-sm">Adress-Sichtbarkeit:</span>
                                        <PrivacyIconSelect
                                            value={formik.values.address_visibility}
                                            onChange={handlePrivacyChange}
                                            fieldName="address_visibility"
                                        />
                                    </div>

                                    {/* Location Public Checkbox */}
                                    <div className="mb-4 p-3 bg-fp-dark-50 rounded border border-fp-cyan/10">
                                        <label className="flex items-start gap-3 cursor-pointer">
                                            <input
                                                type="checkbox"
                                                name="location_public"
                                                checked={formik.values.location_public}
                                                onChange={(e) => formik.setFieldValue('location_public', e.target.checked)}
                                                className="mt-1 w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                                            />
                                            <div>
                                                <span className="text-fp-silver text-sm font-medium block">Exakte Position öffentlich zeigen</span>
                                                <span className="text-fp-silver/60 text-xs">Gilt für dein Profil und deine Anzeigen. Aus: Andere sehen nur PLZ, Ort und einen ungefähren Bereich, keine Straße.</span>
                                            </div>
                                        </label>
                                    </div>

                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                        <div>
                                            <label className="text-sm text-fp-silver/70 mb-1 block">Straße & Hausnummer</label>
                                            <input aria-label="Straße & Hausnummer" autoComplete="street-address"
                                                type="text"
                                                name="address"
                                                value={formik.values.address}
                                                onChange={formik.handleChange}
                                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                            />
                                        </div>
                                        <div>
                                            <label className="text-sm text-fp-silver/70 mb-1 block">Adresszusatz</label>
                                            <input aria-label="Adresszusatz"
                                                type="text"
                                                name="address_line_2"
                                                value={formik.values.address_line_2}
                                                onChange={formik.handleChange}
                                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                            />
                                        </div>
                                        <div>
                                            <label className="text-sm text-fp-silver/70 mb-1 block">PLZ</label>
                                            <input aria-label="PLZ" autoComplete="postal-code" inputMode="numeric"
                                                type="text"
                                                name="postal_code"
                                                value={formik.values.postal_code}
                                                onChange={formik.handleChange}
                                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                            />
                                        </div>
                                        <div>
                                            <label className="text-sm text-fp-silver/70 mb-1 block">Stadt</label>
                                            <input aria-label="Stadt" autoComplete="address-level2"
                                                type="text"
                                                name="city"
                                                value={formik.values.city}
                                                onChange={formik.handleChange}
                                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                            />
                                        </div>
                                        <div>
                                            <label className="text-sm text-fp-silver/70 mb-1 block">Bundesland</label>
                                            <input aria-label="Bundesland"
                                                type="text"
                                                name="state"
                                                value={formik.values.state}
                                                onChange={formik.handleChange}
                                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                            />
                                        </div>
                                        <div>
                                            <label className="text-sm text-fp-silver/70 mb-1 block">Land</label>
                                            <input aria-label="Land"
                                                type="text"
                                                name="country"
                                                value={formik.values.country}
                                                onChange={formik.handleChange}
                                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                            />
                                        </div>
                                    </div>
                                </div>

                                {/* Aktionsradius */}
                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10">
                                    <div className="flex items-center gap-2 mb-3">
                                        <Target className="w-5 h-5 text-fp-cyan" />
                                        <span className="text-fp-silver font-medium">Aktionsradius</span>
                                        <span className="text-fp-cyan font-bold ml-auto">
                                            {formik.values.active_radius >= RADIUS_NATIONWIDE ? 'Deutschlandweit' : formik.values.active_radius > 0 ? `${formik.values.active_radius} km` : 'Aus'}
                                        </span>
                                    </div>
                                    <p className="text-fp-silver/60 text-xs mb-3">
                                        Zeigt anderen, in welchem Umkreis du für Projekte verfügbar bist
                                    </p>

                                    {/* Custom radius selector: 0-10km in 1km steps, dann 5km-Schritte, ganz am
                                        Ende "Deutschlandweit" (Nutzerfeedback 2026-09-30) */}
                                    {(() => {
                                        // Create radius values: 0, 1, 2, ..., 10, 15, 20, ..., 100, Deutschlandweit
                                        const radiusValues = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, RADIUS_NATIONWIDE]
                                        const currentIndex = radiusValues.indexOf(formik.values.active_radius)
                                        const sliderIndex = currentIndex >= 0 ? currentIndex : 0

                                        const handleSliderChange = (e) => {
                                            const index = parseInt(e.target.value)
                                            formik.setFieldValue('active_radius', radiusValues[index])
                                        }

                                        return (
                                            <>
                                                <input aria-label="Aktionsradius"
                                                    type="range"
                                                    min="0"
                                                    max={radiusValues.length - 1}
                                                    step="1"
                                                    value={sliderIndex}
                                                    onChange={handleSliderChange}
                                                    className="w-full h-2 bg-fp-dark-100 rounded-lg appearance-none cursor-pointer accent-fp-cyan"
                                                />
                                                <div className="flex justify-between text-xs text-fp-silver/60 mt-1">
                                                    <span>Aus</span>
                                                    <span>5km</span>
                                                    <span>10km</span>
                                                    <span>25km</span>
                                                    <span>50km</span>
                                                    <span>75km</span>
                                                    <span>100km</span>
                                                    <span>DE</span>
                                                </div>
                                            </>
                                        )
                                    })()}

                                    {/* Ausland (Nutzerfeedback 2026-09-30) -- bewusst getrennter Schalter, nicht
                                        Teil des Radius: Entfernung im Inland und Bereitschaft fuer Auslands-
                                        produktionen sind zwei unabhaengige Fragen. */}
                                    <label className="flex items-center gap-3 cursor-pointer mt-4 pt-4 border-t border-fp-cyan/10">
                                        <input
                                            type="checkbox"
                                            name="available_abroad"
                                            checked={formik.values.available_abroad}
                                            onChange={(e) => formik.setFieldValue('available_abroad', e.target.checked)}
                                            className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                                        />
                                        <span className="text-fp-silver text-sm">Ich kann/möchte auch bei Produktionen im Ausland dabei sein</span>
                                    </label>

                                    {/* Preview Map */}
                                    {formik.values.city && (
                                        <div className="mt-4 rounded-lg overflow-hidden">
                                            <EquipmentMap
                                                location={profileLocation}
                                                userDisplayHeight={200}
                                                userDisplayZoom={formik.values.active_radius > 0 ? 8 : 12}
                                                activeRadius={formik.values.active_radius}
                                                isOwnRadiusPreview
                                            />
                                        </div>
                                    )}
                                </div>

                                {/* Mobility Checkboxes */}
                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10 mt-4">
                                    <div className="flex items-center justify-between gap-4 mb-3">
                                        <h4 className="text-fp-silver font-medium flex items-center gap-2">
                                            <Target className="w-4 h-4 text-fp-cyan" />
                                            Mobilität
                                        </h4>
                                        <PrivacyIconSelect
                                            value={formik.values.mobility_visibility}
                                            onChange={handlePrivacyChange}
                                            fieldName="mobility_visibility"
                                        />
                                    </div>
                                    <div className="space-y-3">
                                        <label className="flex items-center gap-3 cursor-pointer">
                                            <input
                                                type="checkbox"
                                                name="has_car"
                                                checked={formik.values.has_car}
                                                onChange={(e) => formik.setFieldValue('has_car', e.target.checked)}
                                                className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                                            />
                                            <span className="text-fp-silver text-sm">Ich besitze ein Auto</span>
                                        </label>
                                        <label className="flex items-center gap-3 cursor-pointer">
                                            <input
                                                type="checkbox"
                                                name="has_drivers_license"
                                                checked={formik.values.has_drivers_license}
                                                onChange={(e) => formik.setFieldValue('has_drivers_license', e.target.checked)}
                                                className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                                            />
                                            <span className="text-fp-silver text-sm">Ich habe einen Führerschein</span>
                                        </label>
                                    </div>
                                </div>

                                {/* Verfügbarkeit für Projekte (2026-10-20, Vorbild Crew United): Wochentage, frei ab, Notiz.
                                    Nur eingeloggte Mitglieder sehen das; Projekte finden so Leute für feste Drehtage. */}
                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10 mt-4">
                                    <h4 className="text-fp-silver font-medium mb-1 flex items-center gap-2">
                                        <CalendarDays className="w-4 h-4 text-fp-cyan" />
                                        Verfügbar für Drehs
                                    </h4>
                                    <p className="text-fp-silver/60 text-xs mb-3">Nur für eingeloggte Mitglieder sichtbar. Leer lassen = keine Angabe.</p>
                                    <div className="flex flex-wrap gap-1.5" role="group" aria-label="Wochentage">
                                        {WEEKDAYS.map(([key, label]) => {
                                            const days = parseDays(formik.values.available_days)
                                            const on = days.includes(key)
                                            return (
                                                <button key={key} type="button" aria-pressed={on}
                                                    onClick={() => formik.setFieldValue('available_days', WEEKDAYS.map(([k]) => k).filter(k => (k === key ? !on : days.includes(k))).join(','))}
                                                    className={`h-10 w-11 rounded-lg border text-sm font-medium ${on ? 'border-fp-cyan bg-fp-cyan/20 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/60'}`}>
                                                    {label}
                                                </button>
                                            )
                                        })}
                                    </div>
                                    <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                                        <label className="text-sm text-fp-silver/80">Frei ab
                                            <input type="date" name="available_from" value={formik.values.available_from || ''}
                                                onChange={(e) => formik.setFieldValue('available_from', e.target.value)}
                                                className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-base text-fp-silver [color-scheme:dark]" />
                                        </label>
                                        <label className="text-sm text-fp-silver/80">Notiz (max. 120 Zeichen)
                                            <input type="text" name="available_note" maxLength={120} value={formik.values.available_note}
                                                onChange={(e) => formik.setFieldValue('available_note', e.target.value)} placeholder="z. B. abends, Ferien in NRW"
                                                className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-base text-fp-silver" />
                                        </label>
                                    </div>
                                </div>

                                {/* Benachrichtigungen -- sicherheitsrelevante Mails (Passwort-Aenderung,
                                    Konto-Loeschung) laufen NICHT hierueber und kommen immer, unabhaengig
                                    von dieser Einstellung. */}
                                <div className="bg-fp-dark rounded-lg p-4 border border-fp-cyan/10 mt-4">
                                    <h4 className="text-fp-silver font-medium mb-3 flex items-center gap-2">
                                        <Mail className="w-4 h-4 text-fp-cyan" />
                                        Benachrichtigungen &amp; Teilnahme
                                    </h4>
                                    <label className="flex items-center gap-3 cursor-pointer">
                                        <input
                                            type="checkbox"
                                            name="notify_new_request_email"
                                            checked={formik.values.notify_new_request_email}
                                            onChange={(e) => formik.setFieldValue('notify_new_request_email', e.target.checked)}
                                            className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                                        />
                                        <span className="text-fp-silver text-sm">Ausleih-Neuigkeiten per E-Mail</span>
                                    </label>
                                    <p className="text-fp-silver/60 text-xs mt-2 ml-7">
                                        Neue Anfragen, Zusagen und Absagen, bestätigte Ausleihen, Rückgaben und Schadensmeldungen – für deine eigenen Anfragen und für deine Anzeigen. Kommentare und Chat-Nachrichten siehst du an der Glocke.
                                    </p>
                                    <p className="text-fp-silver/60 text-xs mt-2">
                                        Wichtige Sicherheitshinweise (Passwort-Änderung, Konto-Löschung) bekommst du immer per E-Mail, unabhängig von dieser Einstellung.
                                    </p>
                                    {/* Teilnahme an Wanderpokalen + Ranglisten (2026-10-28, ein Schalter statt vieler -- Gründer) */}
                                    <label className="mt-4 flex items-center gap-3 cursor-pointer">
                                        <input
                                            type="checkbox"
                                            name="awards_opt_out"
                                            checked={formik.values.awards_opt_out}
                                            onChange={(e) => formik.setFieldValue('awards_opt_out', e.target.checked)}
                                            className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                                        />
                                        <span className="text-fp-silver text-sm">Nicht an öffentlichen Auszeichnungen und Ranglisten teilnehmen</span>
                                    </label>
                                    <p className="text-fp-silver/60 text-xs mt-2 ml-7">
                                        Dann tauchst du (und deine Anzeigen) nicht bei den Wanderpokalen auf der Startseite und nicht in den
                                        Ranglisten für Mitglieder auf. Deine Abzeichen im Profil bleiben.
                                    </p>
                                    {/* Gaeste-Vorschau (30.10.2026): freiwillig, Standard aus */}
                                    <label className="mt-4 flex items-center gap-3 cursor-pointer">
                                        <input
                                            type="checkbox"
                                            name="guest_preview_opt_in"
                                            checked={formik.values.guest_preview_opt_in}
                                            onChange={(e) => formik.setFieldValue('guest_preview_opt_in', e.target.checked)}
                                            className="w-4 h-4 rounded border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-fp-cyan focus:ring-2"
                                        />
                                        <span className="text-fp-silver text-sm">In der Vorschau für Gäste auf der Startseite zeigen</span>
                                    </label>
                                    <p className="text-fp-silver/60 text-xs mt-2 ml-7">
                                        Besucher ohne Konto sehen dann eine Karte mit deinem Vornamen, dem ersten Buchstaben deines Nachnamens, Beruf, Stadt,
                                        bis zu drei Fähigkeiten und deinem Profilfoto – nichts sonst, auch nicht deine Einstellungen oben. Nur für Erwachsene.
                                        Jederzeit wieder ausschaltbar (wirkt nach spätestens einer Minute).
                                    </p>
                                </div>
                            </div>
                            </MobileSection>

                            {/* Section: Sicherheit */}
                            <MobileSection title="Passwort & Geräte" summary="Passwort ändern, andere Geräte abmelden" className="">
                            <div className="border-b border-fp-cyan/20 pb-6">
                                <h3 className="hidden md:flex items-center gap-2 text-lg font-semibold text-fp-silver mb-4">
                                    <Lock className="w-5 h-5 text-fp-cyan" />
                                    Passwort ändern
                                </h3>
                                <div className="space-y-4 max-w-md">
                                    <div>
                                        <label htmlFor="pw-old" className="text-sm text-fp-silver/70 mb-1 block">Aktuelles Passwort</label>
                                        <input
                                            id="pw-old"
                                            type="password"
                                            autoComplete="current-password"
                                            onKeyDown={passwordEnter}
                                            value={passwordData.oldPassword}
                                            onChange={(e) => setPasswordData(prev => ({ ...prev, oldPassword: e.target.value }))}
                                            placeholder="Dein aktuelles Passwort"
                                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                        />
                                    </div>
                                    <div>
                                        <label htmlFor="pw-new" className="text-sm text-fp-silver/70 mb-1 block">Neues Passwort</label>
                                        <input
                                            id="pw-new"
                                            type="password"
                                            autoComplete="new-password"
                                            onKeyDown={passwordEnter}
                                            value={passwordData.newPassword}
                                            onChange={(e) => setPasswordData(prev => ({ ...prev, newPassword: e.target.value }))}
                                            placeholder="Mindestens 12 Zeichen"
                                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                        />
                                    </div>
                                    <div>
                                        <label htmlFor="pw-confirm" className="text-sm text-fp-silver/70 mb-1 block">Neues Passwort bestätigen</label>
                                        <input
                                            id="pw-confirm"
                                            type="password"
                                            autoComplete="new-password"
                                            onKeyDown={passwordEnter}
                                            value={passwordData.confirmPassword}
                                            onChange={(e) => setPasswordData(prev => ({ ...prev, confirmPassword: e.target.value }))}
                                            placeholder="Passwort wiederholen"
                                            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                        />
                                    </div>
                                    <button
                                        type="button"
                                        onClick={handlePasswordChange}
                                        disabled={passwordChanging || (!passwordData.oldPassword && !passwordData.newPassword && !passwordData.confirmPassword)}
                                        className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
                                            passwordChanging || (!passwordData.oldPassword && !passwordData.newPassword && !passwordData.confirmPassword)
                                                ? 'bg-fp-dark-100 text-fp-silver/60 cursor-not-allowed'
                                                : 'bg-fp-amber text-fp-dark hover:bg-fp-cyan'
                                        }`}
                                    >
                                        {passwordChanging ? (
                                            <span className="flex items-center gap-2">
                                                <Loader2 className="w-4 h-4 animate-spin" />
                                                Wird geändert...
                                            </span>
                                        ) : (
                                            'Passwort ändern'
                                        )}
                                    </button>
                                    <p className="text-xs text-fp-silver/60">Nach dem Ändern sind alle anderen Geräte abgemeldet.</p>
                                    <div className="border-t border-fp-cyan/10 pt-4">
                                        <button type="button" onClick={logoutOthers} className="rounded-lg border border-fp-cyan/30 px-4 py-2 text-sm text-fp-cyan hover:bg-fp-cyan/10">
                                            Auf allen anderen Geräten abmelden
                                        </button>
                                        <p className="mt-1 text-xs text-fp-silver/60">Zum Beispiel, wenn du dich an einem fremden Rechner angemeldet hast oder ein Handy verloren ist.</p>
                                    </div>
                                </div>
                            </div>
                            </MobileSection>

                            {/* Section: Zwei-Faktor-Anmeldung (2026-10-20, components/TwoFactor.jsx) -- freiwillig, fuer Admins Pflicht */}
                            <MobileSection title="Zwei-Faktor-Anmeldung" summary="Code aus einer Authenticator-App" className="">
                            <div className="border-b border-fp-cyan/20 pb-6">
                                <TwoFactorSettings />
                            </div>
                            </MobileSection>

                            {/* Section: Website (Owner only) */}
                            {role === 'owner' && (
                                <MobileSection title="Webpräsenz" summary={formik.values.website || formik.values.instagram || 'Website, Instagram'} className="">
                                <div className="border-b border-fp-cyan/20 pb-6">
                                    <h3 className="hidden md:flex items-center gap-2 text-lg font-semibold text-fp-silver mb-4">
                                        <Globe className="w-5 h-5 text-fp-cyan" />
                                        Webpräsenz
                                    </h3>
                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                        <div>
                                            <label className="text-sm text-fp-silver/70 mb-1 block">Website</label>
                                            <input aria-label="Website"
                                                type="text"
                                                name="website"
                                                value={formik.values.website}
                                                onChange={formik.handleChange}
                                                placeholder="https://..."
                                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                            />
                                        </div>
                                        <div>
                                            <label className="text-sm text-fp-silver/70 mb-1 block">Instagram</label>
                                            <input aria-label="Instagram"
                                                type="text"
                                                name="instagram"
                                                value={formik.values.instagram}
                                                onChange={formik.handleChange}
                                                placeholder="@benutzername"
                                                className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan transition"
                                            />
                                        </div>
                                    </div>
                                </div>
                                </MobileSection>
                            )}

                            {/* Actions (Handy: untereinander, 2026-10-21) */}
                            <div className="flex flex-col gap-3 pt-4 sm:flex-row sm:items-center sm:justify-between">
                                <div className="flex w-full flex-wrap gap-3 sm:w-auto">
                                    <button
                                        type="submit"
                                        onClick={() => setHasSubmitted(true)}
                                        className="rounded-lg bg-fp-amber px-6 py-2.5 text-sm font-semibold text-fp-dark outline-none transition duration-200 hover:bg-fp-cyan hover:shadow-[0_0_15px_rgba(0,217,255,0.4)]"
                                    >
                                        Änderungen speichern
                                    </button>

                                    {!toggleDelete ? (
                                        <button
                                            onClick={handleToggleDelete}
                                            type="button"
                                            className="bg-fp-dark border border-fp-magenta/50 text-fp-magenta-50 px-6 py-2.5 rounded-lg hover:bg-fp-magenta-200 hover:text-white transition duration-200"
                                        >
                                            Account löschen
                                        </button>
                                    ) : (
                                        <div className="flex w-full flex-col gap-2 rounded-lg border border-fp-magenta/30 bg-fp-magenta/5 p-3 sm:w-80">
                                            <p className="text-sm text-fp-silver">Dein Konto und deine Daten werden gelöscht. Das lässt sich nicht rückgängig machen.</p>
                                            <label htmlFor="delete-pw" className="text-sm text-fp-silver/80">Zur Bestätigung: dein Passwort</label>
                                            <input id="delete-pw" type="password" autoComplete="current-password" value={deletePw}
                                                onChange={(e) => setDeletePw(e.target.value)}
                                                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); handleDeleteUser() } }}
                                                className="rounded-lg border border-fp-magenta/40 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-magenta" />
                                            {deleteNeedsCode && (
                                                <input aria-label="Code aus der Authenticator-App" inputMode="numeric" autoComplete="one-time-code" value={deleteCode}
                                                    onChange={(e) => setDeleteCode(e.target.value)} placeholder="Code aus der App"
                                                    onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); handleDeleteUser() } }}
                                                    className="rounded-lg border border-fp-magenta/40 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-magenta" />
                                            )}
                                        <div className="flex flex-wrap gap-2">
                                            <button
                                                type="button"
                                                disabled={!deletePw}
                                                onClick={handleDeleteUser}
                                                className="whitespace-nowrap bg-fp-magenta-200 text-white px-5 py-2.5 rounded-lg hover:bg-fp-magenta/80 transition duration-200 disabled:opacity-50"
                                            >
                                                Ja, endgültig löschen
                                            </button>
                                            <button
                                                type="button"
                                                onClick={handleToggleDelete}
                                                className="bg-fp-dark border border-fp-cyan/30 text-fp-silver px-6 py-2.5 rounded-lg hover:bg-fp-dark-100 transition duration-200"
                                            >
                                                Abbrechen
                                            </button>
                                        </div>
                                        </div>
                                    )}
                                </div>
                                <span className="text-sm text-fp-silver/60">* Pflichtfeld</span>
                            </div>
                        </form>
                    </div>
                )}

                {/* Privacy Legend */}
                <div className="mt-8 bg-fp-dark-50 rounded-lg p-4 border border-fp-cyan/20">
                    <h4 className="text-fp-silver font-semibold mb-3">Datenschutz-Legende</h4>
                    <div className="flex flex-wrap gap-6 text-sm">
                        <div className="flex items-center gap-2">
                            <div className="p-1.5 rounded bg-fp-cyan text-fp-dark"><Globe className="w-3.5 h-3.5" /></div>
                            <span className="text-fp-silver">Alle — Öffentlich sichtbar</span>
                        </div>
                        <div className="flex items-center gap-2">
                            <div className="p-1.5 rounded bg-fp-dark-100 text-fp-amber"><Users className="w-3.5 h-3.5" /></div>
                            <span className="text-fp-silver">Kollaborateure — Nur für aktive Projektpartner</span>
                        </div>
                        <div className="flex items-center gap-2">
                            <div className="p-1.5 rounded bg-fp-dark-100 text-fp-silver/60"><Lock className="w-3.5 h-3.5" /></div>
                            <span className="text-fp-silver">Niemand — Nur du kannst es sehen</span>
                        </div>
                    </div>
                </div>

                {role !== 'owner' && <CalendarFeed />}
                <PushSettings />
                <DataExport />

                {/* Debug-Log Export */}
                <div className="mt-6 bg-fp-dark-50 rounded-lg p-4 border border-fp-cyan/10">
                    <h4 className="text-fp-silver/70 text-sm font-semibold mb-2">Debug-Log</h4>
                    <p className="text-fp-silver/60 text-xs mb-3">
                        Falls Probleme auftreten, kannst du dein Aktivitätsprotokoll exportieren und uns zusenden.
                    </p>
                    <div className="flex gap-2">
                        <button
                            type="button"
                            onClick={() => {
                                if (SessionLogger.downloadLog()) {
                                    toast.success('Log heruntergeladen')
                                } else {
                                    toast.info('Kein Log vorhanden')
                                }
                            }}
                            className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-fp-dark border border-fp-cyan/20 text-fp-silver rounded-lg hover:border-fp-cyan/40 transition-colors"
                        >
                            <Download className="w-3.5 h-3.5" />
                            Herunterladen
                        </button>
                        <button
                            type="button"
                            onClick={async () => {
                                if (await SessionLogger.copyToClipboard()) {
                                    toast.success('Log in Zwischenablage kopiert')
                                } else {
                                    toast.info('Kein Log vorhanden')
                                }
                            }}
                            className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-fp-dark border border-fp-cyan/20 text-fp-silver rounded-lg hover:border-fp-cyan/40 transition-colors"
                        >
                            <Copy className="w-3.5 h-3.5" />
                            Kopieren
                        </button>
                    </div>
                </div>
            </div>
            {showAddressSync && (
                <AddressSyncPrompt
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

export default OwnerEditForm
