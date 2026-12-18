import { shallowRef, watch } from 'vue';
import type { RouteLocationNormalized, RouteLocationRaw } from 'vue-router';
import { browserSession } from '@/services/userSession';

export const catalogDestination = shallowRef<RouteLocationRaw>({ name: 'knowledge' });
let catalogOrigin = false;
let catalogScroll = 0;
export function saveCatalogScroll(top: number): void { if (browserSession.value && catalogOrigin) catalogScroll = Math.max(0, Math.min(100000, top)); }
export function takeCatalogScroll(): number { const top = browserSession.value ? catalogScroll : 0; catalogScroll = 0; return top; }
export function resetNavigation(): void {
  catalogDestination.value = { name: 'knowledge' };
  catalogOrigin = false;
  catalogScroll = 0;
}
watch([() => browserSession.value?.user?.id, () => browserSession.value?.admin?.id, () => browserSession.value === null], resetNavigation, { flush: 'sync' });

export function rememberNavigation(to: RouteLocationNormalized, from: RouteLocationNormalized): void {
  if (!['home', 'history', 'preferences', 'knowledge', 'ingredient', 'scan', 'scan-result'].includes(String(to.name))) {
    resetNavigation();
    return;
  }
  if (to.name === 'knowledge') {
    catalogOrigin = true;
    catalogDestination.value = { name: 'knowledge' };
    return;
  }
  if (to.name === 'ingredient' && typeof to.params.id === 'string') {
    const saved = catalogDestination.value;
    const restored = ['home', 'history', 'preferences'].includes(String(from.name)) &&
      typeof saved === 'object' && 'name' in saved && saved.name === 'ingredient' &&
      'params' in saved && saved.params?.id === to.params.id;
    catalogOrigin = from.name === 'knowledge' || (from.name === 'ingredient' && catalogOrigin) || restored;
    if (catalogOrigin) catalogDestination.value = { name: 'ingredient', params: { id: to.params.id } };
    return;
  }
  catalogOrigin = false;
}
