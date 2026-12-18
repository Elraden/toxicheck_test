<script setup lang="ts">
defineProps<{ kind: 'loading' | 'empty' | 'error' | 'offline' | 'permission'; message: string }>();
</script>
<template>
  <div class="system-state" :class="'system-state--' + kind">
    <p :role="kind === 'error' || kind === 'permission' ? 'alert' : 'status'">{{ message }}</p>
    <slot />
  </div>
</template>
<style scoped>
.system-state { padding: var(--tc-space-16, 1rem); border: 1px solid var(--tc-subtle-border, #DCE4DF); border-radius: var(--tc-radius-card, 20px); background: var(--tc-card, #fff); color: var(--tc-secondary, #52635B); overflow-wrap: anywhere; }
.system-state p { margin: 0; font: var(--tc-font-callout, 400 1rem/1.375rem system-ui); }
.system-state--error, .system-state--permission { color: var(--tc-restricted, #B91C1C); }
.system-state :deep(button) { min-height: 48px; }
</style>
