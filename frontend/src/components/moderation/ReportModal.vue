<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { moderationApi } from '../../api/moderation'
import { useToast } from '../../composables/useToast'

const props = defineProps({
  targetType: {
    type: String,
    required: true,
    validator: (v) => ['user', 'clan'].includes(v),
  },
  targetId: {
    type: [Number, String],
    required: true,
  },
  targetLabel: {
    type: String,
    default: '',
  },
})

const emit = defineEmits(['close', 'submitted'])
const toast = useToast()

const reasons = [
  { value: 'cheating', label: 'Читерство / скрипты' },
  { value: 'toxic', label: 'Токсичность / оскорбления' },
  { value: 'scam', label: 'Скам / мошенничество' },
  { value: 'spam', label: 'Спам / реклама' },
  { value: 'fake', label: 'Фейковый профиль / клан' },
  { value: 'offensive', label: 'Оскорбительный контент' },
  { value: 'other', label: 'Другое' },
]

const reason = ref('toxic')
const details = ref('')
const error = ref('')
const submitting = ref(false)
const reasonSelect = ref(null)

const targetTypeLabel = computed(() => (props.targetType === 'clan' ? 'клан' : 'игрока'))
const targetName = computed(() => props.targetLabel || (props.targetType === 'clan' ? 'этот клан' : 'этот профиль'))
const detailsError = computed(() => {
  const value = details.value.trim()
  if (reason.value === 'other' && value.length < 10) {
    return 'Для причины «Другое» опиши ситуацию подробнее (минимум 10 символов)'
  }
  return ''
})
const canSubmit = computed(
  () => !submitting.value && !!reason.value && !detailsError.value,
)

function close() {
  if (submitting.value) return
  emit('close')
}

function onKeydown(e) {
  if (e.key === 'Escape') close()
}

function extractError(e) {
  const status = e.response?.status
  const data = e.response?.data
  if (data && typeof data === 'object') {
    if (typeof data.detail === 'string') return data.detail
    if (Array.isArray(data.detail) && data.detail.length) return String(data.detail[0])
    for (const key of ['reason', 'target_id', 'target_type', 'details', 'non_field_errors']) {
      const value = data[key]
      if (Array.isArray(value) && value.length) return String(value[0])
      if (typeof value === 'string' && value) return value
    }
  }
  if (status === 409) return 'Ты уже отправлял жалобу на эту цель. Она ещё на проверке.'
  if (status === 429) return 'Слишком много жалоб за последние 24 часа. Попробуй позже.'
  if (status === 404) return 'Цель не найдена — возможно, её уже удалили.'
  if (status === 401 || status === 403) return 'Нужно войти в аккаунт, чтобы отправить жалобу.'
  return 'Не удалось отправить жалобу. Попробуй ещё раз.'
}

async function submit() {
  if (submitting.value) return
  error.value = ''
  const detailsValue = details.value.trim()
  if (reason.value === 'other' && detailsValue.length < 10) {
    error.value = detailsError.value
    return
  }
  if (detailsValue.length > 1000) {
    error.value = 'Описание слишком длинное (максимум 1000 символов)'
    return
  }

  submitting.value = true
  try {
    const res = await moderationApi.createReport({
      target_type: props.targetType,
      target_id: Number(props.targetId),
      reason: reason.value,
      details: detailsValue,
    })
    toast.success('Жалоба отправлена. Модераторы её проверят.')
    emit('submitted', res.data)
    emit('close')
  } catch (e) {
    error.value = extractError(e)
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKeydown)
  await nextTick()
  reasonSelect.value?.focus()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <Teleport to="body">
    <div class="overlay" @click.self="close">
      <div
        class="modal card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="report-modal-title"
      >
        <div class="modal-header">
          <h3 id="report-modal-title">Пожаловаться на {{ targetTypeLabel }}</h3>
          <button
            type="button"
            class="close-btn"
            aria-label="Закрыть"
            :disabled="submitting"
            @click="close"
          >✕</button>
        </div>

        <p class="target-line">
          Цель: <strong>{{ targetName }}</strong>
        </p>
        <p class="hint">
          Жалоба уйдёт модераторам. Мы сохраним имя и описание цели на момент
          отправки, даже если её потом изменят или удалят.
        </p>

        <form class="form" @submit.prevent="submit">
          <label>
            Причина
            <select ref="reasonSelect" v-model="reason" :disabled="submitting">
              <option v-for="r in reasons" :key="r.value" :value="r.value">
                {{ r.label }}
              </option>
            </select>
          </label>

          <label>
            Что случилось
            <textarea
              v-model="details"
              rows="4"
              maxlength="1000"
              :disabled="submitting"
              placeholder="Опиши ситуацию: что произошло, где и когда. Без личных данных и ссылок на сторонние сайты."
            />
            <span class="counter">{{ details.trim().length }} / 1000</span>
          </label>

          <span v-if="detailsError && reason === 'other'" class="hint warn">
            {{ detailsError }}
          </span>
          <span v-if="error" class="error" role="alert">{{ error }}</span>

          <div class="actions">
            <button
              type="button"
              class="btn-secondary"
              :disabled="submitting"
              @click="close"
            >
              Отмена
            </button>
            <button type="submit" class="btn-primary" :disabled="!canSubmit">
              {{ submitting ? 'Отправляем...' : 'Отправить жалобу' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.65);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 200;
  padding: 16px;
}
.modal {
  width: 460px;
  max-width: 100%;
  max-height: 90vh;
  overflow-y: auto;
}
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.modal-header h3 {
  margin: 0;
  font-size: 16px;
}
.close-btn {
  background: none;
  border: none;
  color: var(--text-secondary);
  cursor: pointer;
  font-size: 16px;
  padding: 2px 4px;
}
.target-line {
  margin: 0 0 6px;
  font-size: 13px;
  color: var(--text-secondary);
  overflow-wrap: anywhere;
}
.target-line strong {
  color: var(--text-primary);
}
.hint {
  margin: 0 0 14px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--text-muted);
}
.hint.warn {
  margin: 0;
  color: var(--warning, var(--danger));
}
.form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  color: var(--text-secondary);
}
select,
textarea {
  width: 100%;
  box-sizing: border-box;
  background: var(--bg-sunken);
  border: 1px solid var(--border-color);
  border-radius: var(--radius-sm);
  padding: 9px 11px;
  color: var(--text-primary);
  font-family: inherit;
  font-size: 13px;
}
textarea {
  resize: vertical;
  min-height: 96px;
}
select:focus,
textarea:focus {
  outline: none;
  border-color: var(--accent);
}
.counter {
  align-self: flex-end;
  font-size: 11px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}
.error {
  color: var(--danger);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
