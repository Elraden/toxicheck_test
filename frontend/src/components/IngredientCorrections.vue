<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { Pencil, Save } from 'lucide-vue-next';
import { getIngredients, saveIngredientCorrections, type CorrectionsResponse, type IngredientCorrection, type IngredientSummary } from '@/services/backendApi';
import { personalExclusions } from '@/services/personalExclusions';
import type { IngredientFragment } from '@/services/backendApi';

const props = defineProps<{
  requestId: string;
  composition: string;
  tokens: string[];
  unmatched: string[];
  fragments?: IngredientFragment[];
  uncertain?: boolean;
}>();
const emit = defineEmits<{ corrected: [result: CorrectionsResponse, requestId: string, composition: string] }>();
const editAll = ref(false);
const confirmed = ref(false);
const drafts = ref<Record<number, string>>({});
const ids = new Map<number, { text: string; id: string }>();
const saving = ref(false);
const error = ref('');
const activeRow = ref<number | null>(null);
const suggestions = ref<IngredientSummary[]>([]);
let timer: ReturnType<typeof setTimeout> | undefined;
let controller: AbortController | undefined;
let alive = true;
const rows = computed(() => {
  if (!props.uncertain && !editAll.value && props.fragments?.length) {
    return props.fragments
      .filter(f => ['unknown', 'conflict', 'negated'].includes(f.kind))
      .map((f, index) => ({ index, token: f.token_index, raw: f.raw_text, start: f.start, end: f.end, kind: f.kind }));
  }
  return (props.tokens.length ? props.tokens : ['']).map((raw, index) => ({
    raw, index, token: index, start: 0, end: Array.from(raw).length, kind: 'unknown'
  })).filter(row => props.uncertain || editAll.value || !row.raw || props.unmatched.includes(row.raw));
});
const changes = computed(() => {
  const updated = new Map<number, string[]>();
  // The API addresses whole tokens. Splice from the end using Python code point offsets.
  for (const row of [...rows.value].reverse()) {
    const text = drafts.value[row.index]?.trim();
    if (!text) continue;
    const chars = updated.get(row.token) ?? Array.from(props.tokens[row.token] ?? '');
    chars.splice(row.start, row.end - row.start, text);
    updated.set(row.token, chars);
  }
  return Array.from(updated, ([index, chars]) => ({
    index, raw: props.tokens[index] ?? '', text: chars.join('')
  }));
});
const listId = computed(() => `corrections-${props.requestId}`);

watch(() => props.composition, () => {
  drafts.value = {};
  ids.clear();
  suggestions.value = [];
  error.value = '';
  confirmed.value = false;
});

function search(index: number): void {
  activeRow.value = index;
  clearTimeout(timer);
  controller?.abort();
  suggestions.value = [];
  const query = drafts.value[index]?.trim() ?? '';
  if (query.length < 2) return;
  const current = new AbortController();
  controller = current;
  timer = setTimeout(async () => {
    try {
      const page = await getIngredients(query, 'all', 0, current.signal);
      if (!current.signal.aborted) suggestions.value = page.items;
    } catch { /* Manual text remains available when suggestions are offline. */ }
  }, 250);
}

async function save(): Promise<void> {
  if (saving.value || !changes.value.length || (props.uncertain && !confirmed.value)) return;
  const requestId = props.requestId;
  const composition = props.composition;
  saving.value = true;
  error.value = '';
  const corrections: IngredientCorrection[] = changes.value.map((row) => {
    const text = row.text;
    const previous = ids.get(row.index);
    const id = previous?.text === text ? previous.id : crypto.randomUUID();
    ids.set(row.index, { text, id });
    return { id, tokenIndex: row.index, tokenRaw: row.raw, correctedText: text };
  });
  try {
    const result = await saveIngredientCorrections(props.requestId, props.composition, corrections, personalExclusions.value);
    if (!alive || requestId !== props.requestId || composition !== props.composition) return;
    drafts.value = {};
    ids.clear();
    editAll.value = false;
    emit('corrected', result, requestId, composition);
  } catch (reason) {
    if (alive) error.value = reason instanceof Error ? reason.message : 'Не удалось сохранить исправления';
  } finally {
    if (alive) saving.value = false;
  }
}

onBeforeUnmount(() => { alive = false; clearTimeout(timer); controller?.abort(); });
</script>

<template>
  <section class="corrections" aria-labelledby="corrections-title">
    <header class="corrections__header">
      <h2 id="corrections-title">{{ uncertain ? 'Проверьте состав' : rows.length ? 'Требуют уточнения' : 'Уточнение состава' }} <span v-if="rows.length">{{ rows.length }}</span></h2>
      <button v-if="!uncertain" type="button" class="corrections__edit" :disabled="saving || !!changes.length" :aria-pressed="editAll" @click="drafts = {}; editAll = !editAll">
        <Pencil :size="16" aria-hidden="true" />{{ editAll ? 'Только нераспознанные' : 'Исправить весь состав' }}
      </button>
    </header>
    <form v-if="rows.length" @submit.prevent="save">
      <fieldset :disabled="saving">
        <div v-for="row in rows" :key="row.index" class="correction-row">
          <strong v-if="row.kind === 'conflict'">Название и код расходятся. Сверьте оба с этикеткой.</strong>
          <strong v-if="row.kind === 'negated'">Обнаружено отрицание. Этот фрагмент не включён в состав.</strong>
          <p class="correction-row__raw">{{ row.raw || 'Состав не распознан' }}</p>
          <label :for="`${listId}-${row.index}`">Правильное название</label>
          <input :id="`${listId}-${row.index}`" v-model="drafts[row.index]" :list="activeRow === row.index ? listId : undefined"
            maxlength="500" placeholder="Например, E202 или сорбат калия" autocomplete="off"
            @input="search(row.index)" @focus="search(row.index)">
        </div>
        <datalist :id="listId">
          <option v-for="item in suggestions" :key="item.id" :value="[item.code, item.name].filter(Boolean).join(' ')"></option>
        </datalist>
      </fieldset>
      <p v-if="error" class="corrections__error" role="alert">{{ error }}</p>
      <label v-if="uncertain" class="corrections__confirmation"><input v-model="confirmed" type="checkbox" :disabled="saving">Состав проверен по этикетке</label>
      <button class="corrections__save" type="submit" :aria-busy="saving" :disabled="saving || !changes.length || changes.length > 50 || (uncertain && !confirmed)">
        <Save :size="18" aria-hidden="true" />{{ saving ? 'Сохраняем...' : 'Сохранить и проверить' }}
      </button>
      <p v-if="changes.length > 50" class="corrections__error">За один раз можно сохранить до 50 исправлений.</p>
    </form>
    <p v-else class="corrections__hint">Если в составе что-то пропущено, откройте редактирование и дополните текст.</p>
  </section>
</template>

<style scoped>
.corrections { padding-block: 16px; border-block: 1px solid var(--tc-subtle-border, #dfe6e3); }
.corrections__header { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; align-items: center; margin-bottom: 12px; }
h2 { font-size: 16px; color: var(--tc-text, #17201d); }
h2 span { color: var(--tc-secondary, #747d80); margin-left: 6px; font-size: 13px; }
.corrections__edit { display: inline-flex; align-items: center; gap: 6px; padding: 6px 0; border: 0; background: transparent; color: var(--tc-brand, #176c56); font: inherit; font-size: 12px; cursor: pointer; }
fieldset { min-width: 0; border: 0; padding: 0; display: grid; gap: 12px; }
.correction-row { padding: 12px; border: 1px solid var(--tc-subtle-border, #d8dfe2); border-radius: 8px; background: var(--tc-card, white); min-width: 0; }
.correction-row__raw { color: var(--tc-caution, #7b4934); font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; margin-bottom: 10px; }
label { display: block; font-size: 12px; color: var(--tc-secondary, #5c6863); margin-bottom: 5px; }
input { width: 100%; min-width: 0; min-height: 48px; padding: 8px 10px; border: 1px solid var(--tc-secondary, #bfcac6); border-radius: 12px; background: var(--tc-card, white); color: var(--tc-text, #17201d); font: inherit; font-size: 14px; }
input:focus-visible { outline: 2px solid var(--tc-focus, #218060); outline-offset: 2px; }
.corrections__save { display: inline-flex; gap: 8px; align-items: center; justify-content: center; width: 100%; min-height: 48px; margin-top: 12px; border: 0; border-radius: 8px; background: var(--tc-brand, #19845f); color: var(--tc-on-primary, white); padding: 10px; font: inherit; font-size: 14px; cursor: pointer; }
button:disabled { opacity: .55; cursor: default; }
.corrections__error { color: var(--tc-restricted, #b42332); font-size: 13px; margin-top: 10px; overflow-wrap: anywhere; }
.corrections__hint { font-size: 13px; color: var(--tc-secondary, #52615b); }
#corrections-title { scroll-margin-top: 80px; }
.corrections__confirmation { display: flex; align-items: center; gap: 8px; margin-top: 12px; }
.corrections__confirmation input { width: 20px; height: 20px; min-height: 20px; flex: 0 0 auto; }
.corrections__edit, .corrections__confirmation { min-height: 48px; }
.corrections__save { min-height: 52px; border-radius: 16px; }
.correction-row { border-radius: 20px; }
button:focus-visible { outline: 2px solid var(--tc-focus, #218060); outline-offset: 2px; }
.corrections__confirmation input { accent-color: var(--tc-brand, #19845f); }
</style>
