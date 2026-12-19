import { test as base, expect } from '@playwright/test';
const origin = 'http://127.0.0.1:5181';
export const test = base.extend({
  context: async ({ context }, use) => {
    const unexpected = [];
    await context.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url());
      if (url.origin !== origin) { unexpected.push('external request'); return route.abort(); }
      if (url.pathname.startsWith('/api/')) {
        if (req.method() === 'GET' && url.pathname === '/api/auth/session')
          return route.fulfill({ json: { user: null, csrf: null, admin: null, admin_csrf: null } });
        unexpected.push(req.method() + ' ' + url.pathname);
        return route.fulfill({ status: 503, json: { detail: 'Unmocked endpoint' } });
      }
      if (!['GET','HEAD'].includes(req.method())) { unexpected.push('unexpected local method'); return route.abort(); }
      return route.continue();
    });
    await context.routeWebSocket('**/*', ws => { unexpected.push('websocket'); ws.close(); });
    await use(context);
    expect(unexpected, 'Unexpected requests must be investigated, not silently allowed').toEqual([]);
  },
});
export { expect };
