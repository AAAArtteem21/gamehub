<script setup>
import { ref } from 'vue'
import { useAuthStore } from '../../stores/auth'
import ReportModal from './ReportModal.vue'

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

const auth = useAuthStore()
const open = ref(false)

function openModal() {
  const noun = props.targetType === 'clan' ? 'на клан' : 'на игрока'
  if (!auth.requireAuth(`Войди через Steam, чтобы пожаловаться ${noun}.`)) return
  open.value = true
}
</script>

<template>
  <button
    type="button"
    class="report-btn"
    :aria-label="`Пожаловаться на ${targetType === 'clan' ? 'клан' : 'игрока'}${targetLabel ? ': ' + targetLabel : ''}`"
    @click.stop="openModal"
  >
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 22V4a1 1 0 0 1 .4-.8A6 6 0 0 1 8 2c3 0 5 2 7.333 2q2 0 3.667-1a1 1 0 0 1 1.6.8v9a1 1 0 0 1-.4.8A6 6 0 0 1 16 14c-3 0-5-2-7.333-2Q6.7 12 5 13v9" />
    </svg>
    <span>Пожаловаться</span>
  </button>

  <ReportModal
    v-if="open"
    :target-type="targetType"
    :target-id="targetId"
    :target-label="targetLabel"
    @close="open = false"
  />
</template>

<style scoped>
.report-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-muted);
  font-size: 12px;
  line-height: 1;
  white-space: nowrap;
  transition: color 0.15s, border-color 0.15s, background 0.15s;
}
.report-btn svg {
  width: 14px;
  height: 14px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
  flex-shrink: 0;
}
.report-btn:hover {
  color: var(--danger);
  border-color: color-mix(in srgb, var(--danger) 45%, transparent);
  background: color-mix(in srgb, var(--danger) 10%, transparent);
}
</style>
