<script setup lang="ts">
import { useDesignTheme } from '@/design/theme';
import '@/design/tokens.css';
const { resolved } = useDesignTheme();

import { onMounted, onBeforeUnmount } from 'vue';
import { useRouter } from 'vue-router';
import BaseSpinner from '@/components/ui/BaseSpinner.vue';
import ToxiCheckLogo from '@/components/ToxiCheckLogo.vue';


const router = useRouter();

let redirectTimer: number | undefined;

onMounted(() => {
  redirectTimer = window.setTimeout(() => {
    router.replace('/welcome');
  }, 3000);
})

onBeforeUnmount(() => {
  if (redirectTimer !== undefined) {
    window.clearTimeout(redirectTimer);
  }
});
</script>

<template>
  <main class="splash tc-design" :data-theme="resolved">
    <div class="splash__info">
      <ToxiCheckLogo />
      <h1 class="splash__title">ToxiCheck</h1>
      <p>Проверяй состав за секунды</p>
    </div>
    <div role="status" aria-label="Загрузка приложения"><BaseSpinner :size="28" :thickness="5" /></div>
  </main>
</template>

<style scoped>
.splash {
  background-color: #25A777;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 20px;
  height: 100dvh;
  text-align: center;
}

.splash__title {
  color: #FFFFFF;
  font-size: 32px;
  margin: 0;
}

.splash__info {
  display: flex;
  flex-direction: column;
  gap: 16px;
  align-items: center;
  color: #BEE5D1;
  font-size: 16px;
}

.splash__link {
  color: #77CAA5;
  font-size: 14px;
  text-decoration: none;
}
.splash { background: var(--tc-canvas); min-height: 100dvh; height: auto; padding: 24px; box-sizing: border-box; }
.splash__title { color: var(--tc-text); font: var(--tc-font-large-title); }
.splash__info { color: var(--tc-secondary); font: var(--tc-font-body); }
@media (prefers-reduced-motion: reduce) { .splash :deep(*) { animation: none !important; } }
</style>
