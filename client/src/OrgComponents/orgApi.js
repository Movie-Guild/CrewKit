import { getCookie } from '../utils/apiRequest'
// Kleiner fetch-Helfer fuer die Institutions-Seiten (mit Login-Cookie + CSRF).
export async function call(apiUrl, url, method = 'GET', body) {
  const r = await fetch(`${apiUrl}${url}`, {
    method, credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = r.status === 204 ? {} : await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || 'Hat nicht geklappt')
  return data
}
