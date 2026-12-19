import { shallowRef, watch } from 'vue';
import type { RouteLocationNormalized, RouteLocationRaw } from 'vue-router';
import { browserSession } from '@/services/userSession';

export const scanDestination = shallowRef<RouteLocationRaw>({ name: 'scan' });
export const catalogDestination = shallowRef<RouteLocationRaw>({ name: 'knowledge' });
export const catalogRoot = shallowRef<RouteLocationRaw>({ name: 'knowledge' });
let catalogOrigin = false;
export const scanIngredientActive = shallowRef(false);
let scanResultRoot: RouteLocationRaw | undefined;
const scanIngredientStack: string[] = [];
export function scanBackDestination(): RouteLocationRaw | undefined {
  if (!scanIngredientActive.value) return undefined;
  const id = scanIngredientStack[scanIngredientStack.length - 2];
  return id ? { name: 'ingredient', params: { id }, query: { section: 'scan' } } : (scanResultRoot ?? { name: 'scan' });
}
const catalogStack: string[] = [];
export function catalogBackDestination(): RouteLocationRaw | undefined {
  if (!catalogOrigin) return undefined;
  const id = catalogStack[catalogStack.length - 2];
  return id ? { name: 'ingredient', params: { id }, query: { section: 'catalog' } } : catalogRoot.value;
}
let catalogScroll = 0;
let scrollKey = '';
export const navigationEpoch = shallowRef(0);
let filters: Record<string, string> = {};
export function discardCatalogScroll(): void { catalogScroll = 0; navigationEpoch.value++; }
export function saveCatalogScroll(top: number, key: string): void { if (browserSession.value && catalogOrigin) { catalogScroll = Math.max(0, Math.min(100000, top)); scrollKey = key; } }
export function takeCatalogScroll(key: string): number { const top = browserSession.value && scrollKey === key ? catalogScroll : 0; catalogScroll = 0; scrollKey = ''; return top; }
export function resetNavigation(): void {
  scanIngredientActive.value = false;
  scanIngredientStack.length = 0;
  scanResultRoot = undefined;
  catalogStack.length = 0;
  scanDestination.value = { name: 'scan' };
  catalogDestination.value = { name: 'knowledge' };
  catalogOrigin = false;
  catalogScroll = 0;
  scrollKey = '';
  filters = {};
  catalogRoot.value = { name: 'knowledge' };
  navigationEpoch.value++;
}
watch([() => browserSession.value?.user?.id, () => browserSession.value?.admin?.id, () => browserSession.value === null], resetNavigation, { flush: 'sync' });

export function rememberNavigation(to: RouteLocationNormalized, from: RouteLocationNormalized): void {
  if (!['home', 'history', 'preferences', 'knowledge', 'ingredient', 'scan', 'scan-result'].includes(String(to.name))) {
    resetNavigation();
    return;
  }
  if (!browserSession.value) { resetNavigation(); return; }
  // Only reproducible barcode results may be restored; OCR images and manual text
  // are transient scanner state and must never be copied into navigation history.
  if (to.name === 'scan') { scanDestination.value = { name: 'scan' }; scanResultRoot = undefined; scanIngredientStack.length = 0; }
  if (to.name === 'scan-result') { scanResultRoot = undefined; scanDestination.value = { name: 'scan' }; scanIngredientStack.length = 0; }
  if (to.name !== 'ingredient') scanIngredientActive.value = false;
  if (to.name === 'scan-result' && typeof to.params.barcode === 'string' && /^(?:[0-9]{8}|[0-9]{12,14})$/.test(to.params.barcode)) {
    scanResultRoot = { name: 'scan-result', params: { barcode: to.params.barcode } };
    scanDestination.value = scanResultRoot;
  }
  if (to.name === 'knowledge') {
    catalogOrigin = true;
    catalogStack.length = 0;
    filters = {};
    if (['additives', 'foods'].includes(String(to.query.kind))) filters.kind = String(to.query.kind);
    if (['neutral', 'attention', 'restricted', 'unknown'].includes(String(to.query.status))) filters.status = String(to.query.status);
    // Owner-bound, memory-only destination; never persist search text.
    if (typeof to.query.q === 'string') filters.q = to.query.q.slice(0, 200);
    catalogRoot.value = { name: 'knowledge', query: { ...filters } };
    catalogDestination.value = catalogRoot.value;
    return;
  }
  if (to.name === 'ingredient' && typeof to.params.id === 'string') {
    if (to.query.section === 'scan' || (to.query.section !== 'catalog' && (from.name === 'scan-result' || (from.name === 'ingredient' && scanIngredientActive.value)))) {
      scanIngredientActive.value = true;
      catalogOrigin = false;
      const id = to.params.id;
      const existing = scanIngredientStack.lastIndexOf(id);
      if (existing >= 0) scanIngredientStack.splice(existing + 1);
      else { scanIngredientStack.push(id); if (scanIngredientStack.length > 32) scanIngredientStack.shift(); }
      if (scanResultRoot) scanDestination.value = { name: 'ingredient', params: { id }, query: { section: 'scan' } };
      else scanDestination.value = { name: 'scan' };
      return;
    }
    scanIngredientActive.value = false;
    const saved = catalogDestination.value;
    const restored = ['home', 'history', 'preferences', 'scan', 'scan-result'].includes(String(from.name)) &&
      typeof saved === 'object' && 'name' in saved && saved.name === 'ingredient' &&
      'params' in saved && saved.params?.id === to.params.id;
    catalogOrigin = to.query.section === 'catalog' || from.name === 'knowledge' || (from.name === 'ingredient' && catalogOrigin) || restored;
    if (catalogOrigin) {
      const id = to.params.id;
      const existing = catalogStack.lastIndexOf(id);
      if (existing >= 0) catalogStack.splice(existing + 1);
      else {
        catalogStack.push(id);
        if (catalogStack.length > 32) catalogStack.shift();
      }
      catalogDestination.value = { name: 'ingredient', params: { id }, query: { section: 'catalog' } };
    }
    return;
  }
  catalogOrigin = false;
}
