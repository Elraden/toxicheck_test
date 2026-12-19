<script setup lang="ts">
import ContextTip from "@/components/ContextTip.vue";
import { saveCatalogScroll, takeCatalogScroll, navigationEpoch } from '@/navigationContext';
import BottomSheet from '@/components/ui/BottomSheet.vue';
import SystemState from '@/components/ui/SystemState.vue';
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router';
import { ArrowLeft, BookOpen, ChevronRight, Search, X } from 'lucide-vue-next';
import IngredientSafetyBadge from '@/components/IngredientSafetyBadge.vue';
import { personalExclusions, preferencesLoaded, preferencesSaving, preferencesError, loadPersonalPreferences } from '@/services/personalExclusions';
import { useLazyIngredients } from '@/composables/useLazyIngredients';

const route = useRoute();
const router = useRouter();
const query = ref('');
const kind = ref('all');
const status = ref('all');
const filtersOpen = ref(false);
const filterSheet = ref<InstanceType<typeof BottomSheet> | null>(null);
const draftKind = ref('all');
const draftStatus = ref('all');
function openFilters() { draftKind.value = kind.value; draftStatus.value = status.value; filtersOpen.value = true; }
function applyFilters() { const nextKind = draftKind.value, nextStatus = draftStatus.value; void filterSheet.value?.closeSheet(() => { kind.value = nextKind; status.value = nextStatus; navigate(); }); }
watch(() => route.fullPath, () => { filtersOpen.value = false; });
const { items, total, loading, error, sentinel, hasMore, loadMore } = useLazyIngredients(query, kind, status);
let timer: ReturnType<typeof setTimeout> | undefined;

function navigate() {
  clearTimeout(timer);
  const target = { name: 'knowledge', query: {
    ...(query.value.trim() ? { q: query.value.trim() } : {}),
    ...(kind.value !== 'all' ? { kind: kind.value } : {}),
    ...(status.value !== 'all' ? { status: status.value } : {})
  } };
  if (router.resolve(target).fullPath !== route.fullPath) void router.replace(target);
}

function search() {
  clearTimeout(timer);
  timer = setTimeout(navigate, 300);
}

watch(() => route.query, () => {
  clearTimeout(timer);
  query.value = typeof route.query.q === 'string' ? route.query.q.slice(0, 200) : '';
  kind.value = ['additives', 'foods'].includes(String(route.query.kind)) ? String(route.query.kind) : 'all';
  status.value = ['neutral', 'attention', 'restricted', 'unknown'].includes(String(route.query.status)) ? String(route.query.status) : 'all';
}, { immediate: true });

function catalogScrollKey() { return JSON.stringify([route.query.q ?? '', route.query.kind ?? '', route.query.status ?? '']); }
let restoreTop = 0;
let remainingPages = 12;
let active = true;
function cancelRestore() { restoreTop = 0; }
function cancelOnKey(event: KeyboardEvent) { if (['ArrowUp','ArrowDown','PageUp','PageDown','Home','End',' '].includes(event.key)) cancelRestore(); }
watch(navigationEpoch, cancelRestore, { flush: 'sync' });
onBeforeRouteLeave(() => { cancelRestore(); saveCatalogScroll(window.scrollY, catalogScrollKey()); });
onMounted(() => {
  void loadPersonalPreferences().catch(() => {});
  restoreTop = takeCatalogScroll(catalogScrollKey());
  window.addEventListener('wheel', cancelRestore, { passive: true });
  window.addEventListener('touchstart', cancelRestore, { passive: true });
  window.addEventListener('pointerdown', cancelRestore, { passive: true });
  window.addEventListener('keydown', cancelOnKey);
});
watch([loading, () => items.value.length], async () => {
  if (!active || !restoreTop || loading.value || error.value) return;
  await nextTick();
  if (!active || !restoreTop || route.name !== 'knowledge') return;
  const max = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
  if (max >= restoreTop || !hasMore.value || remainingPages-- <= 0) {
    window.scrollTo({ top: Math.min(max, restoreTop), behavior: 'auto' });
    restoreTop = 0;
  } else void loadMore();
}, { flush: 'post' });
watch(() => route.fullPath, cancelRestore, { flush: 'sync' });
onBeforeUnmount(() => { active = false; cancelRestore(); clearTimeout(timer); window.removeEventListener('wheel', cancelRestore); window.removeEventListener('touchstart', cancelRestore); window.removeEventListener('pointerdown', cancelRestore); window.removeEventListener('keydown', cancelOnKey); });
</script>

<template>
  <main class="knowledge-screen">
    <header class="knowledge-header">
      <RouterLink :to="{ name: 'home' }" class="icon-button" aria-label="На главную" title="На главную"><ArrowLeft /></RouterLink>
      <h1>База знаний</h1>
      <BookOpen class="header-symbol" aria-hidden="true" />
    </header>
    <ContextTip tip="catalog" message="Ищите по названию или E-коду. Фильтры помогают сузить список." />
    <div class="knowledge-content">
      <form class="search-field" role="search" @submit.prevent="navigate()">
        <Search aria-hidden="true" />
        <input v-model="query" type="search" maxlength="200" placeholder="Название или E-код" aria-label="Поиск ингредиентов" @input="search">
        <button v-if="query" class="icon-button" type="button" aria-label="Очистить поиск" title="Очистить поиск" @click="query = ''; search()"><X /></button>
      </form>
      <button class="text-button" type="button" @click="openFilters">Фильтры</button>
      <BottomSheet ref="filterSheet" v-if="filtersOpen" title="Фильтры каталога" @close="filtersOpen = false">
      <div class="catalog-filters">
        <div class="catalog-filter">
        <label for="ingredient-kind">Ингредиенты</label>
        <select id="ingredient-kind" v-model="draftKind">
          <option value="all">Все</option>
          <option value="additives">Е-добавки</option>
          <option value="foods">Без E-кода</option>
        </select>
        </div>
        <div class="catalog-filter">
          <label for="ingredient-status">Статус</label>
          <select id="ingredient-status" v-model="draftStatus">
            <option value="all">Все статусы</option>
            <option value="neutral">Нет предупреждений</option>
            <option value="attention">Внимание</option>
            <option value="restricted">Ограничения</option>
            <option value="unknown">Оценки нет</option>
          </select>
        </div>
      </div>
      <button class="text-button" type="button" @click="applyFilters">Применить</button>
      </BottomSheet>
        <button v-if="query || kind !== 'all' || status !== 'all'" type="button" class="text-button" @click="query = ''; kind = 'all'; status = 'all'; navigate()">Сбросить фильтры</button>
        <p v-if="total !== null" class="catalog-count" role="status">Найдено: {{ total }}</p>
        <SystemState v-if="!loading && !error && total === 0" kind="empty" message="Ингредиенты не найдены" />
        <ul class="catalog-list">
          <li v-for="item in items" :key="item.id">
            <RouterLink :to="{ name: 'ingredient', params: { id: item.id }, query: { section: 'catalog' } }" class="catalog-item">
              <div class="catalog-item__body">
                <span v-if="item.code" class="catalog-code">{{ item.code }}</span>
                <h2>{{ item.name }}</h2>
                <p v-if="item.category" class="catalog-category">{{ item.category }}</p>
                <IngredientSafetyBadge :severity="item.severity" />
                <span v-if="preferencesLoaded && personalExclusions.includes(item.id)" class="catalog-personal"><span aria-hidden="true">⊘ </span>{{ preferencesSaving ? 'Личное исключение (сохранение)' : preferencesError ? 'Личное исключение (последние подтверждённые данные)' : 'Личное исключение' }}</span>
              </div>
              <ChevronRight aria-hidden="true" />
            </RouterLink>
          </li>
        </ul>
        <div ref="sentinel" class="catalog-state">
          <SystemState v-if="loading"  kind="loading" message="Загружаем ингредиенты..." />
          <SystemState v-else-if="error" kind="error" :message="String(error)"><button class="text-button" @click="loadMore">Повторить</button></SystemState>
          <button v-else-if="hasMore" class="text-button" @click="loadMore">Загрузить ещё</button>
          <span v-else-if="items.length">Все ингредиенты загружены</span>
        </div>
    </div>
  </main>
</template>

<style scoped>
.knowledge-screen { color: var(--tc-text); min-height: calc(100dvh - 72px); }
.knowledge-header { display: grid; grid-template-columns: 48px minmax(0, 1fr) 24px; align-items: center; gap: 8px; padding: 8px 16px; border-bottom: 1px solid var(--tc-subtle-border); background: var(--tc-card); }
h1 { font: var(--tc-font-large-title); overflow-wrap: anywhere; }
.header-symbol { color: var(--tc-secondary); width: 22px; }
.icon-button { display: grid; place-items: center; flex-shrink: 0; width: var(--tc-touch); min-height: var(--tc-touch); border: 0; border-radius: var(--tc-radius-input); background: transparent; color: inherit; cursor: pointer; }
.icon-button svg { width: 22px; height: 22px; }
.icon-button:disabled { opacity: .35; cursor: default; }
.knowledge-content { padding: 20px 16px 24px; }
.search-field { display: flex; align-items: center; gap: 8px; min-height: var(--tc-touch); padding: 0 4px 0 12px; background: var(--tc-card); border: 1px solid var(--tc-secondary); border-radius: var(--tc-radius-input); }
.search-field > svg { width: 20px; flex-shrink: 0; color: var(--tc-secondary); }
.search-field input { width: 100%; min-width: 0; border: 0; background: transparent; color: inherit; font: inherit; font-size: 14px; }
.search-field input:focus { outline: none; }
.search-field:focus-within { outline: 2px solid var(--tc-focus); outline-offset: 2px; }
.search-field input::-webkit-search-cancel-button { display: none; }
.catalog-filters { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr); gap: 12px; margin: 16px 0; font-size: 13px; }
.catalog-filter { display: grid; gap: 6px; min-width: 0; }
.catalog-filters select { width: 100%; min-width: 0; min-height: var(--tc-touch); padding: 8px; font: inherit; color: inherit; border: 1px solid var(--tc-secondary); border-radius: 6px; background: var(--tc-card); }
@media (max-width: 380px) { .catalog-filters { grid-template-columns: minmax(0, 1fr); } }
.catalog-count, .catalog-category { color: var(--tc-secondary); font-size: 12px; line-height: 1.5; }
.catalog-count { margin-bottom: 12px; }
.catalog-list { list-style: none; display: grid; gap: 10px; }
.catalog-item { display: grid; grid-template-columns: minmax(0, 1fr) 20px; align-items: center; gap: 12px; padding: 14px; border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-input); background: var(--tc-card); color: inherit; text-decoration: none; }
.catalog-item:hover { border-color: var(--tc-brand); }
.catalog-item__body { display: grid; justify-items: start; gap: 7px; min-width: 0; overflow-wrap: anywhere; }
.catalog-item > svg { width: 20px; color: var(--tc-secondary); }
.catalog-item h2 { font: var(--tc-font-headline); }
.catalog-code { font-size: 13px; color: var(--tc-brand); font-weight: 700; }
.catalog-state { padding: 40px 8px; text-align: center; color: var(--tc-secondary); font-size: 14px; line-height: 1.6; }
.catalog-error { color: var(--tc-restricted); }
.text-button { margin-top: 12px; padding: 10px; border: 0; background: transparent; color: var(--tc-brand); font: inherit; cursor: pointer; }
:is(button, a, select):focus-visible { outline: 2px solid var(--tc-focus); outline-offset: 3px; }
.text-button { min-height: var(--tc-touch); }
@media (min-width: 600px) { .catalog-list { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.catalog-personal { display: block; color: var(--tc-restricted); font-weight: 600; overflow-wrap: anywhere; }
.catalog-item__body { min-width: 0; overflow-wrap: anywhere; }
</style>
