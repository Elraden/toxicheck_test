<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { RotateCcw, RotateCw } from 'lucide-vue-next';
import { prepareLabelImage } from '@/services/imageOrientation';
import { request } from '@/services/http';
import { ensureGuestSession } from '@/services/userSession';
import { getIngredient, type IngredientDetail } from '@/services/backendApi';
import { rulePresentation } from '@/services/ingredientPresentation';
import ResearchBarcode from '@/components/ResearchBarcode.vue';
import ResearchAnswers from '@/components/ResearchAnswers.vue';
import ResearchTimingSummary from '@/components/ResearchTimingSummary.vue';
import { researchWrite, photoUrl, fileData, duration, finalTimings, stageNames, type Answers, type Attempt, type ResearchRun } from '@/services/research';
import '@/research.css';

const route = useRoute(), router = useRouter();
const runId = computed(() => String(route.params.runId));
const run = ref<ResearchRun | null>(null), answers = ref<Answers>({}), external = ref('');
const busy = ref(false), saving = ref(false), error = ref(''), notice = ref('');
const barcodeBusy = ref(false);
const label = ref(''), skip = ref(false), selectedAttempt = ref('');
const photo = ref(''), selectedFile = ref(''), fileInput = ref<HTMLInputElement | null>(null), galleryInput = ref<HTMLInputElement | null>(null);
const preparingPhoto = ref(false);
let originalPhoto = '', rotation = 0, photoVersion = 0;
const photoId = ref<string | null>(null), attemptId = ref<string | null>(null), pendingTiming = ref<{ id: string; ms: number } | null>(null);
const now = ref(Date.now()), source = ref<'native_camera' | 'file'>('file');
const details = ref<Record<string, IngredientDetail>>({}), detailError = ref('');
let draftTimer: ReturnType<typeof setTimeout> | undefined;
let dirty = false, writing: Promise<void> | undefined;
const ticker = setInterval(() => { now.value = Date.now(); }, 1000);
const codes = computed(() => run.value?.exclusions.map(item => item.e_code) ?? []);
const active = computed(() => ['manual_active', 'app_active'].includes(run.value?.stage || ''));
const clock = computed(() => {
  const start = run.value?.stage === 'manual_active' ? run.value.manual_started_at : run.value?.app_started_at;
  return start ? duration(Math.max(0, now.value - Date.parse(start))) : '0 с';
});
const chosen = computed(() => run.value?.attempts.find(item => item.id === selectedAttempt.value));
const labelingPhotos = computed(() => {
  const photos=run.value?.photos||[];
  const accepted=run.value?.attempts.find(a=>a.id===run.value?.selected_attempt_id)||run.value?.attempts.at(-1);
  return accepted ? photos.filter(p=>p.id===accepted.photo_id) : photos.slice(-1);
});
const ocrProcessing = computed(() => run.value?.attempts.some(a=>a.status==='processing'));
const answered = computed(() => codes.value.every(code => answers.value[code]));
const searchPending = computed(() => run.value?.stage === 'app_ready' && run.value.scenario === 'comparison' && !run.value.manual_skipped && run.value.external_search_used == null);
const step = computed(() => {
  const stage = run.value?.stage || '';
  if(searchPending.value)return 'Дополнительный вопрос · Ручная проверка';
  if(run.value?.barcode_required)return stage.startsWith('manual')?'Шаг 1 из 4 · Самостоятельная проверка':stage.startsWith('app')?'Шаг 2 из 4 · Проверка OCR':stage.startsWith('barcode')?'Шаг 3 из 4 · Проверка штрихкода':'Шаг 4 из 4 · Разметка состава';
  return stage.startsWith('manual') ? 'Шаг 1 из 3 · Самостоятельная проверка' : stage.startsWith('app') ?
    (run.value?.scenario === 'comparison' ? 'Шаг 2 из 3 · Проверка ToxiCheck' : 'Шаг 1 из 2 · Проверка OCR') : 'Разметка состава';
});

async function load() {
  busy.value = true; error.value = ''; clearTimeout(draftTimer);
  try {
    await ensureGuestSession();
    const value = await request<ResearchRun>(`/research/runs/${runId.value}`);
    run.value = value;
    answers.value = { ...(value.stage === 'manual_active' ? value.manual_answers : {}) };
    external.value = value.external_search_used == null ? '' : String(value.external_search_used);
    selectedAttempt.value = value.stage==='app_active' ? value.attempts.at(-1)?.id || '' : value.selected_attempt_id || value.attempts.at(-1)?.id || '';
    label.value = value.user_label_text || '';
    dirty = false;
  } catch (e) { error.value = e instanceof Error ? e.message : 'Не удалось открыть проверку'; }
  finally { busy.value = false; }
}
function queueDraft(value?: Answers) {
  if (value) answers.value = value;
  dirty = true; notice.value = 'Есть несохранённые ответы';
  clearTimeout(draftTimer);
  draftTimer = setTimeout(() => { void saveDraft(); }, 650);
}
function saveDraft(): Promise<void> {
  if (writing) return writing;
  writing = (async () => {
    if (!run.value || run.value.stage !== 'manual_active') return;
    saving.value = true;
    try {
      while (dirty) {
        dirty = false;
        const current: ResearchRun | null = run.value;
        if (!current || current.stage !== 'manual_active') return;
        const result: ResearchRun = await researchWrite<ResearchRun>(`/runs/${runId.value}/stage`, {
          revision: current.revision, action: 'save_manual',
          answers: { ...answers.value }
        });
        run.value = result;
      }
      notice.value = 'Ответы сохранены';
    } catch (e) { dirty = true; error.value = e instanceof Error ? e.message : 'Ответы не сохранены'; }
    finally { saving.value = false; }
  })().finally(() => { writing = undefined; });
  return writing;
}
async function stage(action: string): Promise<boolean> {
  if (!run.value || busy.value) return false;
  if (action.startsWith('skip_') && !window.confirm('Пропустить этот этап? Его время не будет измерено.')) return false;
  busy.value = true; error.value = ''; clearTimeout(draftTimer);
  try {
    // The final Manual request saves the current answers and stops the timer
    // atomically; do not make a redundant draft request before it.
    if (action === 'finish_manual') {
      if (writing) await writing;
    } else if (active.value && dirty) await saveDraft();
    else if (writing) await writing;
    if (dirty && action !== 'abort' && action !== 'finish_manual') throw new Error('Сначала сохраните ответы или загрузите актуальные данные.');
    run.value = await researchWrite<ResearchRun>(`/runs/${runId.value}/stage`, {
      revision: run.value.revision, action,
      ...(run.value.stage === 'manual_active' ? { answers: answers.value } : {}),
      ...(action === 'save_external_search' ? { external_search_used: external.value === 'true' } : {}),
      selected_attempt_id: selectedAttempt.value || null,
      ...(action==='finish_barcode' ? {selected_barcode_attempt_id:run.value.barcode_attempts?.at(-1)?.id||null} : {}),
      user_label_text: label.value, skip_label: skip.value,
      reason: action === 'abort' ? 'Участник завершил проверку досрочно' : ''
    });
    answers.value = { ...(run.value.stage === 'manual_active' ? run.value.manual_answers : {}) };
    dirty = false;
    external.value = run.value.external_search_used == null ? '' : String(run.value.external_search_used);
    notice.value = '';
    if (['completed','aborted'].includes(run.value.stage) && run.value.enrollment_id) {
      await router.replace({name:'research-tasks',params:{enrollmentId:run.value.enrollment_id}});
      window.scrollTo({top:0});
    } else if(action !== 'start_barcode') window.scrollTo({ top: 0, behavior: 'smooth' });
    return true;
  } catch (e) { error.value = e instanceof Error ? e.message : 'Не удалось сохранить этап'; return false; }
  finally { busy.value = false; }
}
async function beginBarcode(): Promise<boolean> {
  if(run.value?.stage === 'barcode_active')return true;
  return run.value?.stage === 'barcode_ready' ? stage('start_barcode') : false;
}
async function selectFile(event: Event, captureSource: 'native_camera' | 'file') {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (!file || busy.value || pendingTiming.value || preparingPhoto.value || ocrProcessing.value) return;
  const version = ++photoVersion;
  preparingPhoto.value = true; error.value = '';
  try {
    const image = await fileData(file);
    const prepared = await prepareLabelImage(image, 0);
    if (version !== photoVersion) return;
    originalPhoto = image; rotation = 0;
    photo.value = prepared; selectedFile.value = file.name; source.value = captureSource;
    photoId.value = null; attemptId.value = null; selectedAttempt.value=''; notice.value='';
  } catch (e) { if(version === photoVersion) error.value = e instanceof Error ? e.message : 'Не удалось открыть фото'; }
  finally { if(version === photoVersion) preparingPhoto.value = false; }
}
async function rotatePhoto(turns: number) {
  if (!originalPhoto || busy.value || pendingTiming.value || preparingPhoto.value || ocrProcessing.value) return;
  const version = ++photoVersion, nextRotation = rotation + turns;
  preparingPhoto.value = true; error.value = '';
  try {
    const image = await prepareLabelImage(originalPhoto, nextRotation);
    if (version !== photoVersion) return;
    rotation = nextRotation; photo.value = image;
    photoId.value = null; attemptId.value = null; selectedAttempt.value=''; notice.value='';
  } catch (e) { if(version === photoVersion) error.value = e instanceof Error ? e.message : 'Не удалось повернуть фото'; }
  finally { if(version === photoVersion) preparingPhoto.value = false; }
}
function camera() { fileInput.value?.click(); }
async function restart() {
  if (!run.value?.enrollment_id || busy.value || !window.confirm('Пройти задание заново? Предыдущие результаты и оценка будут заменены.')) return;
  busy.value = true; error.value = '';
  try {
    const result = await researchWrite<{enrollment_id:string}>(`/runs/${runId.value}/restart`);
    await router.replace({name:'research-tasks',params:{enrollmentId:result.enrollment_id}});
    window.scrollTo({top:0});
  } catch(e) { error.value = e instanceof Error ? e.message : 'Не удалось перезапустить задание'; }
  finally { busy.value = false; }
}
async function sendTiming() {
  if (!pendingTiming.value) return;
  await researchWrite(`/runs/${runId.value}/attempts/${pendingTiming.value.id}/displayed`, { app_e2e_ms: pendingTiming.value.ms });
  const item = run.value?.attempts.find(item => item.id === pendingTiming.value!.id);
  if (item) { item.displayed_at = new Date().toISOString(); item.app_e2e_ms = pendingTiming.value.ms; }
  pendingTiming.value = null;
}
async function retryTiming() {
  busy.value = true; error.value = '';
  try { await sendTiming(); } catch (e) { error.value = e instanceof Error ? e.message : 'Не удалось сохранить замер'; }
  finally { busy.value = false; }
}
async function analyze() {
  if (!run.value || !photo.value || busy.value || preparingPhoto.value || pendingTiming.value || ocrProcessing.value) return;
  busy.value = true; error.value = '';
  // Authorize before the measurement. Then count upload, processing and result rendering.
  try {
    clearTimeout(draftTimer);
    if (dirty) await saveDraft();
    else if (writing) await writing;
    if (dirty) throw new Error('Сначала сохраните ответы перед анализом.');
    await ensureGuestSession();
    const freshAttempt = !attemptId.value;
    selectedAttempt.value=''; notice.value='';
    const start = performance.now();
    photoId.value ||= crypto.randomUUID();
    // Preserve the actual source for independent ground truth, including after rotation.
    await researchWrite(`/runs/${runId.value}/photos`, { id: photoId.value, image_base64: originalPhoto });
    attemptId.value ||= crypto.randomUUID();
    const result = await researchWrite<Attempt>(`/runs/${runId.value}/attempts`, {
      id: attemptId.value, photo_id: photoId.value, capture_source: source.value,
      prepared_image_base64: photo.value, rotation_quarter_turns: ((rotation % 4) + 4) % 4
    });
    const position = run.value.attempts.findIndex(item => item.id === result.id);
    if (position >= 0) run.value.attempts[position] = result; else run.value.attempts.push(result);
    selectedAttempt.value = result.id;
    await nextTick();
    await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())));
    if(result.status !== 'processing')attemptId.value = null;
    if (freshAttempt && result.status !== 'processing' && result.displayed_at === null) {
      pendingTiming.value = { id: result.id, ms: Math.round(performance.now() - start) };
      await sendTiming();
    }
    notice.value = result.status==='success' && result.result?.analysis ? 'Изучите состав и персональные предупреждения. При завершении будет принят этот результат.' : 'Не получен готовый результат. Можно повторить анализ или завершить проверку с ошибкой.';
  } catch (e) { error.value = e instanceof Error ? e.message : 'Не удалось выполнить анализ. Загрузите состояние проверки перед повтором.'; }
  finally { busy.value = false; }
}
async function recover(attempt: Attempt) {
  busy.value = true; error.value = '';
  try { run.value = await researchWrite<ResearchRun>(`/runs/${runId.value}/attempts/${attempt.id}/recover`); selectedAttempt.value=run.value.attempts.at(-1)?.id||''; }
  catch (e) { error.value = e instanceof Error ? e.message : 'Не удалось восстановить'; }
  finally { busy.value = false; }
}
async function ingredient(id: string) {
  if (details.value[id]) return;
  try { details.value[id] = await getIngredient(id); }
  catch { detailError.value = 'Не удалось загрузить описание ингредиента. Попробуйте раскрыть карточку снова.'; }
}
watch(runId, () => {
  photoVersion++; originalPhoto = ''; rotation = 0; photo.value = ''; selectedFile.value = '';
  photoId.value = null; attemptId.value = null; pendingTiming.value = null; preparingPhoto.value = false;
  void load();
}, { immediate: true });
onBeforeUnmount(() => { photoVersion++; clearInterval(ticker); clearTimeout(draftTimer); });
</script>
<template>
  <section class="research-shell">
    <header class="research-heading"><RouterLink :to="{ name: 'research' }">← Мои исследования</RouterLink><span v-if="run" class="research-tag">{{ stageNames[run.stage] }}</span></header>
    <p v-if="error" class="research-error" role="alert">{{ error }}<span class="research-actions"><button :disabled="busy" @click="load">Загрузить сохранённое</button><button v-if="dirty" :disabled="busy || saving" @click="saveDraft">Сохранить ответы</button><button v-if="pendingTiming" :disabled="busy" @click="retryTiming">Повторить сохранение замера</button></span></p>
    <p v-if="busy" role="status">Выполняем запрос…</p>
    <template v-if="run">
      <h1>{{ step }}</h1>
      <p v-if="run.participant_number">Участник P-{{String(run.participant_number).padStart(6,'0')}}</p>
      <RouterLink v-if="run.enrollment_id" :to="{name:'research-tasks',params:{enrollmentId:run.enrollment_id}}">Мои задания и прогресс</RouterLink>
      <template v-if="run.stage==='barcode_ready'||run.stage==='barcode_active'">
        <p v-if="run.stage==='barcode_ready'">Теперь отдельно проверьте штрихкод того же товара. Таймер начнётся при нажатии «Начать сканирование штрихкода».</p>
        <p v-if="run.stage==='barcode_active'&&run.barcode_started_at" class="research-timer">Время этапа: {{duration(Math.max(0,now-Date.parse(run.barcode_started_at)))}}</p>
        <ResearchBarcode :run-id="run.id" :attempts="run.barcode_attempts||[]" :begin="beginBarcode" @updated="load" @busy-change="barcodeBusy=$event" />
        <button v-if="run.stage==='barcode_ready'" :disabled="busy||barcodeBusy" @click="stage('skip_barcode')">Пропустить проверку штрихкода</button>
        <button v-if="run.stage==='barcode_active'" class="research-primary" :disabled="busy||barcodeBusy||!run.barcode_attempts?.length||run.barcode_attempts.some(a=>['scanning','lookup'].includes(a.status))||(run.barcode_attempts.at(-1)?.status==='success'&&!run.barcode_attempts.at(-1)?.displayed_at)" @click="stage('finish_barcode')">Завершить Barcode и перейти к разметке</button>
      </template>
      <p v-if="active" class="research-timer">Время задания: {{ clock }}</p>
      <p class="muted" v-if="active">Таймер продолжает идти при поиске в интернете и переходе в другую вкладку. Точное время фиксируется при завершении на сервере.</p>
      <section v-if="searchPending" class="research-card research-form">
        <p>Ручная проверка завершена. Время зафиксировано: {{ duration(run.manual_duration_ms) }}.</p>
        <label>Использовали поиск в интернете или дополнительные справочные источники?<select v-model="external" :disabled="busy"><option value="">Выберите ответ</option><option value="false">Нет</option><option value="true">Да</option></select></label>
        <button class="research-primary" :disabled="busy || !external" @click="stage('save_external_search')">Сохранить ответ и продолжить</button>
      </section>
      <div v-if="run.stage === 'manual_ready' || (run.stage === 'app_ready' && !searchPending)" class="research-card">
        <p class="research-prewrap">{{ run.instruction }}</p>
        <p>Ваши нежелательные E-добавки: <strong>{{ codes.join(', ') || 'Не выбраны' }}</strong></p>
        <template v-if="run.stage === 'manual_ready'">
          <p>Изучите полный состав на упаковке. Обратите внимание на незнакомые ингредиенты и определите, присутствуют ли выбранные E-добавки, в том числе под альтернативными названиями.</p>
          <p>При необходимости используйте поиск в интернете и справочники. Не используйте автоматические анализаторы состава.</p>
          <button class="research-primary" :disabled="busy" @click="stage('start_manual')">Начать ручную проверку</button>
          <button :disabled="busy" @click="stage('skip_manual')">Пропустить ручную проверку</button>
        </template>
        <template v-else><p>Теперь проверьте {{ run.scenario === 'comparison' ? 'тот же продукт' : 'продукт' }} через ToxiCheck. После распознавания изучите полный результат, включая ингредиенты и предупреждения.</p><button class="research-primary" :disabled="busy" @click="stage('start_app')">Начать проверку ToxiCheck</button><button :disabled="busy" @click="stage('skip_app')">Пропустить проверку OCR</button></template>
      </div>
      <section v-if="run.stage === 'app_active'" class="research-card">
        <h2>Фото полного состава</h2><p>Снимите этикетку целиком и убедитесь, что текст читается. Снимок сохранится для проверки командой.</p>
        <div class="research-actions">
          <button :disabled="busy || preparingPhoto || !!pendingTiming || ocrProcessing" @click="camera">{{photo?'Переснять фото':'Сфотографировать'}}</button>
          <button :disabled="busy || preparingPhoto || !!pendingTiming || ocrProcessing" @click="galleryInput?.click()">{{photo?'Заменить фото':'Выбрать фото'}}</button>
        </div>
        <input ref="galleryInput" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="selectFile($event,'file')">
        <input ref="fileInput" type="file" accept="image/*" capture="environment" hidden @change="selectFile($event,'native_camera')">
        <img v-if="photo" :src="photo" class="research-photo" :alt="selectedFile">
        <img v-else-if="chosen?.photo_id" :src="photoUrl(run.id,chosen.photo_id)" class="research-photo" alt="Фото текущего результата">
        <p v-if="preparingPhoto" role="status">Подготавливаем фото…</p>
        <div v-if="photo" class="research-actions" role="group" aria-label="Поворот фото">
          <button type="button" :disabled="busy || preparingPhoto || !!pendingTiming || ocrProcessing" aria-label="Повернуть влево" title="Повернуть влево" @click="rotatePhoto(-1)"><RotateCcw :size="22" /></button>
          <button type="button" :disabled="busy || preparingPhoto || !!pendingTiming || ocrProcessing" aria-label="Повернуть вправо" title="Повернуть вправо" @click="rotatePhoto(1)"><RotateCw :size="22" /></button>
        </div>
        <button v-if="photo" class="research-primary" :disabled="busy || preparingPhoto || !!pendingTiming || ocrProcessing" @click="analyze">Распознать состав</button>
        <div v-if="chosen" class="research-form">
          <h2>Текущий результат OCR</h2>
          <template v-if="chosen">
            <p v-if="chosen.status==='success' && chosen.result?.analysis" class="research-note" role="status">App E2E: {{duration(chosen.app_e2e_ms ?? (pendingTiming?.id===chosen.id ? pendingTiming.ms : null))}}</p>
            <p v-if="chosen.error" class="research-note">{{ chosen.error }}</p>
            <button v-if="!chosen.displayed_at && !pendingTiming" :disabled="busy" @click="recover(chosen)">{{ chosen.status === 'processing' ? 'Прервать зависшую попытку' : 'Продолжить с сохранённым результатом' }}</button>
            <p v-if="chosen.status === 'processing'" class="muted">После потери связи обновите состояние. Если обработка не завершилась, прервите попытку перед повтором.</p>
            <template v-if="chosen.status==='success' && chosen.result?.analysis">
              <h2>{{ chosen.result.analysis.verdict.title }}</h2><p>{{ chosen.result.analysis.verdict.description }}</p>
              <p v-if="chosen.result.matched_restrictions.length" class="research-error">Найдены ингредиенты из ваших исключений: {{ chosen.result.matched_restrictions.join(', ') }}</p>
              <details v-for="item in chosen.result.analysis.matched" :key="`${item.ingredient_id}-${item.raw_text}`" @toggle="($event.target as HTMLDetailsElement).open && ingredient(item.ingredient_id)">
                <summary><strong>{{ item.code }} {{ item.name }}</strong> — {{ item.raw_text }}</summary>
                <p v-if="details[item.ingredient_id]">{{ details[item.ingredient_id]!.full_description || details[item.ingredient_id]!.description }}</p>
                <p v-for="rule in item.rules" :key="rule.id"><strong>{{ rulePresentation(rule).title }}.</strong> {{ rulePresentation(rule).summary }}</p>
              </details>
              <p v-if="detailError" class="research-error">{{ detailError }}</p>
              <p v-if="chosen.result.analysis.unmatched.length">Не удалось определить: {{ chosen.result.analysis.unmatched.join(', ') }}</p>
            </template>
            <details v-if="chosen.result?.raw_ingredient_text"><summary>Распознанный текст</summary><p class="research-prewrap">{{ chosen.result.raw_ingredient_text }}</p></details>
          </template>
        </div>
      </section>
      <section v-if="run.stage === 'manual_active'" class="research-card">
        <h2>Какие добавки присутствуют?</h2><p>Учитывайте альтернативные названия. Завершайте проверку после изучения всего состава.</p>
        <ResearchAnswers :codes="codes" :model-value="answers" :disabled="busy" @update:model-value="queueDraft" />
        <p class="muted" role="status">{{ saving ? 'Сохраняем ответы…' : notice }}</p>
        <button class="research-primary" :disabled="busy || !answered" @click="stage('finish_manual')">Завершить проверку и остановить таймер</button>
      </section>
      <section v-if="run.stage === 'app_active'" class="research-card">
        <p>Изучите результат анализа, включая персональные предупреждения. Повторно вводить ответы по E-добавкам не нужно. Если анализ не удался, можно повторить попытку или завершить проверку с сохранением ошибки.</p>
        <p class="muted" role="status">{{ notice }}</p>
        <button class="research-primary" :disabled="busy || preparingPhoto || ocrProcessing || !chosen?.displayed_at || chosen?.status === 'processing' || !!pendingTiming" @click="stage('finish_app')">{{chosen && chosen.status!=='success' ? 'Завершить с ошибкой и остановить таймер' : 'Завершить проверку и остановить таймер'}}</button>
      </section>
      <form v-if="run.stage === 'labeling'" class="research-card research-form" @submit.prevent="stage('annotate')">
        <h2>Перенесите состав с этикетки</h2><p>Таймеры остановлены. Введите состав так, как он указан производителем: не заменяйте названия E-кодами и не исправляйте формулировки.</p>
        <p>Разметка необязательна. Результаты предыдущих этапов уже сохранены.</p>
        <a v-for="item in labelingPhotos" :key="item.id" :href="photoUrl(run.id, item.id)" target="_blank" rel="noopener"><img class="research-photo" :src="photoUrl(run.id, item.id)" alt="Исходная этикетка — открыть крупнее"></a>
        <label>Полный состав<textarea v-model="label" maxlength="30000" :disabled="skip || busy" :required="!skip" placeholder="Введите текст с оригинальной этикетки"></textarea></label>
        <label class="research-check"><input v-model="skip" type="checkbox" :disabled="busy">Пропустить разметку</label>
        <button class="research-primary" :disabled="busy">Сохранить и завершить исследование</button>
      </form>
      <section v-if="['completed','aborted'].includes(run.stage)" class="research-card"><h2>{{ run.stage === 'completed' ? 'Спасибо за участие!' : 'Проверка прервана' }}</h2><p>Сохранённые этапы доступны команде исследования.</p><ResearchTimingSummary v-if="run.stage==='completed'&&!run.enrollment_id" :timings="finalTimings(run)" /><p v-else-if="run.stage==='aborted'">Ручная проверка: {{ duration(run.manual_duration_ms) }}. ToxiCheck: {{ duration(run.app_duration_ms) }}.</p><p v-else>Итоговые замеры доступны в списке заданий после оценки удовлетворённости.</p><div class="research-actions"><button v-if="run.enrollment_id" :disabled="busy" @click="restart">Пройти заново</button><RouterLink :to="run.enrollment_id?{name:'research-tasks',params:{enrollmentId:run.enrollment_id}}:{name:'research'}">К заданиям и итоговой оценке →</RouterLink></div></section>
      <details v-else class="research-card"><summary>Завершить участие досрочно</summary><p>Уже сохранённые данные останутся в исследовании. Проверка будет отмечена как прерванная.</p><button class="research-danger" :disabled="busy" @click="stage('abort')">Прервать эту проверку</button></details>
    </template>
  </section>
</template>
