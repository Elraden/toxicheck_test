<script setup lang="ts">
import ContextTip from "@/components/ContextTip.vue";
import { browserSession } from '@/services/userSession';
import SystemState from '@/components/ui/SystemState.vue';
import {
  computed,
  onBeforeUnmount,
  onMounted,
  ref,
  watch
} from 'vue';

import { storeToRefs } from 'pinia';
import {
  useRoute,
  useRouter
} from 'vue-router';

import { ArrowLeft, RotateCcw, RotateCw, Smartphone, RectangleHorizontal } from 'lucide-vue-next';
import { prepareLabelImage } from '@/services/imageOrientation';

import CameraControls from '@/components/CameraControls.vue';

import { useCameraScanner } from '@/composables/useCameraScanner';
import { useScannerStore } from '@/stores/scanner';

import { getProductByBarcode } from '@/services/openFoodFacts';
import { loadPersonalPreferences, personalExclusions } from '@/services/personalExclusions';
import {
  scanCompositionImage,
  type CompositionScanResponse
} from '@/services/backendApi';

import type { ScanMode } from '@/types/camera';

const route = useRoute();
const router = useRouter();

const scannerStore = useScannerStore();
const galleryInput = ref<HTMLInputElement | null>(null);
const nativeCameraInput =
  ref<HTMLInputElement | null>(null);
const orientation = ref<'landscape' | 'portrait'>('landscape');
const pendingImage = ref('');
const preparingImage = ref(false);
const pendingSource = ref<'browser_camera' | 'native_camera' | 'gallery'>('browser_camera');
let originalImage = '';
let rotation = 0;
let imageVersion = 0;

const {
  mode,
  status,
  message,
  errorKind,

  barcode,
  capturedImage,

  scannerStarted,
  scanAttempts,
  scannerMessage,
  cameraResolution,

  zoom,
  torchEnabled
} = storeToRefs(scannerStore);

const {
  videoElement,

  canZoom,
  canUseTorch,
  canUseExposure, exposureMin, exposureMax, exposureStep, exposure,

  zoomMin,
  zoomMax,
  zoomStep,

  openCamera,
  startBarcodeScanning,
  stopCamera,

  setZoom,
  setExposure,
  toggleTorch,

  captureCurrentFrame
} = useCameraScanner();

const modeSwitchDisabled = computed(() => {
  return (
    preparingImage.value || status.value === 'starting' ||
    status.value === 'loading'
  );
});

let componentMounted = false;
let scanSession = 0;
let resumeCameraOnReturn = false;
const activePointers = new Map<number, { x: number; y: number }>();
let pinchStartDistance = 0;
let pinchStartZoom = 1;
let pinchRequestedZoom = 1;
function pointerDown(event: PointerEvent): void {
  if (!canZoom.value || status.value !== 'scanning') return;
  (event.currentTarget as HTMLVideoElement).setPointerCapture(event.pointerId);
  activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  if (activePointers.size === 2) {
    const [first, second] = activePointers.values();
    if (!first || !second) return;
    pinchStartDistance = Math.hypot(first.x - second.x, first.y - second.y);
    pinchStartZoom = zoom.value;
    pinchRequestedZoom = zoom.value;
  }
}
function pointerMove(event: PointerEvent): void {
  if (!activePointers.has(event.pointerId) || activePointers.size !== 2 || !pinchStartDistance) return;
  activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  const [first, second] = activePointers.values();
  if (!first || !second) return;
  const distance = Math.hypot(first.x - second.x, first.y - second.y);
  pinchRequestedZoom = pinchStartZoom * distance / pinchStartDistance;
}
function pointerUp(event: PointerEvent): void {
  const wasPinching = activePointers.size === 2 && pinchStartDistance > 0;
  activePointers.delete(event.pointerId);
  if (wasPinching) void setZoom(pinchRequestedZoom);
  if (activePointers.size < 2) pinchStartDistance = 0;
}
function cancelPointer(event: PointerEvent): void { activePointers.delete(event.pointerId); pinchStartDistance = 0; }
function stopForPageLifecycle(): void {
  activePointers.clear();
  pinchStartDistance = 0;
  if (!componentMounted || resumeCameraOnReturn) return;
  resumeCameraOnReturn = !manualEntry.value && !galleryEntry.value && !galleryOnly.value &&
    (status.value === 'scanning' || status.value === 'starting');
  if (!resumeCameraOnReturn) return;
  scanSession++;
  stopCamera();
  scannerStore.setStatus('idle', 'Камера остановлена в фоновом режиме');
}
function resumeAfterPageLifecycle(): void {
  if (!componentMounted || !resumeCameraOnReturn || document.visibilityState === 'hidden') return;
  resumeCameraOnReturn = false;
  void startSelectedMode();
}
function handleVisibilityChange(): void {
  if (document.visibilityState === 'hidden') stopForPageLifecycle();
  else resumeAfterPageLifecycle();
}
const galleryEntry = computed(() => route.query.mode === 'text' && route.query.source === 'gallery');
const galleryOnly = ref(false);
const manualEntry = computed(() => route.query.source === 'manual');
const manualValue = ref('');
const manualError = ref('');
function submitManual(): void {
  if (!manualEntry.value || modeSwitchDisabled.value) return;
  const value = manualValue.value.trim();
  if (mode.value === 'barcode' ? !/^(?:[0-9]{8}|[0-9]{12,14})$/.test(value) : !value || value.length > 20000) {
    manualError.value = mode.value === 'barcode' ? 'Введите 8, 12, 13 или 14 цифр.' : 'Введите состав длиной от 1 до 20 000 символов.';
    return;
  }
  manualError.value = '';
  const session = ++scanSession;
  stopCamera();
  scannerStore.resetForNewScan();
  if (mode.value === 'barcode') { void loadProduct(value, session); return; }
  scannerStore.setProductJson({ status: 'success', source: 'manual_label', product: { product_name: 'Состав, введённый вручную', ingredients_text: value } });
  scannerStore.setStatus('loading', 'Открываем результат…');
  void router.push({ name: 'scan-result' }).finally(() => { if (session === scanSession) scannerStore.setStatus('idle', 'Введите данные с упаковки'); });
}

function enterSelectedSource(): void {
  resumeCameraOnReturn = false;
  activePointers.clear();
  pinchStartDistance = 0;
  if (manualEntry.value) {
    scanSession++;
    imageVersion++;
    stopCamera();
    scannerStore.resetForNewScan();
    pendingImage.value = '';
    originalImage = '';
    preparingImage.value = false;
    galleryOnly.value = false;
    manualValue.value = '';
    manualError.value = '';
    scannerStore.setStatus('idle', 'Введите данные с упаковки');
  } else if (galleryEntry.value && mode.value === 'text') {
    scanSession++;
    imageVersion++;
    stopCamera();
    scannerStore.resetForNewScan();
    pendingImage.value = '';
    originalImage = '';
    preparingImage.value = false;
    galleryOnly.value = true;
    scannerStore.setStatus('idle', 'Выберите фото состава из галереи');
  } else {
    void startSelectedMode();
  }
}

function getModeFromRoute(): ScanMode {
  return route.query.mode === 'text'
    ? 'text'
    : 'barcode';
}

scannerStore.setMode(getModeFromRoute());

function selectMode(value: ScanMode): void {
  if (
    modeSwitchDisabled.value ||
    mode.value === value
  ) {
    return;
  }

  if (manualEntry.value) {
    void router.replace({ name: 'scan', query: { mode: value, source: 'manual' } });
    return;
  }
  if (galleryEntry.value) {
    void router.replace({ name: 'scan', query: { mode: value } });
    return;
  }
  scannerStore.setMode(value);
}

function handleVideoReady(event: Event): void {
  const video =
    event.currentTarget as HTMLVideoElement;

  scannerStore.setCameraResolution(
    `${video.videoWidth} × ${video.videoHeight}`
  );
}

function handleCameraError(error: unknown): void {
  console.error(
    'Ошибка запуска сканера:',
    error
  );

  if (
    error instanceof DOMException &&
    error.name === 'NotAllowedError'
  ) {
    scannerStore.setStatus(
      'error',
      'Доступ к камере запрещён',
      'permission'
    );

    return;
  }

  if (
    error instanceof DOMException &&
    error.name === 'NotFoundError'
  ) {
    scannerStore.setStatus(
      'error',
      'Камера на устройстве не найдена'
    );

    return;
  }

  scannerStore.setStatus(
    'error',

    error instanceof Error
      ? error.message
      : 'Не удалось запустить камеру'
  );
}

async function loadProduct(
  detectedCode: string,
  session: number
): Promise<void> {
  if (session !== scanSession) {
    return;
  }

  scannerStore.setBarcode(detectedCode);

  scannerStore.setStatus(
    'loading',
    `Штрихкод ${detectedCode} найден. Загружаем товар…`
  );

  try {
    const product =
      await getProductByBarcode(
        detectedCode
      );

    if (session !== scanSession) {
      return;
    }

    scannerStore.setProductJson(product);

    scannerStore.setStatus(
      'done',
      'Ответ Open Food Facts получен'
    );

    void router.push({
      name: 'scan-result',
      params: {
        barcode: detectedCode
      }
    });
  } catch (error) {
    if (session !== scanSession) {
      return;
    }

    scannerStore.setStatus(
      'error',

      error instanceof Error
        ? error.message
        : 'Не удалось загрузить товар'
    );
  }
}

function createCompositionProduct(
  result: CompositionScanResponse,
  requestId: string
): Record<string, unknown> {
  const ingredientsText =
    result.ingredientsText?.trim() ?? '';
  const allergensText =
    result.allergensText?.trim() ?? '';

  return {
    status: 'success',
    code: '',
    product: {
      code: '',
      product_name: 'Состав с изображения',
      ingredients_text: ingredientsText,
      allergens: allergensText
    },
    ocr: {
      request_id: requestId,
      tokens: result.tokens ?? [],
      flagged_hazards: result.flaggedHazards ?? [],
      outside_composition_codes: result.outsideCompositionCodes ?? [],
      engine_version: result.engineVersion,
      queued_for_review: result.queuedForReview ?? 0,
      review_queue_status: result.reviewQueueStatus,
      status: result.status,
      capture_source:
        result.captureSource ?? 'unknown',
      raw_text: result.recognizedText ?? '',
      composition_text: ingredientsText,
      allergens_text: allergensText,
      confidence: result.confidence ?? null,
      processing_time_ms:
        result.processingTimeMs ?? null
    },
    result: {
      id: ingredientsText
        ? 'composition_found'
        : 'composition_empty',
      name: ingredientsText
        ? 'Composition found'
        : 'Composition was not extracted'
    }
  };
}

function readImageFileAsDataUrl(
  file: File
): Promise<string> {
  if(file.size>12*1024*1024)return Promise.reject(new Error('Выберите фото размером до 12 МБ.'));
  if(!['image/jpeg','image/png','image/webp'].includes(file.type))return Promise.reject(new Error('Поддерживаются JPEG, PNG и WebP. Сохраните фото или скриншот в одном из этих форматов.'));
  return new Promise((resolve, reject) => {
    const reader = new FileReader();

    reader.onerror = () => {
      reject(
        new Error('Не удалось прочитать изображение')
      );
    };

    reader.onload = () => {
      if (typeof reader.result === 'string') {
        resolve(reader.result);
        return;
      }

      reject(
        new Error('Не удалось получить изображение')
      );
    };

    reader.readAsDataURL(file);
  });
}

async function submitCompositionImage(
  image: string,
  session: number,
  captureSource: 'browser_camera' | 'native_camera' | 'gallery'
): Promise<void> {
  scannerStore.setCapturedImage(image);

  scannerStore.setStatus(
    'loading',
    'Отправляем состав на распознавание...'
  );

  scannerStore.ocrTiming = null;
  const startedAt = performance.now();
  // The result screen retries profile loading and reports errors if it is still offline.
  await loadPersonalPreferences().catch(() => undefined);
  if (session !== scanSession) return;
  const result = await scanCompositionImage(image, captureSource, personalExclusions.value);

  if (session !== scanSession) {
    return;
  }

  if (!['success', 'needs_retake'].includes(result.status)) {
    scannerStore.setStatus(
      'error',
      result.message ||
      'Не удалось распознать состав'
    );

    return;
  }

  const requestId = result.requestId ?? crypto.randomUUID();
  scannerStore.ocrTiming = {requestId,startedAt,appE2eMs:null};
  scannerStore.setProductJson(
    createCompositionProduct(result,requestId)
  );

  scannerStore.setStatus(
    'done',
    result.ingredientsText?.trim()
      ? 'Состав распознан'
      : 'Состав не определен'
  );

  void router.push({
    name: 'scan-result'
  });
}

async function startSelectedMode():
  Promise<void> {
  galleryOnly.value = false;
  activePointers.clear();
  pinchStartDistance = 0;
  if (document.visibilityState === 'hidden') {
    resumeCameraOnReturn = true;
    stopCamera();
    return;
  }
  resumeCameraOnReturn = false;
  const currentSession = ++scanSession;

  imageVersion++;
  pendingImage.value = '';
  originalImage = '';
  preparingImage.value = false;

  stopCamera();
  scannerStore.resetForNewScan();

  scannerStore.setStatus(
    'starting',
    'Запускаем камеру…'
  );

  try {
    if (mode.value === 'barcode') {
      await startBarcodeScanning(
        (detectedCode) =>
          loadProduct(
            detectedCode,
            currentSession
          )
      );

      if (currentSession !== scanSession) return;

      if (status.value !== 'starting') return;
      scannerStore.setStatus(
        'scanning',
        'Наведите камеру на штрихкод'
      );

      return;
    }

    await openCamera(orientation.value);

    if (currentSession !== scanSession) return;

    scannerStore.setStatus(
      'scanning',
      'Наведите камеру на состав продукта'
    );
  } catch (error) {
    if (currentSession !== scanSession) {
      return;
    }

    handleCameraError(error);
  }
}

async function captureText(): Promise<void> {
  const currentSession = scanSession;

  try {
    const image =
      captureCurrentFrame();

    stopCamera();

    await previewImage(image, 'browser_camera');
  } catch (error) {
    if (currentSession !== scanSession) {
      return;
    }

    scannerStore.setStatus(
      'error',

      error instanceof Error
        ? error.message
        : 'Не удалось обработать изображение'
    );
  }
}

function captureTextWithNativeCamera(): void {
  if (
    mode.value !== 'text' ||
    modeSwitchDisabled.value
  ) {
    return;
  }

  nativeCameraInput.value?.click();
}

async function handleNativeCameraChange(
  event: Event, source: 'native_camera' | 'gallery' = 'native_camera'
): Promise<void> {
  const input =
    event.currentTarget as HTMLInputElement;
  const file = input.files?.[0];

  input.value = '';

  if (!file || manualEntry.value || modeSwitchDisabled.value || mode.value !== 'text') {
    return;
  }

  const currentSession = scanSession;
  preparingImage.value = true;
  pendingImage.value = '';
  originalImage = '';
  scannerStore.setCapturedImage('');

  try {
    const image =
      await readImageFileAsDataUrl(file);

    if (currentSession !== scanSession) return;

    stopCamera();

    await previewImage(image, source);
  } catch (error) {
    if (currentSession !== scanSession) {
      return;
    }

    scannerStore.setStatus(
      'error',

      error instanceof Error
        ? error.message
        : 'Не удалось обработать изображение'
    );
  } finally {
    if (currentSession === scanSession) preparingImage.value = false;
  }
}

function retryScanning(): void {
  enterSelectedSource();
}

async function previewImage(image: string, source: 'browser_camera' | 'native_camera' | 'gallery'): Promise<void> {
  originalImage = image;
  rotation = 0;
  pendingSource.value = source;
  scannerStore.setStatus('idle', 'Фото состава');
  await rotatePreview(0);
}

async function rotatePreview(turns: number): Promise<void> {
  if (!originalImage || status.value === 'loading') return;
  const version = ++imageVersion;
  const nextRotation = rotation + turns;
  preparingImage.value = true;
  try {
    const image = await prepareLabelImage(originalImage, nextRotation);
    if (version !== imageVersion) return;
    rotation = nextRotation;
    pendingImage.value = image;
    scannerStore.setCapturedImage(image);
  } catch {
    if (version === imageVersion) {
      pendingImage.value = '';
      originalImage = '';
      scannerStore.setCapturedImage('');
      scannerStore.setStatus('error', 'Не удалось открыть фото. Попробуйте JPEG или PNG.');
    }
  } finally {
    if (version === imageVersion) preparingImage.value = false;
  }
}

async function confirmImage(): Promise<void> {
  if (!pendingImage.value || modeSwitchDisabled.value) return;
  const session = scanSession;
  try {
    await submitCompositionImage(pendingImage.value, session, pendingSource.value);
  } catch (error) {
    if (session === scanSession) scannerStore.setStatus('error', error instanceof Error ? error.message : 'Не удалось распознать состав');
  }
}

function selectOrientation(value: 'landscape' | 'portrait'): void {
  if (modeSwitchDisabled.value || pendingImage.value || value === orientation.value) return;
  orientation.value = value;
  void startSelectedMode();
}

function handleZoomChange(
  value: number
): void {
  void setZoom(value);
}

function handleTorchToggle(): void {
  void toggleTorch();
}

function goBack(): void {
  const previous = router.options.history.state.back;
  if (typeof previous === 'string' && ["home","history","knowledge","preferences","ingredient"].includes(String(router.resolve(previous).name))) {
    router.back();
    return;
  }
  void router.replace({ name: 'home' });
}

watch(
  mode,

  () => {
    if (componentMounted) {
      if (manualEntry.value || (mode.value === 'text' && galleryEntry.value)) enterSelectedSource();
      else void startSelectedMode();
    }
  }
);

watch(
  () => [route.query.mode, route.query.source],

  () => {
    const routeMode =
      getModeFromRoute();

    if (routeMode !== mode.value) {
      scannerStore.setMode(routeMode);
    } else if (componentMounted) {
      enterSelectedSource();
    }
  }
);

onMounted(() => {
  componentMounted = true;
  document.addEventListener('visibilitychange', handleVisibilityChange);
  window.addEventListener('pagehide', stopForPageLifecycle);
  window.addEventListener('pageshow', resumeAfterPageLifecycle);

  enterSelectedSource();
});

onBeforeUnmount(() => {
  componentMounted = false;
  document.removeEventListener('visibilitychange', handleVisibilityChange);
  window.removeEventListener('pagehide', stopForPageLifecycle);
  window.removeEventListener('pageshow', resumeAfterPageLifecycle);
  activePointers.clear();
  resumeCameraOnReturn = false;

  // Делает незавершённые запросы неактуальными.
  scanSession += 1;
  imageVersion++;

  stopCamera();
});
</script>

<template>
  <main class="scanner" :class="{ 'scanner--text': mode === 'text' }">
    <header class="scanner__header">
      <button
        type="button"
        class="scanner__back"
        aria-label="Назад"
        @click="goBack"
      >
        <ArrowLeft aria-hidden="true" />
      </button>

      <h1 class="scanner__title">
        Сканирование
      </h1>

      <div class="scanner__modes" role="group" aria-label="Режим сканирования">
        <button type="button" class="scanner__mode" :class="{
          'scanner__mode--active':
            mode === 'barcode'
        }" :aria-pressed="mode === 'barcode'" :disabled="modeSwitchDisabled" @click="selectMode('barcode')">
          Штрихкод
        </button>

        <button type="button" class="scanner__mode" :class="{
          'scanner__mode--active':
            mode === 'text'
        }" :aria-pressed="mode === 'text'" :disabled="modeSwitchDisabled" @click="selectMode('text')">
          Состав
        </button>
      </div>
    <div v-if="!manualEntry && !galleryOnly && mode === 'text' && !pendingImage" class="scanner__orientation" role="group" aria-label="Ориентация фото">
      <button type="button" :aria-pressed="orientation === 'landscape'" :disabled="modeSwitchDisabled" title="Горизонтально" aria-label="Горизонтально" @click="selectOrientation('landscape')"><RectangleHorizontal /></button>
      <button type="button" :aria-pressed="orientation === 'portrait'" :disabled="modeSwitchDisabled" title="Вертикально" aria-label="Вертикально" @click="selectOrientation('portrait')"><Smartphone /></button>
    </div>
    </header>
    <ContextTip tip="scan" message="Выберите штрихкод или состав. При недоступной камере используйте ручной ввод или фото состава." />
    <form v-if="manualEntry" class="manual-form" @submit.prevent="submitManual">
      <label for="manual-value">{{ mode === 'barcode' ? 'Штрихкод' : 'Состав с упаковки' }}</label>
      <input v-if="mode === 'barcode'" id="manual-value" v-model="manualValue" inputmode="numeric" maxlength="14" autocomplete="off" :disabled="modeSwitchDisabled" />
      <textarea v-else id="manual-value" v-model="manualValue" maxlength="20000" rows="6" :disabled="modeSwitchDisabled" />
      <p v-if="manualError" role="alert">{{ manualError }}</p>
      <SystemState v-if="status === 'error'" kind="error" :message="message" />
      <p v-if="status === 'loading'" role="status">{{ message }}</p>
      <button class="scanner__action" type="submit" :disabled="modeSwitchDisabled">Проверить</button>
    </form>
    <div v-show="!manualEntry" class="scanner__camera" :class="{ 'scanner__camera--wide': mode === 'text' && orientation === 'landscape' }">
      <video ref="videoElement" class="scanner__video" autoplay muted playsinline @loadedmetadata="handleVideoReady" @resize="handleVideoReady" @pointerdown="pointerDown" @pointermove="pointerMove" @pointerup="pointerUp" @pointercancel="cancelPointer" @lostpointercapture="cancelPointer" />

      <img v-if="capturedImage" class="scanner__preview" :src="capturedImage" alt="Снимок состава продукта">

      <div v-if="status === 'scanning'" class="scanner__frame" :class="{
        'scanner__frame--barcode':
          mode === 'barcode',

        'scanner__frame--text':
          mode === 'text'
      }" />

      <CameraControls v-if="status === 'scanning'" :can-zoom="canZoom" :zoom="zoom" :zoom-min="zoomMin"
        :zoom-max="zoomMax" :zoom-step="zoomStep"  :can-use-torch="canUseTorch" :torch-enabled="torchEnabled" :can-use-exposure="canUseExposure" :exposure-min="exposureMin" :exposure-max="exposureMax" :exposure-step="exposureStep" :exposure="exposure" @exposure-change="setExposure"
        @zoom-change="handleZoomChange" @torch-toggle="handleTorchToggle" />

      <div v-if="
        status === 'starting' ||
        status === 'loading'
      " class="scanner__overlay">
        {{ message }}
      </div>
    </div>

    <div v-if="!manualEntry" class="scanner__actions">
    <SystemState v-if="status === 'error'" :kind="errorKind === 'permission' ? 'permission' : 'error'" :message="message" />
    <p v-else class="scanner__message" role="status">{{ message }}</p>

    <button v-if="
      mode === 'text' &&
      status === 'scanning'
    " type="button" class="scanner__action" @click="captureText">
      Сфотографировать состав
    </button>

    <button v-if="
      mode === 'text' &&
      !pendingImage && !modeSwitchDisabled
    " type="button" class="scanner__action scanner__action--secondary" @click="captureTextWithNativeCamera">
      Сфотографировать состав нативной камерой
    </button>

    <button v-if="galleryOnly && !pendingImage" type="button" class="scanner__action scanner__action--secondary" :disabled="modeSwitchDisabled" @click="startSelectedMode">Открыть камеру</button>
    <button v-if="mode==='text' && !pendingImage" type="button" class="scanner__action scanner__action--secondary" :disabled="modeSwitchDisabled" @click="galleryInput?.click()">Выбрать из галереи</button>
    <input ref="galleryInput" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="handleNativeCameraChange($event,'gallery')">
    <template v-if="pendingImage">
      <div class="scanner__orientation" role="group" aria-label="Поворот фото">
        <button type="button" :disabled="modeSwitchDisabled" aria-label="Повернуть влево" title="Повернуть влево" @click="rotatePreview(-1)"><RotateCcw /></button>
        <button type="button" :disabled="modeSwitchDisabled" aria-label="Повернуть вправо" title="Повернуть вправо" @click="rotatePreview(1)"><RotateCw /></button>
      </div>
      <button type="button" class="scanner__action" :disabled="modeSwitchDisabled" @click="confirmImage">Распознать состав</button>
      <button type="button" class="scanner__action scanner__action--secondary" :disabled="modeSwitchDisabled" @click="galleryOnly ? enterSelectedSource() : retryScanning()">{{ galleryOnly ? 'Выбрать другое фото' : 'Переснять' }}</button>
    </template>
    <button v-else-if="status === 'error'" type="button" class="scanner__action" @click="retryScanning">Попробовать снова</button>
    </div>

    <input
      ref="nativeCameraInput"
      class="scanner__native-input"
      type="file"
      accept="image/*"
      capture="environment"
      @change="handleNativeCameraChange($event)"
    >

    <section v-if="browserSession?.admin" class="scanner-debug">
      <h2 class="scanner-debug__title">
        Диагностика
      </h2>

      <p>
        ZXing:
        <strong>
          {{
            scannerStarted
              ? 'запущен'
              : 'не запущен'
          }}
        </strong>
      </p>

      <p>
        Камера:
        <strong>
          {{ cameraResolution }}
        </strong>
      </p>

      <p>
        Проверено кадров:
        <strong>
          {{ scanAttempts }}
        </strong>
      </p>

      <p>
        Результат:
        <strong>
          {{ barcode || 'код не найден' }}
        </strong>
      </p>

      <p>
        Увеличение:
        <strong>
          {{ zoom.toFixed(1) }}×
        </strong>
      </p>

      <p>
        Фонарик:
        <strong>
          {{
            canUseTorch
              ? torchEnabled
                ? 'включён'
                : 'выключен'
              : 'не поддерживается'
          }}
        </strong>
      </p>

      <p>
        Состояние:
        <strong>
          {{ scannerMessage }}
        </strong>
      </p>
    </section>


  </main>
</template>

<style scoped>
.scanner {
  min-height: calc(100dvh - 72px);
  box-sizing: border-box;
  padding: 20px;
  background-color: #f6f8f7;
}

.scanner__header {
  display: grid;
  grid-template-columns: 40px minmax(0, 1fr);
  align-items: center;
  gap: 12px 4px;
  margin-bottom: 20px;
}

.scanner__back {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 8px;
  color: #17201d;
  background: transparent;
  cursor: pointer;
}

.scanner__back svg {
  width: 22px;
  height: 22px;
  stroke-width: 2;
}

.scanner__title {
  margin: 0;
  color: #17201d;
  font-size: 24px;
}

.scanner__modes {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  padding: 4px;
  border-radius: 12px;
  background-color: #e7ecea;
}

.scanner__mode {
  min-height: 42px;
  border: 0;
  border-radius: 9px;
  color: #66736e;
  background: transparent;
  font: inherit;
  cursor: pointer;
}

.scanner__mode--active {
  color: #ffffff;
  background-color: #25a777;
}

.scanner__mode:disabled {
  cursor: default;
  opacity: 0.6;
}

.scanner__camera {
  position: relative;
  overflow: hidden;
  aspect-ratio: 3 / 4;
  border-radius: 18px;
  background-color: #17201d;
}

.scanner__video { touch-action: none; }
.scanner__video,
.scanner__preview {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.scanner__preview {
  position: absolute;
  inset: 0;
  z-index: 1;
}

.scanner__frame {
  position: absolute;
  z-index: 2;
  top: 46%;
  left: 50%;
  border: 2px solid #51b992;
  border-radius: 14px;
  box-shadow:
    0 0 0 999px rgb(0 0 0 / 18%);
  transform: translate(-50%, -50%);
  pointer-events: none;
}

.scanner__frame--barcode {
  width: 82%;
  height: 25%;
}

.scanner__frame--text {
  width: 84%;
  height: 58%;
}

.scanner__overlay {
  position: absolute;
  z-index: 5;
  inset: 0;
  display: grid;
  place-items: center;
  padding: 24px;
  color: #ffffff;
  text-align: center;
  background-color: rgb(0 0 0 / 55%);
}

.scanner__message {
  min-height: 24px;
  margin: 16px 0;
  color: #66736e;
  text-align: center;
}

.scanner__action {
  width: 100%;
  min-height: 48px;
  margin-top: 10px;
  border: 0;
  border-radius: 12px;
  color: #ffffff;
  background-color: #25a777;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

.scanner__action--secondary {
  border: 1px solid #25a777;
  color: #1c8f66;
  background-color: #eefaf5;
}

.scanner__native-input {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}

.scanner-debug {
  margin: 16px 0;
  padding: 14px;
  border: 1px solid #dfe6e3;
  border-radius: 12px;
  color: #56625e;
  background-color: #ffffff;
  font-size: 13px;
}

.scanner-debug__title {
  margin: 0 0 10px;
  color: #17201d;
  font-size: 15px;
}

.scanner-debug p {
  margin: 6px 0;
}

.manual-form { display: grid; gap: var(--tc-space-12); padding: var(--tc-space-16); }
.manual-form input, .manual-form textarea { box-sizing: border-box; width: 100%; min-height: var(--tc-touch); padding: var(--tc-space-12); color: var(--tc-text); background: var(--tc-card); border: 1px solid var(--tc-secondary); border-radius: var(--tc-radius-input); font: var(--tc-font-body); }
.manual-form p { overflow-wrap: anywhere; }
</style>

<style scoped>
.scanner__orientation { display: flex; gap: 8px; margin-bottom: 12px; }
.scanner__header > .scanner__orientation { grid-column: 1 / -1; margin-bottom: 0; }
.scanner__orientation button { display: grid; place-items: center; width: 44px; height: 44px; border: 1px solid #cbd8d3; border-radius: 8px; color: #394b44; background: white; cursor: pointer; }
.scanner__orientation button[aria-pressed="true"] { color: #176c56; border-color: #19845f; background: #e9f6f1; }
.scanner__action { padding: 10px; overflow-wrap: anywhere; }
button:disabled { opacity: .55; cursor: default; }
.scanner--text .scanner__video, .scanner__preview { object-fit: contain; }
.scanner__camera--wide { aspect-ratio: 4 / 3; }
.scanner--text .scanner__frame { display: none; }
@media (orientation: landscape) and (max-height: 600px) {
  .scanner--text { display: grid; grid-template-columns: minmax(0, 1fr) minmax(220px, .6fr); gap: 10px 16px; padding: 12px 20px; align-items: start; }
  .scanner__header { grid-column: 1 / -1; margin-bottom: 0; grid-template-columns: 40px minmax(0, 1fr) auto 210px; }
  .scanner__title { font-size: 20px; }
  .scanner__modes { grid-column: 4; grid-row: 1; }
  .scanner__header > .scanner__orientation { grid-column: 3; grid-row: 1; margin: 0 8px; }
  .scanner__camera { grid-column: 1; width: 100%; height: min(calc(100dvh - 160px), 300px); aspect-ratio: auto; }
  .scanner__actions { grid-column: 2; }
  .scanner__actions .scanner__orientation { margin-bottom: 0; }
  .scanner__action { font-size: 13px; min-height: 44px; padding: 8px; margin-top: 6px; }
  .scanner__message { margin: 0 0 4px; font-size: 12px; }
  .scanner-debug { grid-column: 1 / -1; }
}
@media (orientation: landscape) and (max-height: 600px) and (max-width: 700px) {
  .scanner__title { font-size: 16px; }
}

.scanner { background: var(--tc-canvas, #f6f8f7); color: var(--tc-text, #17201d); max-width: 960px; margin-inline: auto; }
.scanner__header { grid-template-columns: 48px minmax(0, 1fr); }
.scanner__back { width: 48px; height: 48px; color: var(--tc-text); }
.scanner__title { color: var(--tc-text); font: var(--tc-font-title); }
.scanner__modes { background: var(--tc-elevated); border: 1px solid var(--tc-subtle-border); }
.scanner__mode { min-height: 48px; color: var(--tc-secondary); }
.scanner__mode--active { background: var(--tc-brand); color: var(--tc-on-primary); font-weight: 600; }
.scanner__message { color: var(--tc-secondary); }
.scanner__action { min-height: var(--tc-primary-height); border-radius: var(--tc-radius-button); background: var(--tc-brand); color: var(--tc-on-primary); }
.scanner__action--secondary { background: var(--tc-card); color: var(--tc-brand); border-color: var(--tc-brand); }
.scanner__orientation button { width: 48px; height: 48px; background: var(--tc-card); color: var(--tc-text); border-color: var(--tc-subtle-border); }
.scanner__orientation button[aria-pressed="true"] { background: var(--tc-brand); color: var(--tc-on-primary); border-color: var(--tc-brand); }
.scanner-debug { background: var(--tc-card); color: var(--tc-secondary); border-color: var(--tc-subtle-border); }
.scanner-debug__title { color: var(--tc-text); }
@media (orientation: landscape) and (max-height: 600px) and (min-width: 701px) {
  .scanner--text .scanner__header { grid-template-columns: 48px minmax(0, 1fr) auto 210px; }
}
@media (orientation: landscape) and (max-height: 600px) and (max-width: 700px) {
  .scanner--text .scanner__header { grid-template-columns: 48px minmax(0, 1fr); }
  .scanner--text .scanner__modes, .scanner--text .scanner__header > .scanner__orientation { grid-column: 1 / -1; grid-row: auto; }
}
</style>
