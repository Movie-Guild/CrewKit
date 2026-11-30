import { getCookie } from '../utils/apiRequest'
// Bild-Upload auf den EIGENEN Server -- ersetzt Google Firebase.
// Grund: Firebase widersprach der Privacy-first-Philosophie, war ein Umzugs-Blocker
// (fremder Account) und die Ursache fuer kaputte Uploads + nicht ladende Bilder in
// Safari. Jetzt liegt alles same-origin auf dem eigenen Server.
//
// Nutzung:  const url = await uploadImage(apiUrl, file, 'project')
// Rueckgabe: relative URL wie '/uploads/project/<uuid>.jpg' -- funktioniert in Dev
// ueber den CRA-Proxy und in Prod ueber nginx (gleiche Herkunft).

const MAX_SIDE = 2048                  // wie der Server (core/uploads.py MASTER_MAX)
const MAX_BYTES = 8 * 1024 * 1024      // Server-Grenze
const SHRINK_FROM = 1.5 * 1024 * 1024  // kleinere Dateien unveraendert schicken

// Grosse Fotos schon im Browser verkleinern (B5 2026-10-21): Handy-Fotos haben 3-12 MB, der Server
// verkleinert ohnehin auf 2048 px. Spart mobiles Datenvolumen und Wartezeit; Fotos ueber 8 MB
// scheiterten vorher ganz. Klappt das Lesen nicht (z. B. HEIC in Chrome), geht das Original raus --
// der Server wandelt HEIC selbst um.
async function shrink(file) {
  if (!file?.type?.startsWith('image/') || file.type === 'image/gif' || file.size < SHRINK_FROM
      || typeof createImageBitmap !== 'function') return file
  try {
    const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' })
    const scale = Math.min(1, MAX_SIDE / Math.max(bmp.width, bmp.height))
    const w = Math.round(bmp.width * scale)
    const h = Math.round(bmp.height * scale)
    const canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    canvas.getContext('2d').drawImage(bmp, 0, 0, w, h)
    if (bmp.close) bmp.close()
    const png = file.type === 'image/png'   // PNG behaelt Transparenz
    const blob = await new Promise(resolve => canvas.toBlob(resolve, png ? 'image/png' : 'image/jpeg', 0.9))
    if (!blob || blob.size >= file.size) return file
    return new File([blob], `${file.name.replace(/\.[^.]+$/, '') || 'bild'}.${png ? 'png' : 'jpg'}`, { type: blob.type })
  } catch {
    return file
  }
}

export async function uploadImage(apiUrl, file, category = 'project') {
  const upload = await shrink(file)
  if (upload.size > MAX_BYTES) throw new Error('Das Bild ist zu groß (höchstens 8 MB). Bitte verkleinern und erneut versuchen.')
  const form = new FormData();
  form.append('file', upload);
  form.append('category', category);

  let res
  try {
    res = await fetch(`${apiUrl}upload`, {
      method: 'POST',
      // KEIN Content-Type setzen -- der Browser setzt den multipart-Boundary selbst.
      headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      credentials: 'include',
      body: form,
    });
  } catch {
    throw new Error('Keine Verbindung – das Bild wurde nicht hochgeladen. Bitte erneut versuchen.')
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || 'Upload fehlgeschlagen');
  }
  const data = await res.json();

  // Das Backend liefert einen relativen Pfad ('/uploads/...'). Wir haengen die
  // API-Basis davor, damit die gespeicherte URL in BEIDEN Umgebungen laedt:
  //  - Dev:  http://localhost:5555/uploads/...  (absolut, direkt vom Backend)
  //  - Prod: /api/uploads/...  (relativ, laeuft ueber den bestehenden nginx-/api-Proxy
  //          -> KEINE zusaetzliche nginx-Regel noetig)
  const base = (apiUrl || '').replace(/\/$/, '');
  return data.url.startsWith('http') ? data.url : base + data.url;
}

export default uploadImage;
