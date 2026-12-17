<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRoute } from 'vue-router'
import { lfgApi } from '../api/lfg'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import GameIcon from '../components/lfg/GameIcon.vue'

const route = useRoute()
const auth = useAuthStore()
const toast = useToast()

const post = ref(null)
const applications = ref([])
const loading = ref(true)
const refreshing = ref(false)
const error = ref(null)
const actingId = ref(null)
const confirmAction = ref(null) // { id, type: 'reject' | 'kick' }

const pending = computed(() => applications.value.filter((a) => a.status === 'pending'))
const accepted = computed(() => applications.value.filter((a) => a.status === 'accepted'))
const rejected = computed(() => applications.value.filter((a) => a.status === 'rejected'))

const slotsTotal = computed(() => Number(post.value?.slots_needed) || 0)
const slotsAccepted = computed(() => Number(post.value?.accepted_count) || 0)
const slotsPercent = computed(() => {
  if (!slotsTotal.value) return 0
  return Math.max(0, Math.min(100, Math.round((slotsAccepted.value / slotsTotal.value) * 100)))
})

async function load({ silent = false } = {}) {
  if (silent) {
    refreshing.value = true
  } else {
    loading.value = true
    error.value = null
  }
  try {
    const res = await lfgApi.get(route.params.id)
    post.value = res.data
    if (auth.isAuthenticated && res.data.is_author) {
      const appRes = await lfgApi.applications(route.params.id)
      applications.value = appRes.data
    } else {
      applications.value = []
    }
  } catch (e) {
    const message =
      e.response?.status === 404 ? 'Заявка не найдена или закрыта' : 'Не удалось загрузить'
    if (silent) {
      toast.error(message)
    } else {
      error.value = message
    }
  } finally {
    loading.value = false
    refreshing.value = false
  }
}

function isConfirming(id, type) {
  return confirmAction.value?.id === id && confirmAction.value?.type === type
}

function askConfirm(app, type) {
  if (actingId.value) return
  confirmAction.value = { id: app.id, type }
}

function cancelConfirm() {
  if (actingId.value) return
  confirmAction.value = null
}

async function accept(app) {
  if (actingId.value) return
  actingId.value = app.id
  confirmAction.value = null
  try {
    await lfgApi.accept(app.id)
    toast.success(`Принят: ${app.user}`)
    await load({ silent: true })
  } catch (e) {
    toast.error(e.response?.data?.detail || 'Не удалось принять')
  } finally {
    actingId.value = null
  }
}

async function reject(app) {
  if (actingId.value) return
  actingId.value = app.id
  try {
    await lfgApi.reject(app.id)
    toast.success('Заявка отклонена')
    confirmAction.value = null
    await load({ silent: true })
  } catch (e) {
    toast.error(e.response?.data?.detail || 'Не удалось отклонить')
  } finally {
    actingId.value = null
  }
}

async function kick(app) {
  if (actingId.value) return
  actingId.value = app.id
  try {
    await lfgApi.withdraw(app.id)
    toast.success('Игрок убран из лобби')
    confirmAction.value = null
    await load({ silent: true })
  } catch (e) {
    toast.error(e.response?.data?.detail || 'Не удалось убрать')
  } finally {
    actingId.value = null
  }
}

function formatDate(dt) {
  if (!dt) return '—'
  return new Date(dt).toLocaleString('ru-RU', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function timeAgo(dt) {
  if (!dt) return ''
  const diff = Date.now() - new Date(dt).getTime()
  if (Number.isNaN(diff)) return ''
  if (diff < 60_000) return 'только что'
  const minutes = Math.floor(diff / 60_000)
  if (minutes < 60) return `${minutes} мин назад`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} ч назад`
  const days = Math.floor(hours / 24)
  if (days === 1) return 'вчера'
  if (days < 7) return `${days} дн назад`
  return formatDate(dt)
}

function hue(name) {
  let h = 0
  for (const ch of String(name || '')) h = (h * 31 + ch.charCodeAt(0)) % 360
  return h
}

function avatarStyle(app) {
  const url = app.profile?.avatar_url
  if (url) return { backgroundImage: `url(${url})` }
  const h = hue(app.user)
  return { background: `linear-gradient(135deg, hsl(${h} 55% 46%), hsl(${(h + 35) % 360} 55% 30%))` }
}

function initial(app) {
  return (app.user || '?')[0]?.toUpperCase()
}

onMounted(load)
</script>

<template>
  <div v-if="loading" class="state">Загрузка...</div>
  <div v-else-if="error" class="state error">{{ error }}</div>

  <div class="lobby-page" v-else-if="post">
    <!-- Шапка заявки -->
    <section class="lobby-hero">
      <GameIcon :game="post.game" :size="54" />
      <div class="hero-main">
        <div class="hero-top">
          <div>
            <span class="eyebrow">Поиск тиммейтов</span>
            <h1>{{ post.game }}</h1>
          </div>
          <span class="status-pill" :class="post.status">
            <i class="status-dot" />
            {{ post.status === 'open' ? 'Открыта' : 'Закрыта' }}
          </span>
        </div>

        <div class="hero-meta">
          <span class="meta-item">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <path d="M16 2v4M8 2v4M3 10h18" />
            </svg>
            {{ formatDate(post.datetime) }}
          </span>
          <span class="meta-item">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
            </svg>
            {{ slotsAccepted }}/{{ slotsTotal }} слотов
          </span>
        </div>

        <div class="slots-bar" v-if="slotsTotal">
          <i :style="{ width: slotsPercent + '%' }" />
        </div>

        <p v-if="post.description" class="desc">{{ post.description }}</p>
      </div>
    </section>

    <div v-if="!auth.isAuthenticated" class="hint">
      <button type="button" class="login-link" @click="auth.loginWithSteam()">
        Войди через Steam
      </button>
      , чтобы видеть участников
    </div>

    <template v-else-if="post.is_author">
      <div class="lobby-grid">
      <!-- Новые заявки -->
      <section class="panel apps-panel">
        <header class="panel-head">
          <div>
            <h2>
              Новые заявки
              <span class="count" :class="{ hot: pending.length > 0 }">{{ pending.length }}</span>
            </h2>
            <p class="panel-sub">Игроки, которые хотят присоединиться к твоей команде</p>
          </div>
          <span v-if="refreshing" class="refresh-hint">Обновляем…</span>
        </header>

        <div v-if="!pending.length" class="empty-state">
          <div class="empty-icon">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M22 12h-6l-2 3h-4l-2-3H2" />
              <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
            </svg>
          </div>
          <p class="empty-title">Пока никто не отозвался</p>
          <span class="empty-sub">Как только кто-то подаст заявку — она появится здесь.</span>
        </div>

        <div v-else class="apps-list">
          <article v-for="app in pending" :key="app.id" class="app-card">
            <div class="app-person">
              <div class="avatar-wrap">
                <div class="avatar" :style="avatarStyle(app)">
                  <span v-if="!app.profile?.avatar_url">{{ initial(app) }}</span>
                </div>
              </div>

              <div class="app-info">
                <div class="name-row">
                  <RouterLink :to="`/players/${app.user_id}`" class="name">
                    {{ app.user }}
                  </RouterLink>
                  <span class="when" :title="formatDate(app.created_at)">
                    {{ timeAgo(app.created_at) }}
                  </span>
                </div>

                <div v-if="app.preferred_role || app.profile?.games?.length" class="chips">
                  <span v-if="app.preferred_role" class="role-chip">
                    {{ app.preferred_role }}
                  </span>
                  <span
                    v-for="g in app.profile?.games || []"
                    :key="g.platform"
                    class="game-chip"
                    :title="g.nickname ? `${g.game_label || g.platform}: ${g.nickname}` : g.game_label || g.platform"
                  >
                    {{ g.game_label || g.platform }}
                    <b v-if="g.skill_rating">{{ g.skill_rating }}</b>
                  </span>
                </div>
                <p v-else class="no-games">Нет привязанных игровых аккаунтов</p>

                <p v-if="app.message" class="msg">
                  <span class="quote">«</span>{{ app.message }}<span class="quote">»</span>
                </p>
              </div>
            </div>

            <div class="app-actions">
              <template v-if="isConfirming(app.id, 'reject')">
                <span class="confirm-label">Отклонить заявку?</span>
                <button
                  type="button"
                  class="btn-reject solid"
                  :disabled="actingId === app.id"
                  @click="reject(app)"
                >
                  {{ actingId === app.id ? 'Отклоняем…' : 'Да, отклонить' }}
                </button>
                <button
                  type="button"
                  class="btn-ghost"
                  :disabled="actingId === app.id"
                  @click="cancelConfirm"
                >
                  Отмена
                </button>
              </template>
              <template v-else>
                <button
                  type="button"
                  class="btn-accept"
                  :disabled="actingId === app.id"
                  @click="accept(app)"
                >
                  <svg v-if="actingId !== app.id" viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M20 6 9 17l-5-5" />
                  </svg>
                  {{ actingId === app.id ? 'Принимаем…' : 'Принять' }}
                </button>
                <button
                  type="button"
                  class="btn-reject"
                  :disabled="actingId === app.id"
                  @click="askConfirm(app, 'reject')"
                >
                  Отклонить
                </button>
                <RouterLink :to="`/players/${app.user_id}`" class="btn-profile">
                  Профиль
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M5 12h14M13 6l6 6-6 6" />
                  </svg>
                </RouterLink>
              </template>
            </div>
          </article>
        </div>
      </section>

      <aside class="lobby-side">
      <!-- Принятые -->
      <section class="panel team-panel">
        <header class="panel-head">
          <div>
            <h2>
              В команде
              <span class="count success">{{ accepted.length }}</span>
            </h2>
            <p class="panel-sub">С этими игроками можно созваниваться и играть</p>
          </div>
          <span v-if="slotsTotal" class="slots-note">{{ accepted.length }} / {{ slotsTotal }}</span>
        </header>

        <div v-if="!accepted.length" class="empty-state compact">
          <p class="empty-title">Никого пока не приняли</p>
          <span class="empty-sub">Прими первую заявку — игрок появится здесь.</span>
        </div>

        <div v-else class="team-list">
          <div v-for="app in accepted" :key="app.id" class="team-row">
            <RouterLink :to="`/players/${app.user_id}`" class="team-person">
              <div class="avatar sm" :style="avatarStyle(app)">
                <span v-if="!app.profile?.avatar_url">{{ initial(app) }}</span>
              </div>
              <div class="team-info">
                <div class="name-row">
                  <span class="name">{{ app.user }}</span>
                  <span class="in-team">
                    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 6 9 17l-5-5" /></svg>
                    в команде
                  </span>
                </div>
                <div v-if="app.profile?.games?.length" class="chips">
                  <span v-for="g in app.profile.games" :key="g.platform" class="game-chip">
                    {{ g.game_label || g.platform }}
                    <b v-if="g.skill_rating">{{ g.skill_rating }}</b>
                  </span>
                </div>
              </div>
            </RouterLink>

            <div class="team-actions">
              <template v-if="isConfirming(app.id, 'kick')">
                <span class="confirm-label">Убрать из лобби?</span>
                <button
                  type="button"
                  class="btn-reject solid"
                  :disabled="actingId === app.id"
                  @click="kick(app)"
                >
                  {{ actingId === app.id ? 'Убираем…' : 'Да, убрать' }}
                </button>
                <button
                  type="button"
                  class="btn-ghost"
                  :disabled="actingId === app.id"
                  @click="cancelConfirm"
                >
                  Отмена
                </button>
              </template>
              <button
                v-else
                type="button"
                class="btn-remove"
                :disabled="actingId === app.id"
                @click="askConfirm(app, 'kick')"
              >
                Убрать
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Отклонённые -->
      <details v-if="rejected.length" class="rejected-panel">
        <summary>
          <span>Отклонённые заявки</span>
          <span class="count">{{ rejected.length }}</span>
          <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true">
            <path d="m6 9 6 6 6-6" />
          </svg>
        </summary>
        <div class="rejected-list">
          <RouterLink
            v-for="app in rejected"
            :key="app.id"
            :to="`/players/${app.user_id}`"
            class="rejected-row"
          >
            <div class="avatar xs" :style="avatarStyle(app)">
              <span v-if="!app.profile?.avatar_url">{{ initial(app) }}</span>
            </div>
            <span class="name">{{ app.user }}</span>
            <span class="when">{{ timeAgo(app.decided_at || app.created_at) }}</span>
          </RouterLink>
        </div>
      </details>
      </aside>
      </div>
    </template>

    <div v-else class="hint">
      Только автор видит список заявок. Если тебя приняли — контакт и чат доступны на главной LFG.
    </div>
  </div>
</template>

<style scoped>
.lobby-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
  width: 100%;
  max-width: none;
}
.lobby-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) clamp(320px, 30%, 440px);
  gap: 16px;
  align-items: start;
  width: 100%;
}
.lobby-side {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

/* ===== Шапка ===== */
.lobby-hero {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  padding: 20px;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
}
.hero-main { flex: 1; min-width: 0; }
.hero-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.eyebrow {
  display: block;
  margin-bottom: 4px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--text-muted);
}
.lobby-hero h1 {
  margin: 0;
  font-size: 24px;
  line-height: 1.15;
  overflow-wrap: anywhere;
}
.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  padding: 5px 11px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}
.status-pill.open {
  background: var(--accent-dim);
  color: var(--accent);
  border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
}
.status-pill.closed {
  background: rgba(201, 122, 114, 0.12);
  color: var(--danger);
  border: 1px solid color-mix(in srgb, var(--danger) 30%, transparent);
}
.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}
.hero-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  margin-top: 10px;
  color: var(--text-secondary);
  font-size: 12.5px;
}
.meta-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.meta-item svg {
  width: 14px;
  height: 14px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
  opacity: 0.8;
}
.slots-bar {
  height: 4px;
  margin-top: 12px;
  border-radius: 999px;
  background: var(--bg-sunken);
  overflow: hidden;
}
.slots-bar i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--accent);
  transition: width 0.3s var(--ease, ease);
}
.desc {
  margin: 14px 0 0;
  padding-top: 14px;
  border-top: 1px solid var(--border-color);
  color: var(--text-primary);
  font-size: 14px;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

/* ===== Панели ===== */
.panel {
  padding: 18px 20px 20px;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
}
.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 14px;
}
.panel-head h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.01em;
}
.panel-sub {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--text-muted);
}
.count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  background: var(--bg-sunken);
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
}
.count.hot {
  background: var(--accent-dim);
  border-color: color-mix(in srgb, var(--accent) 35%, transparent);
  color: var(--accent);
}
.count.success {
  background: color-mix(in srgb, var(--success) 14%, transparent);
  border-color: color-mix(in srgb, var(--success) 35%, transparent);
  color: var(--success);
}
.refresh-hint,
.slots-note {
  flex-shrink: 0;
  color: var(--text-muted);
  font-size: 11px;
  font-family: var(--font-mono);
}
.slots-note { padding-top: 2px; }

/* ===== Пустые состояния ===== */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 28px 16px 24px;
  border: 1px dashed var(--border-color);
  border-radius: var(--radius-md);
  background: color-mix(in srgb, var(--bg-sunken) 55%, transparent);
}
.empty-state.compact { padding: 18px 16px; }
.empty-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  margin-bottom: 10px;
  border-radius: 12px;
  background: var(--bg-sunken);
  border: 1px solid var(--border-color);
  color: var(--text-muted);
}
.empty-icon svg {
  width: 20px;
  height: 20px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.7;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.empty-title {
  margin: 0;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text-secondary);
}
.empty-sub {
  margin-top: 4px;
  max-width: 340px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--text-muted);
}

/* ===== Карточки заявок ===== */
.apps-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.app-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 16px;
  background: var(--bg-sunken);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  transition: border-color 0.15s, background 0.15s, transform 0.15s;
}
.app-card:hover {
  border-color: color-mix(in srgb, var(--accent) 35%, var(--border-color));
  background: color-mix(in srgb, var(--bg-card-hover) 75%, var(--bg-sunken));
}
.app-person {
  display: flex;
  align-items: flex-start;
  gap: 13px;
  min-width: 0;
  flex: 1;
}
.avatar-wrap {
  position: relative;
  flex-shrink: 0;
}
.avatar {
  width: 46px;
  height: 46px;
  border-radius: 12px;
  background-color: var(--bg-card);
  background-position: center;
  background-size: cover;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 16px;
  font-weight: 700;
  box-shadow: 0 0 0 1px var(--border-color), 0 0 0 3px var(--bg-sunken);
  overflow: hidden;
}
.avatar.sm {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  font-size: 13px;
  box-shadow: 0 0 0 1px var(--border-color);
}
.avatar.xs {
  width: 24px;
  height: 24px;
  border-radius: 7px;
  font-size: 10px;
  box-shadow: none;
}

.app-info { min-width: 0; flex: 1; }
.name-row {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 10px;
}
.name {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
  text-decoration: none;
  overflow-wrap: anywhere;
}
a.name:hover { color: var(--accent); }
.when {
  font-size: 11px;
  font-family: var(--font-mono);
  color: var(--text-muted);
  white-space: nowrap;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 7px;
}
.game-chip,
.role-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}
.game-chip {
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
}
.game-chip b {
  font-family: var(--font-mono);
  font-weight: 600;
  color: var(--text-primary);
}
.role-chip {
  background: var(--accent-dim);
  border: 1px solid color-mix(in srgb, var(--accent) 28%, transparent);
  color: var(--accent);
}
.no-games {
  margin: 6px 0 0;
  font-size: 11.5px;
  color: var(--text-muted);
}
.msg {
  margin: 9px 0 0;
  padding: 8px 11px;
  border-left: 2px solid color-mix(in srgb, var(--accent) 55%, transparent);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: color-mix(in srgb, var(--bg-card) 80%, transparent);
  color: var(--text-secondary);
  font-size: 12.5px;
  line-height: 1.45;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
.quote { color: var(--text-muted); }

/* ===== Кнопки действий ===== */
.app-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 6px;
  flex-shrink: 0;
}
.app-actions button,
.btn-profile {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 34px;
  padding: 0 12px;
  border-radius: var(--radius-sm);
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  transition: background 0.15s, border-color 0.15s, color 0.15s, transform 0.1s;
}
.app-actions svg {
  width: 13px;
  height: 13px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2.2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.btn-accept {
  background: var(--accent);
  border: 1px solid var(--accent);
  color: #fff;
}
.btn-accept:hover:not(:disabled) {
  background: var(--accent-hover);
  border-color: var(--accent-hover);
}
.btn-reject {
  background: transparent;
  border: 1px solid color-mix(in srgb, var(--danger) 35%, var(--border-color));
  color: var(--danger);
}
.btn-reject:hover:not(:disabled) {
  background: color-mix(in srgb, var(--danger) 12%, transparent);
  border-color: color-mix(in srgb, var(--danger) 60%, transparent);
}
.btn-reject.solid {
  background: color-mix(in srgb, var(--danger) 16%, transparent);
  border-color: color-mix(in srgb, var(--danger) 55%, transparent);
}
.btn-ghost {
  background: transparent;
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
}
.btn-ghost:hover:not(:disabled) {
  color: var(--text-primary);
  background: var(--bg-card-hover);
}
.btn-profile {
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
}
.btn-profile:hover {
  color: var(--text-primary);
  border-color: var(--border-hover, var(--border-color));
}
.btn-remove {
  background: transparent;
  border: 1px solid transparent;
  color: var(--text-muted);
  padding: 6px 10px;
  border-radius: var(--radius-sm);
  font-size: 11.5px;
  font-weight: 600;
}
.btn-remove:hover:not(:disabled) {
  color: var(--danger);
  border-color: color-mix(in srgb, var(--danger) 35%, transparent);
  background: color-mix(in srgb, var(--danger) 10%, transparent);
}
.confirm-label {
  font-size: 11.5px;
  color: var(--text-secondary);
  margin-right: 2px;
}

/* ===== Команда ===== */
.team-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.team-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: color-mix(in srgb, var(--success) 6%, var(--bg-sunken));
  border: 1px solid color-mix(in srgb, var(--success) 22%, var(--border-color));
  flex-wrap: wrap;
}
.team-person {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
  flex: 1;
  text-decoration: none;
}
.team-info { min-width: 0; }
.in-team {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 1px 7px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--success) 14%, transparent);
  color: var(--success);
  font-size: 10px;
  font-weight: 700;
  white-space: nowrap;
}
.in-team svg {
  width: 10px;
  height: 10px;
  fill: none;
  stroke: currentColor;
  stroke-width: 2.6;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.team-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.team-actions button {
  height: 30px;
  padding: 0 10px;
  border-radius: var(--radius-sm);
  font-size: 11.5px;
  font-weight: 600;
}
.team-actions .btn-ghost,
.team-actions .btn-reject {
  border: 1px solid var(--border-color);
  background: transparent;
  color: var(--text-secondary);
}
.team-actions .btn-reject.solid {
  border-color: color-mix(in srgb, var(--danger) 55%, transparent);
  color: var(--danger);
  background: color-mix(in srgb, var(--danger) 14%, transparent);
}

/* ===== Отклонённые ===== */
.rejected-panel {
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  overflow: hidden;
}
.rejected-panel summary {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 13px 18px;
  cursor: pointer;
  list-style: none;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--text-secondary);
  user-select: none;
}
.rejected-panel summary::-webkit-details-marker { display: none; }
.rejected-panel summary:hover { color: var(--text-primary); }
.chevron {
  width: 14px;
  height: 14px;
  margin-left: auto;
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
  transition: transform 0.15s;
}
.rejected-panel[open] .chevron { transform: rotate(180deg); }
.rejected-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 0 10px 10px;
  border-top: 1px solid var(--border-color);
}
.rejected-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px;
  border-radius: var(--radius-sm);
  text-decoration: none;
  color: inherit;
  opacity: 0.75;
  transition: background 0.12s, opacity 0.12s;
}
.rejected-row:hover {
  background: var(--bg-card-hover);
  opacity: 1;
}
.rejected-row .name { font-size: 12.5px; font-weight: 600; }
.rejected-row .when { margin-left: auto; }

/* ===== Прочее ===== */
.state {
  color: var(--text-secondary);
  padding: 24px 0;
}
.state.error { color: var(--danger); }
.hint {
  color: var(--text-secondary);
  font-size: 13px;
}
.login-link {
  background: none;
  border: none;
  color: var(--accent);
  font-weight: 600;
  cursor: pointer;
  padding: 0;
}

/* ===== Адаптив ===== */
@media (max-width: 1100px) {
  .lobby-grid { grid-template-columns: 1fr; }
}
@media (max-width: 700px) {
  .lobby-hero { padding: 16px; gap: 12px; }
  .lobby-hero h1 { font-size: 20px; }
  .panel { padding: 15px 14px 16px; }
  .app-card {
    flex-direction: column;
    align-items: stretch;
    gap: 12px;
    padding: 13px;
  }
  .app-actions {
    justify-content: flex-start;
    padding-top: 10px;
    border-top: 1px solid var(--border-color);
  }
  .btn-accept,
  .btn-reject,
  .btn-profile {
    flex: 1;
  }
  .team-actions {
    width: 100%;
    justify-content: flex-start;
  }
}
@media (max-width: 440px) {
  .lobby-hero { flex-direction: column; }
  .hero-top { flex-wrap: wrap; }
  .app-actions { gap: 5px; }
  .app-actions button,
  .btn-profile { padding: 0 9px; }
}
</style>
