<script setup lang="ts">
import { browserSession } from '@/services/userSession';
import SystemState from '@/components/ui/SystemState.vue';
import {
  computed,
  nextTick,
  onBeforeUnmount,
  ref,
  watch
} from 'vue';

import { storeToRefs } from 'pinia';
import {
  useRoute,
  useRouter
} from 'vue-router';

import {
  AlertTriangle,
  ArrowLeft,
  Bookmark,
  ChevronRight,
  Info
} from 'lucide-vue-next';

import { getProductByBarcode } from '@/services/openFoodFacts';
import { useScannerStore } from '@/stores/scanner';
import { analyzeIngredients, type IngredientAnalysis, type IngredientRule, type CorrectionsResponse } from '@/services/backendApi';
import BottomSheet from '@/components/ui/BottomSheet.vue';
import IngredientRules from '@/components/IngredientRules.vue';
import IngredientCorrections from '@/components/IngredientCorrections.vue';
import { loadPersonalPreferences, personalExclusions } from '@/services/personalExclusions';

type RiskLevel =
  | 'unknown'
  | 'neutral'
  | 'warning'
  | 'avoid';

type ProductRecord = Record<string, unknown>;

type IngredientItem = {
  id: string;
  name: string;
  code?: string;
  risk: RiskLevel;
  rules: IngredientRule[];
  matchedBy?: string;
  rawText?: string;
};

type OcrDiagnostics = {
  status: string;
  source: string;
  rawText: string;
  compositionText: string;
  allergensText: string;
  confidence: string;
  processingTime: string;
  appE2e: string;
};

const scannerStore = useScannerStore();
const route = useRoute();
const router = useRouter();

const {
  barcode,
  productJson
} = storeToRefs(scannerStore);

const isLoading = ref(false);
const loadError = ref('');
const analysis = ref<IngredientAnalysis | null>(null);
const analysisLoading = ref(false);
const analysisError = ref('');
const showReasons = ref(false);
const quickIngredient = ref<IngredientItem | null>(null);
const ingredientSheet = ref<InstanceType<typeof BottomSheet> | null>(null);
function openFullIngredient() { const id = quickIngredient.value?.id; if (id) void ingredientSheet.value?.closeSheet(() => { void router.push({ name: 'ingredient', params: { id }, query: { section: 'scan' } }); }); }
watch(() => route.fullPath, () => { quickIngredient.value = null; });
const correctionsSaved = ref(0);
let analysisController: AbortController | undefined;
let productRequestId = 0;

function isRecord(
  value: unknown
): value is ProductRecord {
  return (
    typeof value === 'object' &&
    value !== null &&
    !Array.isArray(value)
  );
}

function getString(
  source: ProductRecord | null,
  key: string
): string {
  const value = source?.[key];

  return typeof value === 'string'
    ? value.trim()
    : '';
}

function getArray(
  source: ProductRecord | null,
  key: string
): unknown[] {
  const value = source?.[key];

  return Array.isArray(value)
    ? value
    : [];
}

function getNumber(
  source: ProductRecord | null,
  key: string
): number | null {
  const value = source?.[key];

  return typeof value === 'number'
    ? value
    : null;
}

function formatTag(value: string): string {
  const withoutLanguage = value.replace(
    /^[a-z]{2}:/i,
    ''
  );

  return withoutLanguage
    .replace(/-/g, ' ')
    .replace(/\b\w/g, (letter) =>
      letter.toUpperCase()
    );
}

function getRouteBarcode(): string {
  const rawBarcode = route.params.barcode;

  if (Array.isArray(rawBarcode)) {
    return rawBarcode[0] ?? '';
  }

  return rawBarcode ?? '';
}

const responseRoot = computed<ProductRecord | null>(() => {
  return isRecord(productJson.value)
    ? productJson.value
    : null;
});

const product = computed<ProductRecord | null>(() => {
  const root = responseRoot.value;

  if (isRecord(root?.product)) {
    return root.product;
  }

  return root;
});

const isProductMissing = computed(() => {
  const root = responseRoot.value;

  if (!root || isRecord(root.product)) {
    return false;
  }

  const result = isRecord(root.result)
    ? root.result
    : null;

  const resultId =
    getString(result, 'id').toLowerCase();

  const status =
    getString(root, 'status').toLowerCase();

  return (
    status === 'failure' ||
    status === 'not_found' ||
    resultId.includes('not_found') ||
    (
      getArray(root, 'errors').length > 0 &&
      Boolean(
        getString(root, 'code') ||
        barcode.value ||
        getRouteBarcode()
      )
    )
  );
});

const productCode = computed(() => {
  return (
    getRouteBarcode() ||
    barcode.value ||
    getString(product.value, 'code') ||
    getString(responseRoot.value, 'code')
  );
});

const productName = computed(() => {
  if (isProductMissing.value) {
    return 'Товар не найден';
  }

  return (
    getString(product.value, 'product_name') ||
    getString(product.value, 'generic_name') ||
    'Продукт без названия'
  );
});

const productBrand = computed(() => {
  return getString(product.value, 'brands');
});

const productCategory = computed(() => {
  const categories = getString(
    product.value,
    'categories'
  );

  if (categories) {
    return categories
      .split(',')
      .map((item) => item.trim())
      .find(Boolean) ?? '';
  }

  const [firstCategory] = getArray(
    product.value,
    'categories_tags'
  );

  return typeof firstCategory === 'string'
    ? formatTag(firstCategory)
    : '';
});

const productQuantity = computed(() => {
  return getString(product.value, 'quantity');
});

const productMeta = computed(() => {
  return [
    productBrand.value,
    productCategory.value,
    productQuantity.value
  ].filter(Boolean);
});

const productFallbackMeta = computed(() => {
  return productCode.value
    ? `Штрихкод ${productCode.value}`
    : responseRoot.value?.source === 'manual_label' ? 'Ручной ввод состава' : 'Скан состава';
});

const ocrDiagnostics = computed<OcrDiagnostics | null>(() => {
  const root = responseRoot.value;
  const ocr = isRecord(root?.ocr)
    ? root.ocr
    : null;

  if (!ocr) {
    return null;
  }

  const confidence =
    getNumber(ocr, 'confidence');
  const processingTime =
    getNumber(ocr, 'processing_time_ms');

  return {
    status: getString(ocr, 'status') || 'success',
    source: getString(ocr, 'capture_source') || 'unknown',
    rawText: getString(ocr, 'raw_text'),
    compositionText:
      getString(ocr, 'composition_text') ||
      getString(product.value, 'ingredients_text'),
    allergensText:
      getString(ocr, 'allergens_text') ||
      getString(product.value, 'allergens'),
    confidence: confidence === null
      ? '—'
      : `${Math.round(confidence * 100)}%`,
    processingTime: processingTime === null
      ? '—'
      : `${processingTime} мс`,
    appE2e: scannerStore.ocrTiming?.requestId === getString(ocr,'request_id') && scannerStore.ocrTiming?.appE2eMs != null
      ? `${(scannerStore.ocrTiming.appE2eMs / 1000).toFixed(2)} с` : 'Нет замера'
  };
});

const compositionText = computed(() => {
  const raw = getString(product.value, 'ingredients_text');
  if (raw) return raw;
  const names: string[] = [];
  const visit = (items: unknown[]) => {
    for (const item of items) {
      if (!isRecord(item)) continue;
      const name = getString(item, 'text') || getString(item, 'id').replace(/^[a-z]{2}:/i, '');
      if (name) names.push(name);
      visit(getArray(item, 'ingredients'));
    }
  };
  visit(getArray(product.value, 'ingredients'));
  return names.join(', ');
});

const hasCompositionData = computed(() => Boolean(compositionText.value));
const ocrRecord = computed(() => isRecord(responseRoot.value?.ocr) ? responseRoot.value.ocr : null);
const ocrHazards = computed(() => getArray(ocrRecord.value, 'flagged_hazards').filter(isRecord));
const outsideCodes = computed(() => getArray(ocrRecord.value, 'outside_composition_codes')
  .filter(code => !analysis.value?.matched.some(item => item.code === code)));
const fallbackRequestId = crypto.randomUUID();
const correctionEpoch = ref(0);
watch(responseRoot, () => { correctionEpoch.value++; }, { flush: 'sync' });
const correctionRequestId = computed(() => getString(ocrRecord.value, 'request_id') || fallbackRequestId);
const needsConfirmation = computed(() => !!ocrRecord.value && ocrRecord.value.status !== 'success'
  && ocrRecord.value.composition_confirmed !== true);
const correctionText = computed(() => compositionText.value || getString(ocrRecord.value, 'raw_text'));
const correctionTokens = computed(() => analysis.value?.tokens ??
  getArray(ocrRecord.value, 'tokens').filter((item): item is string => typeof item === 'string'));

function acceptCorrections(result: CorrectionsResponse, sourceRequestId: string, sourceComposition: string): void {
  if (route.name !== 'scan-result' || sourceRequestId !== correctionRequestId.value || sourceComposition !== correctionText.value) return;
  correctionsSaved.value += result.saved;
  scannerStore.setProductJson({ ...responseRoot.value,
    product: { ...product.value, ingredients_text: result.ingredientsText },
    ocr: { ...ocrRecord.value, tokens: result.analysis.tokens, composition_confirmed: true }
  });
}

const ingredientItems = computed<IngredientItem[]>(() => {
  if (!analysis.value) return [];
  return [
    ...analysis.value.matched.map((item): IngredientItem => ({
      id: item.ingredient_id, name: item.name, code: item.code || undefined,
      rawText: item.raw_text, matchedBy: item.matched_by, rules: item.rules,
      risk: ['avoid', 'forbidden'].includes(item.severity) ? 'avoid' :
        item.severity === 'attention' ? 'warning' :
        item.severity === 'unknown' || !item.rules.length ? 'unknown' : 'neutral'
    })),
    ...(ocrRecord.value ? [] : analysis.value.unmatched).map((name, index): IngredientItem => ({
      id: `unmatched-${index}`, name, risk: 'unknown', rules: []
    }))
  ];
});
const riskLevel = computed<RiskLevel>(() => {
  const level = analysis.value?.verdict.level;
  if (level === 'dangerous' || level === 'risky_for_user') return 'avoid';
  if (level === 'attention') return 'warning';
  return 'unknown';
});
const personalIds = computed(() => new Set(analysis.value?.verdict.reasons
  .filter(reason => reason.severity === 'personal').map(reason => reason.ingredient_id) ?? []));
const ingredientGroups = computed(() => {
  const excluded = ingredientItems.value.filter(item => personalIds.value.has(item.id));
  const regular = ingredientItems.value;
  return [
    { key: 'excluded', title: 'Личные ограничения', items: excluded },
    { key: 'regular', title: 'Регуляторная оценка', items: regular.filter(i => i.matchedBy && i.matchedBy !== 'similarity' && i.risk !== 'unknown') },
    { key: 'unrated', title: 'Ингредиенты без оценки', items: regular.filter(i => i.matchedBy && i.matchedBy !== 'similarity' && i.risk === 'unknown') },
    { key: 'possible', title: 'Возможные совпадения', items: regular.filter(i => i.matchedBy === 'similarity') },
    { key: 'unknown', title: 'Не сопоставлено со справочником', items: regular.filter(i => !i.matchedBy) }
  ].filter(group => group.items.length);
});
const possibleCount = computed(() => analysis.value?.matched.filter(i => i.matched_by === 'similarity').length ?? 0);
const mentions = computed(() => {
  const names = new Map<string, Set<string>>();
  for (const fragment of analysis.value?.fragments ?? []) {
    if (!fragment.ingredient_id) continue;
    const values = names.get(fragment.ingredient_id) ?? new Set<string>();
    values.add(fragment.raw_text);
    names.set(fragment.ingredient_id, values);
  }
  return names;
});
const resultTitle = computed(() => analysis.value?.verdict.title || '');
const resultDescription = computed(() => analysis.value?.verdict.description || '');
const personalReasons = computed(() => analysis.value?.verdict.reasons.filter(reason => reason.severity === 'personal') ?? []);
const regulatoryReasons = computed(() => analysis.value?.verdict.reasons.filter(reason => reason.severity !== 'personal') ?? []);

function getRiskLabel(level: RiskLevel): string {
  return { unknown: 'Нет данных', neutral: 'Нет предупреждений', warning: 'Внимание', avoid: 'Ограничения' }[level];
}

function sourceUrl(value: string | null | undefined): string | undefined {
  if (!value) return undefined;
  try {
    const url = new URL(value);
    return ['https:', 'http:'].includes(url.protocol) ? url.href : undefined;
  } catch { return undefined; }
}

async function runAnalysis(): Promise<void> {
  quickIngredient.value = null;
  analysisController?.abort();
  const controller = new AbortController();
  analysisController = controller;
  analysis.value = null;
  analysisError.value = '';
  analysisLoading.value = false;
  showReasons.value = false;
  if (isProductMissing.value || !compositionText.value || needsConfirmation.value) return;
  analysisLoading.value = true;
  try {
    await loadPersonalPreferences();
    if (controller.signal.aborted || route.name !== 'scan-result') return;
    const result = await analyzeIngredients(compositionText.value, personalExclusions.value, controller.signal, ocrRecord.value && ocrRecord.value.composition_confirmed !== true ? 'ocr' : 'label');
    if (!controller.signal.aborted && route.name === 'scan-result') analysis.value = result;
  } catch (error) {
    if (!controller.signal.aborted) {
      analysisError.value = error instanceof Error ? error.message : 'Не удалось проверить состав';
    }
  } finally {
    if (!controller.signal.aborted) analysisLoading.value = false;
  }
  const timing = scannerStore.ocrTiming;
  if (!controller.signal.aborted && analysis.value && timing && timing.appE2eMs === null
      && ocrRecord.value?.status === 'success' && ocrRecord.value.composition_confirmed !== true
      && timing.requestId === getString(ocrRecord.value,'request_id')) {
    await nextTick();
    await new Promise<void>(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())));
    if (!controller.signal.aborted && scannerStore.ocrTiming === timing && timing.appE2eMs === null)
      scannerStore.ocrTiming = {...timing,appE2eMs:Math.round(performance.now()-timing.startedAt)};
  } else if (!controller.signal.aborted && timing && timing.appE2eMs === null && analysisError.value) {
    scannerStore.ocrTiming = null;
  }
}

function goBack(): void {
  const previous = router.options.history.state.back;
  if (typeof previous === 'string' && ["scan","home","history"].includes(String(router.resolve(previous).name))) {
    router.back();
    return;
  }
  void router.replace({ name: 'scan' });
}

async function ensureProductLoaded(): Promise<void> {
  const requestId = ++productRequestId;
  isLoading.value = false;
  loadError.value = '';
  const code = getRouteBarcode();
  const root = isRecord(productJson.value) ? productJson.value : null;
  const storedProduct = isRecord(root?.product) ? root.product : root;
  const storedCode = getString(storedProduct, 'code') || getString(root, 'code');
  if (root && (!code || code === storedCode)) return;
  scannerStore.setProductJson(null);
  scannerStore.ocrTiming = null;
  if (!code) return;
  isLoading.value = true;
  try {
    const data = await getProductByBarcode(code);
    if (requestId !== productRequestId) return;
    scannerStore.setBarcode(code);
    scannerStore.setProductJson(data);
  } catch (error) {
    if (requestId === productRequestId) {
      loadError.value = error instanceof Error ? error.message : 'Не удалось загрузить товар';
    }
  } finally {
    if (requestId === productRequestId) isLoading.value = false;
  }
}

watch(() => route.params.barcode, () => { void ensureProductLoaded(); }, { immediate: true });
watch([responseRoot, compositionText, isProductMissing, needsConfirmation], () => { void runAnalysis(); }, { immediate: true });
onBeforeUnmount(() => {
  productRequestId++;
  analysisController?.abort();
});
</script>

<template>
  <section class="result-screen">
    <header class="result-header">
      <button type="button" class="result-header__button" aria-label="Назад" @click="goBack">
        <ArrowLeft aria-hidden="true" />
      </button>

      <h1 class="result-header__title">
        Результат проверки
      </h1>

      <button type="button" class="result-header__button" disabled aria-label="Сохранение пока недоступно">
        <Bookmark aria-hidden="true" />
      </button>
    </header>

    <main class="result-content">
      <SystemState v-if="isLoading" kind="loading" message="Загружаем результат..." />

      <SystemState v-else-if="loadError" kind="error" :message="String(loadError)">
        <button type="button" class="risk-card__details" @click="ensureProductLoaded">Повторить загрузку</button>
      </SystemState>

      <SystemState v-else-if="!product" kind="empty" message="Результат сканирования пока пуст" />

      <template v-else>
        <section class="product-card">
          <h2 class="product-card__title">
            {{ productName }}
          </h2>

          <p class="product-card__meta">
            <template v-if="productMeta.length">
              {{ productMeta.join(' • ') }}
            </template>

            <template v-else>
              {{ productFallbackMeta }}
            </template>
          </p>
        </section>

        <details v-if="browserSession?.admin && ocrDiagnostics" class="ocr-debug">
          <summary>Диагностика OCR</summary>
          <div class="ocr-debug__header">
            <h2 class="ocr-debug__title">
              Диагностика OCR
            </h2>

            <span class="ocr-debug__status">
              {{ ocrDiagnostics.status }}
            </span>
          </div>

          <dl class="ocr-debug__meta">
            <div>
              <dt>Источник</dt>
              <dd>{{ ocrDiagnostics.source }}</dd>
            </div>

            <div>
              <dt>Confidence</dt>
              <dd>{{ ocrDiagnostics.confidence }}</dd>
            </div>

            <div>
              <dt>Время OCR</dt>
              <dd>{{ ocrDiagnostics.processingTime }}</dd>
            </div>
            <div>
              <dt>App E2E</dt>
              <dd>{{ ocrDiagnostics.appE2e }}</dd>
            </div>
          </dl>

        </details>

        <details v-if="responseRoot?.source === 'manual_label'" class="ocr-evidence">
          <summary>Введённый состав</summary>
          <p class="ingredient-evidence">{{ compositionText }}</p>
          <p>Проверяется введённый текст, а не фотография упаковки.</p>
        </details>
        <details v-if="ocrDiagnostics" class="ocr-evidence">
          <summary>Распознанный текст этикетки</summary>
          <p class="ocr-evidence__note">Сверьте распознанный текст с упаковкой: OCR может ошибаться или пропускать фрагменты.</p>
          <div class="ocr-evidence__block">
            <h3>Состав по результатам распознавания</h3>
            <p>{{ ocrDiagnostics.compositionText || 'Состав не определён' }}</p>
          </div>
          <div v-if="ocrDiagnostics.allergensText" class="ocr-evidence__block">
            <h3>Распознанные сведения об аллергенах</h3>
            <p>{{ ocrDiagnostics.allergensText }}</p>
          </div>
          <div class="ocr-evidence__block">
            <h3>Исходный распознанный текст</h3>
            <p>{{ ocrDiagnostics.rawText || 'OCR не вернул текст' }}</p>
          </div>
        </details>

        <details v-if="ocrDiagnostics && scannerStore.capturedImage" class="label-photo">
          <summary>Фото этикетки</summary>
          <img :src="scannerStore.capturedImage" alt="Сфотографированный состав">
        </details>
        <p v-if="needsConfirmation" class="result-state">Состав распознан неуверенно. Оценка пока недоступна.</p>
        <p v-if="outsideCodes.length" class="scan-coverage">
          За пределами состава замечены коды {{ outsideCodes.join(', ') }}.
          Проверьте их на этикетке. В оценку состава они не включены.
        </p>

        <section v-if="ocrHazards.length" class="risk-card risk-card--warning" role="alert">
          <h2>Проверьте E-коды на этикетке</h2>
          <p>OCR заметил обозначения, которые могут соответствовать добавкам с ограничениями. Сверьте текст с упаковкой, особенно если фотография нечёткая.</p>
          <p v-for="(flag,index) in ocrHazards" :key="index">
            «{{flag.tokenRaw}}» — {{flag.certainty==='needs_verification'?'возможно, ':''}}
            <RouterLink :to="{name:'ingredient',params:{id:String(flag.ingredientId)}}">{{flag.eCode}} {{flag.name}}</RouterLink>
          </p>
        </section>
        <SystemState v-if="analysisLoading" kind="loading" message="Проверяем состав по справочнику..." />
        <SystemState v-else-if="analysisError" kind="error" :message="String(analysisError)">
          <button type="button" class="risk-card__details" @click="runAnalysis">Повторить проверку</button>
        </SystemState>

        <section v-if="isProductMissing" class="result-state result-state--empty">
          Товар не найден в базе Open Food Facts
        </section>

        <section v-if="!isProductMissing && analysis" class="risk-card" :class="`risk-card--${riskLevel}`">
          <div class="risk-card__title">
            <AlertTriangle aria-hidden="true" />
            <h2>{{ resultTitle }}</h2>
          </div>

          <p class="risk-card__text">
            {{ resultDescription }}
          </p>

          <button type="button" class="risk-card__details" :aria-expanded="showReasons" @click="showReasons = !showReasons">
            <Info aria-hidden="true" />
            <span>Почему такой результат?</span>
            <ChevronRight aria-hidden="true" />
          </button>
        </section>

        <div v-if="showReasons && analysis" class="verdict-reasons">
          <h3 v-if="personalReasons.length">Личные ограничения</h3>
          <p v-for="(reason, index) in personalReasons" :key="`personal-${index}`"><strong>{{ reason.title }}</strong><br>{{ reason.explanation }}</p>
          <h3 v-if="regulatoryReasons.length">Основания регуляторной оценки</h3>
          <p v-for="(reason, index) in regulatoryReasons" :key="`regulatory-${index}`">
            <strong>{{ reason.title }}</strong><br>{{ reason.explanation }}
          </p>
          <p v-if="!analysis.verdict.reasons.length">{{ analysis.verdict.description }}</p>
        </div>

        <template v-if="!isProductMissing && hasCompositionData">
        <section v-if="analysis && ocrRecord" class="scan-coverage" aria-label="Полнота распознавания">
          <strong>Ингредиентов в результате — {{ analysis.matched.length }}</strong>
          <span v-if="possibleCount">Возможных совпадений — {{ possibleCount }}</span>
          <a v-if="analysis.unmatched.length" href="#corrections-title">
            Фрагментов для уточнения — {{ analysis.unmatched.length }}
          </a>
          <span>Сверьте состав с этикеткой. При распознавании часть текста могла быть пропущена.</span>
        </section>
        <section v-if="analysis && ocrRecord && analysis.unmatched.length" class="scan-coverage" aria-label="Несопоставленные фрагменты">
          <h2>Нераспознанные или несопоставленные фрагменты</h2>
          <p>Эти фрагменты получены из OCR, но не сопоставлены со справочником. Сверьте их с этикеткой.</p>
          <ul><li v-for="(fragment, index) in analysis.unmatched" :key="index">{{ fragment }}</li></ul>
        </section>
        <details v-for="group in ingredientGroups" :key="group.key" open class="composition" :class="`composition--${group.key}`">
          <summary class="composition__title">{{ group.title }} ({{ group.items.length }})</summary>

          <div class="composition__list">
            <article v-for="item in group.items" :key="item.id" class="ingredient-card">
              <div class="ingredient-card__main">
                <h3 class="ingredient-card__name">
                  <button v-if="item.matchedBy" type="button" class="ingredient-card__link" @click="quickIngredient = item">
                    {{ item.name }}
                    <ChevronRight class="ingredient-card__arrow" aria-hidden="true" />
                  </button>
                  <template v-else>{{ item.name }}</template>
                </h3>

                <span v-if="item.code" class="ingredient-card__code">
                  {{ item.code }}
                </span>
              </div>

              <span v-if="group.key === 'excluded'" class="ingredient-card__badge ingredient-card__badge--avoid">Личное исключение</span>
              <span v-if="item.matchedBy" class="ingredient-card__badge" :class="`ingredient-card__badge--${item.risk}`">
                {{ item.matchedBy === 'similarity' ? 'Предварительно: ' : '' }}{{ item.risk === 'unknown' ? 'Оценки нет' : getRiskLabel(item.risk) }}
              </span>


              <p v-if="item.matchedBy === 'similarity'" class="ingredient-evidence">Возможное совпадение для «{{item.rawText}}». Сверьте с этикеткой.</p>
              <p v-else-if="(mentions.get(item.id)?.size ?? 0) > 1" class="ingredient-evidence">
                На этикетке — {{ [...(mentions.get(item.id) ?? [])].join(', ') }}
              </p>
              <details v-if="item.rules.length" class="ingredient-evidence">
                <summary>Правила и источники ({{ item.rules.length }})</summary>
                <p v-if="item.matchedBy === 'similarity'">Приблизительное совпадение: {{ item.rawText }}</p>
                <div v-for="rule in item.rules" :key="rule.id" class="ingredient-evidence__rule">
                  <h4>{{ rule.title }}</h4>
                  <p>{{ rule.assessment_note || rule.explanation }}</p>
                  <template v-if="rule.conditions.evidence?.length">
                    <p v-for="(evidence, index) in rule.conditions.evidence" :key="index">
                      <a v-if="sourceUrl(evidence.url)" :href="sourceUrl(evidence.url)" target="_blank" rel="noopener noreferrer">{{ evidence.locator }}</a>
                      <span v-else>{{ evidence.locator }}</span>
                      <small v-if="evidence.verification_status !== 'verified_primary'">Нормативное основание требует проверки</small>
                    </p>
                  </template>
                  <p v-else>
                    {{ rule.citation }}
                    <a v-if="sourceUrl(rule.source_url)" :href="sourceUrl(rule.source_url)" target="_blank" rel="noopener noreferrer">{{ rule.source_title || 'Источник' }}</a>
                  </p>
                </div>
              </details>
            </article>
          </div>

        </details>
        <SystemState v-if="!ingredientGroups.length && !analysisLoading && !analysisError" kind="empty" message="Нет подтверждённых ингредиентов." />
        </template>

        <p v-else-if="!isProductMissing" class="composition__empty">
          Состав не определен
        </p>
        <IngredientCorrections :key="correctionEpoch" v-if="ocrRecord && !analysisLoading && (analysis || needsConfirmation || !hasCompositionData)"
          :request-id="correctionRequestId" :composition="correctionText" :tokens="correctionTokens"
          :fragments="analysis?.fragments"
          :unmatched="analysis?.unmatched ?? []" :uncertain="needsConfirmation || !hasCompositionData"
          @corrected="acceptCorrections" />
        <p v-if="correctionsSaved" class="correction-saved" role="status">Исправления сохранены: {{ correctionsSaved }}</p>
      </template>
    </main>
    <BottomSheet ref="ingredientSheet" v-if="quickIngredient" :title="quickIngredient.name" @close="quickIngredient = null">
      <p v-if="quickIngredient.code">{{ quickIngredient.code }}</p>
      <p v-if="quickIngredient.matchedBy === 'similarity'">Возможное совпадение. Сверьте с этикеткой.</p>
      <IngredientRules v-if="quickIngredient.rules.length" :rules="quickIngredient.rules" />
      <p v-else>В результате нет сведений об условиях применения.</p>
      <button type="button" @click="openFullIngredient">Полная карточка ингредиента</button>
    </BottomSheet>
  </section>
</template>

<style scoped>
.result-screen {
  min-height: calc(100dvh - 72px);
  background-color: var(--tc-canvas);
}

.result-header {
  position: sticky;
  top: 0;
  z-index: 20;
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr) 48px;
  align-items: center;
  gap: 8px;
  min-height: 56px;
  padding: 8px 16px;
  border-bottom: 1px solid var(--tc-subtle-border);
  background-color: var(--tc-card);
}

.result-header__button {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border: 0;
  border-radius: 8px;
  color: var(--tc-text);
  background: transparent;
  cursor: pointer;
}

.result-header__button svg {
  width: 22px;
  height: 22px;
  stroke-width: 2;
}

.result-header__title {
  overflow-wrap: anywhere;
  margin: 0;
  color: var(--tc-text);
  font-size: 18px;
  line-height: 1.2;
}

.result-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 18px 24px 24px;
}

.result-state {
  padding: 18px;
  border: 1px solid var(--tc-subtle-border);
  border-radius: 12px;
  color: var(--tc-secondary);
  background-color: var(--tc-card);
  text-align: center;
}

.result-state--error {
  color: var(--tc-restricted);
  border-color: var(--tc-restricted);
  background-color: var(--tc-card);
}

.product-card,
.risk-card,
.ocr-debug,
.ingredient-card,
.composition__empty {
  border: 1px solid var(--tc-subtle-border);
  border-radius: 12px;
  background-color: var(--tc-card);
}

.product-card {
  padding: 16px;
}

.product-card__title {
  margin: 0 0 8px;
  color: var(--tc-text);
  font: var(--tc-font-headline);
}

.product-card__meta {
  margin: 0;
  color: var(--tc-secondary);
  font-size: 12px;
  line-height: 1.4;
}

.ocr-debug {
  padding: 14px;
}

.ocr-debug__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.ocr-debug__title {
  margin: 0;
  color: var(--tc-text);
  font-size: 14px;
  line-height: 1.3;
}

.ocr-debug__status {
  max-width: 120px;
  padding: 5px 9px;
  border-radius: 999px;
  color: var(--tc-secondary);
  background-color: var(--tc-elevated);
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
  text-align: center;
}

.ocr-debug__meta {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin: 0 0 12px;
}

.ocr-debug__meta div {
  min-width: 0;
  padding: 10px;
  border-radius: 8px;
  background-color: var(--tc-canvas);
}

.ocr-debug__meta dt {
  margin: 0 0 4px;
  color: var(--tc-secondary);
  font-size: 11px;
}

.ocr-debug__meta dd {
  margin: 0;
  color: var(--tc-text);
  font-size: 13px;
  font-weight: 700;
}

.ocr-evidence {
  min-width: 0;
  padding: 0 var(--tc-space-16) var(--tc-space-12);
  border: 1px solid var(--tc-subtle-border);
  border-radius: var(--tc-radius-card);
  background: var(--tc-card);
  color: var(--tc-text);
}
.ocr-evidence > summary {
  font: var(--tc-font-headline);
  box-sizing: border-box;
}
.ocr-evidence__note {
  color: var(--tc-secondary);
  font: var(--tc-font-subhead);
}
.ocr-evidence__block {
  margin-top: var(--tc-space-16);
  overflow-wrap: anywhere;
}
.ocr-evidence__block h3 {
  margin: 0 0 var(--tc-space-8);
  font: var(--tc-font-headline);
}
.ocr-evidence__block p {
  margin: 0;
  padding: var(--tc-space-12);
  border-radius: var(--tc-radius-input);
  background: var(--tc-canvas);
  color: var(--tc-text);
  font: var(--tc-font-body);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.risk-card {
  padding: 18px 16px;
}

.risk-card--neutral {
  border-color: var(--tc-positive);
  background-color: var(--tc-card);
}

.risk-card--warning {
  border-color: var(--tc-caution);
  background-color: var(--tc-card);
}

.risk-card__title {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--tc-caution);
}

.risk-card--neutral .risk-card__title {
  color: var(--tc-positive);
}

.risk-card__title svg {
  flex: 0 0 auto;
  width: 18px;
  height: 18px;
  stroke-width: 2.2;
}

.risk-card__title h2 {
  margin: 0;
  font-size: 16px;
  line-height: 1.25;
}

.risk-card__text {
  margin: 14px 0;
  color: var(--tc-text);
  font-size: 14px;
  line-height: 1.55;
}

.risk-card__details {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 48px;
  border: 0;
  color: var(--tc-positive);
  background: transparent;
  font: inherit;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}

.risk-card__details svg {
  width: 16px;
  height: 16px;
  stroke-width: 2.2;
}

.scan-coverage {
  display: grid;
  gap: 5px;
  padding: 14px;
  border: 1px solid var(--tc-subtle-border);
  border-radius: 14px;
  background: var(--tc-card);
  font-size: 13px;
  line-height: 1.45;
  color: var(--tc-secondary);
}
.scan-coverage strong { color: var(--tc-text); font-size: 15px; }
.scan-coverage a { color: var(--tc-caution); font-weight: 600; }
.composition--possible > summary { color: var(--tc-caution); }
.composition {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.composition__title {
  margin: 0;
  color: var(--tc-text);
  font-size: 14px;
  line-height: 1.3;
}

.composition__list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.ingredient-card {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  min-height: 48px;
  padding: 10px 32px 10px 12px;
}

.ingredient-card__link { color: inherit; text-decoration: none; font: inherit; text-align: left; border: 0; background: transparent; padding: 0; min-height: 48px; cursor: pointer; }
.ingredient-card__link::after { content: ''; position: absolute; inset: 0; border-radius: 12px; }
.ingredient-card__link:focus-visible { outline: none; }
.ingredient-card__link:focus-visible::after { outline: 2px solid var(--tc-focus); outline-offset: 2px; }
.ingredient-card__link .ingredient-card__arrow { position: absolute; right: 10px; top: 16px; }
.ingredient-evidence { position: relative; z-index: 1; }

.ingredient-card__main {
  min-width: 0;
}

.ingredient-card__name {
  display: inline;
  margin: 0;
  color: var(--tc-text);
  font-size: 14px;
  line-height: 1.35;
}

.ingredient-card__code {
  margin-left: 6px;
  color: var(--tc-secondary);
  font-size: 11px;
  white-space: nowrap;
}

.ingredient-card__badge {
  max-width: 140px;
  padding: 5px 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.3;
  white-space: normal;
}

.ingredient-card__badge--neutral {
  color: var(--tc-secondary);
  background-color: var(--tc-elevated);
}

.ingredient-card__badge--warning {
  color: var(--tc-caution);
  background-color: var(--tc-card);
}

.ingredient-card__badge--avoid {
  color: var(--tc-restricted);
  background-color: var(--tc-card);
}

.ingredient-card__arrow {
  justify-self: end;
  width: 18px;
  height: 18px;
  color: var(--tc-secondary);
  stroke-width: 2.2;
}

.composition__empty {
  padding: 16px;
  color: var(--tc-secondary);
  font-size: 13px;
  line-height: 1.5;
}

@media (max-width: 360px) {
  .result-content {
    padding-right: 16px;
    padding-left: 16px;
  }

  .ingredient-card {
    grid-template-columns: minmax(0, 1fr) 24px;
  }

  .ingredient-card__badge {
    grid-column: 1 / -1;
    width: fit-content;
  }

  .ocr-debug__meta {
    grid-template-columns: 1fr;
  }
}
.ingredient-evidence { grid-column: 1 / -1; min-width: 0; font-size: 13px; line-height: 1.5; }
.ingredient-evidence[open] { max-height: 420px; overflow-y: auto; overscroll-behavior: contain; }
.ingredient-evidence summary { cursor: pointer; color: var(--tc-brand); padding: 8px 0; }
.ingredient-evidence__rule { border-top: 1px solid var(--tc-subtle-border); padding: 8px 0; }
.ingredient-evidence h4 { margin: 4px 0; font-size: 13px; }
.ingredient-evidence p { margin: 8px 0; }
.ingredient-evidence a { color: var(--tc-brand); }
.ingredient-evidence small { display: block; color: var(--tc-secondary); }
.ingredient-evidence, .product-card, .ingredient-card__name, .ocr-debug__meta dd { overflow-wrap: anywhere; }
.ingredient-card__badge--unknown { color: var(--tc-secondary); background: var(--tc-elevated); }
.risk-card--unknown { background: var(--tc-elevated); border-color: var(--tc-subtle-border); }
.risk-card--unknown .risk-card__title { color: var(--tc-secondary); }
.verdict-reasons { font-size: 13px; line-height: 1.5; overflow-wrap: anywhere; }
.result-content { max-width: 960px; margin-inline: auto; }
.result-header__button:disabled { opacity: .5; cursor: not-allowed; }
.ingredient-card__badge { border: 1px solid currentColor; }
.ingredient-card__badge--neutral { color: var(--tc-positive); }
.risk-card__details { color: var(--tc-brand); }
summary { min-height: 48px; padding-block: 12px; }
.composition--excluded > summary { font-weight: 700; }
.scan-coverage li, .ocr-evidence p { overflow-wrap: anywhere; }
.verdict-reasons h3, .scan-coverage h2 { font: var(--tc-font-headline); }
</style>

<style scoped>
.risk-card--avoid { border-color: var(--tc-restricted); background: var(--tc-card); }
.risk-card--avoid .risk-card__title { color: var(--tc-restricted); }
.risk-card__text { overflow-wrap: anywhere; }
.correction-saved { color: var(--tc-positive); font-size: 13px; }
.composition--excluded > summary { color: var(--tc-restricted); }
summary { cursor: pointer; }
.label-photo img { display: block; max-width: 100%; max-height: 480px; object-fit: contain; margin-top: 12px; }
</style>
