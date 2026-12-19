import {
  computed,
  ref
} from 'vue';

import {
  BrowserMultiFormatOneDReader,
  type IScannerControls
} from '@zxing/browser';

import {
  BarcodeFormat,
  DecodeHintType
} from '@zxing/library';

import { useScannerStore } from '@/stores/scanner';

import type {
  ExtendedCameraCapabilities,
  ExtendedCameraConstraints,
  ExtendedCameraSettings
} from '@/types/camera';

type BarcodeDetectedHandler = (
  barcode: string
) => void | Promise<void>;

const cameraConstraints: MediaStreamConstraints = {
  audio: false,

  video: {
    facingMode: {
      ideal: 'environment'
    },

    width: {
      ideal: 1280
    },

    height: {
      ideal: 720
    },

    frameRate: {
      ideal: 30,
      max: 30
    }
  }
};

const expectedScannerErrors = new Set([
  'NotFoundException',
  'ChecksumException',
  'FormatException'
]);

function createCodeReader() {
  const hints = new Map<
    DecodeHintType,
    BarcodeFormat[]
  >();

  hints.set(
    DecodeHintType.POSSIBLE_FORMATS,
    [
      BarcodeFormat.EAN_13,
      BarcodeFormat.EAN_8,
      BarcodeFormat.UPC_A,
      BarcodeFormat.UPC_E
    ]
  );

  return new BrowserMultiFormatOneDReader(
    hints,

    {
      delayBetweenScanAttempts: 100,
      delayBetweenScanSuccess: 500
    }
  );
}

export function useCameraScanner() {
  const scannerStore = useScannerStore();

  const videoElement =
    ref<HTMLVideoElement | null>(null);

  const exposure = ref(0);

  const cameraCapabilities =
    ref<ExtendedCameraCapabilities | null>(null);

  let generation = 0;
  let constraintTail: Promise<void> = Promise.resolve();
  let barcodeTail: Promise<void> = Promise.resolve();

  let mediaStream: MediaStream | null = null;
  let cameraTrack: MediaStreamTrack | null = null;
  let scannerControls: IScannerControls | null = null;

  const canZoom = computed(() => {
    const capability =
      cameraCapabilities.value?.zoom;

    return Boolean(
      capability &&
      capability.max > capability.min
    );
  });

  const canUseExposure = computed(() => {
    const capability = cameraCapabilities.value?.exposureCompensation;
    return Boolean(capability && capability.max > capability.min);
  });
  const exposureMin = computed(() => cameraCapabilities.value?.exposureCompensation?.min ?? 0);
  const exposureMax = computed(() => cameraCapabilities.value?.exposureCompensation?.max ?? 0);
  const exposureStep = computed(() => cameraCapabilities.value?.exposureCompensation?.step ?? 0.1);

  const canUseTorch = computed(() => {
    return (
      cameraCapabilities.value?.torch === true
    );
  });

  const zoomMin = computed(() => {
    return (
      cameraCapabilities.value?.zoom?.min ?? 1
    );
  });

  const zoomMax = computed(() => {
    return (
      cameraCapabilities.value?.zoom?.max ?? 1
    );
  });

  const zoomStep = computed(() => {
    return (
      cameraCapabilities.value?.zoom?.step ??
      0.1
    );
  });

  async function applyCameraConstraint(
    constraint: ExtendedCameraConstraints
  ): Promise<void> {
    const track = cameraTrack;
    const epoch = generation;
    if (!track) return;
    const task = constraintTail.then(async () => {
      if (epoch !== generation || track !== cameraTrack) return;
      await track.applyConstraints({ advanced: [constraint as MediaTrackConstraintSet] });
      if (epoch !== generation || track !== cameraTrack) return;
      const settings = track.getSettings() as ExtendedCameraSettings;
      const caps = cameraCapabilities.value;
      if (constraint.zoom !== undefined) {
        if (typeof settings.zoom === 'number') scannerStore.setZoom(settings.zoom);
        if (caps && (settings.zoom === undefined || Math.abs(settings.zoom - constraint.zoom) > (caps.zoom?.step ?? 0.1))) cameraCapabilities.value = { ...caps, zoom: undefined };
      }
      if (constraint.torch !== undefined) {
        scannerStore.setTorchEnabled(settings.torch === true);
        if (caps && settings.torch !== constraint.torch) cameraCapabilities.value = { ...caps, torch: false };
      }
      if (constraint.exposureCompensation !== undefined) {
        if (typeof settings.exposureCompensation === 'number') exposure.value = settings.exposureCompensation;
        if (caps && (settings.exposureCompensation === undefined || Math.abs(settings.exposureCompensation - constraint.exposureCompensation) > (caps.exposureCompensation?.step ?? 0.1))) cameraCapabilities.value = { ...caps, exposureCompensation: undefined };
      }
    });
    constraintTail = task.catch(() => undefined);
    await task;
  }

  async function enableContinuousFocus():
    Promise<void> {
    const modes =
      cameraCapabilities.value?.focusMode;

    if (
      !cameraTrack ||
      !modes?.includes('continuous')
    ) {
      return;
    }

    try {
      await applyCameraConstraint({
        focusMode: 'continuous'
      });
    } catch (error) {
      // Отсутствие управления фокусом не должно
      // останавливать сам сканер.
      console.warn(
        'Не удалось включить автофокус:',
        error
      );
    }
  }

  async function setZoom(
    requestedZoom: number
  ): Promise<void> {
    const capability =
      cameraCapabilities.value?.zoom;

    if (!cameraTrack || !capability) {
      return;
    }

    const epoch = generation;
    if (!Number.isFinite(requestedZoom)) return;

    const normalizedZoom = Math.min(
      capability.max,

      Math.max(
        capability.min,
        requestedZoom
      )
    );

    try {
      await applyCameraConstraint({
        zoom: normalizedZoom
      });
    } catch (error) {
      if (epoch !== generation) return;
      if (cameraCapabilities.value) cameraCapabilities.value = { ...cameraCapabilities.value, zoom: undefined };

      scannerStore.setScannerMessage(
        'Камера не разрешила изменить увеличение'
      );

      console.error(
        'Ошибка изменения zoom:',
        error
      );
    }
  }

  async function setExposure(value: number): Promise<void> {
    const capability = cameraCapabilities.value?.exposureCompensation;
    const track = cameraTrack;
    if (!track || !capability || !Number.isFinite(value)) return;
    const epoch = generation;
    const normalized = Math.min(capability.max, Math.max(capability.min, value));
    try {
      await applyCameraConstraint({ exposureCompensation: normalized });

    } catch (error) {
      if (epoch !== generation) return;
      if (cameraCapabilities.value) cameraCapabilities.value = { ...cameraCapabilities.value, exposureCompensation: undefined };
      scannerStore.setScannerMessage('Управление экспозицией недоступно на этой камере');
      console.warn('Не удалось изменить экспозицию:', error);
    }
  }

  async function toggleTorch(): Promise<void> {
    if (
      !cameraTrack ||
      !canUseTorch.value
    ) {
      return;
    }

    const epoch = generation;
    const nextValue =
      !scannerStore.torchEnabled;

    try {
      await applyCameraConstraint({
        torch: nextValue
      });


    } catch (error) {
      if (epoch !== generation) return;
      if (cameraCapabilities.value) cameraCapabilities.value = { ...cameraCapabilities.value, torch: false };

      scannerStore.setScannerMessage(
        'Не удалось переключить фонарик'
      );

      console.error(
        'Ошибка фонарика:',
        error
      );
    }
  }

  async function configureActiveStream():
    Promise<void> {
    const video = videoElement.value;

    if (!video) {
      throw new Error(
        'Не найден элемент камеры'
      );
    }

    const stream =
      video.srcObject as MediaStream | null;

    if (!stream) {
      throw new Error(
        'Поток камеры не найден'
      );
    }

    const track = stream.getVideoTracks()[0];

    if (!track) {
      throw new Error(
        'Видеодорожка камеры не найдена'
      );
    }

    mediaStream = stream;
    cameraTrack = track;

    const settings =
      track.getSettings() as ExtendedCameraSettings;

    exposure.value = settings.exposureCompensation ?? 0;

    const width =
      settings.width ?? video.videoWidth;

    const height =
      settings.height ?? video.videoHeight;

    scannerStore.setCameraResolution(
      `${width} × ${height}`
    );

    try {
      cameraCapabilities.value =
        track.getCapabilities() as
          ExtendedCameraCapabilities;
    } catch (error) {
      cameraCapabilities.value = null;

      console.warn(
        'Браузер не вернул возможности камеры:',
        error
      );

      return;
    }

    const epoch = generation;
    await enableContinuousFocus();
    if (epoch !== generation) return;

    const zoomCapability =
      cameraCapabilities.value?.zoom;

    if (zoomCapability) {
      const currentZoom =
        settings.zoom ??
        scannerStore.zoom ??
        zoomCapability.min;

      const normalizedZoom = Math.min(
        zoomCapability.max,

        Math.max(
          zoomCapability.min,
          currentZoom
        )
      );

      scannerStore.setZoom(normalizedZoom);
    }
  }

  async function openCamera(orientation: 'landscape' | 'portrait' = 'landscape'): Promise<void> {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error(
        'Браузер не поддерживает работу с камерой'
      );
    }

    const video = videoElement.value;

    if (!video) {
      throw new Error(
        'Не найден элемент для вывода камеры'
      );
    }

    const epoch = generation;
    await barcodeTail;
    if (epoch !== generation) return;
    const stream =
      await navigator.mediaDevices.getUserMedia(
        { audio: false, video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: orientation === 'landscape' ? 1920 : 1080 },
          height: { ideal: orientation === 'landscape' ? 1080 : 1920 }
        } }
      );

    if (epoch !== generation) {
      stream.getTracks().forEach(track => track.stop());
      return;
    }
    mediaStream = stream;
    video.srcObject = stream;

    try {
      await video.play();
      if (epoch !== generation) return;
      await configureActiveStream();
    } catch (error) {
      stream
        .getTracks()
        .forEach((track) => track.stop());

      if (video.srcObject === stream) video.srcObject = null;
      if (epoch !== generation) return;
      releaseMediaTracks();
      throw error;
    }
  }

  function releaseMediaTracks(): void {
    const streams = new Set<MediaStream>();

    if (mediaStream) {
      streams.add(mediaStream);
    }

    const videoStream =
      videoElement.value
        ?.srcObject as MediaStream | null;

    if (videoStream) {
      streams.add(videoStream);
    }

    streams.forEach((stream) => {
      stream
        .getTracks()
        .forEach((track) => track.stop());
    });

    mediaStream = null;
    cameraTrack = null;
    cameraCapabilities.value = null;
    exposure.value = 0;

    scannerStore.setTorchEnabled(false);
    scannerStore.setCameraResolution('Не определено');

    if (videoElement.value) {
      videoElement.value.pause();
      videoElement.value.srcObject = null;
    }
  }

  function stopCamera(): void {
    generation++;
    constraintTail = Promise.resolve();
    try {
      scannerControls?.stop();
    } catch (error) {
      console.warn(
        'Ошибка остановки ZXing:',
        error
      );
    }

    scannerControls = null;

    releaseMediaTracks();

    scannerStore.setScannerStarted(false);
  }

  function startBarcodeScanning(onDetected: BarcodeDetectedHandler): Promise<void> {
    const epoch = generation;
    const task = barcodeTail.then(async () => {
      if (epoch !== generation) return;
      try { await startBarcodeSession(onDetected, epoch); }
      catch (error) {
        // No subsequent queued camera startup can run until this task settles.
        try { scannerControls?.stop(); } finally { scannerControls = null; releaseMediaTracks(); }
        if (epoch === generation) throw error;
      }
    });
    barcodeTail = task.catch(() => undefined);
    return task;
  }

  async function startBarcodeSession(onDetected: BarcodeDetectedHandler, epoch: number): Promise<void> {
    const codeReader = createCodeReader();
    const video = videoElement.value;

    if (!video) {
      throw new Error(
        'Не найден элемент для вывода камеры'
      );
    }

    let resultHandled = false;
    let attempts = 0;

    scannerStore.setScannerStarted(false);
    scannerStore.setScannerMessage(
      'Запускаем ZXing'
    );

    const controlsForSession =
      await codeReader.decodeFromConstraints(
        cameraConstraints,

        video,

        (result, error, controls) => {
          if (epoch !== generation || resultHandled) {
            return;
          }

          attempts += 1;

          // Не обновляем Pinia на каждом кадре,
          // иначе диагностика будет постоянно
          // перерисовывать DOM.
          if (attempts % 5 === 0) {
            scannerStore.setScanAttempts(
              attempts
            );

            scannerStore.setScannerMessage(
              'Ищем штрихкод…'
            );
          }

          if (result) {
            resultHandled = true;

            const detectedCode =
              result.getText();

            scannerStore.setScanAttempts(
              attempts
            );

            scannerStore.setBarcode(
              detectedCode
            );

            scannerStore.setScannerMessage(
              `Найден код: ${detectedCode}`
            );

            navigator.vibrate?.(100);

            controls.stop();
            scannerControls = null;

            releaseMediaTracks();

            scannerStore.setScannerStarted(
              false
            );

            void Promise.resolve()
              .then(() =>
                epoch === generation ? onDetected(detectedCode) : undefined
              )
              .catch((handlerError) => {
                console.error(
                  'Ошибка обработки штрихкода:',
                  handlerError
                );
              });

            return;
          }

          if (
            error &&
            !expectedScannerErrors.has(
              error.name
            )
          ) {
            scannerStore.setScannerMessage(
              `${error.name}: ${error.message}`
            );

            console.error(
              'Ошибка ZXing:',
              error
            );
          }
        }
      );

    if (epoch !== generation || resultHandled) {
      controlsForSession.stop();
      if (epoch !== generation) releaseMediaTracks();
      return;
    }
    scannerControls = controlsForSession;
    await configureActiveStream();
    if (epoch !== generation || resultHandled) return;

    scannerStore.setScannerStarted(true);
    scannerStore.setScannerMessage(
      'ZXing запущен, ищем штрихкод'
    );
  }

  function captureCurrentFrame(): string {
    const video = videoElement.value;

    if (
      !video ||
      video.videoWidth === 0 ||
      video.videoHeight === 0
    ) {
      throw new Error(
        'Камера ещё не готова'
      );
    }

    const canvas =
      document.createElement('canvas');

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;

    const context =
      canvas.getContext('2d');

    if (!context) {
      throw new Error(
        'Не удалось обработать изображение'
      );
    }

    context.drawImage(
      video,
      0,
      0,
      canvas.width,
      canvas.height
    );

    return canvas.toDataURL(
      'image/jpeg',
      0.9
    );
  }

  return {
    videoElement,

    cameraCapabilities,

    canZoom,
    canUseTorch,

    zoomMin,
    zoomMax,
    zoomStep,

    openCamera,
    startBarcodeScanning,
    stopCamera,

    setZoom,
    toggleTorch,

    captureCurrentFrame,
    canUseExposure, exposureMin, exposureMax, exposureStep, exposure, setExposure
  };
}
