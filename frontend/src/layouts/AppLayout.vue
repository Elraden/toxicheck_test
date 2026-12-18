<script setup lang="ts">
import { computed } from 'vue';
import { useRoute } from 'vue-router';
import { useDesignTheme } from '@/design/theme';
import '@/design/tokens.css';
const route = useRoute();
const { resolved } = useDesignTheme();
const themed = computed(() => ['home', 'preferences'].includes(String(route.name)));
import BottomNavigation from '@/components/BottomNavigation.vue';
</script>

<template>
  <div class="app-layout" :class="{ 'tc-design': themed }" :data-theme="themed ? resolved : undefined">
    <main class="app-layout__content">
      <RouterView />
    </main>

    <BottomNavigation />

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
</style>
