import { request, apiBaseUrl } from './http';
import { csrfHeaders, ensureGuestSession, refreshSession } from './userSession';
import type { IngredientAnalysis } from './backendApi';

export type Study = { id: string; title: string; instruction: string; scenario: 'comparison' | 'ocr_quality'; protocol_version: string; is_open: boolean };
export type Answers = Record<string, 'present' | 'absent' | 'unknown'>;
export type Photo = { id: string; mime_type: string; sha256: string; size_bytes: number; uploaded_at: string };
export type Attempt = {
  id: string; photo_id: string; status: string; error: string | null; app_e2e_ms: number | null; failure_response_ms?: number|null;
  server_processing_ms: number | null; displayed_at: string | null; started_at: string;
  app_version: string; pipeline_version: string; catalog_version: string;
  result?: { raw_ingredient_text: string | null; ingredients_text: string | null; analysis: IngredientAnalysis | null;
    app_detected_e_codes: string[]; matched_restrictions: string[] } | null;
};
export type Validation = { revision: number; status: string; verified_label_text: string; ground_truth_e_codes: string[]; personal_e_answers?: Answers | null; legacy_ground_truth_e_codes?: string[] | null; comment: string; reviewer_id: string | null; updated_at: string };
export type BarcodeAttempt = {id:string;status:string;barcode:string|null;error:string|null;detection_ms:number|null;lookup_ms:number|null;total_ms:number|null;displayed_at?:string|null;client_e2e_ms?:number|null;client_detection_ms?:number|null;app_e2e_ms?:number|null;failure_response_ms?:number|null;result?:{productName?:string;message?:string;ingredientsText?:string;matched_restrictions?:string[]|null;analysis?:IngredientAnalysis}|null};
export type ResearchRun = {
  participant_number?:number;enrollment_id?:string|null;barcode_required?:boolean;barcode_started_at?:string|null;barcode_duration_ms?:number|null;barcode_attempts?:BarcodeAttempt[];
  id: string; study_id: string; participant_id: string; case_id: string; scenario: string; stage: string;
  revision: number; instruction: string; protocol_version: string; created_at: string;
  exclusions: { ingredient_id: string; e_code: string }[];
  manual_answers?: Answers; app_answers?: Answers; external_search_used: boolean | null;
  manual_started_at: string | null; app_started_at: string | null;
  manual_duration_ms: number | null; app_duration_ms: number | null; selected_attempt_id: string | null;
  manual_skipped?:boolean;app_skipped?:boolean;barcode_skipped?:boolean;selected_barcode_attempt_id?:string|null;
  user_label_text: string | null; labeling_status: string; error_reason: string | null;
  photos: Photo[]; attempts: Attempt[]; validation?: Validation; audit?: { id: number; event: string; created_at: string; actor_id: string; details: unknown }[];
  case_title?: string; study_title?: string;
};
export type RunSummary = Pick<ResearchRun, 'id' | 'stage' | 'scenario' | 'created_at'> & {
  title?: string; case_title?: string; study_title: string; participant_number?:number; participant_id?: string; case_id?: string; validation_status?: string; legacy_validation?: boolean; photo_count?: number; export_excluded?: boolean; export_exclusion_reason?: string;
};

export async function researchWrite<T>(path: string, body: unknown = {}, admin = false, method = 'POST'): Promise<T> {
  const state = admin ? await refreshSession() : await ensureGuestSession();
  return request<T>((admin ? '/admin/research' : '/research') + path,
    { method, headers: csrfHeaders(admin ? state.admin_csrf : state.csrf), body: JSON.stringify(body) });
}

export function photoUrl(runId: string, photoId: string, admin = false) {
  return `${apiBaseUrl}/${admin ? 'admin/research' : 'research'}/runs/${runId}/photos/${photoId}`;
}

export const stageNames: Record<string, string> = {
  manual_ready: 'Перед ручной проверкой', manual_active: 'Ручная проверка', app_ready: 'Перед ToxiCheck',
  barcode_ready:'Перед проверкой штрихкода',barcode_active:'Проверка штрихкода',
  app_active: 'Проверка ToxiCheck', labeling: 'Разметка состава', completed: 'Завершено', aborted: 'Прервано'
};
export const validationNames: Record<string, string> = {
  unreviewed: 'Не проверено', confirmed: 'Подтверждено', clarification: 'Требуется уточнение', unverifiable: 'Невозможно проверить'
};
export const answerNames = { present: 'Присутствует', absent: 'Отсутствует', unknown: 'Не удалось определить' };
export const attemptNames: Record<string, string> = { processing: 'Обрабатывается', success: 'Готово', needs_retake: 'Нужен повторный снимок', error: 'Ошибка', interrupted: 'Прервано' };
export function duration(ms: number | null | undefined) { return ms == null ? 'Нет замера' : `${(ms / 1000).toFixed(1)} с`; }

export type FinalTimings = {
  manual_duration_ms: number | null;
  app_duration_ms: number | null;
  ocr_e2e_ms: number | null;
  barcode_e2e_ms: number | null;
  barcode_required: boolean;
};

export function finalTimings(run: ResearchRun): FinalTimings {
  const ocr = run.selected_attempt_id
    ? run.attempts.find(a => a.id === run.selected_attempt_id)
    : run.attempts.at(-1);
  const barcode = run.selected_barcode_attempt_id
    ? run.barcode_attempts?.find(a => a.id === run.selected_barcode_attempt_id)
    : run.barcode_attempts?.at(-1);
  return {
    manual_duration_ms: run.manual_duration_ms ?? null,
    app_duration_ms: run.app_duration_ms ?? null,
    ocr_e2e_ms: run.stage === 'completed' && !run.app_skipped && ocr?.status === 'success'
      && ocr.displayed_at && ocr.result?.analysis ? ocr.app_e2e_ms ?? null : null,
    barcode_e2e_ms: run.stage === 'completed' && !run.barcode_skipped && barcode?.status === 'success'
      && barcode.displayed_at && barcode.result?.analysis ? barcode.app_e2e_ms ?? null : null,
    barcode_required: !!run.barcode_required,
  };
}

export function fileData(file: File): Promise<string> {
  if (file.size > 32 * 1024 * 1024) return Promise.reject(new Error('Выберите фото размером до 32 МБ.'));
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(new Error('Не удалось прочитать фото.'));
    reader.readAsDataURL(file);
  });
}
