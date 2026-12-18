import { shallowRef } from 'vue';
import type { RouteLocationNormalized, RouteLocationRaw } from 'vue-router';

// Only public catalog navigation is restorable. Never retain result routes,
// query strings, captured images, or research context.
export const catalogDestination = shallowRef<RouteLocationRaw>({ name: 'knowledge' });
export function rememberNavigation(to: RouteLocationNormalized, from: RouteLocationNormalized): void {
  const consumer = ['home', 'history', 'preferences', 'knowledge', 'ingredient', 'scan', 'scan-result'];
  if (!consumer.includes(String(to.name))) {
    catalogDestination.value = { name: 'knowledge' };
    return;
  }
  if (to.name === 'knowledge') catalogDestination.value = { name: 'knowledge' };
  if (to.name === 'ingredient' && (from.name === 'knowledge' || from.name === 'ingredient') &&
      typeof to.params.id === 'string' && from.name !== 'scan-result') {
    // A detail reached from a result is not a catalog stack entry.
    if (from.name === 'knowledge' || (typeof catalogDestination.value === 'object' &&
        'name' in catalogDestination.value && catalogDestination.value.name === 'ingredient')) {
      catalogDestination.value = { name: 'ingredient', params: { id: to.params.id } };
    }
  }
}
