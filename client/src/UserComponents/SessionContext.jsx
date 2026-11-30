import React, { createContext, useState, useContext, useEffect, useRef, useCallback } from 'react';
import { toast } from 'react-toastify';
import SessionLogger from '../utils/SessionLogger';
import { getCookie } from '../utils/apiRequest';

const SessionContext = createContext();

export const UserSessionContext = () => useContext(SessionContext)

export const SessionProvider = ({ children }) => {
  const [currentUser, setCurrentUser] = useState()
  const [role, setRole] = useState('')
  const apiUrl=import.meta.env.VITE_API_URL

// useCallback (2026-09-30): checkSession bleibt ueber alle Renders DIESELBE Funktion.
// Vorher entstand bei jeder Sitzungspruefung eine neue -- Komponenten, die davon
// abhaengen (z.B. NavBar-Benachrichtigungen), liefen dadurch staendig neu an.
const checkSession = useCallback(() => {
  return new Promise((resolve, reject) => {
    // F144 (30.10.2026): Ohne Anmelde-Hinweis gar nicht erst fragen. Der Server setzt beim Login neben dem unsichtbaren Sitzungs-Cookie
    // das lesbare Cookie csrf_access_token (gleiche Laufzeit, Abmelden loescht beide). Fehlt es, ist die Person ein Gast -- das spart
    // jedem Gast einen Abruf, der sonst mit 401 beantwortet wurde (roter Eintrag in der Konsole, 401 im Server-Protokoll).
    // Steht das Cookie noch, die Sitzung ist aber abgelaufen/beendet, antwortet der Server wie bisher mit 401 (unten behandelt).
    if (!getCookie('csrf_access_token')) {
      setCurrentUser(null)
      setRole('')
      resolve(null)
      return
    }
    fetch(`${apiUrl}check_session`, {
      credentials: 'include'
    })
    .then(async (response) => {
      const contentType = response.headers.get("content-type");

      // Check if response is JSON before parsing
      if (contentType && contentType.includes("application/json")) {
        const data = await response.json();

        if (response.ok) {
          if (data.role === 'user' || data.role === 'owner' || data.role === 'admin') {
            setCurrentUser(data.details)
            setRole(data.role)
            resolve(data.details)
          } else {
            reject(new Error('No valid user role found'))
          }
        } else if (response.status === 401) {
          // Not authenticated - this is normal on first load
          setCurrentUser(null)
          setRole('')
          resolve(null)
        } else {
          reject(new Error(`Session check failed with status: ${response.status}`))
        }
      } else {
        // Response is not JSON (probably HTML error page)
        const text = await response.text();
        console.warn('Non-JSON response from check_session:', text.substring(0, 100));
        setCurrentUser(null)
        setRole('')
        resolve(null)
      }
    })
    .catch(error => {
      console.error('Error during session check:', error)
      setCurrentUser(null)
      setRole('')
      resolve(null) // Resolve instead of reject to prevent app crash
    })
  })
}, [apiUrl])
  // Run session check on mount (checkSession ist stabil -> laeuft genau einmal)
  useEffect(() => {
    checkSession()
  }, [checkSession])

  // Server hat die Sitzung beendet (utils/apiRequest.js, 2026-10-21): abmelden + einmal Bescheid geben
  useEffect(() => {
    const onRelogin = (e) => {
      setCurrentUser(null)
      setRole('')
      toast.info(e.detail || 'Bitte melde dich neu an.', { toastId: 'relogin' })
    }
    window.addEventListener('crewkit:relogin', onRelogin)
    return () => window.removeEventListener('crewkit:relogin', onRelogin)
  }, [])

  // Session Logger: start on login, end on logout
  const prevRole = useRef(role)
  useEffect(() => {
    if (role && !prevRole.current) {
      SessionLogger.startSession(role)
    } else if (!role && prevRole.current) {
      SessionLogger.endSession()
    }
    prevRole.current = role
  }, [role])

  return (
    <SessionContext.Provider value={{ currentUser, role, setCurrentUser, setRole, checkSession }}>
      {children}
    </SessionContext.Provider>
  )
}

export default SessionContext;