<script setup>
import { ref, onMounted } from 'vue'
import api from '../api/axios'
import { profilesApi } from '../api/profiles'
import { useAuthStore } from '../stores/auth'
import { useRouter } from 'vue-router'
import { useToast } from '../composables/useToast'
import { GAMES } from '../constants/games'

const router = useRouter()
const authStore = useAuthStore()
const toast = useToast()

const step = ref(1)
const selectedGames = ref([])
const saving = ref(false)
const finished = ref(false)

// --- Шаг 1: форма подключения аккаунта ---
const connectPlatform = ref('steam')
const connectExternalId = ref('')
const connectErrors = ref({})

const platforms = [
  { value: 'steam', label: 'Steam', hint: 'Steam ID64 (17 цифр)' },
  { value: 'faceit', label: 'Faceit', hint: 'Player ID или никнейм' },
  { value: 'opendota', label: 'OpenDota (Dota 2)', hint: 'Account ID (число)' },
  { value: 'lol', label: 'League of Legends', hint: 'Ник#TAG (Riot ID)' },
  { value: 'valorant', label: 'Valorant', hint: 'Ник#TAG (Riot ID)' },
  { value: 'pubg', label: 'PUBG', hint: 'Ник в PUBG (Steam)' },
  { value: 'roblox', label: 'Roblox', hint: 'Никнейм Roblox' },
  { value: 'fortnite', label: 'Fortnite', hint: 'Никнейм Epic Games' },
  { value: 'deadlock', label: 'Deadlock', hint: 'SteamID64 или account ID (число)' },
]

async function loadMe() {
  try {
    const res = await api.get('me/')
    const p = res.data

    if (p && p.onboarding_step >= 4) {
      router.push({ name: 'home' })
      return
    }

    const completedSteps = Math.max(0, p?.onboarding_step ?? 0)
    step.value = Math.min(completedSteps + 1, 3)
    selectedGames.value = Array.isArray(p?.game_preferences) ? p.game_preferences : []
  } catch (e) {
    if (e.response?.status === 401) {
      router.push({ name: 'login' })
    }
  }
}

async function saveProgress(payload) {
  saving.value = true
  try {
    await api.patch('me/', payload)
    return true
  } catch (e) {
    console.error('[onboarding] saveProgress failed:', e)
    toast.error('Не удалось сохранить шаг онбординга')
    return false
  } finally {
    saving.value = false
  }
}

async function connectAccount() {
  connectErrors.value = {}
  saving.value = true
  try {
    await profilesApi.create({
      platform: connectPlatform.value,
      external_id: connectExternalId.value,
    })
    if (!await saveProgress({ onboarding_step: 1 })) return
    step.value = 2
    if (authStore.user) authStore.user.onboarding_step = 1
  } catch (e) {
    console.error('[onboarding] connectAccount failed:', e)
    connectErrors.value = e.response?.data || { detail: 'Не удалось подключить аккаунт' }
    toast.error(connectErrors.value.detail || 'Ошибка подключения аккаунта')
  } finally {
    saving.value = false
  }
}

function toggleGame(game) {
  if (selectedGames.value.includes(game)) {
    selectedGames.value = selectedGames.value.filter((g) => g !== game)
  } else {
    selectedGames.value = [...selectedGames.value, game]
  }
}

async function savePreferences() {
  if (!await saveProgress({
    onboarding_step: 2,
    game_preferences: selectedGames.value,
  })) return
  step.value = 3
  if (authStore.user) {
    authStore.user.onboarding_step = 2
    authStore.user.game_preferences = selectedGames.value
  }
}

async function skipPreferences() {
  if (!await saveProgress({
    onboarding_step: 2,
    game_preferences: [],
  })) return
  step.value = 3
  if (authStore.user) {
    authStore.user.onboarding_step = 2
    authStore.user.game_preferences = []
  }
}

async function createPost() {
  if (!await saveProgress({ onboarding_step: 4 })) return
  finished.value = true
  if (authStore.user) authStore.user.onboarding_step = 4
  router.push({ name: 'lfg', query: { create: '1' } })
}

async function skipToLfg() {
  if (!await saveProgress({ onboarding_step: 4 })) return
  finished.value = true
  if (authStore.user) authStore.user.onboarding_step = 4
  router.push({ name: 'lfg', query: { onboarded: '1' } })
}

onMounted(() => {
  loadMe()
})
</script>

<template>
  <div class="onboarding-page" v-if="authStore.isAuthenticated && !finished">
    <div class="onboarding-card">
      <div class="onboarding-header">
        <h1>Добро пожаловать в GameEyes</h1>
        <p class="subtitle">Настроим профиль за 3 шага — дальше будет проще искать тиммейтов.</p>
      </div>

      <div class="onboarding-steps">
        <div
          v-for="i in 3"
          :key="i"
          class="onboarding-step"
          :class="{ active: step === i, done: step > i }"
        >
          <span class="step-number">{{ i }}</span>
          <span class="step-text">
            {{ i === 1 ? 'Подключить игру' : i === 2 ? 'Игровые предпочтения' : 'Заявка или поиск' }}
          </span>
        </div>
      </div>

      <!-- Шаг 1: Подключить аккаунт -->
      <div v-if="step === 1" class="onboarding-step-content">
        <p class="step-title">Шаг 1 из 3 — Подключи свой игровой аккаунт</p>
        <p class="step-desc">
          Это позволит показывать твою статистику и ранг в профиле и в заявках на поиск тиммейтов.
        </p>

        <div class="form-group">
          <label class="form-label">Платформа</label>
          <select v-model="connectPlatform" class="form-select">
            <option v-for="p in platforms" :key="p.value" :value="p.value">{{ p.label }}</option>
          </select>
        </div>

        <div class="form-group">
          <label class="form-label">ID аккаунта</label>
          <input
            v-model="connectExternalId"
            type="text"
            class="form-input"
            :placeholder="platforms.find((p) => p.value === connectPlatform)?.hint"
          />
          <span class="error" v-if="connectErrors.external_id">{{ connectErrors.external_id[0] }}</span>
          <span class="error" v-if="connectErrors.platform">{{ connectErrors.platform[0] }}</span>
        </div>

        <span class="error" v-if="connectErrors.detail">{{ connectErrors.detail }}</span>

        <div class="step-actions">
          <button type="button" class="btn-primary" :disabled="saving" @click="connectAccount">
            {{ saving ? 'Подключаем...' : 'Подключить аккаунт' }}
          </button>
        </div>
        <div class="step-hint">Можно подключить Steam, Faceit, Valorant, LoL и другие.</div>
      </div>

      <!-- Шаг 2: Предпочтения -->
      <div v-if="step === 2" class="onboarding-step-content">
        <p class="step-title">Шаг 2 из 3 — Какие игры ты предпочитаешь?</p>
        <p class="step-desc">Выбери игры, в которые играешь чаще всего. Это поможет показывать подходящие заявки.</p>
        <div class="games-grid">
          <button
            v-for="g in GAMES"
            :key="g"
            type="button"
            class="game-chip"
            :class="{ active: selectedGames.includes(g) }"
            @click="toggleGame(g)"
          >
            {{ g }}
          </button>
        </div>
        <div class="step-actions">
          <button type="button" class="btn-secondary" @click="skipPreferences">Пропустить</button>
          <button type="button" class="btn-primary" @click="savePreferences">Далее</button>
        </div>
      </div>

      <!-- Шаг 3: Заявка или поиск -->
      <div v-if="step === 3" class="onboarding-step-content">
        <p class="step-title">Шаг 3 из 3 — Найди свою команду</p>
        <p class="step-desc">Создай свою заявку или посмотри существующие — так быстрее найти людей в пати.</p>
        <div class="step-actions">
          <button type="button" class="btn-primary" @click="createPost">
            Создать первую заявку
          </button>
          <button type="button" class="btn-secondary" @click="skipToLfg">
            Посмотреть заявки других
          </button>
        </div>
      </div>

    </div>
  </div>
</template>

<style scoped>
.onboarding-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg-primary);
  padding: 24px;
}
.onboarding-card {
  width: 100%;
  max-width: 480px;
  background: var(--bg-card);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-md);
  padding: 32px 28px;
}
.onboarding-header h1 {
  margin: 0 0 8px;
  font-size: 22px;
  font-weight: 700;
}
.subtitle {
  margin: 0 0 24px;
  font-size: 13px;
  color: var(--text-secondary);
}
.onboarding-steps {
  display: flex;
  gap: 8px;
  margin-bottom: 24px;
}
.onboarding-step {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
}
.onboarding-step.done {
  color: var(--success);
}
.onboarding-step.active {
  color: var(--accent);
}
.step-number {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 10px;
  font-family: var(--font-mono);
  background: var(--bg-sunken);
  border: 1px solid var(--border-color);
}
.onboarding-step.done .step-number {
  background: var(--success);
  color: #12100c;
  border-color: var(--success);
}
.onboarding-step.active .step-number {
  background: var(--accent);
  color: #12100c;
  border-color: var(--accent);
}
.onboarding-step-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.step-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
}
.step-desc {
  margin: 0;
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.5;
}
.step-hint {
  font-size: 11px;
  color: var(--text-muted);
}
.step-actions {
  display: flex;
  gap: 10px;
  margin-top: 8px;
}
.btn-primary {
  width: 100%;
  background: var(--accent);
  color: #12100c;
  border: 1px solid var(--accent);
  padding: 10px;
  border-radius: var(--radius-sm);
  font-weight: 600;
  font-size: 13px;
  cursor: pointer;
}
.btn-primary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.btn-secondary {
  width: 100%;
  background: transparent;
  color: var(--text-primary);
  border: 1px solid var(--border-color);
  padding: 10px;
  border-radius: var(--radius-sm);
  font-weight: 600;
  font-size: 13px;
  cursor: pointer;
}
.games-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  margin: 12px 0;
}
.game-chip {
  background: var(--bg-sunken);
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  text-align: center;
}
.game-chip.active {
  background: var(--accent-dim);
  border-color: var(--accent);
  color: var(--accent);
}
.game-chip:hover {
  border-color: var(--accent);
}

/* Форма шага 1 */
.form-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 14px;
}
.form-label {
  font-size: 12px;
  color: var(--text-secondary);
  font-weight: 600;
}
.form-select,
.form-input {
  background: var(--bg-sunken);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-sm);
  padding: 10px 12px;
  color: var(--text-primary);
  font-size: 13px;
  font-family: inherit;
  width: 100%;
  box-sizing: border-box;
}
.form-select:focus,
.form-input:focus {
  outline: none;
  border-color: var(--accent);
}
.error {
  color: var(--danger);
  font-size: 12px;
  margin-top: 4px;
}
</style>
