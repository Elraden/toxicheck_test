<script setup lang="ts">
import { catalogBackDestination, scanBackDestination } from '@/navigationContext';
import { catalogRoot } from '@/navigationContext';
import SystemState from '@/components/ui/SystemState.vue';
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ArrowLeft, Heart, FileText, FlaskConical, Leaf, Info, ShieldQuestion, ShieldAlert } from 'lucide-vue-next';
import IngredientSafetyBadge from '@/components/IngredientSafetyBadge.vue';
import IngredientRules from '@/components/IngredientRules.vue';
import { getIngredient, type IngredientDetail } from '@/services/backendApi';
import { personalExclusions, preferencesLoaded, preferencesSaving, preferencesError, preferencesRetryable, setPersonalExclusions, savePersonalPreferences, loadPersonalPreferences } from '@/services/personalExclusions';
import { alternativeNames } from '@/services/ingredientPresentation';

const route = useRoute();
const router = useRouter();
const ingredient = ref<IngredientDetail | null>(null);
const loading = ref(false);
const error = ref('');
const favoriteError = ref('');
const favoriteKey = 'toxicheck.favorite-ingredients';
const favorites = ref<string[]>(readFavorites());
let controller: AbortController | undefined;
const favorite = computed(() => ingredient.value ? favorites.value.includes(ingredient.value.id) : false);
const personallyExcluded = computed(() => preferencesLoaded.value && !!ingredient.value && personalExclusions.value.includes(ingredient.value.id));
const description = computed(() => ingredient.value?.full_description?.trim() || ingredient.value?.description?.trim());
const functions = computed(() => ingredient.value?.functions.filter(value => value.trim()).join(', ') || ingredient.value?.category?.trim());
const origins = computed(() => ingredient.value?.origins.filter(value => value.trim()).join(', '));
const aliases = computed(() => ingredient.value ? alternativeNames(ingredient.value) : []);
const assessmentText = computed(() => {
  if (!ingredient.value || ingredient.value.severity === 'unknown') {
    return 'Недостаточно данных для оценки.';
  }
  if (ingredient.value.severity === 'neutral') {
    return 'Учитывайте условия применения и личные ограничения.';
  }
  return 'Есть ограничения или предупреждения.';
});

function toggleExclusion() {
  if (!ingredient.value || !preferencesLoaded.value || preferencesSaving.value || preferencesError.value) return;
  const id = ingredient.value.id;
  setPersonalExclusions(personallyExcluded.value ? personalExclusions.value.filter(value => value !== id) : [...personalExclusions.value, id]);
}
function readFavorites(): string[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(favoriteKey) || '[]');
    return Array.isArray(value) ? value.filter((id): id is string => typeof id === 'string') : [];
  } catch { return []; }
}

function toggleFavorite() {
  if (!ingredient.value) return;
  const id = ingredient.value.id;
  const stored = readFavorites();
  const next = stored.includes(id) ? stored.filter((value) => value !== id) : [...stored, id];
  try {
    localStorage.setItem(favoriteKey, JSON.stringify(next));
    favorites.value = next;
    favoriteError.value = '';
  } catch { favoriteError.value = 'Не удалось сохранить избранное в браузере'; }
}

function goBack(): void {
  const destination = scanBackDestination() ?? catalogBackDestination();
  if (destination) { void router.replace(destination); return; }
  const previous = router.options.history.state.back;
  if (typeof previous === 'string' && ["knowledge","scan-result","ingredient"].includes(String(router.resolve(previous).name))) {
    router.back();
    return;
  }
  void router.replace(catalogRoot.value);
}

async function load() {
  controller?.abort();
  const request = new AbortController();
  controller = request;
  loading.value = true;
  error.value = '';
  ingredient.value = null;
  try {
    const result = await getIngredient(String(route.params.id), request.signal);
    if (!request.signal.aborted) ingredient.value = result;
  } catch (cause) {
    if (!request.signal.aborted) error.value = cause instanceof Error ? cause.message : 'Не удалось загрузить ингредиент';
  } finally {
    if (!request.signal.aborted) loading.value = false;
  }
}

watch(() => route.params.id, () => { favoriteError.value = ''; void load(); void loadPersonalPreferences().catch(() => {}); }, { immediate: true });
onBeforeUnmount(() => controller?.abort());
</script>

<template>
  <main class="ingredient-screen">
    <header class="detail-header">
      <button class="icon-button" aria-label="Назад" title="Назад" @click="goBack"><ArrowLeft /></button>
      <h1>Ингредиент</h1>
      <button class="icon-button favorite-button" :disabled="!ingredient" :aria-pressed="favorite" :aria-label="favorite ? 'Убрать из избранного' : 'В избранное'" :title="favorite ? 'Убрать из избранного' : 'В избранное'" @click="toggleFavorite"><Heart :fill="favorite ? 'currentColor' : 'none'" /></button>
    </header>
    <SystemState v-if="loading" kind="loading" message="Загружаем карточку..." />
    <SystemState v-else-if="error" kind="error" :message="String(error)"><button class="retry-button" @click="load">Повторить</button></SystemState>
    <template v-else-if="ingredient">
      <div class="ingredient-identity">
        <span v-if="ingredient.code" class="ingredient-code">{{ ingredient.code }}</span>
        <h2>{{ ingredient.name }}</h2>
        <p v-if="ingredient.name_en">{{ ingredient.name_en }}</p>
      </div>
      <p v-if="favoriteError" class="favorite-error" role="alert">{{ favoriteError }}</p>
      <div class="detail-content">
        <section class="detail-section assessment-section">
          <ShieldQuestion class="section-icon section-icon--assessment" aria-hidden="true" />
          <div><h3>Регуляторная оценка</h3><IngredientSafetyBadge explain :severity="ingredient.severity" /><p>{{ assessmentText }}</p></div>
        </section>
        <section class="detail-section">
          <ShieldAlert class="section-icon" aria-hidden="true" />
          <div><h3>Личное ограничение</h3><p v-if="personallyExcluded" class="personal-label">{{ preferencesError || preferencesSaving ? "В ваших исключениях (изменения не подтверждены)" : "В ваших исключениях" }}</p><p v-if="!preferencesLoaded">Личные настройки недоступны или загружаются.</p><button class="retry-button" :disabled="!preferencesLoaded || preferencesSaving || !!preferencesError" :aria-pressed="personallyExcluded" @click="toggleExclusion">{{ personallyExcluded ? "Убрать исключение" : "Добавить исключение" }}</button><p v-if="preferencesSaving" role="status">Сохранение…</p><p v-if="preferencesError" role="alert">{{ preferencesError }}. Изменения не подтверждены сервером. Показаны последние подтверждённые настройки.</p><button v-if="preferencesError && preferencesLoaded" class="retry-button" :disabled="preferencesSaving" @click="loadPersonalPreferences(true).catch(() => {})">Загрузить сохранённые настройки (отменить несохранённые изменения)</button><button v-if="preferencesRetryable || !preferencesLoaded" class="retry-button" :disabled="preferencesSaving" @click="preferencesRetryable ? savePersonalPreferences() : loadPersonalPreferences(true).catch(() => {})">Повторить</button><details><summary>Что означает личное ограничение?</summary><p>Это ваш выбор, а не регуляторная оценка ингредиента.</p></details><RouterLink :to="{ name: 'preferences' }">Настройки исключений</RouterLink></div>
        </section>
        <section class="detail-section">
          <FileText class="section-icon section-icon--description" aria-hidden="true" />
          <div>
            <h3>Описание</h3>
            <p class="description-text">{{ description || 'Описание пока не добавлено' }}</p>
          </div>
        </section>
        <section v-if="functions" class="detail-section">
          <FlaskConical class="section-icon section-icon--function" aria-hidden="true" />
          <div><h3>Функция</h3><p>{{ functions }}</p></div>
        </section>
        <section v-if="origins" class="detail-section">
          <Leaf class="section-icon section-icon--origin" aria-hidden="true" />
          <div><h3>Происхождение</h3><p>{{ origins }}</p></div>
        </section>
        <section v-if="aliases.length" class="detail-section">
          <Info class="section-icon" aria-hidden="true" />
          <div><details><summary>Другие названия ({{ aliases.length }})</summary><ul class="alias-list"><li v-for="alias in aliases" :key="alias">{{ alias }}</li></ul></details></div>
        </section>
        <section class="rule-section">
          <h3>Условия применения</h3>
          <IngredientRules v-if="ingredient.rules.length" :rules="ingredient.rules" />
          <p v-else>В справочнике нет сведений об условиях применения.</p>
        </section>
      </div>
    </template>
  </main>
</template>

<style scoped>
.ingredient-screen { color: var(--tc-text); min-height: calc(100dvh - 72px); }
.detail-header { display: grid; grid-template-columns: 48px minmax(0, 1fr) 48px; align-items: center; gap: 8px; padding: 8px 16px; background: var(--tc-card); border-bottom: 1px solid var(--tc-subtle-border); }
.detail-header h1 { font-size: 18px; text-align: center; overflow-wrap: anywhere; }
.icon-button { display: grid; place-items: center; width: var(--tc-touch); min-height: var(--tc-touch); border: 0; border-radius: var(--tc-radius-input); background: transparent; color: inherit; cursor: pointer; }
.icon-button svg { width: 24px; height: 24px; }
.icon-button:disabled { opacity: .35; cursor: default; }
.favorite-button[aria-pressed="true"] { color: var(--tc-restricted); }
.ingredient-identity { padding: 28px 24px; background: var(--tc-elevated); border-bottom: 1px solid var(--tc-subtle-border); overflow-wrap: anywhere; }
.ingredient-code { display: inline-block; max-width: 100%; margin-bottom: 12px; padding: 6px 12px; border-radius: var(--tc-radius-input); color: var(--tc-brand); background: var(--tc-card); font-size: 30px; line-height: 1.2; font-weight: 700; }
.ingredient-identity h2 { font: var(--tc-font-title); }
.ingredient-identity p { margin-top: 10px; color: var(--tc-secondary); font-size: 13px; line-height: 1.5; }
.detail-content { padding: 0 20px 24px; }
.detail-section { display: grid; grid-template-columns: 40px minmax(0, 1fr); gap: 14px; padding: 22px 0; border-bottom: 1px solid var(--tc-subtle-border); }
.section-icon { width: 40px; height: 40px; padding: 9px; border-radius: var(--tc-radius-input); background: var(--tc-elevated); color: var(--tc-secondary); }
.section-icon--description { background: var(--tc-elevated); color: var(--tc-secondary); }
.section-icon--function { background: var(--tc-elevated); color: var(--tc-brand); }
.section-icon--origin { background: var(--tc-elevated); color: var(--tc-secondary); }
.section-icon--assessment { background: var(--tc-elevated); color: var(--tc-caution); }
.detail-content h3 { margin-bottom: 10px; font-size: 17px; line-height: 1.4; }
.detail-content p { font-size: 14px; line-height: 1.7; color: var(--tc-secondary); margin-top: 8px; }
.detail-content { overflow-wrap: anywhere; }
.description-text { white-space: pre-line; }
.detail-content summary { padding: 8px 0; cursor: pointer; color: var(--tc-brand); font-size: 14px; line-height: 1.5; }
.alias-list { padding-left: 18px; font-size: 13px; line-height: 1.8; color: var(--tc-secondary); }
.rule-section { padding-top: 22px; }
.detail-state { padding: 40px 24px; text-align: center; font-size: 14px; line-height: 1.6; }
.retry-button { margin-top: 12px; padding: 10px; border: 0; color: var(--tc-brand); background: transparent; font: inherit; cursor: pointer; }
.favorite-error { padding: 12px 20px; color: var(--tc-restricted); font-size: 13px; }
:is(button, a, summary):focus-visible { outline: 2px solid var(--tc-focus); outline-offset: 3px; }
.retry-button, .detail-content summary { min-height: var(--tc-touch); }
.detail-content, .ingredient-identity { max-width: 900px; margin-inline: auto; }
.personal-label { color: var(--tc-restricted); font-weight: 600; }
.detail-section > div { min-width: 0; overflow-wrap: anywhere; }
</style>
