<script setup lang="ts">
import ContextTip from "@/components/ContextTip.vue";
import SystemState from '@/components/ui/SystemState.vue';
</script>

<template>
  <main class="history">
    <h1>История проверок</h1>
    <ContextTip tip="history" message="Сохранение истории пока недоступно. Можно перейти к новой проверке." />
    <SystemState kind="empty" message="Сохранение истории проверок пока недоступно.">
      <p class="history__note">Здесь будут отображаться сохранённые проверки продуктов, когда эта функция станет доступна.</p>
      <RouterLink class="history__action" :to="{ name: 'scan' }">Проверить продукт</RouterLink>
    </SystemState>
  </main>
</template>

<style scoped>
.history {
  box-sizing: border-box;
  max-width: 960px;
  margin-inline: auto;
  padding: var(--tc-space-24);
  color: var(--tc-text);
}
.history h1 {
  margin: 0 0 var(--tc-space-24);
  font: var(--tc-font-large-title);
  overflow-wrap: anywhere;
}
.history__note {
  margin: var(--tc-space-12) 0;
  color: var(--tc-secondary);
  font: var(--tc-font-subhead);
}
.history__action {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: var(--tc-primary-height);
  padding: var(--tc-space-8) var(--tc-space-16);
  box-sizing: border-box;
  border-radius: var(--tc-radius-button);
  background: var(--tc-brand);
  color: var(--tc-on-primary);
  font: var(--tc-font-headline);
  text-align: center;
  text-decoration: none;
  overflow-wrap: anywhere;
}
</style>
