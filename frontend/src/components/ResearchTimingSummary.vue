<script setup lang="ts">
import { duration, type FinalTimings } from '@/services/research';
defineProps<{timings:FinalTimings}>();
</script>
<template>
  <div class="research-form" aria-label="Итоговые замеры">
    <h3>Итоговое время</h3>
    <p>Ручная проверка (UTCT): {{duration(timings.manual_duration_ms)}}</p>
    <p>ToxiCheck OCR (UTCT): {{duration(timings.app_duration_ms)}}</p>
    <p>App E2E OCR: {{duration(timings.ocr_e2e_ms)}}</p>
    <p v-if="timings.barcode_required">App E2E Barcode: {{duration(timings.barcode_e2e_ms)}}</p>
  </div>
</template>
