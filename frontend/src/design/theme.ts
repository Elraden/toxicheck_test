import { computed, readonly, ref } from 'vue';

export type ThemePreference = 'system' | 'light' | 'dark';
const key = 'toxicheck.theme';
function readPreference(): ThemePreference {
  try {
    const value = window.localStorage.getItem(key);
    return value === 'light' || value === 'dark' ? value : 'system';
  } catch {
    return 'system';
  }
}
const preference = ref<ThemePreference>(readPreference());
const media = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
  ? window.matchMedia('(prefers-color-scheme: dark)') : undefined;
const systemDark = ref(media?.matches ?? false);
media?.addEventListener?.('change', event => { systemDark.value = event.matches; });
const resolved = computed(() => preference.value === 'system'
  ? (systemDark.value ? 'dark' : 'light') : preference.value);

function setTheme(value: ThemePreference): void {
  preference.value = value;
  try { window.localStorage.setItem(key, value); } catch { /* Session-only fallback. */ }
}

export function useDesignTheme() {
  return { preference: readonly(preference), resolved, setTheme };
}
