import React, { useContext, useState } from 'react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { Eye, EyeOff, Shield } from 'lucide-react'
import { toast } from 'react-toastify'
import { getCookie } from '../utils/apiRequest'
import TwoFactorSettings from '../components/TwoFactor'

// Eigenes, bewusst schlankes Konto-Panel fuer Admin/Moderator-Accounts --
// Nutzerfeedback 2026-09-29: ein Admin braucht keine der marktplatz-typischen
// Felder (Auto/Fuehrerschein, Skills, "Mein Equipment" etc., siehe UserProfile.jsx)
// und soll bewusst nicht ins "Alltagsgeschaeft" der Plattform eingebunden sein.
// GET /user/<id> blockt Admin-Profile absichtlich (siehe app.py, "Admin-Profile
// sind nicht oeffentlich zugaenglich") -- UserProfile.jsx ist fuer diesen Account-
// Typ also gar nicht erreichbar. Name/Foto laufen ueber den normalen PATCH
// /user/<id> (Admin darf sich selbst patchen), das Passwort ueber den bisher
// ungenutzten, aber bereits fertigen Endpoint UserPasswordChange (prueft das
// alte Passwort -- sicherer als der Forgot-Password-Mail-Umweg, den es vorher
// als einzige Option gab).
function AdminAccountSettings() {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser, setCurrentUser } = UserSessionContext()

  const [firstName, setFirstName] = useState(currentUser?.firstName || '')
  const [lastName, setLastName] = useState(currentUser?.lastName || '')
  const [profileImage, setProfileImage] = useState(currentUser?.profileImage || '')
  const [savingProfile, setSavingProfile] = useState(false)

  const [oldPassword, setOldPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPasswords, setShowPasswords] = useState(false)
  const [savingPassword, setSavingPassword] = useState(false)

  const handleProfileSave = async (e) => {
    e.preventDefault()
    setSavingProfile(true)
    try {
      const res = await fetch(`${apiUrl}user/${currentUser.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ firstName, lastName, profileImage }),
      })
      if (res.ok) {
        const updated = await res.json()
        setCurrentUser(prev => ({ ...prev, firstName: updated.firstName, lastName: updated.lastName, profileImage: updated.profileImage }))
        toast.success('Gespeichert')
      } else {
        toast.error('Speichern fehlgeschlagen')
      }
    } catch {
      toast.error('Netzwerkfehler — bitte erneut versuchen.')
    }
    setSavingProfile(false)
  }

  const handlePasswordSave = async (e) => {
    e.preventDefault()
    if (newPassword !== confirmPassword) {
      toast.error('Die beiden neuen Passwörter stimmen nicht überein.')
      return
    }
    setSavingPassword(true)
    try {
      const res = await fetch(`${apiUrl}user/${currentUser.id}/change_password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
      })
      const data = await res.json().catch(() => ({}))
      if (res.ok) {
        toast.success(data.message || 'Passwort geändert')
        setOldPassword(''); setNewPassword(''); setConfirmPassword('')
      } else {
        toast.error(data.error || 'Passwort ändern fehlgeschlagen')
      }
    } catch {
      toast.error('Netzwerkfehler — bitte erneut versuchen.')
    }
    setSavingPassword(false)
  }

  const pwType = showPasswords ? 'text' : 'password'

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-fp-silver mb-1">Mein Konto</h2>
        <p className="text-fp-silver/60 text-sm">
          Nur das, was ein Admin-Konto tatsächlich braucht — keine Marktplatz-Funktionen.
        </p>
      </div>

      <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6 flex items-center gap-3">
        <div className="w-10 h-10 rounded-full bg-fp-magenta/20 flex items-center justify-center shrink-0">
          <Shield className="w-5 h-5 text-fp-magenta-50" />
        </div>
        <p className="text-fp-silver/70 text-sm">
          {currentUser?.is_super_admin ? 'Super-Admin' : 'Moderator'} — Rolle wird nur von einem anderen Super-Admin vergeben, nicht hier.
        </p>
      </div>

      <form onSubmit={handleProfileSave} className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6 space-y-4">
        <h3 className="text-lg font-semibold text-fp-silver">Name & Profilbild</h3>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-fp-silver/60 text-xs mb-1">Vorname</label>
            <input aria-label="Vorname"
              value={firstName} onChange={e => setFirstName(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-fp-dark-100 border border-fp-cyan/30 text-fp-silver text-sm focus:outline-none focus:border-fp-cyan"
            />
          </div>
          <div>
            <label className="block text-fp-silver/60 text-xs mb-1">Nachname</label>
            <input aria-label="Nachname"
              value={lastName} onChange={e => setLastName(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-fp-dark-100 border border-fp-cyan/30 text-fp-silver text-sm focus:outline-none focus:border-fp-cyan"
            />
          </div>
        </div>
        <div>
          <label className="block text-fp-silver/60 text-xs mb-1">Profilbild-URL (optional)</label>
          <input aria-label="Profilbild-URL (optional)"
            value={profileImage} onChange={e => setProfileImage(e.target.value)}
            placeholder="https://…"
            className="w-full px-3 py-2 rounded-lg bg-fp-dark-100 border border-fp-cyan/30 text-fp-silver text-sm focus:outline-none focus:border-fp-cyan"
          />
        </div>
        <button
          type="submit" disabled={savingProfile}
          className="px-5 py-2 rounded-lg bg-fp-cyan text-fp-dark text-sm font-semibold hover:bg-fp-cyan/80 transition-colors disabled:opacity-50"
        >
          {savingProfile ? 'Speichert…' : 'Speichern'}
        </button>
      </form>

      <form onSubmit={handlePasswordSave} className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6 space-y-4">
        <h3 className="text-lg font-semibold text-fp-silver">Passwort ändern</h3>

        {[
          { label: 'Aktuelles Passwort', value: oldPassword, set: setOldPassword },
          { label: 'Neues Passwort', value: newPassword, set: setNewPassword },
          { label: 'Neues Passwort bestätigen', value: confirmPassword, set: setConfirmPassword },
        ].map(({ label, value, set }) => (
          <div className="relative" key={label}>
            <label className="block text-fp-silver/60 text-xs mb-1">{label}</label>
            <input aria-label={label}
              type={pwType} value={value} onChange={e => set(e.target.value)}
              className="w-full px-3 py-2 pr-10 rounded-lg bg-fp-dark-100 border border-fp-cyan/30 text-fp-silver text-sm focus:outline-none focus:border-fp-cyan"
            />
            <button
              type="button" onClick={() => setShowPasswords(v => !v)}
              className="absolute right-3 bottom-2 text-fp-silver/60 hover:text-fp-cyan transition-colors"
              title={showPasswords ? 'Passwörter verbergen' : 'Passwörter anzeigen'} tabIndex={-1}
            >
              {showPasswords ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
            </button>
          </div>
        ))}

        <button
          type="submit" disabled={savingPassword}
          className="px-5 py-2 rounded-lg bg-fp-cyan text-fp-dark text-sm font-semibold hover:bg-fp-cyan/80 transition-colors disabled:opacity-50"
        >
          {savingPassword ? 'Speichert…' : 'Passwort ändern'}
        </button>
      </form>

      {/* Zwei-Faktor (2026-10-20): fuer Admins Pflicht -- hier neue Wiederherstellungs-Codes oder neues Handy */}
      <div className="bg-fp-dark-50 rounded-lg border border-fp-cyan/20 p-6">
        <h3 className="mb-2 text-lg font-semibold text-fp-silver md:hidden">Zwei-Faktor-Anmeldung</h3>
        <TwoFactorSettings />
      </div>
    </div>
  )
}

export default AdminAccountSettings
