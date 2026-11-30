import React from "react";
import { useState, useContext, useRef, useEffect } from 'react'
import { useNavigate } from "react-router";
import {useFormik} from "formik"
import { object, string, boolean } from 'yup'
import ApiUrlContext from "../Api";
import GERMAN_PLZ_DATA from "../data/germanPlzData";
import { Eye, EyeOff } from "lucide-react";

// PLZ-Daten werden aus externer Datei importiert (germanPlzData.js)
// Enthält 2500+ deutsche PLZ für alle Regionen 0-9

// Genaues Alter aus 'YYYY-MM-DD' (Altersregeln 2026-10-06)
function exactAge(iso) {
    if (!iso) return null
    const d = new Date(iso)
    if (isNaN(d)) return null
    const t = new Date()
    return t.getFullYear() - d.getFullYear() - ((t.getMonth() < d.getMonth() || (t.getMonth() === d.getMonth() && t.getDate() < d.getDate())) ? 1 : 0)
}

function UserForm({ addUser }){
    const [error, setError] = useState()
    const navigate = useNavigate()
    const [loading, setLoading] = useState(false)
    const [hasSubmitted, setHasSubmitted] = useState(false)
    const [showPassword, setShowPassword] = useState(false)

    // PLZ Autocomplete State
    const [plzSuggestions, setPlzSuggestions] = useState([])
    const [showPlzDropdown, setShowPlzDropdown] = useState(false)
    const [selectedCity, setSelectedCity] = useState('')
    const plzInputRef = useRef(null)

    const apiUrl = useContext(ApiUrlContext)


    // Nach der Registrierung (2026-10-21): kein automatischer Login mehr. Der Login verlangt eine bestätigte E-Mail
    // (server routes/auth.py) – vorher blieb hier der Lade-Bildschirm „Konto wird erstellt …“ für immer stehen.
    const [done, setDone] = useState(null)   // { email, minor }
    const [resent, setResent] = useState('')
    const resend = () => {
        fetch(`${apiUrl}resend-verification-email-public`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: done.email }),
        }).then(() => setResent('Neue Mail ist unterwegs (falls sie nicht kommt: Spam-Ordner prüfen).'))
          .catch(() => setResent('Keine Verbindung – bitte später noch einmal.'))
    }

    // Geburtsjahr-Optionen (von aktuellem Jahr - 100 bis aktuellem Jahr - 14)
    // Mindestens 14 Jahre alt für Plattform-Nutzung
    const currentYear = new Date().getFullYear()
    const birthYearOptions = []
    for (let year = currentYear - 14; year >= currentYear - 100; year--) {
        birthYearOptions.push(year)
    }

    const formSchema = object({
        firstName: string().required('Vorname erforderlich'),
        lastName: string().required('Nachname erforderlich'),
        email: string()
            .required('E-Mail erforderlich')
            .email('Ungültige E-Mail-Adresse')
            .matches(
                /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/,
                'Bitte gib eine gültige E-Mail-Adresse ein'
            ),
        password: string()
            .required('Passwort erforderlich')
            // 2026-10-16: wie auf dem Server (server/core/passwords.py) -- Laenge statt Zeichen-Pflicht,
            // Passphrasen erlaubt; bekannte Passwoerter lehnt der Server mit eigener Meldung ab.
            .min(12, 'Mindestens 12 Zeichen. Tipp: ein Satz aus 3–4 Wörtern.'),
        confirmPassword: string()
            .required('Passwort-Bestätigung erforderlich')
            .test('passwords-match', 'Passwörter stimmen nicht überein', function(value) {
                return this.parent.password === value
            }),
        postal_code: string()
            .required('PLZ erforderlich')
            .matches(/^[0-9]{5}$/, 'PLZ muss 5 Ziffern haben'),
        birth_year: string().required('Geburtsjahr erforderlich'),
        accepted_terms: boolean().oneOf([true], 'AGB müssen akzeptiert werden'),
        accepted_disclaimer: boolean().oneOf([true], 'Haftungsausschluss muss akzeptiert werden'),
    })

    // PLZ-Autocomplete Handler
    const handlePlzChange = (e) => {
        const value = e.target.value.replace(/\D/g, '').slice(0, 5) // Nur Zahlen, max 5
        formik.setFieldValue('postal_code', value)

        if (value.length >= 1) {
            const matches = GERMAN_PLZ_DATA.filter(item =>
                item.plz.startsWith(value)
            ).slice(0, 5) // Max 5 Vorschläge
            setPlzSuggestions(matches)
            setShowPlzDropdown(matches.length > 0)
        } else {
            setPlzSuggestions([])
            setShowPlzDropdown(false)
        }
        setSelectedCity('')
    }

    const selectPlz = (item) => {
        formik.setFieldValue('postal_code', item.plz)
        setSelectedCity(item.city)
        setShowPlzDropdown(false)
        setPlzSuggestions([])
    }

    // Close dropdown when clicking outside
    useEffect(() => {
        const handleClickOutside = (e) => {
            if (plzInputRef.current && !plzInputRef.current.contains(e.target)) {
                setShowPlzDropdown(false)
            }
        }
        document.addEventListener('mousedown', handleClickOutside)
        return () => document.removeEventListener('mousedown', handleClickOutside)
    }, [])

    //user POST
    const formik = useFormik({
        initialValues: {
            firstName: '',
            lastName: '',
            email: '',
            password: '',
            confirmPassword: '',
            postal_code: '',
            birth_year: '',
            birth_date_full: '',   // nur bei möglichen Minderjährigen (Altersregeln 2026-10-06)
            parent_email: '',
            usage_purposes: [],
            accepted_terms: false,
            accepted_disclaimer: false,
            has_liability_insurance: false,
            is_over_18_confirmed: false,
            website: '',  // Honeypot: bleibt immer leer — Bots füllen es aus
        },
        validationSchema: formSchema,
        validateOnChange: false,  // Nicht bei jedem Tastendruck validieren
        validateOnBlur: false,    // Nicht beim Verlassen des Feldes validieren
        onSubmit: (values, { setSubmitting }) => {
          // Altersregeln (2026-10-06, server/core/age.py): bei möglichen Minderjährigen das volle Datum
          const yearsAgo = currentYear - parseInt(values.birth_year)
          if (yearsAgo <= 19 && !values.birth_date_full) {
            setError('Bitte gib dein genaues Geburtsdatum an.')
            return
          }
          const dob = yearsAgo <= 19 ? values.birth_date_full : `${values.birth_year}-01-01`
          const age = exactAge(dob)
          if (age !== null && age < 14) {
            setError('Unter 14 Jahren geht CrewKit nur zusammen mit deinen Eltern (Eltern-Konto, kommt bald).')
            return
          }
          setLoading(true)
          // Convert usage_purposes array to comma-separated string
          const submissionData = {
            ...values,
            usage_purposes: values.usage_purposes.join(','),
            date_of_birth: dob, // Backend erwartet date_of_birth
          }
          if (age === null || age >= 18) delete submissionData.parent_email
          const ref = new URLSearchParams(window.location.search).get('ref')   // Einladungs-Link
          if (ref) submissionData.ref = ref
          delete submissionData.birth_year
          delete submissionData.birth_date_full
          delete submissionData.confirmPassword

            fetch(`${apiUrl}users` , {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(submissionData)
            })
                .then(res => {
                    if (res.ok){
                        res.json().then(() => {
                            setLoading(false)
                            setDone({ email: values.email, minor: age !== null && age < 18 })
                            window.scrollTo({ top: 0 })
                        })
                    } else {
                        res.json().then(err => {
                            setError(err.error || err.message || 'Ein Fehler ist aufgetreten')
                            setLoading(false)
                        })
                    }
                })
                .catch(() => {
                    setError('Verbindungsfehler. Bitte versuche es erneut.')
                    setLoading(false)
                })
        }
    })




    // <form className="form" onSubmit={formik.handleSubmit}> FOR THE LOVE OF GOD INCLUDE THE SUBMIT IN THE FORM
    // MAKE 2 FORM COMPONENTS, CONDITIONALLY RENDER THOSE 2


    // Handle checkbox changes for multiple-choice purposes
    const handlePurposeChange = (purpose) => {
        const currentPurposes = formik.values.usage_purposes
        if (currentPurposes.includes(purpose)) {
            // Remove if already selected
            formik.setFieldValue('usage_purposes', currentPurposes.filter(p => p !== purpose))
        } else {
            // Add if not selected
            formik.setFieldValue('usage_purposes', [...currentPurposes, purpose])
        }
    }

    const yearsAgo = formik.values.birth_year ? currentYear - parseInt(formik.values.birth_year) : null
    const needsFullDate = yearsAgo !== null && yearsAgo <= 19
    const selectedAge = needsFullDate ? exactAge(formik.values.birth_date_full) : yearsAgo
    const isUnder18 = selectedAge !== null && selectedAge < 18
    const isUnder14 = selectedAge !== null && selectedAge < 14

    const purposeOptions = [
        'Equipment leihen',
        'Equipment verleihen',
        'Leute finden (Crew)',
        'Projekte finden',
        'Sonstiges'
    ]

    return (
    <div className="bg-fp-dark min-h-screen py-12 sm:py-16 lg:py-20">
        {loading && (
          <div className="fixed inset-0 bg-fp-dark/90 backdrop-blur-sm z-50 flex justify-center items-center">
            <div className="flex flex-col items-center justify-center">
              <div className="animate-spin rounded-full h-32 w-32 border-b-4 border-fp-cyan shadow-[0_0_30px_rgba(0,217,255,0.5)]"></div>
              <p className="mt-6 text-fp-silver text-xl font-light tracking-wide">Konto wird erstellt...</p>
            </div>
          </div>
        )}

        <div className="mx-auto max-w-2xl px-4 md:px-8">
            {/* Hero Section */}
            <div className="mb-12 text-center">
                <h1 className="mb-4 text-4xl font-bold text-fp-silver md:text-5xl lg:text-6xl">
                    Willkommen bei <span className="text-fp-cyan">CrewKit</span>
                </h1>
                <p className="mx-auto max-w-xl text-fp-silver/70 text-lg md:text-xl font-light">
                    Nur wenige Felder – dann kannst du loslegen
                </p>
            </div>

            {done ? (
              <div className="space-y-4 rounded-xl border border-fp-cyan/30 bg-fp-dark-50 p-6 text-fp-silver">
                <h2 className="ck-pixelschrift text-2xl font-semibold">Fast geschafft!</h2>
                <p>Wir haben dir eine E-Mail an <strong className="break-all">{done.email}</strong> geschickt. Öffne den Link darin – danach kannst du dich anmelden. Hattest du schon ein Konto, steht in der Mail, wie du dich anmeldest.</p>
                {done.minor && <p className="text-sm text-fp-amber">Du bist unter 18: Deine Eltern bekommen auch eine E-Mail. Bis sie zustimmen, kannst du dich umsehen, aber noch nichts anbieten oder anfragen.</p>}
                <div className="flex flex-wrap gap-3 pt-2">
                  <button type="button" onClick={() => navigate('/login')} className="rounded-lg bg-fp-amber px-5 py-2.5 font-semibold text-fp-dark hover:bg-fp-cyan">Zur Anmeldung</button>
                  <button type="button" onClick={resend} className="rounded-lg border border-fp-cyan/30 px-4 py-2.5 text-sm text-fp-cyan hover:bg-fp-cyan/10">Mail nicht bekommen? Neu senden</button>
                </div>
                {resent && <p role="status" className="text-sm text-fp-silver/70">{resent}</p>}
              </div>
            ) : (
            <form onSubmit={formik.handleSubmit} className="space-y-6">
                {/* Honeypot — für Bots unsichtbar, muss leer bleiben */}
                <input
                    type="text"
                    name="website"
                    value={formik.values.website}
                    onChange={formik.handleChange}
                    tabIndex={-1}
                    autoComplete="off"
                    aria-hidden="true"
                    style={{ position: 'absolute', left: '-9999px', opacity: 0, height: 0 }}
                />

                {/* Error Display - nur nach Submit anzeigen */}
                {hasSubmitted && ((formik.errors && Object.keys(formik.errors).length > 0) || error) && (
                    <div className="bg-fp-magenta/10 border border-fp-magenta/30 rounded-lg p-4">
                        {formik.errors && Object.entries(formik.errors).map(([field, err]) => (
                            <p key={field + err} className="text-fp-magenta-50 text-sm mb-1">• {err}</p>
                        ))}
                        {error && <p className="text-fp-magenta-50 text-sm">• {error}</p>}
                    </div>
                )}

                {/* Grid for Name Fields */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {/* First Name */}
                    <div>
                        <label htmlFor="firstName" className="block mb-2 text-sm text-fp-silver font-medium">
                            Vorname *
                        </label>
                        <input
                            type="text"
                            id="firstName"
                            name="firstName"
                            autoComplete="given-name"
                            value={formik.values.firstName}
                            onChange={formik.handleChange}
                            className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition-all duration-200 focus:border-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.3)]"
                            placeholder="Max"
                        />
                    </div>

                    {/* Last Name */}
                    <div>
                        <label htmlFor="lastName" className="block mb-2 text-sm text-fp-silver font-medium">
                            Nachname *
                        </label>
                        <input
                            type="text"
                            id="lastName"
                            name="lastName"
                            autoComplete="family-name"
                            value={formik.values.lastName}
                            onChange={formik.handleChange}
                            className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition-all duration-200 focus:border-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.3)]"
                            placeholder="Mustermann"
                        />
                    </div>
                </div>

                {/* Email */}
                <div>
                    <label htmlFor="email" className="block mb-2 text-sm text-fp-silver font-medium">
                        E-Mail *
                    </label>
                    <input
                        type="email"
                        id="email"
                        name="email"
                        autoComplete="email"
                        value={formik.values.email}
                        onChange={formik.handleChange}
                        className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition-all duration-200 focus:border-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.3)]"
                        placeholder="max@beispiel.de"
                    />
                </div>

                {/* Password */}
                <div>
                    <label htmlFor="password" className="block mb-2 text-sm text-fp-silver font-medium">
                        Passwort *
                    </label>
                    <div className="relative">
                        <input
                            type={showPassword ? "text" : "password"}
                            id="password"
                            name="password"
                            autoComplete="new-password"
                            value={formik.values.password}
                            onChange={formik.handleChange}
                            className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-3 pr-12 text-fp-silver placeholder-fp-silver/55 outline-none transition-all duration-200 focus:border-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.3)]"
                            placeholder="••••••••"
                        />
                        <button
                            type="button"
                            onClick={() => setShowPassword(v => !v)}
                            className="absolute right-2 top-1/2 -translate-y-1/2 p-2 text-fp-silver/60 hover:text-fp-cyan transition-colors"
                            title={showPassword ? "Passwort verbergen" : "Passwort anzeigen"}
                            tabIndex={-1}
                        >
                            {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                        </button>
                    </div>
                    <p className="mt-1 text-fp-silver/55 text-xs">Mind. 12 Zeichen. Am besten ein Satz aus 3–4 Wörtern, z. B. „Kamera leihen statt kaufen 2027“ (nicht dieses Beispiel nehmen).</p>
                </div>

                {/* Confirm Password */}
                <div>
                    <label htmlFor="confirmPassword" className="block mb-2 text-sm text-fp-silver font-medium">
                        Passwort bestätigen *
                    </label>
                    <input
                        type={showPassword ? "text" : "password"}
                        id="confirmPassword"
                        name="confirmPassword"
                        autoComplete="new-password"
                        value={formik.values.confirmPassword}
                        onChange={formik.handleChange}
                        className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition-all duration-200 focus:border-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.3)]"
                        placeholder="••••••••"
                    />
                </div>

                {/* Grid for PLZ and Birth Year */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {/* Postal Code with Autocomplete */}
                    <div ref={plzInputRef} className="relative">
                        <label htmlFor="postal_code" className="block mb-2 text-sm text-fp-silver font-medium">
                            PLZ *
                        </label>
                        <input
                            type="text"
                            id="postal_code"
                            name="postal_code"
                            inputMode="numeric"
                            value={formik.values.postal_code}
                            onChange={handlePlzChange}
                            onFocus={() => {
                                if (plzSuggestions.length > 0) setShowPlzDropdown(true)
                            }}
                            className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition-all duration-200 focus:border-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.3)]"
                            placeholder="z.B. 40213"
                            autoComplete="off"
                        />
                        {selectedCity && (
                            <p className="mt-1 text-fp-cyan text-sm">{selectedCity}</p>
                        )}

                        {/* PLZ Dropdown */}
                        {showPlzDropdown && plzSuggestions.length > 0 && (
                            <div className="absolute z-50 w-full mt-1 bg-fp-dark-50 border border-fp-cyan/30 rounded-lg shadow-lg max-h-48 overflow-y-auto">
                                {plzSuggestions.map((item, idx) => (
                                    <button
                                        key={`${item.plz}-${idx}`}
                                        type="button"
                                        onClick={() => selectPlz(item)}
                                        className="w-full px-4 py-2 text-left text-fp-silver hover:bg-fp-cyan/20 transition-colors flex justify-between items-center"
                                    >
                                        <span className="font-medium">{item.plz}</span>
                                        <span className="text-fp-silver/60 text-sm">{item.city}</span>
                                    </button>
                                ))}
                            </div>
                        )}
                    </div>

                    {/* Birth Year */}
                    <div>
                        <label htmlFor="birth_year" className="block mb-2 text-sm text-fp-silver font-medium">
                            Geburtsjahr *
                        </label>
                        <select
                            id="birth_year"
                            name="birth_year"
                            value={formik.values.birth_year}
                            onChange={formik.handleChange}
                            className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-3 text-fp-silver outline-none transition-all duration-200 focus:border-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.3)]"
                        >
                            <option value="" className="text-fp-silver/55">Jahr wählen</option>
                            {birthYearOptions.map(year => (
                                <option key={year} value={year}>{year}</option>
                            ))}
                        </select>
                        {needsFullDate && (
                            <div className="mt-2">
                                <label htmlFor="birth_date_full" className="block mb-1 text-xs text-fp-silver/70">Genaues Geburtsdatum (für die Altersregeln)</label>
                                <input type="date" id="birth_date_full" name="birth_date_full" value={formik.values.birth_date_full}
                                    onChange={formik.handleChange} max={new Date().toISOString().slice(0, 10)}
                                    className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-2 text-fp-silver outline-none focus:border-fp-cyan" />
                            </div>
                        )}
                    </div>
                </div>

                {/* Multiple-Choice Section */}
                <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                    <label className="block mb-4 text-fp-silver font-medium">
                        Wofür möchtest du CrewKit nutzen? <span className="text-fp-silver/60 text-sm font-normal">(Mehrfachauswahl möglich)</span>
                    </label>

                    <div className="space-y-3">
                        {purposeOptions.map((purpose) => (
                            <label
                                key={purpose}
                                className="flex items-center space-x-3 cursor-pointer group"
                            >
                                <input
                                    type="checkbox"
                                    checked={formik.values.usage_purposes.includes(purpose)}
                                    onChange={() => handlePurposeChange(purpose)}
                                    className="w-5 h-5 rounded border-2 border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-2 focus:ring-fp-cyan/50 focus:ring-offset-0 cursor-pointer transition-all"
                                />
                                <span className="text-fp-silver/80 group-hover:text-fp-cyan transition-colors">
                                    {purpose}
                                </span>
                            </label>
                        ))}
                    </div>

                    {formik.values.usage_purposes.includes('Sonstiges') && (
                        <div className="mt-4">
                            <input aria-label="Anderes Vorhaben"
                                type="text"
                                placeholder="Bitte beschreibe kurz dein Vorhaben..."
                                className="w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-4 py-3 text-fp-silver placeholder-fp-silver/55 outline-none transition-all duration-200 focus:border-fp-cyan focus:shadow-[0_0_15px_rgba(0,217,255,0.3)]"
                            />
                        </div>
                    )}
                </div>

                {/* Rechtliche Zustimmung */}
                <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
                    <label className="block mb-4 text-fp-silver font-medium">
                        Rechtliche Zustimmung *
                    </label>

                    <div className="space-y-4">
                        {/* Über 18 / Unter 18 Hinweis */}
                        {isUnder14 ? (
                            <div className="bg-fp-magenta/10 border border-fp-magenta/30 rounded-lg p-3">
                                <p className="text-fp-magenta-50 text-sm">
                                    Unter 14 Jahren geht CrewKit nur zusammen mit deinen Eltern. Ein Eltern-Konto, über das du mitmachen kannst, kommt bald.
                                </p>
                            </div>
                        ) : isUnder18 ? (
                            <div className="bg-fp-amber/10 border border-fp-amber/30 rounded-lg p-3 space-y-2">
                                <p className="text-fp-amber text-sm">
                                    Du bist unter 18. Wir schicken deinen Eltern eine E-Mail. Erst wenn sie zustimmen, kannst du schreiben und mitmachen.
                                    {selectedAge < 16
                                        ? ' Ausleihen schließen bis 16 deine Eltern für dich ab.'
                                        : ' Mit 16 und 17 kannst du kostenlose Angebote bis 500 € Wert ausleihen – jede Ausleihe bestätigen deine Eltern per E-Mail.'}
                                </p>
                                <label htmlFor="parent_email" className="block text-xs text-fp-silver/80">E-Mail-Adresse eines Elternteils *
                                    <input type="email" id="parent_email" name="parent_email" value={formik.values.parent_email} onChange={formik.handleChange}
                                        className="mt-1 w-full rounded-lg bg-fp-dark-100 border border-fp-cyan/20 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan" />
                                </label>
                            </div>
                        ) : (
                            <label className="flex items-start space-x-3 cursor-pointer group">
                                <input
                                    type="checkbox"
                                    checked={formik.values.is_over_18_confirmed}
                                    onChange={() => formik.setFieldValue('is_over_18_confirmed', !formik.values.is_over_18_confirmed)}
                                    className="w-5 h-5 mt-0.5 rounded border-2 border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-2 focus:ring-fp-cyan/50 focus:ring-offset-0 cursor-pointer transition-all"
                                />
                                <span className="text-fp-silver/80 group-hover:text-fp-cyan transition-colors">
                                    Ich bin über 18 Jahre alt
                                </span>
                            </label>
                        )}

                        {/* AGB */}
                        <label className="flex items-start space-x-3 cursor-pointer group">
                            <input
                                type="checkbox"
                                checked={formik.values.accepted_terms}
                                onChange={() => formik.setFieldValue('accepted_terms', !formik.values.accepted_terms)}
                                className="w-5 h-5 mt-0.5 rounded border-2 border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-2 focus:ring-fp-cyan/50 focus:ring-offset-0 cursor-pointer transition-all"
                            />
                            <span className="text-fp-silver/80 group-hover:text-fp-cyan transition-colors">
                                Ich akzeptiere die <a href="/terms/and/conditions" className="text-fp-cyan underline hover:text-fp-amber" onClick={e => e.stopPropagation()} target="_blank" rel="noopener noreferrer">AGB</a> *
                            </span>
                        </label>

                        {/* Haftungsausschluss */}
                        <label className="flex items-start space-x-3 cursor-pointer group">
                            <input
                                type="checkbox"
                                checked={formik.values.accepted_disclaimer}
                                onChange={() => formik.setFieldValue('accepted_disclaimer', !formik.values.accepted_disclaimer)}
                                className="w-5 h-5 mt-0.5 rounded border-2 border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-2 focus:ring-fp-cyan/50 focus:ring-offset-0 cursor-pointer transition-all"
                            />
                            <span className="text-fp-silver/80 group-hover:text-fp-cyan transition-colors">
                                Ich habe den <a href="/haftungsausschluss" className="text-fp-cyan underline hover:text-fp-amber" onClick={e => e.stopPropagation()} target="_blank" rel="noopener noreferrer">Haftungsausschluss</a> gelesen und akzeptiere diesen *
                            </span>
                        </label>

                        {/* Optional: Haftpflichtversicherung */}
                        <label className="flex items-start space-x-3 cursor-pointer group">
                            <input
                                type="checkbox"
                                checked={formik.values.has_liability_insurance}
                                onChange={() => formik.setFieldValue('has_liability_insurance', !formik.values.has_liability_insurance)}
                                className="w-5 h-5 mt-0.5 rounded border-2 border-fp-cyan/30 bg-fp-dark-100 text-fp-cyan focus:ring-2 focus:ring-fp-cyan/50 focus:ring-offset-0 cursor-pointer transition-all"
                            />
                            <span className="text-fp-silver/80 group-hover:text-fp-cyan transition-colors">
                                Ich besitze eine private Haftpflichtversicherung <span className="text-fp-silver/60">(optional)</span>
                            </span>
                        </label>
                    </div>
                </div>

                {/* Info Box */}
                <div className="bg-fp-cyan/5 border border-fp-cyan/20 rounded-lg p-4">
                    <p className="text-fp-silver/70 text-sm">
                        Weitere Details wie Adresse, Telefon und Bio kannst du nach der Registrierung in deinem Profil ergänzen.
                    </p>
                </div>

                {/* Submit Button */}
                <div className="flex flex-col sm:flex-row items-center justify-between gap-4 pt-4">
                    <button
                        type="submit"
                        onClick={() => setHasSubmitted(true)}
                        disabled={loading}
                        className="w-full sm:w-auto bg-fp-amber hover:bg-fp-magenta text-fp-dark font-bold px-10 py-4 rounded-lg transition-all duration-300 transform hover:scale-105 hover:shadow-[0_0_25px_rgba(244,164,96,0.5)] focus:outline-none focus:ring-2 focus:ring-fp-cyan focus:ring-offset-2 focus:ring-offset-fp-dark disabled:opacity-50 disabled:cursor-not-allowed disabled:transform-none"
                    >
                        {loading ? 'Wird erstellt...' : 'Account erstellen'}
                    </button>
                    <span className="text-fp-silver/60 text-sm">* Pflichtfelder</span>
                </div>
            </form>
            )}
        </div>
    </div>
    )
}

export default UserForm;