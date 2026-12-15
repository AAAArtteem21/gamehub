<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { usePresence, STATUS_LABELS, STATUS_COLORS, PRESENCE_STATUS } from '../composables/usePresence'
import { useAuthStore } from '../stores/auth'

const props = defineProps({
  maxUsers: { type: Number, default: 10 },
  showOwnStatus: { type: Boolean, default: true },
  compact: { type: Boolean, default: false },
})

const {
  onlineUsers,
  isConnected,
  currentUserPresence,
  fetchOnlineUsers,
  fetchMyPresence,
  updatePresence,
} = usePresence()

const authStore = useAuthStore()
const statusFilter = ref('all')
const statusOpen = ref(false)
const myStatusOpen = ref(false)

const filteredUsers = computed(() => {
  let users = onlineUsers.value
  if (statusFilter.value !== 'all') {
    users = users.filter(u => u.presence?.status === statusFilter.value)
  }
  return users.slice(0, props.maxUsers)
})

const statusCounts = computed(() => {
  const counts = { free: 0, lfg: 0, ranked: 0, offline: 0 }
  onlineUsers.value.forEach(u => {
    const s = u.presence?.status || 'offline'
    if (counts[s] !== undefined) counts[s]++
  })
  return counts
})

const totalOnline = computed(() => 
  statusCounts.value.free + statusCounts.value.lfg + statusCounts.value.ranked
)

function getStatusColor(status) {
  return STATUS_COLORS[status] || STATUS_COLORS.offline
}

function getStatusLabel(status) {
  return STATUS_LABELS[status] || status
}

function getStatusDotClass(status) {
  return `status-dot status-dot--${status}`
}

function formatActivity(user) {
  const p = user.presence
  if (!p) return ''
  const parts = []
  if (p.game) parts.push(p.game)
  if (p.note) parts.push(p.note)
  return parts.join(' · ')
}

async function changeMyStatus(status) {
  if (!authStore.isAuthenticated) return
  myStatusOpen.value = false
  await updatePresence(status)
}

async function changeMyStatusWithNote(status, note, game) {
  if (!authStore.isAuthenticated) return
  myStatusOpen.value = false
  await updatePresence(status, note, game)
}

onMounted(async () => {
  if (authStore.isAuthenticated) {
    await fetchMyPresence()
    await fetchOnlineUsers()
  }
})

watch(() => authStore.isAuthenticated, async (v) => {
  if (v) {
    await fetchMyPresence()
    await fetchOnlineUsers()
  }
})
</script>

<template>
  <div class="online-users">
    <!-- Header -->
    <div class="online-header">
      <div class="online-title">
        <span class="online-icon" :class="{ connected: isConnected, disconnected: !isConnected }">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="12" cy="12" r="10" />
            <path d="M12 6v6l4 2" />
          </svg>
        </span>
        <span class="online-label">Онлайн</span>
        <span class="online-count">{{ totalOnline }}</span>
      </div>

      <div class="online-filters" v-if="!compact">
        <button
          type="button"
          class="filter-btn"
          :class="{ active: statusFilter === 'all' }"
          @click="statusFilter = 'all'"
        >
          Все <span class="filter-count">{{ onlineUsers.length }}</span>
        </button>
        <button
          type="button"
          class="filter-btn"
          :class="{ active: statusFilter === 'free' }"
          @click="statusFilter = 'free'"
        >
          <span class="status-dot status-dot--free" /> Свободны
          <span class="filter-count">{{ statusCounts.free }}</span>
        </button>
        <button
          type="button"
          class="filter-btn"
          :class="{ active: statusFilter === 'lfg' }"
          @click="statusFilter = 'lfg'"
        >
          <span class="status-dot status-dot--lfg" /> Ищут
          <span class="filter-count">{{ statusCounts.lfg }}</span>
        </button>
        <button
          type="button"
          class="filter-btn"
          :class="{ active: statusFilter === 'ranked' }"
          @click="statusFilter = 'ranked'"
        >
          <span class="status-dot status-dot--ranked" /> Рейтинг
          <span class="filter-count">{{ statusCounts.ranked }}</span>
        </button>
      </div>
    </div>

    <!-- My Status -->
    <div v-if="showOwnStatus && authStore.isAuthenticated" class="my-status">
      <div class="my-status-main" @click.stop="myStatusOpen = !myStatusOpen">
        <div class="my-avatar">
          <img v-if="authStore.user?.avatar_url" :src="authStore.user.avatar_url" alt="" />
          <span v-else>{{ (authStore.user?.display_name || authStore.user?.username || '?')[0]?.toUpperCase() }}</span>
        </div>
        <div class="my-info">
          <div class="my-name">{{ authStore.user?.display_name || authStore.user?.username }}</div>
          <div class="my-presence" v-if="currentUserPresence">
            <span :class="getStatusDotClass(currentUserPresence.status)" />
            <span>{{ getStatusLabel(currentUserPresence.status) }}</span>
            <span v-if="currentUserPresence.game" class="my-game">{{ currentUserPresence.game }}</span>
          </div>
        </div>
        <svg class="my-chevron" :class="{ open: myStatusOpen }" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M6 9l6 6 6-6" />
        </svg>
      </div>

      <transition name="status-fade">
        <div v-if="myStatusOpen" class="status-menu">
          <div class="status-section">
            <div class="status-section-title">Мой статус</div>
            <button
              type="button"
              class="status-option"
              :class="{ active: currentUserPresence?.status === PRESENCE_STATUS.FREE }"
              @click="changeMyStatus(PRESENCE_STATUS.FREE)"
            >
              <span class="status-dot status-dot--free" />
              <span>Свободен</span>
            </button>
            <button
              type="button"
              class="status-option"
              :class="{ active: currentUserPresence?.status === PRESENCE_STATUS.LFG }"
              @click="changeMyStatus(PRESENCE_STATUS.LFG)"
            >
              <span class="status-dot status-dot--lfg" />
              <span>Ищу команду</span>
            </button>
            <button
              type="button"
              class="status-option"
              :class="{ active: currentUserPresence?.status === PRESENCE_STATUS.RANKED }"
              @click="changeMyStatus(PRESENCE_STATUS.RANKED)"
            >
              <span class="status-dot status-dot--ranked" />
              <span>Играю в рейтинг</span>
            </button>
            <button
              type="button"
              class="status-option"
              :class="{ active: currentUserPresence?.status === PRESENCE_STATUS.OFFLINE }"
              @click="changeMyStatus(PRESENCE_STATUS.OFFLINE)"
            >
              <span class="status-dot status-dot--offline" />
              <span>Невидимка</span>
            </button>
          </div>
        </div>
      </transition>
    </div>

    <!-- Users List -->
    <div class="users-list">
      <div v-if="filteredUsers.length === 0" class="users-empty">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
          <path d="M16 3.13a4 4 0 0 1 0 7.75" />
        </svg>
        <span v-if="statusFilter !== 'all'">Нет пользователей с этим статусом</span>
        <span v-else>Пока никого нет в сети</span>
      </div>

      <div v-else class="user-items">
        <RouterLink
          v-for="user in filteredUsers"
          :key="user.id"
          :to="`/players/${user.id}`"
          class="user-item"
        >
          <div class="user-avatar">
            <img v-if="user.avatar_url" :src="user.avatar_url" alt="" />
            <span v-else>{{ (user.username || '?')[0].toUpperCase() }}</span>
            <span :class="getStatusDotClass(user.presence?.status || 'offline')" class="user-status-dot" />
          </div>
          <div class="user-details">
            <div class="user-name-row">
              <span class="user-name">{{ user.username }}</span>
              <span :class="getStatusDotClass(user.presence?.status || 'offline')" class="user-status-badge" />
            </div>
            <div v-if="formatActivity(user)" class="user-activity">{{ formatActivity(user) }}</div>
          </div>
        </RouterLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
.online-users {
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: var(--bg-card);
  border: 1px solid var(--panel-border);
  border-radius: 14px;
  padding: 14px;
  max-height: 500px;
  overflow: hidden;
}

.online-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}

.online-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  font-size: 14px;
}

.online-icon {
  width: 18px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  transition: color 0.2s;
}
.online-icon svg { width: 16px; height: 16px; }
.online-icon.connected { color: var(--success); }
.online-icon.disconnected { color: var(--danger); }

.online-count {
  font-size: 12px;
  font-weight: 700;
  color: var(--success);
  background: color-mix(in srgb, var(--success) 15%, transparent);
  padding: 2px 8px;
  border-radius: 999px;
}

.online-filters {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.filter-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border: 1px solid var(--panel-border);
  background: var(--bg-primary);
  border-radius: 8px;
  font-size: 11px;
  font-weight: 500;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.15s;
}
.filter-btn:hover {
  border-color: var(--accent);
  color: var(--accent);
}
.filter-btn.active {
  border-color: var(--accent);
  background: var(--accent-dim);
  color: var(--accent);
}
.filter-count {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 999px;
  background: var(--bg-card);
}
.filter-btn.active .filter-count {
  background: var(--accent);
  color: #fff;
}

.my-status {
  padding-top: 8px;
  border-top: 1px solid var(--border-color);
}

.my-status-main {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  padding: 6px;
  border-radius: 10px;
  transition: background 0.15s;
}
.my-status-main:hover { background: var(--bg-card-hover); }

.my-avatar {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: var(--accent-dim);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 12px;
  color: var(--accent);
  flex-shrink: 0;
}
.my-avatar img { width: 100%; height: 100%; border-radius: 8px; object-fit: cover; }

.my-info {
  flex: 1;
  min-width: 0;
}
.my-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.my-presence {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 2px;
  font-size: 11px;
  color: var(--text-secondary);
}
.my-game {
  color: var(--accent);
  font-weight: 500;
}

.my-chevron {
  width: 16px;
  height: 16px;
  color: var(--text-muted);
  transition: transform 0.15s;
}
.my-chevron.open { transform: rotate(180deg); }

.status-menu {
  position: absolute;
  margin-top: 8px;
  right: 0;
  min-width: 180px;
  background: var(--bg-card);
  border: 1px solid var(--panel-border);
  border-radius: 12px;
  box-shadow: var(--shadow-md);
  padding: 8px;
  z-index: 50;
  animation: status-fade-in 0.15s ease;
}
@keyframes status-fade-in {
  from { opacity: 0; transform: translateY(-4px); }
  to { opacity: 1; transform: translateY(0); }
}

.status-section { display: flex; flex-direction: column; gap: 2px; }
.status-section-title {
  padding: 4px 8px 6px;
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--text-muted);
}

.status-option {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 9px 10px;
  border: none;
  background: none;
  border-radius: 8px;
  color: var(--text-primary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  text-align: left;
  transition: background 0.15s;
}
.status-option:hover { background: var(--bg-card-hover); }
.status-option.active { background: var(--accent-dim); color: var(--accent); }

.users-list { display: flex; flex-direction: column; gap: 4px; max-height: 340px; overflow-y: auto; }

.users-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 24px 16px;
  text-align: center;
  color: var(--text-muted);
  font-size: 13px;
}
.users-empty svg { width: 32px; height: 32px; opacity: 0.5; }

.user-items { display: flex; flex-direction: column; gap: 2px; }

.user-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: 10px;
  text-decoration: none;
  color: inherit;
  transition: background 0.15s;
}
.user-item:hover { background: var(--bg-card-hover); }

.user-avatar {
  position: relative;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--accent-dim);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 13px;
  color: var(--accent);
  flex-shrink: 0;
}
.user-avatar img { width: 100%; height: 100%; border-radius: 10px; object-fit: cover; }

.user-status-dot {
  position: absolute;
  bottom: -2px;
  right: -2px;
  width: 12px;
  height: 12px;
  border: 2px solid var(--bg-card);
}

.user-details { flex: 1; min-width: 0; }
.user-name-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.user-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.user-status-badge {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.user-activity {
  font-size: 11px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  margin-top: 2px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.status-dot--free { background: var(--success); box-shadow: 0 0 8px var(--success); }
.status-dot--lfg { background: var(--accent); box-shadow: 0 0 8px var(--accent); }
.status-dot--ranked { background: var(--warning); box-shadow: 0 0 8px var(--warning); }
.status-dot--offline { background: var(--text-muted); }

.status-fade-enter-active,
.status-fade-leave-active {
  transition: opacity 0.15s, transform 0.15s;
}
.status-fade-enter-from,
.status-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}

@media (max-width: 480px) {
  .online-filters { display: none; }
  .my-name { max-width: 120px; }
}
</style>