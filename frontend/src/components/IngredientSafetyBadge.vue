<script setup lang="ts">
import { computed } from 'vue';
import { ShieldAlert, AlertTriangle, Info, ShieldQuestion } from 'lucide-vue-next';

const props = defineProps<{ severity: string; explain?: boolean }>();
const status = computed(() => {
  if (['forbidden', 'avoid'].includes(props.severity)) return { tone: 'danger', text: 'Ограничения', icon: ShieldAlert, explanation: 'Оценка содержит ограничения. Уточните условия применения в карточке ингредиента.' };
  if (props.severity === 'attention') return { tone: 'attention', text: 'Внимание', icon: AlertTriangle, explanation: 'Оценка требует внимания к условиям применения.' };
  if (props.severity === 'neutral') return { tone: 'neutral', text: 'Нет предупреждений', icon: Info, explanation: 'В текущей оценке нет предупреждений. Это не гарантия индивидуальной безопасности.' };
  return { tone: 'unknown', text: 'Оценки нет', icon: ShieldQuestion, explanation: 'Доступная оценка отсутствует или не определена.' };
});
</script>

<template>
  <details v-if="explain" class="safety-explanation">
    <summary class="safety-badge" :class="`safety-badge--${status.tone}`"><component :is="status.icon" :size="14" aria-hidden="true" />{{ status.text }} · Пояснение</summary>
    <p>{{ status.explanation }}</p>
  </details>
  <span v-else class="safety-badge" :class="`safety-badge--${status.tone}`"><component :is="status.icon" :size="14" aria-hidden="true" />{{ status.text }}</span>
</template>

<style scoped>
.safety-explanation summary { cursor: pointer; min-height: 48px; }
.safety-explanation summary:focus-visible { outline: 2px solid currentColor; outline-offset: 3px; }
.safety-explanation p { margin: 8px 0; overflow-wrap: anywhere; }
.safety-badge { display: inline-flex; align-items: center; gap: 4px; width: fit-content; max-width: 100%; padding: 5px 8px; border-radius: 999px; border: 1px solid currentColor; font-size: .75rem; font-weight: 600; line-height: 1.4; overflow-wrap: anywhere; }
.safety-badge--unknown { color: var(--tc-secondary, #53616a); background: var(--tc-elevated, #edf0f2); }
.safety-badge--neutral { color: var(--tc-positive, #276b55); background: var(--tc-card, #e9f5ef); }
.safety-badge--attention { color: var(--tc-caution, #875607); background: var(--tc-card, #fff1d6); }
.safety-badge--danger { color: var(--tc-restricted, #b03039); background: var(--tc-card, #ffe9e8); }
</style>
