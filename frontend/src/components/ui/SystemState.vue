<script setup lang="ts">
import { LoaderCircle, Info, AlertCircle, WifiOff, CameraOff } from 'lucide-vue-next';
defineProps<{ kind: 'loading' | 'empty' | 'error' | 'offline' | 'permission'; message: string }>();
</script>
<template>
  <div class="system-state" :class="'system-state--' + kind">
    <div class="system-state__message">
      <LoaderCircle v-if="kind === 'loading'" class="system-state__spinner" aria-hidden="true" />
      <WifiOff v-else-if="kind === 'offline'" aria-hidden="true" />
      <CameraOff v-else-if="kind === 'permission'" aria-hidden="true" />
      <AlertCircle v-else-if="kind === 'error'" aria-hidden="true" />
      <Info v-else aria-hidden="true" />
    <p :role="kind === 'error' || kind === 'permission' ? 'alert' : 'status'">{{ message }}</p>
    </div>
    <slot />
  </div>
</template>
<style scoped>
.system-state { padding: var(--tc-space-16, 1rem); border: 1px solid var(--tc-subtle-border, #DCE4DF); border-radius: var(--tc-radius-card, 20px); background: var(--tc-card, #fff); color: var(--tc-secondary, #52635B); overflow-wrap: anywhere; }
.system-state p { margin: 0; font: var(--tc-font-callout, 400 1rem/1.375rem system-ui); }
.system-state--error, .system-state--permission { color: var(--tc-restricted, #B91C1C); }
.system-state :deep(button) { min-height: 48px; }
.system-state__message { display: flex; align-items: flex-start; gap: 12px; }
.system-state__message svg { width: 20px; height: 20px; flex: 0 0 20px; }
.system-state__spinner { animation: tc-state-spin 1s linear infinite; }
@keyframes tc-state-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .system-state__spinner { animation: none; } }
</style>
