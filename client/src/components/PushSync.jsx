import { useContext, useEffect } from 'react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { syncPush } from '../utils/push'

// Unsichtbar (2026-11-21, Web-Push): meldet bei jedem Start der angemeldeten Person das Abo dieses Geräts, falls eins da ist. Fragt nie nach einer Erlaubnis.
export default function PushSync() {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const id = currentUser?.id ?? null
  useEffect(() => {
    if (id) syncPush(apiUrl).catch(() => {})
  }, [apiUrl, id])
  return null
}
