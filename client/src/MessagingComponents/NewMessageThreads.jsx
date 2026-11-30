import React, { useContext, useEffect, useState, useCallback, useRef } from 'react'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { useNavigate, useLocation, Link } from 'react-router'
import ApiUrlContext from '../Api'
import LoadingPage from '../ExtraPageComponents/LoadingPage'
import Avatar from '../components/Avatar'
import { ArrowLeft, MessageSquare, Trash2, Send, MailOpen, CheckSquare, Square, X, Flag, Ban, Check, Inbox } from 'lucide-react'
import { toast } from 'react-toastify'
import ReportContentModal, { MODERATION_TEXT } from '../ReportComponents/ReportContentModal'
import { apiRequest, errorText } from '../utils/apiRequest'
import { profilePath } from '../utils/links'
import { getCookie } from '../utils/apiRequest'
import PullToRefresh from '../components/PullToRefresh'
import useVisibleInterval from '../utils/useVisibleInterval'
import { QuickReplyChips, answerReplies, withReply } from './quickReplies'
import { PixelBild } from '../design/PixelIcon';

// Nachrichten-Zentrale -- baut auf dem generischen Teilnehmer-Modell auf:
// funktioniert für JEDE Kombination (User<->User, Owner<->Owner, User<->Owner).
// Liste: GET /my/threads   Detail: GET /thread/:id   Senden: POST /thread/start
// `embedded` = wird innerhalb des Dashboards ("Mein Bereich" -> Nachrichten) gerendert.
// Dann entfaellt der Vollbild-Rahmen und die eigene Ueberschrift, damit die Seitenleiste
// stehen bleibt und der Titel nicht doppelt erscheint. Die eigenstaendige /inbox-Seite
// verhaelt sich unveraendert.
// Link-Karten unter Nachrichten (Message.links): Anzeige, Projekt, Ausleihe
const LINK_TARGET = {
  equipment: (id) => `/equipment/${id}`,
  project: (id) => `/project/${id}`,
  agreement: (id) => `/handle/agreements/${id}`,
}
const LINK_ICON = { equipment: '📦', project: '🎬', agreement: '📩' }
// Tab-Leiste (BottomTabBar) zählt Ungelesenes selbst -- nach Lesen/Löschen hier Bescheid geben
const announceUnread = () => window.dispatchEvent(new Event('crewkit:unread-changed'))

function NewMessageThreads({ fromOwnerDash, setFromOwnerDash, embedded = false }) {
  const { currentUser, role } = UserSessionContext()
  const apiUrl = useContext(ApiUrlContext)
  const navigate = useNavigate()
  const location = useLocation()

  const [threads, setThreads] = useState([])       // Übersicht (Zusammenfassungen)
  const [isLoading, setIsLoading] = useState(true)
  const [selected, setSelected] = useState(null)   // { thread_id, partner, subject, source, equipment_id }
  const [messages, setMessages] = useState([])      // Nachrichten des gewählten Threads
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false)
  // Mehrfachauswahl in der Chat-Uebersicht (Nutzerfeedback 2026-09-29): Loeschen/
  // (Un)gelesen fuer mehrere Chats auf einmal, ohne jeden einzeln zu oeffnen.
  const [selectMode, setSelectMode] = useState(false)
  const [selectedIds, setSelectedIds] = useState(new Set())
  const [reporting, setReporting] = useState(null)   // Nachricht, die gerade gemeldet wird
  const scrollRef = useRef(null)

  const loadThreads = useCallback(() => {
    fetch(`${apiUrl}my/threads`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : []))
      .then(data => { setThreads(Array.isArray(data) ? data : []); setIsLoading(false); announceUnread() })
      .catch(() => setIsLoading(false))
  }, [apiUrl])

  useEffect(() => { loadThreads() }, [loadThreads])

  // Nachrichten eines Chats holen (beim Öffnen und alle 15 s, solange er offen und der Tab sichtbar ist)
  const fetchMessages = useCallback(async (threadId) => {
    const r = await fetch(`${apiUrl}thread/${threadId}`, { credentials: 'include' }).catch(() => null)
    if (!r?.ok) return false
    const data = await r.json()
    setMessages((data.messages || []).slice().sort((a, b) => new Date(a.created_at) - new Date(b.created_at)))
    return true
  }, [apiUrl])

  // Detail eines Threads laden + als gelesen markieren
  const openThread = useCallback(async (summary) => {
    setSelected(summary)
    setMessages([])
    try {
      if (!(await fetchMessages(summary.thread_id))) {
        toast.error('Der Chat lässt sich gerade nicht öffnen')
        setSelected(null)
        return
      }
      // als gelesen markieren + Übersicht auffrischen (Ungelesen-Zähler)
      fetch(`${apiUrl}thread/${summary.thread_id}/read`, {
        method: 'POST',
        headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
      }).then(() => { setThreads(prev => prev.map(t =>
        t.thread_id === summary.thread_id ? { ...t, unread: 0 } : t)); announceUnread() })
    } catch { /* still */ }
  }, [apiUrl, fetchMessages])

  // Neue Nachrichten ohne Neuladen der Seite (vorher sah man Antworten erst nach F5, B4 2026-10-21).
  // Nur nachladen, wenn sich etwas geändert hat (sonst springt die Ansicht nicht unnötig).
  const lastCount = useRef(0)
  useEffect(() => { lastCount.current = messages.length }, [messages])
  useVisibleInterval(async () => {
    if (!selected?.thread_id || sending) return
    const r = await fetch(`${apiUrl}thread/${selected.thread_id}`, { credentials: 'include' }).catch(() => null)
    if (!r?.ok) return
    const data = await r.json()
    if ((data.messages || []).length !== lastCount.current) {
      setMessages((data.messages || []).slice().sort((a, b) => new Date(a.created_at) - new Date(b.created_at)))
      fetch(`${apiUrl}thread/${selected.thread_id}/read`, {
        method: 'POST', headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') }, credentials: 'include',
      }).then(announceUnread).catch(() => {})
    }
  }, 15000, Boolean(selected?.thread_id))
  // Chat-Liste (ungelesen, neue Chats) jede Minute auffrischen, solange sie offen ist
  useVisibleInterval(loadThreads, 60000, !selected)

  // Direkt in ein Gespräch springen (z.B. aus einer Benachrichtigung: /inbox?thread=42)
  useEffect(() => {
    if (isLoading) return
    const params = new URLSearchParams(location.search)
    const wanted = params.get('thread')
    if (wanted && !selected) {
      const t = threads.find(x => String(x.thread_id) === wanted)
      if (t) openThread(t)
      else {
        // Gelöscht oder abgelehnt: sagen statt still nichts tun; Parameter weg, sonst kommt die Meldung immer wieder
        toast.info('Dieser Chat ist nicht mehr in deiner Liste (gelöscht oder Anfrage abgelehnt).')
        navigate(location.pathname, { replace: true })
      }
    }
  }, [isLoading, threads, location.search, location.pathname, selected, openThread, navigate])

  // Nur den Nachrichtenbereich selbst ans Ende scrollen, NICHT das ganze Fenster --
  // scrollIntoView() schob beim Oeffnen eines Chats die komplette Seite nach oben, kurze
  // Verlaeufe verschwanden dadurch unter der festen Kopfzeile (2026-09-30 gefunden).
  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' })
  }, [messages])

  const send = async () => {
    const content = draft.trim()
    if (!content || !selected?.partner || sending) return
    setSending(true)
    try {
      const r = await fetch(`${apiUrl}thread/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({
          recipient_id: selected.partner.id,
          recipient_type: selected.partner.type,
          thread_id: selected.thread_id,
          content,
          source: selected.source || 'profile',
          equipment_id: selected.equipment_id || null,
        }),
      })
      if (r.ok) {
        const summary = await r.json().catch(() => null)
        if (summary) setSelected(prev => (prev ? { ...prev, request: summary.request } : prev))
        setDraft('')
        // Nachricht sofort anzeigen (optimistisch) + Detail neu laden für IDs
        setMessages(prev => [...prev, {
          id: `tmp-${Date.now()}`, content, sender_id: selected.me?.id ?? currentUser?.id,
          user_type: selected.me?.type || role, created_at: new Date().toISOString(),
        }])
        await fetchMessages(selected.thread_id)
        loadThreads()
      } else {
        const e = await r.json().catch(() => ({}))
        toast.error(e.error || 'Nachricht konnte nicht gesendet werden')
      }
    } finally {
      setSending(false)
    }
  }

  // Nachrichtenanfrage (Direktnachricht von jemandem, den man noch nicht ueber ein Projekt
  // oder als Kollaborateur:in kennt) -- Regeln: server/routes/messaging.py
  const answerRequest = async (action) => {
    const name = selected?.partner?.name || 'diese Person'
    if (action === 'block' && !window.confirm(`${name} blockieren? Ihr könnt euch dann gegenseitig keine Nachrichten mehr schicken. Du kannst das jederzeit aufheben.`)) return
    const { ok, data } = await apiRequest(apiUrl, `thread/${selected.thread_id}/request`, 'POST', { action })
    if (!ok) { toast.error(errorText(data, 'Das hat nicht geklappt')); return }
    if (action === 'accept') {
      setSelected(prev => ({ ...prev, ...data }))
      toast.success('Anfrage angenommen')
    } else {
      setSelected(null)
      toast.success(action === 'block' ? `${name} ist blockiert` : 'Anfrage gelöscht')
    }
    loadThreads()
  }

  const blockPartner = async () => {
    const p = selected?.partner
    if (!p || !window.confirm(`${p.name} blockieren? Ihr könnt euch keine Nachrichten mehr schicken, ${p.name} sieht deine Kontaktdaten nicht mehr und kann dich nicht anfragen oder einladen. Offene Anfragen zwischen euch enden. Du kannst das jederzeit aufheben.`)) return
    const { ok, data } = await apiRequest(apiUrl, 'blocks', 'POST', { target_type: p.type, target_id: p.id })
    if (!ok) { toast.error(errorText(data, 'Blockieren hat nicht geklappt')); return }
    setSelected(prev => ({ ...prev, blocked_by_me: true, block_id: data.id, blocked_rental_open: (data.open_rentals || 0) > 0 }))
    toast.success(`${p.name} ist blockiert`)
    // Was bleibt (2026-10-21): laufende Ausleihe (Chat bis zur Rückgabe), gemeinsame Projekte (Mitgliedschaft bleibt)
    if (data.open_rentals) toast.info('Für eure laufende Ausleihe könnt ihr weiter schreiben – bis zur Rückgabe.', { autoClose: 8000 })
    if (data.shared_projects?.length) toast.info(`Ihr seid weiter zusammen im Projekt „${data.shared_projects.map(x => x.title).join('“, „')}“. Austreten kannst du im Projekt, die Projektleitung kann Mitglieder entfernen.`, { autoClose: 10000 })
    loadThreads()
  }

  const unblockPartner = async () => {
    const { ok, data } = await apiRequest(apiUrl, `blocks/${selected.block_id}`, 'DELETE')
    if (!ok) { toast.error(errorText(data, 'Aufheben hat nicht geklappt')); return }
    setSelected(prev => ({ ...prev, blocked_by_me: false, block_id: null }))
    toast.success('Blockierung aufgehoben')
    loadThreads()
  }

  const deleteThread = async () => {
    if (!selected) return
    try {
      const r = await fetch(`${apiUrl}thread/${selected.thread_id}`, {
        method: 'DELETE',
        headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
      })
      if (r.ok) {
        setThreads(prev => prev.filter(t => t.thread_id !== selected.thread_id))
        setSelected(null)
        setShowDeleteConfirm(false)
        toast.success('Konversation gelöscht')
      } else {
        toast.error('Löschen fehlgeschlagen')
      }
    } catch {
      toast.error('Löschen fehlgeschlagen')
    }
  }

  // Ein-Klick-Aktion aus der Liste heraus (ohne den Chat zu oeffnen) oder
  // Mehrfachauswahl -- ids ist immer ein Array, auch bei genau einem Element.
  const bulkAction = async (action, ids) => {
    if (!ids.length) return
    try {
      const r = await fetch(`${apiUrl}threads/bulk`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ thread_ids: ids, action }),
      })
      if (r.ok) {
        loadThreads()
        setSelectedIds(new Set())
        if (action === 'hide') toast.success(ids.length > 1 ? `${ids.length} Chats gelöscht` : 'Chat gelöscht')
        if (action === 'unread') toast.success(ids.length > 1 ? `${ids.length} Chats auf ungelesen gesetzt` : 'Als ungelesen markiert')
      } else {
        toast.error('Aktion fehlgeschlagen')
      }
    } catch {
      toast.error('Netzwerkfehler')
    }
  }

  const toggleSelected = (id) => {
    setSelectedIds(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id); else next.add(id)
      return next
    })
  }

  const toggleSelectAll = () => {
    setSelectedIds(prev => prev.size === threads.length ? new Set() : new Set(threads.map(t => t.thread_id)))
  }

  // Shadow-Owner-Vereinheitlichung (siehe attach_linked_account_ids in app.py):
  // verlinkt auf das EINE oeffentliche Profil dieser Person.
  const partnerPath = (p) => {
    if (!p) return '#'
    if (p.type === 'owner') {
      return p.linked_user_id ? `/user/profile/${p.linked_user_id}` : `/equipment_owner/${p.id}`
    }
    return `/user/profile/${p.id}`
  }

  const formatDate = (dateString) => {
    if (!dateString) return ''
    const date = new Date(dateString)
    const diffDays = Math.floor((new Date() - date) / 86400000)
    if (diffDays === 0) return 'Heute'
    if (diffDays === 1) return 'Gestern'
    if (diffDays < 7) return `vor ${diffDays} Tagen`
    return date.toLocaleDateString('de-DE')
  }

  if (isLoading) return <LoadingPage loadDetails="Nachrichten" variant="rows" />

  // ==================== LISTE ====================
  if (!selected) {
    return (
      <PullToRefresh onRefresh={loadThreads}>
      <div className={embedded ? '' : 'min-h-screen bg-fp-dark'}>
        <div className={embedded ? '' : 'max-w-3xl mx-auto px-4 py-8'}>
          {!embedded && (
          <div className="flex items-center justify-between mb-6">
            <h1 className="text-2xl font-bold text-fp-silver flex items-center gap-2">
              <MessageSquare className="w-6 h-6 text-fp-cyan" /> Nachrichten
            </h1>
            {fromOwnerDash && (
              <button
                onClick={() => { setFromOwnerDash(false); navigate('/dashboard') }}
                className="text-fp-silver hover:text-fp-cyan transition-colors text-sm"
              >
                Zurück zum Dashboard
              </button>
            )}
          </div>
          )}

          {threads.length > 0 && (
            <div className="flex items-center justify-between mb-3">
              <button
                onClick={() => { setSelectMode(v => !v); setSelectedIds(new Set()) }}
                className="text-sm text-fp-silver/60 hover:text-fp-cyan transition-colors flex items-center gap-1.5"
              >
                {selectMode ? <X className="w-4 h-4" /> : <CheckSquare className="w-4 h-4" />}
                {selectMode ? 'Fertig' : 'Auswählen'}
              </button>
              {selectMode && (
                <button
                  onClick={toggleSelectAll}
                  className="text-sm text-fp-silver/60 hover:text-fp-cyan transition-colors"
                >
                  {selectedIds.size === threads.length ? 'Keine auswählen' : 'Alle auswählen'}
                </button>
              )}
            </div>
          )}

          {selectMode && selectedIds.size > 0 && (
            <div className="sticky top-0 z-10 mb-3 flex items-center justify-between gap-3 bg-fp-dark-100 border border-fp-cyan/30 rounded-lg px-4 py-2.5">
              <span className="text-sm text-fp-silver">{selectedIds.size} ausgewählt</span>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => bulkAction('unread', [...selectedIds])}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-sm text-fp-silver hover:text-fp-cyan hover:bg-fp-dark rounded-lg transition-colors"
                  title="Als ungelesen markieren"
                >
                  <MailOpen className="w-4 h-4" /> Ungelesen
                </button>
                <button
                  onClick={() => {
                    if (selectedIds.size === 1 || window.confirm(`${selectedIds.size} Chats löschen? Sie verschwinden nur aus deinem Postfach.`)) {
                      bulkAction('hide', [...selectedIds])
                    }
                  }}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-sm text-fp-magenta-50 hover:bg-fp-magenta/10 rounded-lg transition-colors"
                  title="Löschen"
                >
                  <Trash2 className="w-4 h-4" /> Löschen
                </button>
              </div>
            </div>
          )}

          {threads.length === 0 ? (
            <div className="text-center py-16 bg-fp-dark-50 rounded-lg border border-fp-cyan/20">
              <PixelBild name="nachricht" scale={5} className="mb-4" klassik={<MessageSquare className="w-16 h-16 text-fp-cyan/30 mx-auto mb-4" />} />
              <h2 className="ck-pixelschrift text-xl font-semibold text-fp-silver mb-2">Noch keine Nachrichten</h2>
              <p className="text-fp-silver/70">
                Schreib jemandem über ein Profil oder eine Anzeige.
              </p>
            </div>
          ) : (
            <div className="space-y-2">
              {threads.some(t => t.request === 'incoming') && !selectMode && (
                <div className="mb-4 rounded-lg border border-fp-amber/40 bg-fp-amber/10 p-3">
                  <p className="mb-2 flex items-center gap-2 text-sm font-semibold text-fp-amber">
                    <Inbox className="h-4 w-4" /> Nachrichtenanfragen ({threads.filter(t => t.request === 'incoming').length})
                  </p>
                  <p className="mb-2 text-xs text-fp-silver/60">Von Personen, die du noch nicht über ein Projekt oder als Kollaborateur:in kennst. Öffnen, dann annehmen, löschen oder blockieren.</p>
                  <div className="space-y-1">
                    {threads.filter(t => t.request === 'incoming').map(t => (
                      <button key={t.thread_id} type="button" onClick={() => openThread(t)}
                        className="flex w-full items-center gap-3 rounded-lg bg-fp-dark-50 px-3 py-2 text-left hover:bg-fp-dark-100">
                        <Avatar src={t.partner?.image} size="w-8 h-8" iconSize="w-4 h-4" />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-medium text-fp-silver">{t.partner?.name || 'Unbekannt'}</span>
                          <span className="block truncate text-xs text-fp-silver/60">{t.last_message || ''}</span>
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {threads.filter(t => selectMode || t.request !== 'incoming').map((t) => (
                <div
                  key={t.thread_id}
                  onClick={() => selectMode ? toggleSelected(t.thread_id) : openThread(t)}
                  className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg p-4 cursor-pointer hover:border-fp-cyan/50 hover:bg-fp-dark-100 transition-all"
                >
                  <div className="flex items-start gap-3">
                    {selectMode ? (
                      <button
                        onClick={e => { e.stopPropagation(); toggleSelected(t.thread_id) }}
                        className="flex-shrink-0 text-fp-cyan mt-1.5"
                      >
                        {selectedIds.has(t.thread_id) ? <CheckSquare className="w-5 h-5" /> : <Square className="w-5 h-5 text-fp-silver/55" />}
                      </button>
                    ) : (
                      <Link aria-label={`Profil von ${t.partner?.name || 'Unbekannt'}`} to={partnerPath(t.partner)} onClick={e => e.stopPropagation()} className="flex-shrink-0">
                        <Avatar src={t.partner?.image} size="w-11 h-11" iconSize="w-5 h-5" />
                      </Link>
                    )}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        {/* Knopf für Tastatur und Screenreader (28.11.2026, WCAG 2.1.1): Klick/Enter läuft zur Zeile hoch (öffnen bzw. auswählen) */}
                        <button type="button" className="min-w-0 truncate text-left font-semibold text-fp-silver"
                          aria-label={selectMode ? `${t.partner?.name || 'Unbekannt'} auswählen` : `Chat mit ${t.partner?.name || 'Unbekannt'} öffnen`}>
                          {t.partner?.name || 'Unbekannt'}
                        </button>
                        {t.unread > 0 && (
                          <span className="bg-fp-magenta-200 text-white text-xs px-1.5 py-0.5 rounded-full flex-shrink-0">
                            {t.unread}
                          </span>
                        )}
                        {t.request === 'outgoing' && <span className="flex-shrink-0 rounded-full border border-fp-amber/30 px-1.5 py-0.5 text-[11px] text-fp-amber">Anfrage gesendet</span>}
                        {t.blocked_by_me && <span className="flex-shrink-0 rounded-full border border-fp-silver/20 px-1.5 py-0.5 text-[11px] text-fp-silver/60">blockiert</span>}
                      </div>
                      <p className={`text-xs mt-0.5 truncate ${t.unread > 0 ? 'text-fp-silver font-medium' : 'text-fp-silver/60'}`}>
                        {t.last_message || 'Keine Nachrichten'}
                      </p>
                    </div>
                    {/* Handy: keine Mini-Knöpfe in jeder Zeile (zu klein, kürzten die Namen, Löschen ohne Rückfrage) –
                        dort über „Auswählen“; ab Laptop-Breite sichtbar */}
                    {!selectMode && (
                      <div className="hidden md:flex items-center gap-1 flex-shrink-0">
                        <button
                          onClick={e => { e.stopPropagation(); bulkAction('unread', [t.thread_id]) }}
                          className="p-1.5 text-fp-silver/55 hover:text-fp-cyan hover:bg-fp-dark rounded-lg transition-colors"
                          title="Als ungelesen markieren"
                        >
                          <MailOpen className="w-4 h-4" />
                        </button>
                        <button
                          onClick={e => { e.stopPropagation(); if (window.confirm(`Chat mit ${t.partner?.name || 'dieser Person'} löschen? Er verschwindet nur aus deinem Postfach.`)) bulkAction('hide', [t.thread_id]) }}
                          className="p-1.5 text-fp-silver/55 hover:text-fp-magenta-50 hover:bg-fp-dark rounded-lg transition-colors"
                          title="Chat löschen"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    )}
                    <span className="text-fp-silver/55 text-xs flex-shrink-0">{formatDate(t.last_at)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
      </PullToRefresh>
    )
  }

  // ==================== DETAIL ====================
  // Schnellantworten nur, wenn die andere Person zuletzt geschrieben hat (2026-10-19)
  const lastMsg = messages[messages.length - 1]
  const lastFromPartner = !!lastMsg && lastMsg.mine === false && !lastMsg.moderation && !selected.blocked_by_me
  return (
    // Gespräch füllt den Bildschirm (Handy: über der Tab-Leiste wie Kleinanzeigen/WhatsApp; Laptop: unter der Kopfleiste).
    // Vorher lag das Eingabefeld unter der Tab-Leiste bzw. wegen des Beta-Hinweises unter dem Bildrand (2026-10-19).
    <div className={`${embedded ? 'h-[70vh] rounded-xl overflow-hidden border border-fp-cyan/20' : 'fixed inset-0 z-50 md:top-16 md:z-30'} bg-fp-dark flex flex-col`}>
      {/* Kopf */}
      <div className="bg-fp-dark-50 border-b border-fp-cyan/20 flex-shrink-0">
        <div className="max-w-3xl mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button aria-label="Zurück zur Liste"
              onClick={() => setSelected(null)}
              className="text-fp-silver hover:text-fp-cyan transition-colors p-2 -ml-2 rounded-lg hover:bg-fp-dark-100"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
            {/* Bild und Name je ein eigener Link (vorher Link im Link = ungültiges HTML, Warnung in der Konsole) */}
            <div className="flex items-center gap-3">
              <Link to={partnerPath(selected.partner)} className="hover:opacity-80 transition-opacity" aria-label={`Profil von ${selected.partner?.name || 'Person'}`}>
                <Avatar src={selected.partner?.image} size="w-10 h-10" iconSize="w-5 h-5" />
              </Link>
              <div>
                <h2 className="font-semibold text-fp-silver">
                  {/* Name -> Profil (Anbieter-Konto mit verknüpftem Nutzerkonto -> Nutzerprofil) */}
                  {selected.partner && selected.partner.type !== 'admin'
                    ? <Link to={profilePath(selected.partner.type, selected.partner.id, selected.partner.linked_user_id)} className="hover:text-fp-cyan">{selected.partner.name}</Link>
                    : (selected.partner?.name || 'Unbekannt')}
                </h2>
                {/* Betreff nur noch bei Moderations-Chats -- private Chats sind seit 2026-10-05
                    EIN Chat pro Person, der Zusammenhang steht als Link-Karte an der Nachricht */}
                {selected.subject && selected.source === 'admin' && <p className="text-fp-silver/60 text-sm">{selected.subject}</p>}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-1">
            {selected.partner && selected.partner.type !== 'admin' && !selected.blocked_by_me && (
              <button
                onClick={blockPartner}
                className="text-fp-silver/60 hover:text-fp-magenta-50 transition-colors p-2 rounded-lg hover:bg-fp-dark-100"
                title="Person blockieren"
              >
                <Ban className="w-5 h-5" />
              </button>
            )}
            <button
              onClick={() => setShowDeleteConfirm(true)}
              className="text-fp-silver/60 hover:text-fp-magenta-50 transition-colors p-2 rounded-lg hover:bg-fp-dark-100"
              title="Konversation löschen"
            >
              <Trash2 className="w-5 h-5" />
            </button>
          </div>
        </div>
      </div>

      {/* Nachrichten */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto">
        <div className="max-w-3xl mx-auto px-4 py-6 space-y-3">
          {messages.map((m) => {
            // "mine" kommt vom Server (irgendeines meiner Konten, seit 2026-10-05 ein Chat pro
            // Person); Rückfall für optimistisch eingefügte Nachrichten ohne Server-Antwort
            const isMine = typeof m.mine === 'boolean' ? m.mine
              : (m.sender_id === (selected.me?.id ?? currentUser?.id) && m.user_type === (selected.me?.type || role))
            const canReport = !isMine && !m.moderation && Number.isInteger(m.id)
            return (
              <div key={m.id} className={`group flex ${isMine ? 'justify-end' : 'justify-start'}`}>
                <div className="max-w-[80%]">
                  {!isMine && (
                    <div className="flex items-center gap-2 mb-1">
                      <Avatar src={selected.partner?.image} size="w-6 h-6" iconSize="w-3 h-3" />
                      <span className="text-fp-silver/70 text-sm">{selected.partner?.name?.split(' ')[0]}</span>
                    </div>
                  )}
                  <div className={`rounded-2xl px-4 py-3 ${
                    isMine ? 'bg-fp-cyan text-fp-dark rounded-br-md' : 'bg-fp-dark-50 text-fp-silver border border-fp-cyan/20 rounded-bl-md'
                  }`}>
                    {m.moderation
                      ? <p className="italic opacity-70">{MODERATION_TEXT[m.moderation]}</p>
                      : <p className="whitespace-pre-wrap break-words">{m.content}</p>}
                    {!m.moderation && Array.isArray(m.links) && m.links.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {m.links.map(link => (
                          <Link key={`${link.kind}-${link.id}`} to={LINK_TARGET[link.kind]?.(link.id) || '#'}
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium border ${
                              isMine ? 'border-fp-dark/30 bg-fp-dark/10 text-fp-dark hover:bg-fp-dark/20' : 'border-fp-cyan/30 bg-fp-cyan/10 text-fp-cyan hover:bg-fp-cyan/20'}`}>
                            {LINK_ICON[link.kind]} {link.label}
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                  <p className={`text-xs text-fp-silver/55 mt-1 flex items-center gap-2 ${isMine ? 'justify-end' : ''}`}>
                    {new Date(m.created_at).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}
                    {canReport && (
                      <button type="button" onClick={() => setReporting(m)} title="Nachricht melden"
                        className="inline-flex items-center gap-0.5 text-fp-silver/55 hover:text-fp-magenta-50 md:opacity-0 md:group-hover:opacity-100 focus:opacity-100">
                        <Flag className="w-3 h-3" /> Melden
                      </button>
                    )}
                  </p>
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Anfrage / Blockiert */}
      {selected.request === 'incoming' && (
        <div className="flex-shrink-0 border-t border-fp-amber/30 bg-fp-amber/10">
          <div className="max-w-3xl mx-auto px-4 py-3">
            <p className="text-sm text-fp-silver"><strong>{selected.partner?.name || 'Diese Person'}</strong> möchte dir schreiben. Ihr kennt euch noch nicht über ein Projekt oder als Kollaborateure.</p>
            <div className="mt-2 flex flex-wrap gap-2">
              <button onClick={() => answerRequest('accept')} className="inline-flex items-center gap-1 rounded-lg bg-fp-amber px-3 py-1.5 text-sm font-semibold text-fp-dark"><Check className="h-4 w-4" /> Annehmen</button>
              <button onClick={() => answerRequest('decline')} className="inline-flex items-center gap-1 rounded-lg border border-fp-silver/30 px-3 py-1.5 text-sm text-fp-silver/70"><Trash2 className="h-4 w-4" /> Löschen</button>
              <button onClick={() => answerRequest('block')} className="inline-flex items-center gap-1 rounded-lg border border-fp-magenta/40 px-3 py-1.5 text-sm text-fp-magenta-50"><Ban className="h-4 w-4" /> Blockieren</button>
            </div>
            <p className="mt-1 text-xs text-fp-silver/60">Antworten nimmt die Anfrage ebenfalls an. Beim Löschen erfährt die Person nichts davon.</p>
          </div>
        </div>
      )}
      {selected.request === 'outgoing' && (
        <div className="flex-shrink-0 border-t border-fp-cyan/20 bg-fp-dark-50">
          <p className="max-w-3xl mx-auto px-4 py-2 text-xs text-fp-silver/60">Deine Nachricht ist eine <strong>Anfrage</strong>: {selected.partner?.name || 'Die Person'} entscheidet, ob sie annimmt. Bis dahin kannst du höchstens 3 Nachrichten schicken.</p>
        </div>
      )}
      {selected.blocked_by_me && !selected.blocked_rental_open ? (
        <div className="bg-fp-dark-50 border-t border-fp-cyan/20 flex-shrink-0">
          <div className="max-w-3xl mx-auto px-4 py-4 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-fp-silver/70">Du hast {selected.partner?.name || 'diese Person'} blockiert – ihr könnt euch keine Nachrichten schicken.</p>
            <button onClick={unblockPartner} className="rounded-lg border border-fp-cyan/40 px-3 py-1.5 text-sm text-fp-cyan">Blockierung aufheben</button>
          </div>
        </div>
      ) : (
      /* Eingabe */
      <div className="bg-fp-dark-50 border-t border-fp-cyan/20 flex-shrink-0">
        {selected.blocked_by_me && selected.blocked_rental_open && (
          <div className="max-w-3xl mx-auto flex flex-wrap items-center justify-between gap-2 px-4 pt-3 text-xs text-fp-silver/70">
            <span>Blockiert – Nachrichten nur noch zur laufenden Ausleihe, bis zur Rückgabe.</span>
            <button onClick={unblockPartner} className="text-fp-cyan underline">Blockierung aufheben</button>
          </div>
        )}
        {!draft.trim() && lastFromPartner && (
          <div className="max-w-3xl mx-auto px-4 pt-3">
            <QuickReplyChips replies={answerReplies(selected.listing_side)} onPick={(r) => setDraft(d => withReply(d, r))} />
          </div>
        )}
        <div className="max-w-3xl mx-auto px-4 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))] flex items-end gap-2">
          <textarea
            value={draft}
            onChange={e => setDraft(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }}
            rows={1} maxLength={5000} aria-label="Nachricht"
            placeholder="Nachricht schreiben…"
            className="flex-1 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2.5 text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan resize-none max-h-32"
          />
          <button
            onClick={send}
            disabled={!draft.trim() || sending}
            className="px-4 py-2.5 bg-fp-cyan text-fp-dark font-semibold rounded-lg hover:bg-fp-amber transition-colors disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5"
          >
            <Send className="w-4 h-4" /> Senden
          </button>
        </div>
      </div>
      )}

      {reporting && (
        <ReportContentModal kind="direct" itemId={reporting.id} authorName={selected.partner?.name}
          onClose={() => setReporting(null)} />
      )}

      {/* Löschen-Bestätigung */}
      {showDeleteConfirm && (
        <div className="fixed inset-0 bg-fp-dark/80 z-50 flex items-center justify-center p-4" onClick={() => setShowDeleteConfirm(false)}>
          <div className="bg-fp-dark-50 border border-fp-cyan/30 rounded-lg p-6 max-w-sm w-full" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-semibold text-fp-silver mb-2">Konversation löschen?</h3>
            <p className="text-fp-silver/70 mb-6">Sie verschwindet nur aus deinem Postfach.</p>
            <div className="flex gap-3">
              <button onClick={() => setShowDeleteConfirm(false)} className="flex-1 px-4 py-2 bg-fp-dark-100 text-fp-silver rounded-lg hover:bg-fp-dark transition-colors">
                Abbrechen
              </button>
              <button onClick={deleteThread} className="flex-1 px-4 py-2 bg-fp-magenta-200 text-white rounded-lg hover:bg-fp-magenta/80 transition-colors">
                Löschen
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default NewMessageThreads
