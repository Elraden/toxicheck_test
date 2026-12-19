<script setup lang="ts">
import {
  House,
  Clock3,
  ScanLine,
  BookOpen,
  Settings
} from 'lucide-vue-next';

import BottomNavigationItem from './ui/BottomNavigationItem.vue';
import { useRoute } from 'vue-router';
const route = useRoute();
import { catalogDestination, scanDestination, scanIngredientActive } from '@/navigationContext';
</script>

<template>
  <nav class="bottom-navigation" aria-label="Основная навигация">
    <BottomNavigationItem label="Главная" :to="{ name: 'home' }">
      <template #icon>
        <House />
      </template>
    </BottomNavigationItem>

    <BottomNavigationItem label="История" :to="{ name: 'history' }">
      <template #icon>
        <Clock3 />
      </template>
    </BottomNavigationItem>

    <BottomNavigationItem label="Скан" :to="scanDestination" variant="accent" :section-active="route.name === 'scan-result' || scanIngredientActive">
      <template #icon>
        <ScanLine />
      </template>
    </BottomNavigationItem>

    <BottomNavigationItem label="База знаний" :to="catalogDestination" :section-active="route.name === 'ingredient' && !scanIngredientActive">
      <template #icon>
        <BookOpen />
      </template>
    </BottomNavigationItem>

    <BottomNavigationItem label="Профиль" :to="{ name: 'preferences' }">
      <template #icon>
        <Settings />
      </template>
    </BottomNavigationItem>
  </nav>
</template>

<style scoped>
.bottom-navigation {
  max-width: 480px;
  margin-inline: auto;
  position: fixed;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 100;

  display: flex;
  align-items: center;

  box-sizing: border-box;
  min-height: calc(72px + env(safe-area-inset-bottom));
  padding: 8px 12px env(safe-area-inset-bottom);

  background-color: var(--tc-glass-solid, #ffffff);
  border: 1px solid var(--tc-subtle-border, #dfe6e3);
}
.tc-design .bottom-navigation { position: relative; bottom: auto; left: auto; right: auto; margin-bottom: 8px; width: calc(100% - max(12px, env(safe-area-inset-left)) - max(12px, env(safe-area-inset-right))); min-height: 72px; flex-wrap: wrap; padding: 8px; border-radius: var(--tc-radius-tab); background: var(--tc-glass); backdrop-filter: var(--tc-glass-filter); }
@media (min-width: 1024px) {
  .tc-design .bottom-navigation { position: relative; top: auto; bottom: auto; left: auto; right: auto; width: 220px; flex-wrap: nowrap; max-width: none; flex-direction: column; align-items: stretch; margin: 16px; align-self: start; max-height: calc(100dvh - 32px); overflow-y: auto; }
}
@media (max-width: 359px) {
  .tc-design .bottom-navigation { padding-inline: 2px; }
}
</style>

<style scoped>
@media (orientation: landscape) and (max-height: 600px) {
  .bottom-navigation { max-width: none; }
}
</style>
