<script setup lang="ts">
withDefaults(defineProps<{ variant?: 'primary' | 'secondary' | 'plain'; disabled?: boolean; loading?: boolean; type?: 'button' | 'submit' | 'reset' }>(), { variant: 'primary', type: 'button' });
</script>
<template>
  <button class="tc-button" :class="'tc-button--' + variant" :type="type" :disabled="disabled || loading" :aria-busy="loading || undefined"><span v-if="loading" role="status">Загрузка…</span><slot v-else /></button>
</template>
<style scoped>
.tc-button { display: inline-flex; align-items: center; justify-content: center; gap: var(--tc-space-8); min-height: var(--tc-touch); min-width: var(--tc-touch); padding: var(--tc-space-12) var(--tc-space-16); border: 1px solid transparent; border-radius: var(--tc-radius-button); font: var(--tc-font-headline); cursor: pointer; overflow-wrap: anywhere; }
.tc-button--primary { min-height: var(--tc-primary-height); background: var(--tc-brand); color: var(--tc-on-primary); }
.tc-button--secondary { background: var(--tc-card); color: var(--tc-text); border-color: var(--tc-secondary); }
.tc-button--plain { background: transparent; color: var(--tc-brand); }
.tc-button:not(:disabled):hover { text-decoration: underline; }
.tc-button:not(:disabled):active { transform: scale(.98); }
.tc-button:disabled { cursor: not-allowed; opacity: .6; }
@media (prefers-reduced-motion: reduce) { .tc-button:not(:disabled):active { transform: none; } }
</style>
