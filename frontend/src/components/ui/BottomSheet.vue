<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue';
import { useRouter } from 'vue-router';
const router = useRouter();
defineProps<{ title: string }>();
const emit = defineEmits<{ close: [] }>();
const dialog = ref<HTMLDialogElement | null>(null);
let opener: HTMLElement | null = null;
let marker = '';
let disposed = false;
let opening: Promise<unknown> | undefined;
let closing = false;
let afterClose: (() => void) | undefined;
function finishClose() { const action = afterClose; afterClose = undefined; emit('close'); action?.(); }
function onBack() { if (marker && history.state?.tcSheet !== marker) finishClose(); }
async function closeSheet(action?: () => void) {
  if (closing) return;
  closing = true;
  afterClose = action;
  await opening;
  if (disposed) return;
  if (marker && history.state?.tcSheet === marker) router.back();
  else finishClose();
}
defineExpose({ closeSheet });
onMounted(() => {
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  dialog.value?.showModal();
  marker = crypto.randomUUID();
  opening = router.push({ path: router.currentRoute.value.path, query: router.currentRoute.value.query, hash: router.currentRoute.value.hash, force: true, state: { tcSheet: marker } }).catch(() => undefined);
  window.addEventListener('popstate', onBack);
});
onBeforeUnmount(() => {
  disposed = true;
  window.removeEventListener('popstate', onBack);
  if (marker && history.state?.tcSheet === marker) {
    const state = { ...history.state };
    delete state.tcSheet;
    history.replaceState(state, '', location.href);
  }
  dialog.value?.close();
  if (opener?.isConnected) opener.focus({ preventScroll: true });
});
</script>
<template>
  <dialog ref="dialog" class="sheet" :aria-label="title" @cancel.prevent="closeSheet()">
    <header><h2>{{ title }}</h2><button autofocus type="button" @click="closeSheet()">Закрыть</button></header>
    <slot />
  </dialog>
</template>
<style scoped>
.sheet { position: fixed; inset: auto 0 0; margin: 0 auto; width: min(100%, 640px); max-width: 100%; max-height: 85dvh; overflow: auto; overscroll-behavior: contain; box-sizing: border-box; padding: 20px 20px calc(20px + env(safe-area-inset-bottom)); border: 1px solid var(--tc-subtle-border); border-radius: 24px 24px 0 0; background: var(--tc-card); color: var(--tc-text); overflow-wrap: anywhere; }
.sheet::backdrop { background: rgb(0 0 0 / .55); }
header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
button { min-height: 48px; color: var(--tc-brand); background: var(--tc-elevated); border: 1px solid var(--tc-subtle-border); border-radius: 12px; padding: 8px 12px; }
button:focus-visible { outline: 2px solid var(--tc-focus); }
</style>
