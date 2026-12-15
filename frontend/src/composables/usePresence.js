import { ref, onMounted, onUnmounted, watch } from 'vue'
import { useAuthStore } from '../stores/auth'
import api from '../api/axios'

const onlineUsers = ref([])
const isConnected = ref(false)
const currentUserPresence = ref(null)
let ws = null
let reconnectTimer = null
let pingTimer = null
let authStore = null

function getWsUrl() {
  const base = import.meta.env.VITE_API_URL || 'http://localhost:8000'
  return base.replace(/^http/, 'ws').replace(/\/+$/, '') + '/ws/presence/?token=' + getToken()
}

function getToken() {
  return localStorage.getItem('gh_token') || ''
}

function connect() {
  if (!authStore?.isAuthenticated) return
  if (ws?.readyState === WebSocket.OPEN || ws?.readyState === WebSocket.CONNECTING) return

  const url = getWsUrl()
  ws = new WebSocket(url)

  ws.onopen = () => {
    isConnected.value = true
    startPing()
    fetchOnlineUsers()
  }

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      handleMessage(data)
    } catch (e) {
      console.error('WS parse error', e)
    }
  }

  ws.onclose = () => {
    isConnected.value = false
    stopPing()
    scheduleReconnect()
  }

  ws.onerror = (err) => {
    console.error('WS error', err)
  }
}

function disconnect() {
  stopPing()
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  if (ws) {
    ws.close()
    ws = null
  }
  isConnected.value = false
}

function scheduleReconnect() {
  if (reconnectTimer) return
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null
    connect()
  }, 5000)
}

function startPing() {
  stopPing()
  pingTimer = setInterval(() => {
    if (ws?.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'ping' }))
    }
  }, 30000)
}

function stopPing() {
  if (pingTimer) {
    clearInterval(pingTimer)
    pingTimer = null
  }
}

function handleMessage(data) {
  switch (data.type) {
    case 'initial':
      onlineUsers.value = data.users || []
      break
    case 'update':
      handlePresenceUpdate(data)
      break
    case 'pong':
      break
  }
}

function handlePresenceUpdate(data) {
  const idx = onlineUsers.value.findIndex(u => u.id === data.user_id)
  const presence = {
    status: data.status,
    note: data.note,
    game: data.game,
    updated_at: data.updated_at,
  }

  if (data.status === 'offline') {
    if (idx !== -1) onlineUsers.value.splice(idx, 1)
  } else {
    if (idx !== -1) {
      onlineUsers.value[idx].presence = presence
    } else {
      onlineUsers.value.unshift({ id: data.user_id, presence, username: '', avatar_url: null })
      if (onlineUsers.value.length > 50) onlineUsers.value.pop()
    }
  }
}

async function fetchOnlineUsers() {
  try {
    const res = await api.get('friends/online/')
    onlineUsers.value = res.data || []
  } catch (e) {
    console.error('Failed to fetch online users', e)
  }
}

async function fetchMyPresence() {
  try {
    const res = await api.get('friends/presence/')
    currentUserPresence.value = res.data
    return res.data
  } catch (e) {
    console.error('Failed to fetch presence', e)
  }
}

async function updatePresence(status, note = '', game = '') {
  try {
    const res = await api.post('friends/presence/', { status, note, game })
    currentUserPresence.value = res.data
    return res.data
  } catch (e) {
    console.error('Failed to update presence', e)
    throw e
  }
}

function setUserData(users) {
  const map = new Map(users.map(u => [u.id, u]))
  onlineUsers.value = onlineUsers.value.map(u => ({
    ...u,
    username: map.get(u.id)?.username || u.username,
    avatar_url: map.get(u.id)?.avatar_url || u.avatar_url,
  }))
}

export function usePresence() {
  if (!authStore) authStore = useAuthStore()

  watch(() => authStore.isAuthenticated, (v) => {
    if (v) connect()
    else disconnect()
  }, { immediate: true })

  onUnmounted(() => {
    disconnect()
  })

  return {
    onlineUsers,
    isConnected,
    currentUserPresence,
    connect,
    disconnect,
    fetchOnlineUsers,
    fetchMyPresence,
    updatePresence,
    setUserData,
  }
}

export const PRESENCE_STATUS = {
  OFFLINE: 'offline',
  FREE: 'free',
  RANKED: 'ranked',
  LFG: 'lfg',
}

export const STATUS_LABELS = {
  offline: 'Не в сети',
  free: 'Свободен',
  ranked: 'В рейтинге',
  lfg: 'Ищет команду',
}

export const STATUS_COLORS = {
  offline: 'var(--text-muted)',
  free: 'var(--success)',
  ranked: 'var(--warning)',
  lfg: 'var(--accent)',
}