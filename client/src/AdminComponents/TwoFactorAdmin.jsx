import React, { useContext, useState } from 'react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// Zwei-Faktor-Stand einer Person im Admin-Detail (2026-10-20). Zurücksetzen nur Super-Admin, mit Begründung
// (z. B. wie die Person sich ausgewiesen hat) -- Server: routes/two_factor.py AdminTwoFactorReset, steht im Protokoll.
export default function TwoFactorAdmin({ type, id, enabled, isSuperAdmin }) {
  const apiUrl = useContext(ApiUrlContext)
  const [on, setOn] = useState(!!enabled)
  const reset = async () => {
    const reason = window.prompt('Zwei-Faktor zurücksetzen. Wie hat sich die Person ausgewiesen? (mind. 10 Zeichen)')
    if (reason === null) return
    const { ok, data } = await apiRequest(apiUrl, 'admin/2fa-reset', 'POST', { person_type: type, id, reason })
    if (!ok) return toast.error(errorText(data))
    toast.success('Zurückgesetzt – die Person bekommt Glocke und Mail')
    setOn(false)
  }
  return (
    <div>
      <span className="text-fp-silver/60 text-xs">Zwei-Faktor</span>
      <p className={on ? 'text-green-400' : 'text-fp-silver'}>
        {on ? 'an' : 'aus'}
        {on && isSuperAdmin && <button type="button" onClick={reset} className="ml-2 text-xs text-fp-cyan underline">Zurücksetzen</button>}
      </p>
    </div>
  )
}
