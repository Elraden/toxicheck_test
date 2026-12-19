<script setup lang="ts">
import { ref } from 'vue';
import HomeSpotlight from '@/components/HomeSpotlight.vue';
const spotlightOpen = ref(false);
import Badge from '@/components/ui/Badge.vue';
import {
  ScanLine,
  Barcode,
  FileText,
  Image,
  BookOpen,
  Filter,
  ChevronRight
} from 'lucide-vue-next';
</script>

<template>
  <main class="home">
    <header class="home__header">
      <div>
        <p class="home__greeting">Добро пожаловать</p>
        <h1 class="home__title">ToxiCheck</h1>
      </div>

      <Badge>Free</Badge>
    </header>

    <button type="button" class="home__tour" @click="spotlightOpen = true">Обзор интерфейса</button>
    <HomeSpotlight v-if="spotlightOpen" @close="spotlightOpen = false" />
    <RouterLink data-tour="scan" class="home__scan-button" :to="{ name: 'scan' }">
      <ScanLine :size="28" aria-hidden="true" />

      <span>Сканировать продукт</span>
    </RouterLink>

    <section data-tour="methods" class="home__methods">

      <h2 class="home__section-title">
        Способ проверки
      </h2>

      <RouterLink class="scan-method" :to="{
        name: 'scan',
        query: { mode: 'barcode' }
      }">
        <span class="scan-method__icon">
          <Barcode :size="24" aria-hidden="true" />
        </span>

        <span class="scan-method__content">
          <strong class="scan-method__title">
            Штрихкод
          </strong>

          <span class="scan-method__description">
            Найти продукт в базе
          </span>
        </span>

        <ChevronRight class="scan-method__arrow" :size="20" aria-hidden="true" />
      </RouterLink>

      <RouterLink class="scan-method" :to="{
        name: 'scan',
        query: { mode: 'text' }
      }">
        <span class="scan-method__icon">
          <FileText :size="24" aria-hidden="true" />
        </span>

        <span class="scan-method__content">
          <strong class="scan-method__title">
            Состав продукта
          </strong>

          <span class="scan-method__description">
            Сфотографировать текст
          </span>
        </span>

        <ChevronRight class="scan-method__arrow" :size="20" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="scan-method" :to="{ name: 'scan', query: { mode: 'text', source: 'gallery' } }">
        <span class="scan-method__icon"><Image :size="24" aria-hidden="true" /></span>
        <span class="scan-method__content"><strong class="scan-method__title">Фото из галереи</strong><span class="scan-method__description">Выбрать готовое фото состава</span></span>
        <ChevronRight class="scan-method__arrow" :size="20" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="scan-method" :to="{ name: 'scan', query: { mode: 'barcode', source: 'manual' } }">
        <span class="scan-method__icon"><Barcode :size="24" aria-hidden="true" /></span>
        <span class="scan-method__content"><strong class="scan-method__title">Ввести штрихкод</strong><span class="scan-method__description">Поиск по цифрам с упаковки</span></span>
        <ChevronRight class="scan-method__arrow" :size="20" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="scan-method" :to="{ name: 'scan', query: { mode: 'text', source: 'manual' } }">
        <span class="scan-method__icon"><FileText :size="24" aria-hidden="true" /></span>
        <span class="scan-method__content"><strong class="scan-method__title">Ввести состав</strong><span class="scan-method__description">Проверить текст с этикетки</span></span>
        <ChevronRight class="scan-method__arrow" :size="20" aria-hidden="true" />
      </RouterLink>
    </section>
    <section data-tour="tools" class="home__methods" aria-labelledby="home-tools">
      <h2 id="home-tools" class="home__section-title">Каталог и настройки</h2>
      <RouterLink class="scan-method" :to="{ name: 'knowledge' }">
        <span class="scan-method__icon"><BookOpen :size="24" aria-hidden="true" /></span>
        <span class="scan-method__content"><strong class="scan-method__title">Каталог ингредиентов</strong><span class="scan-method__description">Найти ингредиент и прочитать его оценку</span></span>
        <ChevronRight class="scan-method__arrow" :size="20" aria-hidden="true" />
      </RouterLink>
      <RouterLink class="scan-method" :to="{ name: 'preferences' }">
        <span class="scan-method__icon"><Filter :size="24" aria-hidden="true" /></span>
        <span class="scan-method__content"><strong class="scan-method__title">Личные исключения</strong><span class="scan-method__description">Открыть настройки личных ограничений</span></span>
        <ChevronRight class="scan-method__arrow" :size="20" aria-hidden="true" />
      </RouterLink>
    </section>
    <section class="home__methods" aria-labelledby="home-research">
      <h2 id="home-research" class="home__section-title">Участие в исследованиях</h2>
      <RouterLink class="scan-method" :to="{ name: 'research' }">
        <span class="scan-method__icon"><FileText :size="24" aria-hidden="true" /></span>
        <span class="scan-method__content"><strong class="scan-method__title">Исследования ToxiCheck</strong><span class="scan-method__description">Проверить приложение и помочь с разметкой</span></span>
        <ChevronRight :size="20" aria-hidden="true" />
      </RouterLink>
    </section>
  </main>
</template>

<style scoped>
.home__tour { min-height: 48px; margin-bottom: 12px; color: var(--tc-brand); background: var(--tc-card); border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-button); padding: 8px 16px; font: inherit; }
.home__tour:focus-visible { outline: 2px solid var(--tc-focus); }
.home {
  min-height: 100%;
  box-sizing: border-box;
  padding: var(--tc-space-20);
  max-width: 960px;
  margin-inline: auto;
  background-color: var(--tc-canvas);
}

.home__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
}

.home__greeting {
  margin: 0 0 4px;
  color: var(--tc-secondary);
  font-size: 13px;
}

.home__title {
  margin: 0;
  color: var(--tc-text);
  font: var(--tc-font-large-title);
  overflow-wrap: anywhere;
}



.home__scan-button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;

  min-height: 56px;
  border-radius: 14px;

  color: var(--tc-on-primary);
  background-color: var(--tc-brand);

  font-size: 16px;
  font-weight: 600;
  text-decoration: none;
}

.home__methods {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 28px;
}

.home__section-title {
  margin: 0 0 4px;
  color: var(--tc-text);
  font-size: 17px;
}

.scan-method {
  display: flex;
  align-items: center;
  gap: 14px;

  padding: 16px;
  border: 1px solid var(--tc-subtle-border);
  border-radius: 14px;

  color: inherit;
  background-color: var(--tc-card);
  text-decoration: none;
}

.scan-method__icon {
  flex-shrink: 0;
  display: grid;
  place-items: center;

  width: 44px;
  height: 44px;
  border-radius: 12px;

  color: var(--tc-brand);
  background-color: var(--tc-elevated);
}

.scan-method__content {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
}

.scan-method__title {
  color: var(--tc-text);
  font-size: 15px;
}

.scan-method__description {
  color: var(--tc-secondary);
  font-size: 13px;
}

.scan-method__arrow {
  flex-shrink: 0;
  color: var(--tc-secondary);
}

.scan-method:active {
  background-color: var(--tc-elevated);
}
.home__header { flex-wrap: wrap; gap: var(--tc-space-12); }
.home__greeting { font: var(--tc-font-footnote); }
.home__scan-button { padding: var(--tc-space-16); font: var(--tc-font-headline); border-radius: var(--tc-radius-button); text-align: center; }
.home__scan-button svg { flex-shrink: 0; }
.home__section-title { font: var(--tc-font-headline); }
.scan-method { min-height: var(--tc-touch); box-sizing: border-box; border-radius: var(--tc-radius-card); }
.scan-method__content { min-width: 0; overflow-wrap: anywhere; }
.scan-method__title { font: var(--tc-font-headline); }
.scan-method__description { font: var(--tc-font-subhead); }
@media (min-width: 600px) {
  .home__methods { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .home__section-title { grid-column: 1 / -1; }
}
</style>
