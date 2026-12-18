<script setup lang="ts">
import { computed } from 'vue';
import { useRoute } from 'vue-router';
import { useDesignTheme } from '@/design/theme';
import '@/design/tokens.css';
const route = useRoute();
const { resolved } = useDesignTheme();
const administrative = computed(() => ['admin', 'ocr-review', 'orchestration', 'research-admin'].includes(String(route.name)));
const research = computed(() => ['research', 'research-run', 'research-invitation', 'research-tasks'].includes(String(route.name)));
const isolated = computed(() => administrative.value || research.value);
const scanning = computed(() => route.name === 'scan');
const themed = computed(() => ['home', 'preferences', 'history', 'knowledge', 'ingredient', 'scan-result', 'scan'].includes(String(route.name)));
import BottomNavigation from '@/components/BottomNavigation.vue';
</script>

<template>
  <div class="app-layout" :class="{ 'tc-design': themed, 'app-layout--scanner': scanning, 'app-layout--isolated': isolated }" :data-theme="themed ? resolved : undefined">
    <header v-if="isolated" class="workspace-header">
      <strong>{{ administrative ? 'Административная зона' : 'Исследовательская зона' }}</strong>
      <RouterLink :to="{ name: 'home' }">В приложение</RouterLink>
    </header>
    <div class="app-layout__content">
      <RouterView />
    </div>

    <BottomNavigation v-if="!scanning && !isolated" />

  </div>
</template>

<style scoped>
.app-layout {
  min-height: 100dvh;
  background-color: var(--tc-canvas, #f6f8f7);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}

.app-layout__content {
  padding-bottom: calc(72px + env(safe-area-inset-bottom));
}
.tc-design .app-layout__content { padding-bottom: calc(100px + env(safe-area-inset-bottom)); min-width: 0; }
@media (min-width: 1024px) {
  .tc-design.app-layout { display: grid; grid-template-columns: 252px minmax(0, 1fr); }
  .tc-design .app-layout__content { grid-column: 2; grid-row: 1; padding-bottom: 0; }
  .tc-design :deep(.bottom-navigation) { grid-column: 1; grid-row: 1; }
}
.tc-design.app-layout--scanner { display: block; }
.tc-design.app-layout--scanner .app-layout__content { padding-bottom: env(safe-area-inset-bottom); }
.app-layout--isolated { display: block; }
.app-layout--isolated .app-layout__content { padding-bottom: env(safe-area-inset-bottom); min-width: 0; }
.workspace-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding: max(12px, env(safe-area-inset-top)) 20px 12px; background: #fff; color: #15231d; border-bottom: 1px solid #dce4df; }
.workspace-header a { display: inline-flex; align-items: center; min-height: 48px; color: #087f5b; }
.workspace-header a:focus-visible { outline: 2px solid #0969da; outline-offset: 3px; }
</style>
