import maskPath from './maskPath'
const STORAGE_KEY = 'crewkit_session_log'
const MAX_SESSIONS = 3
const MAX_ENTRIES_PER_SESSION = 500

class SessionLoggerClass {
  constructor() {
    this.currentSession = null
    this._originalFetch = null
  }

  startSession(role) {
    this.currentSession = {
      sessionId: Math.random().toString(36).substring(2, 10),
      startedAt: new Date().toISOString(),
      endedAt: null,
      role: role || 'unknown',
      browser: navigator.userAgent.replace(/[^a-zA-Z0-9/. ]/g, '').substring(0, 80),
      viewport: `${window.innerWidth}x${window.innerHeight}`,
      entries: []
    }
    this.log('SESSION', 'start')
    this._installFetchInterceptor()
    this._installErrorHandlers()
  }

  endSession() {
    if (!this.currentSession) return
    this.log('SESSION', 'end')
    this.currentSession.endedAt = new Date().toISOString()
    this._saveSession()
    this.currentSession = null
    this._removeFetchInterceptor()
  }

  log(type, detail) {
    if (!this.currentSession) return
    if (this.currentSession.entries.length >= MAX_ENTRIES_PER_SESSION) return
    this.currentSession.entries.push({
      t: new Date().toISOString(),
      type,
      detail: typeof detail === 'string' ? detail : JSON.stringify(detail)
    })
  }

  _saveSession() {
    try {
      const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]')
      stored.push(this.currentSession)
      while (stored.length > MAX_SESSIONS) stored.shift()
      localStorage.setItem(STORAGE_KEY, JSON.stringify(stored))
    } catch (e) {
      // localStorage might be full or unavailable
    }
  }

  _installFetchInterceptor() {
    if (this._originalFetch) return
    this._originalFetch = window.fetch
    const logger = this
    window.fetch = function(url, options) {
      const method = options?.method || 'GET'
      const urlStr = typeof url === 'string' ? url : url?.url || ''
      // Strip API base, keep only path
      const path = maskPath(urlStr.replace(/^https?:\/\/[^/]+/, '').split('?')[0])
      return logger._originalFetch.apply(this, arguments).then(response => {
        logger.log('API', `${method} ${path} -> ${response.status}`)
        return response
      }).catch(err => {
        logger.log('API_ERROR', `${method} ${path} -> ${err.message}`)
        throw err
      })
    }
  }

  _removeFetchInterceptor() {
    if (this._originalFetch) {
      window.fetch = this._originalFetch
      this._originalFetch = null
    }
  }

  _installErrorHandlers() {
    window.addEventListener('error', this._handleError)
    window.addEventListener('unhandledrejection', this._handleRejection)
  }

  _handleError = (event) => {
    this.log('ERROR', `${event.message} at ${event.filename}:${event.lineno}`)
  }

  _handleRejection = (event) => {
    const reason = event.reason?.message || event.reason || 'unknown'
    this.log('PROMISE_ERROR', String(reason).substring(0, 200))
  }

  getStoredSessions() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]')
    } catch {
      return []
    }
  }

  exportAsText() {
    const sessions = this.getStoredSessions()
    if (sessions.length === 0) return null

    let text = '=== CrewKit Debug-Log ===\n'
    text += `Exportiert: ${new Date().toISOString()}\n\n`

    sessions.forEach((session, i) => {
      text += `--- Session ${i + 1} (${session.role}) ---\n`
      text += `Start: ${session.startedAt}\n`
      text += `Ende: ${session.endedAt || 'aktiv'}\n`
      text += `Browser: ${session.browser}\n`
      text += `Viewport: ${session.viewport}\n`
      text += `Einträge: ${session.entries.length}\n\n`

      session.entries.forEach(entry => {
        const time = entry.t.substring(11, 19)
        text += `[${time}] ${entry.type}: ${entry.detail}\n`
      })
      text += '\n'
    })

    return text
  }

  downloadLog() {
    const text = this.exportAsText()
    if (!text) return false

    const blob = new Blob([text], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `crewkit-debug-log-${new Date().toISOString().slice(0, 10)}.txt`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    return true
  }

  async copyToClipboard() {
    const text = this.exportAsText()
    if (!text) return false
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      return false
    }
  }

  clearLog() {
    localStorage.removeItem(STORAGE_KEY)
  }
}

const SessionLogger = new SessionLoggerClass()
export default SessionLogger
