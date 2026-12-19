<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue';
const emit = defineEmits<{ close: [] }>();
const dialog = ref<HTMLDialogElement | null>(null);
const heading = ref<HTMLElement | null>(null);
const index = ref(0);
const rect = ref({ x: 0, y: 0, width: 0, height: 0 });
const steps = [
  { target: 'scan', title: 'Сканирование', text: 'Эта кнопка открывает сканер. Во время обучения камера не запускается.' },
  { target: 'methods', title: 'Способы проверки', text: 'Выберите штрихкод, фотографию или ручной ввод состава.' },
  { target: 'tools', title: 'Каталог и исключения', text: 'Здесь можно изучать ингредиенты и настраивать личные исключения.' }
];
const step = computed(() => steps[index.value]!);
let opener: HTMLElement | null = null;
let observer: ResizeObserver | undefined;
function target() { return document.querySelector<HTMLElement>('[data-tour="' + step.value.target + '"]'); }
function measure() {
  const r = target()?.getBoundingClientRect();
  if (!r) { rect.value = { x: 0, y: 0, width: 0, height: 0 }; return; }
  const x = Math.max(0, r.left), y = Math.max(0, r.top);
  rect.value = { x, y, width: Math.max(0, Math.min(innerWidth, r.right) - x), height: Math.max(0, Math.min(innerHeight, r.bottom) - y) };
}
async function showStep() {
  await nextTick();
  observer?.disconnect();
  const el = target();
  el?.scrollIntoView({ block: 'start', behavior: 'instant' });
  if (el) observer?.observe(el);
  measure();
  heading.value?.focus({ preventScroll: true });
}
function move(delta: number) { index.value += delta; void showStep(); }
onMounted(() => {
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  dialog.value?.showModal();
  if (typeof ResizeObserver !== 'undefined') observer = new ResizeObserver(measure);
  window.addEventListener('resize', measure);
  window.addEventListener('scroll', measure, true);
  window.visualViewport?.addEventListener('resize', measure);
  void showStep();
});
onBeforeUnmount(() => {
  observer?.disconnect();
  window.removeEventListener('resize', measure);
  window.removeEventListener('scroll', measure, true);
  window.visualViewport?.removeEventListener('resize', measure);
  dialog.value?.close();
  if (opener?.isConnected) opener.focus({ preventScroll: true });
});
</script>
<template>
  <dialog ref="dialog" class="spotlight" aria-labelledby="spotlight-title" @cancel.prevent="emit('close')">
    <div v-if="rect.width && rect.height" class="spotlight__ring" aria-hidden="true" :style="{ left: rect.x + 'px', top: rect.y + 'px', width: rect.width + 'px', height: rect.height + 'px' }"></div>
    <section class="spotlight__panel">
      <p>Обзор интерфейса · {{ index + 1 }} из {{ steps.length }}</p>
      <h2 id="spotlight-title" ref="heading" tabindex="-1">{{ step.title }}</h2>
      <p>{{ step.text }}</p>
      <div class="spotlight__actions">
        <button type="button" @click="emit('close')">Пропустить</button>
        <button v-if="index > 0" type="button" @click="move(-1)">Назад</button>
        <button v-if="index < steps.length - 1" type="button" @click="move(1)">Далее</button>
        <button v-else type="button" @click="emit('close')">Завершить</button>
      </div>
    </section>
  </dialog>
</template>
<style scoped>
.spotlight { position: fixed; inset: 0; margin: 0; padding: 0; border: 0; width: 100%; height: 100%; max-width: none; max-height: none; background: transparent; color: var(--tc-text); overflow: hidden; }
.spotlight::backdrop { background: transparent; }
.spotlight__ring { position: fixed; box-sizing: border-box; border: 3px solid var(--tc-focus); box-shadow: 0 0 0 200vmax rgb(0 0 0 / .65); pointer-events: none; border-radius: 12px; }
.spotlight__panel { position: absolute; bottom: max(12px, env(safe-area-inset-bottom)); left: 50%; transform: translateX(-50%); width: min(560px, calc(100% - 24px)); max-height: 45%; overflow: auto; box-sizing: border-box; padding: 16px; background: var(--tc-card); color: var(--tc-text); border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-card); overflow-wrap: anywhere; }
.spotlight__actions { display: flex; flex-wrap: wrap; gap: 8px; }
.spotlight button { min-height: 48px; padding: 8px 12px; background: var(--tc-card); color: var(--tc-text); border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-button); font: inherit; }
.spotlight button:focus-visible, .spotlight h2:focus-visible { outline: 2px solid var(--tc-focus); }
</style>
