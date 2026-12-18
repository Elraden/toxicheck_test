<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { apiBaseUrl, request } from '@/services/http';
import { refreshSession } from '@/services/userSession';
import { researchWrite, photoUrl, duration, stageNames, validationNames, answerNames, attemptNames,
  type Study, type RunSummary, type ResearchRun, type Validation, type Answers } from '@/services/research';
import '@/research.css';
import ResearchAssignmentsAdmin from '@/components/ResearchAssignmentsAdmin.vue';
import ResearchAnswers from '@/components/ResearchAnswers.vue';

const router = useRouter();
const authorized = ref(false), busy = ref(false), error = ref(''), message = ref('');
const studies = ref<Study[]>([]), rows = ref<RunSummary[]>([]), total = ref(0), offset = ref(0);
const navigationIds = ref<string[]>([]), appliedFilter = ref('');
const navigationIndex = computed(() => navigationIds.value.indexOf(detail.value?.id ?? ''));
const studyId = ref(''), participantId = ref(''), caseId = ref(''), stage = ref(''), validationStatus = ref(''), since = ref(''), until = ref(''), errorsOnly = ref(false);
const editing = ref<string|null>(null), editTitle = ref(''), editInstruction = ref(''), editProtocol = ref('');
const assignmentsVersion = ref(0);
const title = ref(''), scenario = ref('comparison'), protocol = ref('2');
const instruction = ref('Изучите полный состав продукта. Обратите внимание на E-добавки и незнакомые ингредиенты. Определите, присутствуют ли E-добавки из ваших исключений, в том числе под альтернативными названиями.');
const detail = ref<ResearchRun | null>(null), reveal = ref(false), linkCase = ref('');
const review = ref<Validation | null>(null), codes = ref(''), includePhotos = ref(false);
const personalAnswers = ref<Answers>({});
const fullCodes = ref(''), savedFullCodes = ref('');
const fullCodesDirty = computed(() => fullCodes.value !== savedFullCodes.value);
function resetFullCodes(validation?: Validation) {
  const values = validation?.legacy_ground_truth_e_codes
    ?? (validation?.personal_e_answers == null ? validation?.ground_truth_e_codes : []) ?? [];
  fullCodes.value = savedFullCodes.value = values.join(', ');
}
function parseFullCodes() {
  return fullCodes.value.split(/[,;\n]+/).map(x => x.trim()).filter(Boolean);
}
const hasUnsavedChanges = computed(() => {
  const saved = detail.value?.validation;
  const draft = review.value;
  return !!detail.value && (linkCase.value !== detail.value.case_id || (!!saved && !!draft && (
    draft.verified_label_text !== saved.verified_label_text || draft.comment !== saved.comment
    || (personalValidation.value
      ? fullCodesDirty.value || personalCodes.value.some(code => personalAnswers.value[code] !== saved.personal_e_answers?.[code])
      : draft.status !== saved.status || codes.value !== saved.ground_truth_e_codes.join(', '))
  )));
});
function canLeaveRun() {
  return !hasUnsavedChanges.value || window.confirm('Есть несохранённые изменения. Перейти без сохранения?');
}
const personalValidation = computed(() => detail.value?.scenario === 'comparison');
const personalCodes = computed(() => [...new Set(detail.value?.exclusions.map(item => item.e_code) ?? [])]);
const answeredCount = computed(() => personalCodes.value.filter(code => !!personalAnswers.value[code]).length);
const allAnswered = computed(() => personalCodes.value.length > 0 && answeredCount.value === personalCodes.value.length);
const proposedStatus = computed(() => !allAnswered.value ? 'unreviewed'
  : personalCodes.value.some(code => personalAnswers.value[code] === 'unknown') ? 'clarification' : 'confirmed');
const legacyReview = computed(() => personalValidation.value && review.value && review.value.personal_e_answers == null
  && (review.value.status !== 'unreviewed' || review.value.ground_truth_e_codes.length > 0 || !!review.value.legacy_ground_truth_e_codes?.length));
const canSaveReview = computed(() => !personalValidation.value || (allAnswered.value
  && ['completed', 'aborted'].includes(detail.value?.stage ?? '')
  && (!!detail.value?.photos.length || personalCodes.value.every(code => personalAnswers.value[code] === 'unknown'))));
const filterQuery = computed(() => {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries({ study_id: studyId.value, case_id: caseId.value,
    stage: stage.value, validation: validationStatus.value })) if (value) params.set(key, value);
  if(participantId.value){
    const number=participantId.value.match(/^(?:P-)?(\d+)$/i);
    params.set(number?'participant_number':'participant_id',number?String(Number(number[1])):participantId.value);
  }
  if (since.value) params.set('since', new Date(since.value).toISOString());
  if (until.value) params.set('until', new Date(`${until.value}T23:59:59.999`).toISOString());
  if (errorsOnly.value) params.set('errors', 'true');
  return params;
});
const originalAnswers = computed(() => detail.value?.exclusions.map(item => ({ code: item.e_code,
  manual: detail.value?.manual_answers?.[item.e_code], app: detail.value?.app_answers?.[item.e_code] })) ?? []);

async function task(fn: () => Promise<void>) {
  if (busy.value) return;
  busy.value = true; error.value = ''; message.value = '';
  try { await fn(); } catch (e) { error.value = e instanceof Error ? e.message : 'Не удалось выполнить запрос'; }
  finally { busy.value = false; }
}
function fetchRows(query: string, start: number, limit: number) {
  const params = new URLSearchParams(query);
  params.set('offset', String(start)); params.set('limit', String(limit));
  return request<{ items: RunSummary[]; total: number }>(`/admin/research/runs?${params}`);
}
async function loadRows(reset = true) {
  const query = reset ? filterQuery.value.toString() : appliedFilter.value;
  let start = reset ? 0 : offset.value;
  let page = await fetchRows(query, start, 30);
  if (start > 0 && start >= page.total) {
    start = Math.floor(Math.max(0, page.total - 1) / 30) * 30;
    page = await fetchRows(query, start, 30);
  }
  appliedFilter.value = query; offset.value = start;
  rows.value = page.items; total.value = page.total;
}
// Freeze the filtered order before reviewing so saving a run cannot shift or skip its neighbours.
async function snapshotNavigation(id: string) {
  const visible = rows.value.map(row => row.id);
  if (offset.value === 0 && total.value <= visible.length) return visible;
  const ids: string[] = [];
  for (let start = 0, count = total.value; start < count; start += 100) {
    const page = await fetchRows(appliedFilter.value, start, 100);
    ids.push(...page.items.map(row => row.id));
    count = page.total;
    if (!page.items.length) break;
  }
  return ids.includes(id) ? [...new Set(ids)] : visible;
}
async function navigateRun(delta: number) {
  if (busy.value || navigationIndex.value < 0) return;
  const id = navigationIds.value[navigationIndex.value + delta];
  if (id && canLeaveRun()) await openRun(id);
}
async function backToRuns() {
  if (busy.value || !canLeaveRun()) return;
  await task(async () => {
    await loadRows(false);
    detail.value = null;
    navigationIds.value = [];
  });
}
async function initialize() {
  await task(async () => {
    const state = await refreshSession();
    if (!state.admin) return;
    await request('/admin/me'); authorized.value = true;
    studies.value = await request<Study[]>('/admin/research/studies');
    await loadRows();
  });
}
async function createStudy() {
  await task(async () => {
    await researchWrite('/studies', { title: title.value, instruction: instruction.value, scenario: scenario.value, protocol_version: protocol.value }, true);
    studies.value = await request<Study[]>('/admin/research/studies'); title.value = '';
    message.value = 'Исследование создано закрытым. Проверьте инструкцию и откройте участие.';
  });
}
function beginEdit(item: Study) {
  editing.value = item.id; editTitle.value = item.title;
  editInstruction.value = item.instruction; editProtocol.value = item.protocol_version;
}
async function saveStudy(item: Study) {
  await task(async () => {
    await researchWrite('/studies/' + item.id, {title: editTitle.value, instruction: editInstruction.value,
      protocol_version: editProtocol.value}, true, 'PUT');
    editing.value = null;
    studies.value = await request<Study[]>('/admin/research/studies');
    assignmentsVersion.value++;
    await loadRows(false);
    message.value = 'Изменения сохранены. Новые проверки получат обновлённую инструкцию и версию протокола.';
  });
}
async function toggleStudy(item: Study) {
  await task(async () => {
    await researchWrite(`/studies/${item.id}/state`, { is_open: !item.is_open }, true, 'PUT');
    item.is_open = !item.is_open;
  });
}
async function openRun(id: string, showResults = false) {
  await task(async () => {
    const preserveDraft = showResults && detail.value?.id === id;
    const navigation = detail.value ? navigationIds.value : await snapshotNavigation(id);
    const value = await request<ResearchRun>(`/admin/research/runs/${id}?reveal=${showResults}`);
    navigationIds.value = navigation;
    detail.value = value; reveal.value = showResults;
    if (!preserveDraft) {
      review.value = value.validation ? { ...value.validation } : null;
      codes.value = value.scenario === 'comparison' ? '' : value.validation?.ground_truth_e_codes.join(', ') || '';
      personalAnswers.value = { ...value.validation?.personal_e_answers };
      resetFullCodes(value.validation);
      linkCase.value = value.case_id;
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
}
async function saveReview() {
  if (!detail.value || !review.value || !canSaveReview.value) return;
  await task(async () => {
    const data = await researchWrite<ResearchRun>(`/runs/${detail.value!.id}/validation`, {
      revision: review.value!.revision, verified_label_text: review.value!.verified_label_text, comment: review.value!.comment,
      ...(personalValidation.value ? { personal_e_answers: { ...personalAnswers.value },
        ...(fullCodesDirty.value ? { full_ground_truth_e_codes: parseFullCodes() } : {}) } : {
        status: review.value!.status, ground_truth_e_codes: codes.value.split(/[,;\n]+/).map(x => x.trim()).filter(Boolean)
      })
    }, true, 'PUT');
    detail.value = data; review.value = { ...data.validation! }; reveal.value = false;
    codes.value = personalValidation.value ? '' : data.validation!.ground_truth_e_codes.join(', ');
    personalAnswers.value = { ...data.validation!.personal_e_answers };
    resetFullCodes(data.validation);
    message.value = 'Эталон сохранён. Действие записано в журнал.';
  });
}
async function saveFullCodes() {
  if (!detail.value || !review.value || !personalValidation.value || !fullCodesDirty.value) return;
  await task(async () => {
    const data = await researchWrite<ResearchRun>(`/runs/${detail.value!.id}/validation`, {
      revision: review.value!.revision, full_ground_truth_e_codes: parseFullCodes()
    }, true, 'PUT');
    // Keep unsaved personal answers, text and comment when only the optional list is saved.
    const { verified_label_text, comment } = review.value!;
    detail.value = data; review.value = { ...data.validation!, verified_label_text, comment }; reveal.value = false;
    resetFullCodes(data.validation);
    message.value = 'Дополнительный список E-кодов сохранён.';
  });
}
async function exportData() {
  await task(async () => {
    const params = new URLSearchParams(filterQuery.value); params.set('include_photos', String(includePhotos.value));
    const response = await fetch(`${apiBaseUrl}/admin/research/export?${params}`, { credentials: 'include', cache: 'no-store' });
    if (!response.ok) { const data = await response.json().catch(() => null); throw new Error(data?.detail || 'Выгрузка не выполнена'); }
    const url = URL.createObjectURL(await response.blob());
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'toxicheck-research.zip'; anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  });
}
function shareLink(id: string) { return new URL(router.resolve({ name: 'research', query: { study: id } }).href, window.location.origin).href; }
async function link() {
  if (!detail.value) return;
  await task(async () => {
    await researchWrite(`/runs/${detail.value!.id}/case`, { case_id: linkCase.value }, true, 'PUT');
    detail.value!.case_id = linkCase.value; message.value = 'Связь с этикеткой обновлена.';
  });
}
onMounted(initialize);
</script>
<template>
  <section class="research-shell">
    <header class="research-heading"><RouterLink to="/app/admin">← Админ-режим</RouterLink><span class="research-tag">Кабинет исследователя</span></header>
    <h1>Исследования ToxiCheck</h1>
    <p v-if="busy" role="status">Выполняем запрос…</p><p v-if="error" role="alert" class="research-error">{{ error }}</p><p v-if="message" role="status" class="research-note">{{ message }}</p>
    <p v-if="!authorized && !busy">Для просмотра нужен <RouterLink to="/app/admin">вход администратора</RouterLink>. <button @click="initialize">Проверить доступ</button></p>
    <template v-if="authorized">
      <ResearchAssignmentsAdmin v-if="!detail" :key="assignmentsVersion" :studies="studies" />
      <template v-if="detail">
        <button :disabled="busy" @click="backToRuns">← К списку проверок</button>
        <nav class="research-actions" aria-label="Навигация по проверкам">
          <button type="button" :disabled="busy || navigationIndex <= 0" @click="navigateRun(-1)">← Предыдущая</button>
          <span aria-live="polite">{{ navigationIndex + 1 }} / {{ navigationIds.length }}</span>
          <button type="button" :disabled="busy || navigationIndex < 0 || navigationIndex >= navigationIds.length - 1" @click="navigateRun(1)">Следующая →</button>
        </nav>
        <section class="research-card"><h2>{{ detail.case_title }}</h2><p>{{ detail.study_title }} · {{ stageNames[detail.stage] }}</p>
          <p class="muted research-prewrap">Проверка: {{ detail.id }}<br>Участник: P-{{ String(detail.participant_number).padStart(6,"0") }} ({{ detail.participant_id }})<br>Этикетка: {{ detail.case_id }}<br>Протокол: {{ detail.protocol_version }}</p>
          <p>Ручной этап: {{ detail.manual_skipped?'Пропущен':duration(detail.manual_duration_ms) }} · ToxiCheck: {{ duration(detail.app_duration_ms) }}</p>
          <p>Исключения: {{ detail.exclusions.map(x => x.e_code).join(', ') || 'Нет' }}</p>
        </section>
        <div class="research-grid">
          <section class="research-card"><h2>Исходная этикетка</h2>
            <p v-if="!detail.photos.length">Фотография не загружена. Подтвердить эталон нельзя.</p>
            <a v-for="photo in detail.photos" :key="photo.id" :href="photoUrl(detail.id, photo.id, true)" target="_blank" rel="noopener"><img class="research-photo" :src="photoUrl(detail.id, photo.id, true)" :alt="`Этикетка ${photo.id}`"><small>{{ photo.id }}</small></a>
            <h3>Перенос состава участником</h3><p class="research-prewrap">{{ detail.user_label_text || (detail.labeling_status === 'skipped' ? 'Участник пропустил разметку' : 'Разметка ещё не выполнена') }}</p>
          </section>
          <form v-if="review" class="research-card research-form" @submit.prevent="saveReview">
            <h2>Проверка эталона</h2>
            <template v-if="personalValidation">
              <p class="muted">Проверьте каждую добавку из профиля на момент эксперимента по исходной фотографии, включая альтернативные названия. Не раскрывайте автоматический результат до сохранения эталона.</p>
              <p v-if="legacyReview" class="research-note">Есть исторический эталон ({{ validationNames[review.status] }}). Он сохранён, но персональные ответы ещё не перепроверены. Выберите их заново по фото.</p>
              <p v-else-if="review.personal_e_answers" class="muted">Сохранённый статус: {{ validationNames[review.status] }}</p>
              <p v-if="!personalCodes.length" class="research-note">В снимке профиля нет персональных E-кодов. Персональный эталон недоступен.</p>
              <ResearchAnswers v-model="personalAnswers" :codes="personalCodes" :disabled="busy" />
              <p aria-live="polite">Проверено {{ answeredCount }} из {{ personalCodes.length }}. Статус при сохранении: {{ validationNames[proposedStatus] }}.</p>
              <p v-if="!['completed', 'aborted'].includes(detail.stage)" class="muted">Сохранение доступно после завершения проверки участником.</p>
              <p v-else-if="!detail.photos.length" class="muted">Без исходного фото можно сохранить только неопределённые ответы.</p>
              <label>Подтверждённый текст состава (необязательно)<textarea v-model="review.verified_label_text" maxlength="30000"></textarea></label>
              <label>Все эталонные E-коды через запятую (необязательно)<input v-model="fullCodes" placeholder="E202, E211"></label>
              <p class="muted">Дополнительный список не заменяет персональные ответы. При изменении старого эталона до персональной перепроверки его статус сбрасывается, предыдущая версия остаётся в журнале.</p>
              <div class="research-actions">
                <button type="button" :disabled="busy || !fullCodes" @click="fullCodes = ''">Очистить список</button>
                <button type="button" :disabled="busy || !fullCodesDirty" @click="saveFullCodes">Сохранить список E-кодов</button>
              </div>
            </template>
            <template v-else>
              <p class="muted">Сверьте текст с фотографией. Ответы участника и результат алгоритма скрыты до отдельного раскрытия.</p>
              <label>Статус<select v-model="review.status"><option v-for="(name,key) in validationNames" :key="key" :value="key">{{ name }}</option></select></label>
              <label>Подтверждённый текст состава<textarea v-model="review.verified_label_text" maxlength="30000"></textarea></label>
              <label>Все эталонные E-коды через запятую<input v-model="codes" placeholder="E202, E211"></label>
              <p class="muted">Укажите и добавки, написанные на этикетке синонимами. Пустой список допустим, если E-добавок действительно нет.</p>
            </template>
            <label>Комментарий<textarea v-model="review.comment" maxlength="10000"></textarea></label>
            <button class="research-primary" :disabled="busy || !canSaveReview">Сохранить эталон</button>
            <small v-if="review.reviewer_id">Проверяющий: {{ review.reviewer_id }} · {{ new Date(review.updated_at).toLocaleString('ru') }}</small>
          </form>
        </div>
        <section class="research-card"><h2>Ответы и автоматический анализ</h2>
          <button v-if="!reveal" :disabled="busy" @click="openRun(detail.id, true)">Раскрыть ответы и результат ToxiCheck</button>
          <template v-else>
            <div v-for="answer in originalAnswers" :key="answer.code" class="research-list-row"><strong>{{ answer.code }}</strong><span>Вручную: {{ answer.manual ? answerNames[answer.manual] : 'Нет ответа' }}</span><span>OCR: {{ detail.attempts[0]?.status==='success' && detail.attempts[0]?.result?.analysis ? (detail.attempts[0]?.result?.matched_restrictions?.includes(answer.code) ? 'Обнаружена' : 'Не обнаружена') : 'Нет результата' }}</span></div>
            <p>Поиск в интернете: {{ detail.external_search_used === null ? 'Нет ответа' : detail.external_search_used ? 'Да' : 'Нет' }}</p>
          </template>
          <p v-if="detail.app_skipped">OCR пропущен.</p>
          <details v-for="attempt in detail.attempts" :key="attempt.id"><summary>Результат OCR · {{ attemptNames[attempt.status] }}</summary>
            <p>{{attempt.status==='success'?'App E2E':'Время до сообщения об ошибке'}}: {{ duration(attempt.status==='success'?attempt.app_e2e_ms:attempt.failure_response_ms) }} · Сервер: {{ duration(attempt.server_processing_ms) }}</p>
            <p v-if="attempt.error" class="research-error">{{ attempt.error }}</p>
            <p class="muted research-prewrap">Фото: {{ attempt.photo_id }}<br>Приложение: {{ attempt.app_version }}<br>Алгоритм: {{ attempt.pipeline_version }}<br>Каталог: {{ attempt.catalog_version }}</p>
            <template v-if="reveal"><p v-if="attempt.status!=='success'">Итоговый анализ не получен. Частичные данные не входят в основной расчёт качества.</p><template v-else><p>Найдены E-коды: {{ attempt.result?.app_detected_e_codes.join(', ') || 'Нет' }}</p><p>Совпали с исключениями: {{ attempt.result?.matched_restrictions.join(', ') || 'Нет' }}</p></template><pre>{{ JSON.stringify(attempt.result, null, 2) }}</pre></template>
          </details>
        </section>
        <p v-if="detail.barcode_skipped">Проверка штрихкода пропущена.</p>
        <section v-if="detail.barcode_attempts?.length" class="research-card"><h2>Проверка штрихкода</h2><p>Длительность этапа: {{duration(detail.barcode_duration_ms)}}</p><details v-for="attempt in detail.barcode_attempts" :key="attempt.id"><summary>{{attempt.status}} · {{attempt.barcode||'Код не найден'}} · {{duration(attempt.total_ms)}}</summary><pre>{{JSON.stringify(attempt,null,2)}}</pre></details></section>
        <details class="research-card"><summary>Связать с другой проверкой той же этикетки</summary><p>Только после сравнения фотографий. Один штрихкод не гарантирует одинаковый состав.</p><label>case_id существующей этикетки<input v-model="linkCase"></label><button :disabled="busy" @click="link">Связать</button></details>
        <details class="research-card"><summary>Журнал изменений</summary><div v-for="event in detail.audit" :key="event.id" class="research-list-row"><span>{{ event.event }}<small>{{ new Date(event.created_at).toLocaleString('ru') }} · {{ event.actor_id }}</small></span><details><summary>Подробности</summary><pre>{{ JSON.stringify(event.details, null, 2) }}</pre></details></div></details>
      </template>
      <template v-else>
        <details class="research-card"><summary>Исследования и ссылки участникам</summary>
          <div v-for="item in studies" :key="item.id" class="research-card">
            <h3>{{ item.title }}</h3>
            <p>{{ item.scenario === 'comparison' ? 'Ручная проверка → OCR → разметка' : 'OCR → разметка' }} · версия {{ item.protocol_version }}</p>
            <form v-if="editing===item.id" class="research-form" @submit.prevent="saveStudy(item)">
              <label>Название исследования<input v-model="editTitle" maxlength="200" required></label>
              <label>Версия протокола<input v-model="editProtocol" maxlength="40" required></label>
              <label>Инструкция участнику<textarea v-model="editInstruction" maxlength="10000" required></textarea></label>
              <p>Уже созданные проверки сохранят исходную инструкцию и версию протокола.</p>
              <div class="research-actions"><button class="research-primary" :disabled="busy||!editTitle.trim()||!editInstruction.trim()||!editProtocol.trim()">Сохранить</button><button type="button" :disabled="busy" @click="editing=null">Отмена</button></div>
            </form>
            <template v-else>
              <p class="research-prewrap">{{ item.instruction }}</p>
              <p>Выдайте персональную ссылку в разделе «Участники, задания и персональные ссылки».</p>
              <div class="research-actions">
                <button :disabled="busy" @click="toggleStudy(item)">{{ item.is_open ? 'Закрыть для новых участников' : 'Открыть участие' }}</button>
                <button :disabled="busy" @click="beginEdit(item)">Редактировать</button>
              </div>
            </template>
          </div>
          <form class="research-form" @submit.prevent="createStudy"><h2>Новое исследование</h2><label>Название<input v-model="title" maxlength="200" required></label><label>Сценарий<select v-model="scenario"><option value="comparison">Ручная проверка → OCR → разметка</option><option value="ocr_quality">OCR → разметка</option></select></label><label>Версия протокола<input v-model="protocol" maxlength="40" required></label><label>Инструкция участнику<textarea v-model="instruction" maxlength="10000" required></textarea></label><p class="muted">Название, инструкцию и версию протокола можно изменить после создания. Условия уже созданных проверок сохраняются.</p><button class="research-primary" :disabled="busy">Создать исследование</button></form>
        </details>
        <form class="research-card research-form" @submit.prevent="task(() => loadRows())"><h2>Проверки участников</h2>
          <div class="research-grid"><label>Исследование<select v-model="studyId"><option value="">Все</option><option v-for="item in studies" :key="item.id" :value="item.id">{{ item.title }}</option></select></label><label>Этап<select v-model="stage"><option value="">Все</option><option v-for="(name,key) in stageNames" :key="key" :value="key">{{ name }}</option></select></label><label>Проверка эталона<select v-model="validationStatus"><option value="">Все</option><option v-for="(name,key) in validationNames" :key="key" :value="key">{{ name }}</option></select></label><label>Номер или ID участника<input v-model="participantId" placeholder="Все участники"></label><label>case_id<input v-model="caseId" placeholder="Все этикетки"></label><label>С даты<input v-model="since" type="date"></label><label>По дату<input v-model="until" type="date"></label></div>
          <label class="research-check"><input v-model="errorsOnly" type="checkbox">Только с итоговыми ошибками или прерываниями</label><button :disabled="busy">Применить фильтры</button>
        </form>
        <p>Найдено проверок: {{ total }}</p>
        <button v-for="row in rows" :key="row.id" class="research-card research-choice" style="width:100%" :disabled="busy" @click="openRun(row.id)"><strong>{{ row.case_title }}</strong><span>{{ row.study_title }} · {{ stageNames[row.stage] }} · {{ validationNames[row.validation_status || 'unreviewed'] }}{{ row.legacy_validation ? ' · исторический эталон; нужна перепроверка' : '' }}</span><small>Участник P-{{ String(row.participant_number).padStart(6,"0") }} · {{ new Date(row.created_at).toLocaleString('ru') }} · Фото: {{ row.photo_count }}</small></button>
        <div class="research-actions"><button :disabled="busy || offset === 0" @click="offset -= 30; task(() => loadRows(false))">Предыдущие</button><span>{{ total ? offset + 1 : 0 }}–{{ Math.min(offset + 30, total) }} из {{ total }}</span><button :disabled="busy || offset + 30 >= total" @click="offset += 30; task(() => loadRows(false))">Следующие</button></div>
        <section class="research-card"><h2>Выгрузка по выбранным фильтрам</h2><p>ZIP: CSV, Excel, полные данные JSON и список фотографий. Итоговые метрики рассчитываются после выгрузки.</p><label class="research-check"><input v-model="includePhotos" type="checkbox">Включить исходные фотографии</label><button class="research-primary" :disabled="busy" @click="exportData">Скачать архив</button></section>
      </template>
    </template>
  </section>
</template>
