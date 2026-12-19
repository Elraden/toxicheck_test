<script setup lang="ts">
import TrainingGuide from "@/components/TrainingGuide.vue";
import { tipsEnabled, setTipsEnabled } from "@/services/tutorial";
import { ref as tutorialRef } from "vue";
const trainingOpen = tutorialRef(false);
import ContextTip from "@/components/ContextTip.vue";
import SystemState from '@/components/ui/SystemState.vue';
import { useDesignTheme, type ThemePreference } from '@/design/theme';
import Card from '@/components/ui/Card.vue';
import Input from '@/components/ui/Input.vue';
const { preference, setTheme } = useDesignTheme();
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { ShieldAlert, X } from 'lucide-vue-next';
import ExclusionIngredientCard from '@/components/ExclusionIngredientCard.vue';
import { useLazyIngredients } from '@/composables/useLazyIngredients';
import { getSelectedPreferenceIngredients, type IngredientSummary } from '@/services/backendApi';
import { loadPersonalPreferences, personalExclusions, preferencesLoaded, preferencesError, preferencesNotice, preferencesSaving, preferencesRetryable, savePersonalPreferences, setPersonalExclusions } from '@/services/personalExclusions';
import { browserSession } from '@/services/userSession';

const selectedIds = personalExclusions;
const clearConfirmation = ref(false);
const canEdit = computed(() => preferencesLoaded.value && !!browserSession.value?.user?.id);
const selectedNames = ref<Record<string, { name: string; code: string | null }>>({});
const searchQuery = ref('');
const kind = ref('all');
const status = ref('all');
const { items, total, loading, error, sentinel, hasMore, loadMore } = useLazyIngredients(searchQuery, kind, status);
const selectedError = ref('');
const selectedLoading = ref(false);
let selectionController: AbortController | undefined;
const selectedIdSet = computed(() => new Set(selectedIds.value));
const selectedIngredients = computed(() => selectedIds.value.map(id => ({ id,
  ...(selectedNames.value[id] || { name: selectedLoading.value ? 'Загружаем название...' : 'Ингредиент недоступен', code: null })
})));

async function loadSelected() {
  selectionController?.abort();
  const current = new AbortController();
  selectionController = current;
  selectedError.value = '';
  selectedLoading.value = true;
  try {
    await loadPersonalPreferences();
    if (current.signal.aborted || !preferencesLoaded.value) return;
    const owner = browserSession.value?.user?.id;
    const selected = await getSelectedPreferenceIngredients(selectedIds.value, current.signal);
    if (current.signal.aborted || owner !== browserSession.value?.user?.id) return;
    selected.forEach(item => { selectedNames.value[item.id] = item; });
  } catch {
    if (!current.signal.aborted) selectedError.value = 'Не удалось загрузить названия ваших исключений';
  } finally { if (!current.signal.aborted) selectedLoading.value = false; }
}
function toggleIngredient(item: IngredientSummary) {
  if (!canEdit.value) return;
  selectedNames.value[item.id] = item;
  if (selectedIdSet.value.has(item.id)) removeIngredient(item.id);
  else setPersonalExclusions([...selectedIds.value, item.id]);
}
function removeIngredient(id: string) {
  if (!canEdit.value) return;
  setPersonalExclusions(selectedIds.value.filter(value => value !== id));
}
function clearSelected() { if (canEdit.value && clearConfirmation.value) setPersonalExclusions([]); clearConfirmation.value = false; }
watch(() => browserSession.value?.user?.id, () => { selectionController?.abort(); selectedNames.value = {}; selectedError.value = ''; selectedLoading.value = false; clearConfirmation.value = false; }, { flush: 'sync' });
watch(preferencesLoaded, loaded => { if (loaded && !selectedLoading.value) void loadSelected(); });
async function reloadPreferences() {
  try { await loadPersonalPreferences(true); await loadSelected(); } catch { /* The profile error is displayed below. */ }
}
onMounted(() => { void loadSelected(); });
onBeforeUnmount(() => selectionController?.abort());
</script>

<template>
  <main class="preferences">
    <header class="preferences__header">
      <div><p class="preferences__eyebrow">Персональные исключения</p><h1>Профиль</h1></div>
      <span class="preferences__counter" :aria-label="`Количество исключений: ${selectedIds.length}`"><ShieldAlert :size="18" aria-hidden="true" />{{ selectedIds.length }}</span>
    </header>
    <ContextTip tip="preferences" message="Личные исключения сохраняются в текущем профиле и учитываются отдельно от оценки." />
    <section class="profile-session" aria-label="Профиль">
      <div><h2>{{ browserSession?.user ? 'Гостевой профиль' : 'Профиль не подтверждён' }}</h2><p class="muted">Исключения привязаны к текущей гостевой сессии. Тема оформления хранится отдельно.</p></div>
      <RouterLink :to="{ name: 'admin' }">{{ browserSession?.admin ? 'Админ-режим' : 'Вход администратора' }}</RouterLink>
    </section>
    <Card class="theme-panel"><label for="tc-theme">Тема оформления</label><select id="tc-theme" :value="preference" @change="setTheme(($event.target as HTMLSelectElement).value as ThemePreference)"><option value="system">Системная</option><option value="light">Светлая</option><option value="dark">Тёмная</option></select></Card>
    <Card><label><input type="checkbox" :checked="tipsEnabled" @change="setTipsEnabled(($event.target as HTMLInputElement).checked)" /> Контекстные подсказки</label><button type="button" class="text-button" :aria-expanded="trainingOpen" @click="trainingOpen = !trainingOpen">Повторить обучение</button><TrainingGuide v-if="trainingOpen" @close="trainingOpen = false" /></Card>
    <section class="selected-panel">
      <header class="selected-panel__header"><h2>Исключаю</h2><button v-if="selectedIds.length" class="text-button" :disabled="!canEdit" @click="clearConfirmation = true">Очистить</button></header>
      <p class="muted">Личные исключения не изменяют регуляторную оценку ингредиентов.</p>
      <div v-if="clearConfirmation" role="group" aria-label="Подтверждение очистки"><p>Удалить все личные исключения?</p><button class="text-button" :disabled="!canEdit" @click="clearSelected">Удалить все</button> <button class="text-button" @click="clearConfirmation = false">Отмена</button></div>
      <div v-if="selectedIngredients.length" class="selected-panel__chips">
        <button v-for="item in selectedIngredients" :key="item.id" class="selected-chip" :disabled="!canEdit" :aria-label="`Убрать исключение: ${item.name}`" @click="removeIngredient(item.id)">
          <span>{{ [item.code, item.name].filter(Boolean).join(' ') }}</span><X :size="14" aria-hidden="true" />
        </button>
      </div>
      <p v-else-if="preferencesLoaded" class="muted">Список исключений пока пуст.</p>
      <p v-else class="muted" role="status">Настройки пока недоступны. Редактирование отключено.</p>
      <div v-if="selectedError" role="alert"><p>{{ selectedError }}</p><button class="text-button" @click="loadSelected">Повторить</button></div>
      <p v-if="preferencesSaving" class="muted" role="status">Сохраняем исключения...</p>
      <p v-else-if="preferencesLoaded && !preferencesError" class="muted" role="status">Сохранено в профиле</p>
      <p v-if="preferencesNotice" class="muted">{{ preferencesNotice }}</p>
      <div v-if="preferencesError" role="alert">
        <p>{{ preferencesError }}. Изменения не подтверждены сервером.</p>
        <button v-if="preferencesRetryable" class="text-button" :disabled="preferencesSaving" @click="savePersonalPreferences">Повторить сохранение</button>
        <button class="text-button" :disabled="preferencesSaving" @click="reloadPreferences">Загрузить сохранённые настройки (отменить несохранённые изменения)</button>
      </div>
    </section>

    <Input v-model="searchQuery" class="preferences-search" type="search" maxlength="200" label="Найти ингредиент или E-код" />
    <section class="ingredients-section" aria-labelledby="ingredients-title">
      <header class="ingredients-section__header"><h2 id="ingredients-title">Ингредиенты</h2><span v-if="total !== null" class="muted">{{ total }}</span></header>
      <div class="ingredients-list">
        <ExclusionIngredientCard v-for="item in items" :key="item.id" :ingredient="item" :selected="selectedIdSet.has(item.id)" :disabled="!canEdit" @toggle="toggleIngredient(item)" />
      </div>
      <SystemState v-if="!loading && !error && total === 0" kind="empty" message="Ингредиенты не найдены" />
      <div ref="sentinel" class="list-state">
        <SystemState v-if="loading" kind="loading" message="Загружаем ингредиенты..." />
        <SystemState v-else-if="error" kind="error" :message="String(error)"><button class="text-button" @click="loadMore">Повторить</button></SystemState>
        <button v-else-if="hasMore" class="text-button" @click="loadMore">Загрузить ещё</button>
        <span v-else-if="items.length" class="muted">Все ингредиенты загружены</span>
      </div>
    </section>
  </main>
</template>

<style scoped>
.preferences { min-height: calc(100dvh - 72px); padding: 24px; background: var(--tc-canvas); color: var(--tc-text); }
.preferences__header, .selected-panel__header, .ingredients-section__header { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
h1 { font-size: 24px; line-height: 1.3; overflow-wrap: anywhere; }
h2 { font-size: 16px; }
.preferences__eyebrow, .muted { color: var(--tc-secondary); font-size: 12px; line-height: 1.5; }
.preferences__counter { display: flex; gap: 6px; align-items: center; border: 1px solid var(--tc-restricted); border-radius: 8px; color: var(--tc-restricted); padding: 10px; font-size: 14px; }
.selected-panel { border-block: 1px solid var(--tc-subtle-border); padding: 16px 0; margin: 20px 0; }
.selected-panel .muted { margin-top: 12px; }
.selected-panel__chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.selected-chip { display: flex; align-items: center; gap: 6px; padding: 8px 10px; max-width: 100%; border: 1px solid var(--tc-restricted); border-radius: 8px; background: var(--tc-card); color: var(--tc-restricted); font: inherit; font-size: 12px; cursor: pointer; }
.selected-chip span { overflow-wrap: anywhere; min-width: 0; }
.selected-chip svg { flex-shrink: 0; }
.text-button { border: 0; background: transparent; color: var(--tc-brand); font: inherit; font-size: 13px; padding: 10px 0; cursor: pointer; }
.selected-panel__header .text-button { color: var(--tc-restricted); }
.preferences-search { margin-bottom: 20px; }
.theme-panel { display: grid; gap: var(--tc-space-8); margin-top: var(--tc-space-16); }
.theme-panel select { min-height: var(--tc-touch); font: inherit; color: var(--tc-text); background: var(--tc-card); border: 1px solid var(--tc-secondary); border-radius: var(--tc-radius-input); padding: var(--tc-space-8); }
.ingredients-list { display: grid; gap: 12px; margin-top: 12px; }
.list-state { min-height: 60px; padding: 18px 0; text-align: center; font-size: 13px; }
[role="alert"] { color: var(--tc-restricted); font-size: 13px; overflow-wrap: anywhere; }
button:focus-visible { outline: 2px solid var(--tc-focus); outline-offset: 3px; }
.profile-session { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; padding-block: 20px; border-top: 1px solid var(--tc-subtle-border); }
.profile-session a { color: var(--tc-brand); font-size: 13px; }
button:disabled { opacity: .5; cursor: default; }
@media (max-width: 360px) { .preferences { padding: 20px 16px; } }

.preferences { max-width: 1120px; margin-inline: auto; }
h1 { font: var(--tc-font-large-title); margin: 0; }
h2 { font: var(--tc-font-title2); }
.preferences__eyebrow, .muted { font: var(--tc-font-footnote); }
.selected-panel, .profile-session { background: var(--tc-card); border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-card); padding: var(--tc-space-16); }
.profile-session { margin-block: var(--tc-space-16); align-items: center; }
.profile-session a, .text-button { display: inline-flex; align-items: center; min-height: var(--tc-touch); font: var(--tc-font-callout); overflow-wrap: anywhere; }
.selected-chip { min-height: var(--tc-touch); border-radius: var(--tc-radius-input); font: var(--tc-font-subhead); }
.list-state, [role="alert"] { font: var(--tc-font-footnote); }
@media (min-width: 600px) {
  .ingredients-list { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; }
}
@media (max-width: 360px) {
  .preferences__header, .selected-panel__header { flex-wrap: wrap; }
}
.profile-session > div { flex: 1 1 220px; min-width: 0; overflow-wrap: anywhere; }
.text-button { min-height: 48px; }
</style>
