import { ref } from 'vue'
import { defineStore } from 'pinia'
import { fetchUnreadCount } from '@/api/message'
import { isDemoToken, profileAdminMock } from '@/features/profile-admin/config'

export const useMessageStore = defineStore('messages', () => {
  const unreadCount = ref(0)
  const revision = ref(0)
  const connection = ref('offline')
  let socket = null
  let token = ''
  let generation = 0
  let countSequence = 0
  let retryTimer = null
  let pollTimer = null
  let guardTimer = null
  let refreshTimer = null
  let retry = 0
  let lastSeen = 0
  let stopped = false

  const silent = { skipErrorToast: true, skipAuthRedirect: true }

  async function refreshUnread() {
    if (!token || stopped) return
    const current = generation
    const sequence = ++countSequence
    try {
      const result = await fetchUnreadCount(silent)
      if (generation === current && sequence === countSequence) {
        unreadCount.value = Math.max(0, Number(result?.unread_count) || 0)
      }
    } catch {
      // Keep the last successful count during temporary network failures.
    }
  }

  function invalidate() {
    if (!token || stopped) return
    clearTimeout(refreshTimer)
    refreshTimer = setTimeout(() => {
      revision.value += 1
      void refreshUnread()
    }, 100)
  }

  function scheduleReconnect(current) {
    if (!token || stopped || generation !== current || retryTimer) return
    connection.value = 'reconnecting'
    const delay = Math.min(1000 * 2 ** Math.min(retry++, 5), 30000)
    retryTimer = setTimeout(() => {
      retryTimer = null
      openSocket(current)
    }, delay)
  }

  function openSocket(current) {
    if (generation !== current || !token || stopped || typeof WebSocket === 'undefined') return
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const url = `${protocol}//${window.location.host}/api/v1/messages/ws`
    connection.value = 'connecting'
    let active
    try {
      active = new WebSocket(url)
    } catch {
      scheduleReconnect(current)
      return
    }
    socket = active
    lastSeen = Date.now()
    const valid = () => generation === current && socket === active && !stopped

    active.onopen = () => {
      if (!valid()) return
      lastSeen = Date.now()
      active.send(JSON.stringify({ type: 'authenticate', access_token: token }))
    }
    active.onmessage = ({ data }) => {
      if (!valid()) return
      let event
      try { event = JSON.parse(data) } catch { return }
      lastSeen = Date.now()
      if (event.type === 'ready') {
        retry = 0
        connection.value = 'online'
        invalidate()
      } else if (event.type === 'messages.changed') {
        invalidate()
      }
    }
    active.onerror = () => {
      if (valid()) active.close()
    }
    active.onclose = ({ code }) => {
      if (!valid()) return
      socket = null
      if (code === 4401 || code === 4403) {
        stopped = true
        connection.value = 'auth-required'
        unreadCount.value = 0
        return
      }
      scheduleReconnect(current)
    }
  }

  function disconnect() {
    generation += 1
    token = ''
    stopped = false
    clearTimeout(retryTimer)
    clearTimeout(refreshTimer)
    clearInterval(pollTimer)
    clearInterval(guardTimer)
    retryTimer = pollTimer = guardTimer = refreshTimer = null
    const old = socket
    socket = null
    if (old) old.close()
    unreadCount.value = 0
    connection.value = 'offline'
    revision.value += 1
  }

  function connect(nextToken) {
    if (nextToken === token && nextToken && !stopped) return
    disconnect()
    if (!nextToken || (profileAdminMock && isDemoToken(nextToken))) return
    token = nextToken
    const current = generation
    retry = 0
    void refreshUnread()
    openSocket(current)
    // Periodic reconciliation also covers reconnects and lost in-process hints.
    pollTimer = setInterval(invalidate, 30000)
    guardTimer = setInterval(() => {
      if (socket && Date.now() - lastSeen > 65000) socket.close()
    }, 15000)
  }

  return { unreadCount, revision, connection, connect, disconnect, refreshUnread, invalidate }
})
