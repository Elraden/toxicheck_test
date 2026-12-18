<script setup lang="ts">
import AdminLayout from "./AdminLayout.vue";
import ResearchLayout from "./ResearchLayout.vue";
import { computed, ref, onMounted, onBeforeUnmount } from 'vue';
import SystemState from '@/components/ui/SystemState.vue';
const offline = ref(false);
function updateConnectivity() { offline.value = navigator.onLine === false; }
onMounted(() => { updateConnectivity(); window.addEventListener('online', updateConnectivity); window.addEventListener('offline', updateConnectivity); });
onBeforeUnmount(() => { window.removeEventListener('online', updateConnectivity); window.removeEventListener('offline', updateConnectivity); });
import { useRoute } from 'vue-router';
import { useDesignTheme } from '@/design/theme';
import '@/design/tokens.css';
const route = useRoute();
const { resolved } = useDesignTheme();
const administrative = computed(() => ['admin', 'ocr-review', 'orchestration', 'research-admin'].includes(String(route.name)));
const research = computed(() => ['research', 'research-run', 'research-invitation', 'research-tasks'].includes(String(route.name)));
const scanning = computed(() => route.name === 'scan');
const themed = computed(() => ['home', 'preferences', 'history', 'knowledge', 'ingredient', 'scan-result', 'scan'].includes(String(route.name)));
import BottomNavigation from '@/components/BottomNavigation.vue';
</script>

<template>
  <AdminLayout v-if="administrative"><RouterView /></AdminLayout>
  <ResearchLayout v-else-if="research"><RouterView /></ResearchLayout>
  <div v-else class="app-layout" :class="{ 'tc-design': themed, 'app-layout--scanner': scanning }" :data-theme="themed ? resolved : undefined">
    
    <div class="app-layout__content">
      <SystemState v-if="offline" kind="offline" message="Устройство сообщает об отсутствии подключения к сети. Некоторые функции могут быть недоступны." />
      <RouterView />
    </div>

    <BottomNavigation v-if="!scanning" />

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
.tc-design .app-layout__content { padding-bottom: calc(112px + env(safe-area-inset-bottom)); padding-inline: env(safe-area-inset-left) env(safe-area-inset-right); min-width: 0; }
@media (min-width: 1024px) {
  .tc-design.app-layout { display: grid; grid-template-columns: 252px minmax(0, 1fr); align-items: start; }
  .tc-design .app-layout__content { grid-column: 2; grid-row: 1; padding-bottom: 0; }
  .tc-design :deep(.bottom-navigation) { grid-column: 1; grid-row: 1; }
}
.tc-design.app-layout--scanner { display: block; }
.tc-design.app-layout--scanner .app-layout__content { padding-bottom: env(safe-area-inset-bottom); padding-inline: 0; }
</style>
