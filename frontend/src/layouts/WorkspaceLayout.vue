<script setup lang="ts">
defineProps<{ title: string }>();
</script>
<template>
  <div class="workspace">
    <header class="workspace-header">
      <strong>{{ title }}</strong>
      <RouterLink :to="{ name: 'home' }">В приложение</RouterLink>
    </header>
    <div class="workspace-content"><slot /></div>
  </div>
</template>
<style scoped>
.workspace { min-height: 100dvh; background: #f6f8f7; }
.workspace-content { min-width: 0; padding-bottom: env(safe-area-inset-bottom); }
.workspace-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding: max(12px, env(safe-area-inset-top)) 20px 12px; background: #fff; color: #15231d; border-bottom: 1px solid #dce4df; }
.workspace-header a { display: inline-flex; align-items: center; min-height: 48px; color: #087f5b; }
.workspace-header a:focus-visible { outline: 2px solid #0969da; outline-offset: 3px; }
</style>
