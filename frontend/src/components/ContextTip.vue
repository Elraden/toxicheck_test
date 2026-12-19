<script setup lang="ts">
import { tipsEnabled, seenTips, dismissTip } from '@/services/tutorial';
defineProps<{ tip: 'scan' | 'catalog' | 'preferences' | 'history'; message: string }>();
</script>
<template>
  <aside v-if="tipsEnabled && !seenTips.includes(tip)" class="context-tip" aria-label="Подсказка">
    <p>{{ message }}</p><button type="button" @click="dismissTip(tip)">Понятно</button>
  </aside>
</template>
<style scoped>
.context-tip { margin-block: 12px; padding: 12px; border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-card); background: var(--tc-card); color: var(--tc-text); overflow-wrap: anywhere; }
.context-tip p { margin: 0; }
.context-tip button { min-height: 48px; color: var(--tc-brand); background: transparent; border: 0; font: inherit; text-decoration: underline; }
.context-tip button:focus-visible { outline: 2px solid var(--tc-focus); }
</style>
