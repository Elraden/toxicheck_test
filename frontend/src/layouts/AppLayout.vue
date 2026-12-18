<script setup lang="ts">
import AdminLayout from "./AdminLayout.vue";
import ResearchLayout from "./ResearchLayout.vue";
import { computed, ref, watch, onMounted, onBeforeUnmount } from 'vue';
import SystemState from '@/components/ui/SystemState.vue';
const offline = ref(false);
function updateConnectivity() { offline.value = navigator.onLine === false; }
onMounted(() => { updateConnectivity(); window.addEventListener('online', updateConnectivity); window.addEventListener('offline', updateConnectivity); });
onBeforeUnmount(() => { window.removeEventListener('online', updateConnectivity); window.removeEventListener('offline', updateConnectivity); });
import { useRoute } from 'vue-router';
import { useDesignTheme } from '@/design/theme';
import '@/design/tokens.css';
const route = useRoute();
const navHost = ref<HTMLElement | null>(null);
const navHeight = ref(0);
const titleSize = ref(34);
let observer: ResizeObserver | undefined;
function updateTitle() {
  titleSize.value = 34 - 17 * Math.min(56, Math.max(0, window.scrollY)) / 56;
}
watch(navHost, (element) => {
  observer?.disconnect();
  navHeight.value = 0;
  if (!element) return;
  const measure = () => { navHeight.value = element.getBoundingClientRect().height; };
  measure();
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(measure);
    observer.observe(element);
  }
}, { flush: 'post' });
onMounted(() => { updateTitle(); window.addEventListener('scroll', updateTitle, { passive: true }); });
onBeforeUnmount(() => { observer?.disconnect(); window.removeEventListener('scroll', updateTitle); });
const rootTitle = computed(() => ['home', 'history', 'knowledge', 'preferences'].includes(String(route.name)));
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
  <div v-else class="app-layout" :class="{ 'tc-design': themed, 'app-layout--scanner': scanning, 'app-layout--root': rootTitle }" :data-theme="themed ? resolved : undefined" :style="{ '--tc-nav-height': navHeight + 'px', '--tc-dynamic-title': (titleSize / 16) + 'rem' }">
    
    <div class="app-layout__content">
      <SystemState v-if="offline" kind="offline" message="Устройство сообщает об отсутствии подключения к сети. Некоторые функции могут быть недоступны." />
      <RouterView />
    </div>

    <div v-if="!scanning" ref="navHost" class="app-layout__nav"><BottomNavigation /></div>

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
.tc-design .app-layout__content { padding-bottom: calc(var(--tc-nav-height, 0px) + 24px); padding-inline: env(safe-area-inset-left) env(safe-area-inset-right); min-width: 0; }
@media (min-width: 1024px) {
  .tc-design.app-layout { display: grid; grid-template-columns: 252px minmax(0, 1fr); align-items: start; }
  .tc-design .app-layout__content { grid-column: 2; grid-row: 1; padding-bottom: 0; }
  .tc-design .app-layout__nav { grid-column: 1; grid-row: 1; position: sticky; top: 0; }
}
.tc-design.app-layout--scanner { display: block; }
.tc-design.app-layout--scanner .app-layout__content { padding-bottom: env(safe-area-inset-bottom); padding-inline: 0; }
.tc-design.app-layout--root :deep(h1) { font-size: var(--tc-dynamic-title, 2.125rem); }
@media (max-width: 1023px) {
  .tc-design .app-layout__nav { position: fixed; bottom: 0; inset-inline: 0; z-index: 100; padding-bottom: env(safe-area-inset-bottom); }
}
</style>
