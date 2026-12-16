<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../api/axios'

const route = useRoute()
const router = useRouter()

const worldGames = [
  { value: 'dota2', label: 'Dota 2' },
  { value: 'lol', label: 'League of Legends' },
  { value: 'cs2', label: 'CS2' },
  { value: 'valorant', label: 'Valorant' },
]
const validGames = worldGames.map((g) => g.value)

function gameFromQuery() {
  const q = String(route.query.game || '').toLowerCase()
  return validGames.includes(q) ? q : 'dota2'
}

const selectedGame = ref(gameFromQuery())
const leaderboard = ref([])
const loading = ref(true)
const error = ref(null)

let requestSeq = 0

const activeGame = computed(
  () => worldGames.find((g) => g.value === selectedGame.value) || worldGames[0],
)

const sourceLabel = computed(
  () => leaderboard.value.find((entry) => entry.source)?.source || 'Открытые игровые API',
)

const podium = computed(() => {
  const top = leaderboard.value.slice(0, 3)
  if (top.length < 3) return []
  return [
    { entry: top[1], rank: 2, tone: 'silver' },
    { entry: top[0], rank: 1, tone: 'gold' },
    { entry: top[2], rank: 3, tone: 'bronze' },
  ]
})

const restEntries = computed(() => {
  const offset = podium.value.length ? 3 : 0
  return leaderboard.value.slice(offset).map((entry, i) => ({
    entry,
    rank: offset + i + 1,
  }))
})

function leaderboardTo(entry) {
  if (!entry) return null
  if (entry.guest_link) return entry.guest_link
  if (entry.gamehub_user_id) return `/players/${entry.gamehub_user_id}`
  return null
}

function avatarLetter(entry) {
  const name = String(entry?.name || '').trim()
  return name ? name[0].toUpperCase() : '?'
}

function rowKey(entry, rank) {
  return `${entry.external_id || entry.name || 'player'}-${rank}`
}

async function loadLeaderboard() {
  const seq = ++requestSeq
  loading.value = true
  error.value = null
  try {
    const res = await api.get('world-leaderboard/', {
      params: { game: selectedGame.value },
    })
    if (seq !== requestSeq) return
    leaderboard.value = Array.isArray(res.data) ? res.data : []
  } catch (e) {
    if (seq !== requestSeq) return
    leaderboard.value = []
    error.value = e.response?.data?.detail || 'Не удалось загрузить лидерборд'
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

function selectGame(value) {
  if (selectedGame.value === value) return
  selectedGame.value = value
  if (route.query.game !== value) {
    router.replace({ query: { ...route.query, game: value } })
  }
}

watch(selectedGame, loadLeaderboard)
watch(
  () => route.query.game,
  () => {
    const next = gameFromQuery()
    if (next !== selectedGame.value) selectedGame.value = next
  },
)

onMounted(loadLeaderboard)
</script>

<template>
  <div class="leaderboard-page">
    <section class="lb-hero card">
      <div class="lb-hero-top">
        <div>
          <p class="lb-eyebrow">Рейтинги</p>
          <h1>Мировой лидерборд</h1>
          <p class="lb-sub">
            Лучшие игроки открытых лиг. Выбери игру и нажми на игрока, чтобы открыть его профиль.
          </p>
        </div>
        <button
          type="button"
          class="btn-ghost lb-refresh"
          :disabled="loading"
          @click="loadLeaderboard"
        >
          {{ loading ? 'Загрузка...' : 'Обновить' }}
        </button>
      </div>

      <div class="game-tabs" role="tablist" aria-label="Выбор игры">
        <button
          v-for="g in worldGames"
          :key="g.value"
          type="button"
          role="tab"
          class="game-tab"
          :class="{ active: selectedGame === g.value }"
          :aria-selected="selectedGame === g.value"
          @click="selectGame(g.value)"
        >
          {{ g.label }}
        </button>
      </div>
    </section>

    <div v-if="loading" class="lb-panel card" aria-busy="true">
      <div class="lb-loading-head skeleton"></div>
      <div v-for="n in 5" :key="n" class="lb-skeleton-row">
        <span class="skeleton sk-rank"></span>
        <span class="skeleton sk-avatar"></span>
        <span class="sk-lines">
          <span class="skeleton sk-name"></span>
          <span class="skeleton sk-sub"></span>
        </span>
        <span class="skeleton sk-value"></span>
      </div>
    </div>

    <div v-else-if="error" class="lb-state card">
      <p class="lb-state-title">{{ error }}</p>
      <p class="lb-state-text">Проверь соединение или попробуй ещё раз чуть позже.</p>
      <button type="button" class="btn-primary" @click="loadLeaderboard">Повторить</button>
    </div>

    <div v-else-if="!leaderboard.length" class="lb-state card">
      <p class="lb-state-title">Пока нет данных по {{ activeGame.label }}</p>
      <p class="lb-state-text">
        Внешний API не вернул игроков. Попробуй обновить или выбрать другую игру.
      </p>
      <button type="button" class="btn-ghost" @click="loadLeaderboard">Обновить</button>
    </div>

    <template v-else>
      <section v-if="podium.length" class="lb-podium" :aria-label="`Топ-3 — ${activeGame.label}`">
        <component
          :is="leaderboardTo(item.entry) ? 'RouterLink' : 'div'"
          v-for="item in podium"
          :key="`podium-${item.rank}`"
          :to="leaderboardTo(item.entry) || undefined"
          class="podium-card card"
          :class="[item.tone, { clickable: !!leaderboardTo(item.entry) }]"
        >
          <span class="podium-rank">{{ item.rank }}</span>
          <div
            class="podium-avatar"
            :style="item.entry.avatar ? { backgroundImage: `url(${item.entry.avatar})` } : {}"
          >
            <span v-if="!item.entry.avatar">{{ avatarLetter(item.entry) }}</span>
          </div>
          <div class="podium-info">
            <span class="podium-name">{{ item.entry.name || 'Игрок' }}</span>
            <span v-if="item.entry.subtitle || item.entry.team" class="podium-sub">
              {{ item.entry.subtitle || item.entry.team }}
            </span>
          </div>
          <span v-if="item.entry.value" class="podium-value">{{ item.entry.value }}</span>
        </component>
      </section>

      <section class="lb-panel card">
        <div class="lb-panel-head">
          <div>
            <h2>{{ activeGame.label }}</h2>
            <p class="lb-panel-sub">{{ sourceLabel }}</p>
          </div>
          <span class="lb-count">{{ leaderboard.length }} в рейтинге</span>
        </div>

        <div v-if="restEntries.length" class="lb-list">
          <component
            :is="leaderboardTo(row.entry) ? 'RouterLink' : 'div'"
            v-for="row in restEntries"
            :key="rowKey(row.entry, row.rank)"
            :to="leaderboardTo(row.entry) || undefined"
            class="lb-row"
            :class="{ clickable: !!leaderboardTo(row.entry) }"
          >
            <span class="lb-rank">{{ row.rank }}</span>
            <div
              class="lb-avatar"
              :style="row.entry.avatar ? { backgroundImage: `url(${row.entry.avatar})` } : {}"
            >
              <span v-if="!row.entry.avatar">{{ avatarLetter(row.entry) }}</span>
            </div>
            <div class="lb-info">
              <span class="lb-name">{{ row.entry.name || 'Игрок' }}</span>
              <span v-if="row.entry.subtitle || row.entry.team" class="lb-subtitle">
                {{ row.entry.subtitle || row.entry.team }}
              </span>
            </div>
            <span v-if="row.entry.value" class="lb-value">{{ row.entry.value }}</span>
            <span v-if="leaderboardTo(row.entry)" class="lb-arrow" aria-hidden="true">→</span>
          </component>
        </div>
        <p v-else class="lb-footnote">Показаны все игроки из открытого рейтинга.</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.leaderboard-page {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.lb-hero {
  position: relative;
  overflow: hidden;
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.lb-hero::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--accent);
}

.lb-hero-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}

.lb-eyebrow {
  margin: 0 0 6px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--accent);
}

.lb-hero h1 {
  margin: 0;
  font-size: clamp(22px, 2.4vw, 30px);
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--text-primary);
}

.lb-sub {
  margin: 8px 0 0;
  max-width: 560px;
  font-size: 13px;
  line-height: 1.5;
  color: var(--text-secondary);
}

.lb-refresh {
  flex-shrink: 0;
  padding: 8px 14px;
  font-size: 12px;
  font-weight: 600;
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.lb-refresh:disabled {
  opacity: 0.6;
  cursor: default;
}

.game-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.game-tab {
  background: var(--bg-sunken);
  border: 1px solid transparent;
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 600;
  padding: 7px 14px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition:
    color 0.15s,
    background 0.15s,
    border-color 0.15s;
}

.game-tab:hover {
  color: var(--text-primary);
}

.game-tab.active {
  background: var(--accent-dim);
  color: var(--accent);
  border-color: var(--accent);
}

/* —— Подиум топ-3 —— */
.lb-podium {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  align-items: stretch;
}

.podium-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 6px;
  padding: 18px 14px;
  text-decoration: none;
  color: inherit;
  overflow: hidden;
  transition:
    transform 0.15s var(--ease),
    border-color 0.15s,
    background 0.15s;
}

.podium-card.clickable {
  cursor: pointer;
}

.podium-card.clickable:hover {
  transform: translateY(-2px);
  border-color: var(--border-hover);
  background: var(--bg-card-hover);
}

.podium-card.gold {
  padding-top: 26px;
  padding-bottom: 24px;
  border-color: rgba(240, 180, 60, 0.45);
  background:
    linear-gradient(180deg, rgba(240, 180, 60, 0.12), transparent 60%),
    var(--bg-card);
}

.podium-card.silver {
  border-color: rgba(190, 198, 210, 0.35);
  background:
    linear-gradient(180deg, rgba(190, 198, 210, 0.09), transparent 60%),
    var(--bg-card);
}

.podium-card.bronze {
  border-color: rgba(205, 127, 50, 0.35);
  background:
    linear-gradient(180deg, rgba(205, 127, 50, 0.1), transparent 60%),
    var(--bg-card);
}

.podium-rank {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 800;
}

.gold .podium-rank {
  background: rgba(240, 180, 60, 0.18);
  color: #f0b43c;
  border: 1px solid rgba(240, 180, 60, 0.5);
}

.silver .podium-rank {
  background: rgba(190, 198, 210, 0.14);
  color: #c5ccd6;
  border: 1px solid rgba(190, 198, 210, 0.4);
}

.bronze .podium-rank {
  background: rgba(205, 127, 50, 0.16);
  color: #cd7f32;
  border: 1px solid rgba(205, 127, 50, 0.45);
}

.podium-avatar {
  width: 64px;
  height: 64px;
  border-radius: 50%;
  flex-shrink: 0;
  background-color: var(--bg-sunken);
  background-size: cover;
  background-position: center;
  border: 2px solid var(--border-color);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 22px;
  font-weight: 700;
  color: var(--text-secondary);
}

.gold .podium-avatar {
  width: 72px;
  height: 72px;
  border-color: rgba(240, 180, 60, 0.65);
}

.podium-info {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  min-width: 0;
  max-width: 100%;
}

.podium-name {
  max-width: 100%;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.gold .podium-name {
  font-size: 16px;
}

.podium-sub {
  max-width: 100%;
  font-size: 11px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.podium-value {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  color: var(--accent);
  background: var(--accent-dim);
  padding: 3px 9px;
  border-radius: 999px;
  white-space: nowrap;
}

.gold .podium-value {
  font-size: 13px;
}

/* —— Список —— */
.lb-panel {
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.lb-panel-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.lb-panel-head h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
}

.lb-panel-sub {
  margin: 3px 0 0;
  font-size: 11px;
  color: var(--text-muted);
}

.lb-count {
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-secondary);
  background: var(--bg-sunken);
  border: 1px solid var(--border-color);
  padding: 4px 10px;
  border-radius: 999px;
  white-space: nowrap;
}

.lb-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.lb-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px;
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  text-decoration: none;
  color: inherit;
  transition:
    background 0.15s,
    border-color 0.15s;
}

.lb-row.clickable {
  cursor: pointer;
}

.lb-row.clickable:hover {
  background: var(--bg-card-hover);
  border-color: var(--border-color);
}

.lb-rank {
  width: 28px;
  flex-shrink: 0;
  text-align: center;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}

.lb-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  flex-shrink: 0;
  background-color: var(--bg-sunken);
  background-size: cover;
  background-position: center;
  border: 1px solid var(--border-color);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-secondary);
}

.lb-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.lb-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.lb-subtitle {
  font-size: 11px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.lb-value {
  flex-shrink: 0;
  text-align: right;
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  color: var(--accent);
  white-space: nowrap;
}

.lb-arrow {
  flex-shrink: 0;
  color: var(--text-muted);
  font-size: 13px;
  transition:
    transform 0.15s,
    color 0.15s;
}

.lb-row.clickable:hover .lb-arrow {
  color: var(--accent);
  transform: translateX(2px);
}

.lb-footnote {
  margin: 4px 0 0;
  text-align: center;
  font-size: 12px;
  color: var(--text-muted);
}

/* —— Состояния —— */
.lb-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 44px 24px;
  text-align: center;
}

.lb-state-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.lb-state-text {
  margin: 0;
  max-width: 420px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--text-secondary);
}

.lb-loading-head {
  width: 180px;
  height: 16px;
  margin-bottom: 4px;
}

.lb-skeleton-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 0;
}

.sk-rank {
  width: 28px;
  height: 14px;
  flex-shrink: 0;
}

.sk-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  flex-shrink: 0;
}

.sk-lines {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sk-name {
  width: 40%;
  max-width: 180px;
  height: 12px;
}

.sk-sub {
  width: 24%;
  max-width: 110px;
  height: 9px;
}

.sk-value {
  width: 64px;
  height: 12px;
  flex-shrink: 0;
}

@media (max-width: 720px) {
  .lb-hero {
    padding: 18px 16px;
  }

  .lb-hero-top {
    flex-direction: column;
    gap: 12px;
  }

  .lb-refresh {
    align-self: flex-start;
  }

  .lb-podium {
    grid-template-columns: 1fr;
    gap: 10px;
  }

  .podium-card,
  .podium-card.gold {
    flex-direction: row;
    align-items: center;
    text-align: left;
    gap: 10px;
    padding: 12px 14px;
  }

  .podium-card.gold {
    order: 1;
  }

  .podium-card.silver {
    order: 2;
  }

  .podium-card.bronze {
    order: 3;
  }

  .podium-avatar,
  .gold .podium-avatar {
    width: 42px;
    height: 42px;
    font-size: 15px;
  }

  .podium-info {
    flex: 1;
    align-items: flex-start;
  }

  .podium-value {
    margin-top: 0;
  }

  .lb-panel {
    padding: 16px 14px;
  }

  .lb-row {
    gap: 8px;
    padding: 8px 6px;
  }

  .lb-value {
    font-size: 11px;
  }
}
</style>
