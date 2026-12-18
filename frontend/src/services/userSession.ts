import { ref } from 'vue';
import { request } from './http';

export type SessionUser = { id: string; role: string; account_kind: string; display_name: string | null };
export type BrowserSession = { user: SessionUser | null; csrf: string | null; admin: SessionUser | null; admin_csrf: string | null };
export const browserSession = ref<BrowserSession | null>(null);
// Serialize session operations; each refresh observes the server anew.
let tail: Promise<void> = Promise.resolve();
let pending: Promise<BrowserSession> | undefined;
function serialize<T>(operation: () => Promise<T>): Promise<T> {
  const task = tail.then(operation);
  tail = task.then(() => undefined, () => undefined);
  return task;
}
// Broadcast only invalidation, never owner IDs, tokens or preferences.
const channel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('toxicheck.session.v1') : undefined;
let epoch = 0;
function invalidate() {
  epoch++;
  browserSession.value = null;
}
function revalidate() {
  invalidate();
  void refreshSession().catch(() => {});
}
channel?.addEventListener('message', event => {
  if (event.data === 'changed') revalidate();
});
if (typeof window !== 'undefined') {
  window.addEventListener('focus', revalidate);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') revalidate();
  });
}
function publish(state: BrowserSession): BrowserSession {
  const previous = browserSession.value;
  browserSession.value = state;
  if (previous && previous.user?.id !== state.user?.id) channel?.postMessage('changed');
  return state;
}
async function readSession(): Promise<BrowserSession> {
  for (;;) {
    const started = epoch;
    const state = await request<BrowserSession>('/auth/session', { cache: 'no-store' });
    if (started === epoch) return publish(state);
  }
}
export function refreshSession(): Promise<BrowserSession> {
  return serialize(readSession);
}
export function ensureGuestSession(): Promise<BrowserSession> {
  if (pending) return pending;
  const task = serialize(async () => {
    const create = async () => {
      const state = await readSession();
      if (state.user) return state;
      await request<BrowserSession>('/auth/guest', {
        method: 'POST', headers: { 'X-ToxiCheck-Request': '1' }, body: '{}'
      });
      channel?.postMessage('changed');
      return readSession();
    };
    return typeof navigator !== 'undefined' && navigator.locks
      ? navigator.locks.request('toxicheck.guest.v1', create) : create();
  });
  pending = task;
  void task.then(() => { if (pending === task) pending = undefined; }, () => { if (pending === task) pending = undefined; });
  return task;
}
export function csrfHeaders(token: string | null | undefined) {
  if (!token) throw new Error('Сессия истекла. Обновите страницу.');
  return { 'X-ToxiCheck-Request': '1', 'X-CSRF-Token': token };
}
export async function loginAdmin(login: string, password: string) {
  await ensureGuestSession();
  await serialize(async () => {
    const guest = await readSession();
    publish(await request<BrowserSession>('/auth/admin/login', {
      method: 'POST', headers: csrfHeaders(guest.csrf), body: JSON.stringify({ login, password })
    }));
    channel?.postMessage('changed');
  });
}
export async function logoutAdmin(all = false) {
  await serialize(async () => {
    const state = await readSession();
    if (!state.admin) { channel?.postMessage('changed'); return; }
    publish(await request<BrowserSession>(`/auth/admin/logout?all_sessions=${all}`, {
      method: 'POST', headers: csrfHeaders(state.admin_csrf), body: '{}'
    }));
    channel?.postMessage('changed');
  });
}
