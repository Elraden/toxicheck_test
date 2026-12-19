import { ref, watch } from 'vue';
import { ApiError, request } from './http';
import { browserSession, csrfHeaders, ensureGuestSession, refreshSession } from './userSession';

export const exclusionsStorageKey = 'toxicheck.personal-exclusions';
const keyFor = (id: string) => `${exclusionsStorageKey}.owner.${encodeURIComponent(id)}`;
export function readPersonalExclusions(): string[] {
  return [...personalExclusions.value];
}
type ServerPreferences = { excludedIngredientIds: string[]; revision: number; localImported: boolean; unresolvedIds: string[] };
export const personalExclusions = ref<string[]>([]);
export const preferencesLoaded = ref(false);
export const preferencesSaving = ref(false);
export const preferencesError = ref('');
export const preferencesNotice = ref('');
let confirmedIds: string[] = [];
let pendingIds: string[] | undefined;
export const preferencesRetryable = ref(false);
let revision = 0;
let owner = '';
let generation = 0;
let loading: Promise<void> | undefined;
let writing: Promise<void> | undefined;
let dirty = false;
let controller = new AbortController();
watch(() => browserSession.value?.user?.id ?? '', id => {
  generation++;
  controller.abort();
  controller = new AbortController();
  owner = id;
  revision = 0;
  confirmedIds = [];
  pendingIds = undefined;
  preferencesRetryable.value = false;
  loading = writing = undefined;
  dirty = false;
  personalExclusions.value = [];
  preferencesLoaded.value = preferencesSaving.value = false;
  preferencesError.value = preferencesNotice.value = '';
}, { flush: 'sync', immediate: true });
function cache(id: string, ids: string[]) {
  try { localStorage.setItem(keyFor(id), JSON.stringify(ids)); }
  catch { preferencesNotice.value = 'Браузер не разрешил сохранить локальную копию настроек.'; }
}
const sameIds = (a: string[], b: string[]) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
const active = (g: number, id: string) => generation === g && owner === id && browserSession.value?.user?.id === id;

export async function loadPersonalPreferences(force = false): Promise<void> {
  const session = await ensureGuestSession();
  const id = session.user?.id;
  if (!id || owner !== id) return;
  if (loading) return loading;
  if (preferencesLoaded.value && !force) return;
  if (writing) { const waitingGeneration = generation; await writing; if (active(waitingGeneration, id)) return loadPersonalPreferences(force); return; }
  const g = generation;
  const signal = controller.signal;
  const task = (async () => {
    preferencesError.value = '';
    let data = await request<ServerPreferences>('/preferences/me', { cache: 'no-store', signal });
    if (!active(g, id)) return;
    if ((await refreshSession()).user?.id !== id || !active(g, id)) return;
    if (!data.localImported) {
      // Legacy storage has no verified owner. Never read or import it.
      data = await request<ServerPreferences>('/preferences/me/import', {
        method: 'POST', headers: csrfHeaders(browserSession.value?.csrf), body: JSON.stringify({ excludedIngredientIds: [] }), signal
      });
      if (!active(g, id)) return;
    }
    if ((await refreshSession()).user?.id !== id || !active(g, id)) return;
    revision = data.revision;
    confirmedIds = [...data.excludedIngredientIds];
    personalExclusions.value = [...confirmedIds];
    cache(id, data.excludedIngredientIds);
    dirty = false;
    pendingIds = undefined;
    preferencesRetryable.value = false;
    preferencesLoaded.value = true;
  })().catch(error => {
    if (!active(g, id)) return;
    preferencesError.value = error instanceof Error ? error.message : 'Не удалось загрузить профиль';
    throw error;
  });
  loading = task;
  try { await task; } finally { if (loading === task) loading = undefined; }
}

export function savePersonalPreferences(): Promise<void> {
  if (writing) return writing;
  if (!preferencesLoaded.value || !owner) return Promise.resolve();
  const id = owner, g = generation, signal = controller.signal;
  if (!pendingIds) return Promise.resolve();
  dirty = true;
  const task = (async () => {
    preferencesSaving.value = true;
    preferencesError.value = '';
    try {
      const session = await ensureGuestSession();
      if (session.user?.id !== id || !active(g, id)) return;
      while (dirty && active(g, id)) {
        const currentSession = await refreshSession();
        if (currentSession.user?.id !== id || !active(g, id)) return;
        dirty = false;
        const ids = [...(pendingIds ?? confirmedIds)];
        let result: ServerPreferences;
        try {
          result = await request<ServerPreferences>('/preferences/me', { method: 'PUT', headers: csrfHeaders(currentSession.csrf),
            body: JSON.stringify({ excludedIngredientIds: ids, revision }), signal });
        } catch (error) {
          if (!active(g, id)) return;
          if (!(error instanceof ApiError) || error.status !== 409) throw error;
          if ((await refreshSession()).user?.id !== id || !active(g, id)) return;
          const current = await request<ServerPreferences>('/preferences/me', { cache: 'no-store', signal });
          if (!active(g, id)) return;
          if (!sameIds(current.excludedIngredientIds, ids)) throw error;
          result = current;
        }
        if (!active(g, id)) return;
        if ((await refreshSession()).user?.id !== id || !active(g, id)) return;
        revision = result.revision;
        confirmedIds = [...result.excludedIngredientIds];
        cache(id, confirmedIds);
        if (!dirty) { personalExclusions.value = [...confirmedIds]; pendingIds = undefined; preferencesRetryable.value = false; }
      }
    } catch (error) {
      if (!active(g, id)) return;
      dirty = false;
      preferencesRetryable.value = !!pendingIds && !(error instanceof ApiError && error.status === 409);
      if (!preferencesRetryable.value) pendingIds = undefined;
      personalExclusions.value = [...confirmedIds];
      preferencesError.value = error instanceof Error ? error.message : 'Не удалось сохранить исключения';
    } finally { if (active(g, id)) preferencesSaving.value = false; }
  })();
  writing = task;
  void task.finally(() => { if (writing === task) writing = undefined; });
  return task;
}

export function setPersonalExclusions(ids: string[]) {
  if (!preferencesLoaded.value || !owner || !active(generation, owner)) return;
  pendingIds = [...new Set(ids)];
  personalExclusions.value = [...pendingIds];
  dirty = true;
  void savePersonalPreferences();
}
