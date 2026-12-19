import { test as base, expect } from '@playwright/test';
const origin = 'http://127.0.0.1:5181';
const items = ['a','b','milk'].map(id => ({id, name: 'Synthetic '+id, code: null, category: null, severity: 'unknown'}));
const sessionFor = (id, admin = false) => ({user: id ? {id, role:'user', account_kind:'guest', display_name:null} : null, csrf:id ? 'synthetic-'+id : null, admin:admin ? {id:'synthetic-admin',role:'admin',account_kind:'admin',display_name:null} : null, admin_csrf:admin ? 'synthetic-admin-token' : null});
const allowed = p => ['/','/favicon.ico','/@vite/client','/@vite/env','/app/home','/app/history','/app/knowledge','/app/preferences','/app/scan','/app/admin','/app/research/invitation','/app/research/tasks/11111111-1111-4111-8111-111111111111','/app/research/run1','/app/research/barcode-run'].includes(p) || /^\/app\/knowledge\/[ab]$/.test(p) || /^\/(src|node_modules\/\.vite\/deps)\/[\w./@-]+$/.test(p);
export const test = base.extend({
  mock: async ({}, use) => {
    await use({owner:null, preferences:{a:['a'],b:['b']}, revisions:{a:1,b:1}, admin:false, holdRead:null, holdWrite:null, handlers:new Map()});
  },
  context: async ({context, mock}, use) => {
    const unexpected = [];
    await context.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url()), p = url.pathname, method = req.method();
      const json = (body, status=200) => route.fulfill({status,json:body});
      if (url.origin !== origin) { unexpected.push('external request'); return route.abort(); }
      const handler = mock.handlers.get(method+' '+p);
      if (handler && (['POST /api/scan/composition','POST /api/analysis','POST /api/scan/corrections',"POST /api/research/invitations/exchange","GET /api/research/enrollments/11111111-1111-4111-8111-111111111111","POST /api/research/enrollments/11111111-1111-4111-8111-111111111111/rating","POST /api/research/runs","GET /api/research/runs/run1","GET /api/research/runs/barcode-run","POST /api/research/runs/barcode-run/barcode/attempts","POST /api/research/runs/barcode-run/stage"].includes(method+' '+p) || (method==='POST' && /^\/api\/research\/runs\/barcode-run\/barcode\/attempts\/[0-9a-f-]{36}\/(finish|timing)$/.test(p)))) return handler(req,json);
      if (p === '/api/auth/session' && method === 'GET') return json(sessionFor(mock.owner, mock.admin));
      if (p === '/api/auth/guest' && method === 'POST' && req.headers()['x-toxicheck-request'] === '1') {
        mock.owner ??= 'a'; return json(sessionFor(mock.owner, mock.admin));
      }
      const owner = mock.owner;
      const snapshot = () => ({excludedIngredientIds:[...mock.preferences[owner]],revision:mock.revisions[owner],localImported:true,unresolvedIds:[]});
      const validCsrf = token => !!token && req.headers()['x-toxicheck-request'] === '1' && req.headers()['x-csrf-token'] === token;
      if (p === '/api/preferences/me' && ['GET','PUT'].includes(method)) {
        if (!owner) return json({detail:'Unauthorized'},401);
        if (method === 'GET') {
          const data = snapshot(), hold = mock.holdRead;
          if (hold) { mock.holdRead = null; hold.started(req); await hold.release; }
          return json(data);
        }
        if (!validCsrf('synthetic-'+owner)) return json({detail:'CSRF'},403);
        const body = req.postDataJSON();
        if (!Array.isArray(body?.excludedIngredientIds) || !body.excludedIngredientIds.every(id=>items.some(i=>i.id===id))) return json({detail:'Invalid IDs'},422);
        if (body.revision !== mock.revisions[owner]) return json({detail:'Revision conflict'},409);
        mock.preferences[owner] = [...new Set(body.excludedIngredientIds)];
        mock.revisions[owner]++;
        const data = snapshot(), hold = mock.holdWrite;
        if (hold) { mock.holdWrite = null; hold.started(req); await hold.release; }
        return json(data);
      }
      if (p === '/api/auth/admin/login' && method === 'POST') {
        if (!owner || !validCsrf('synthetic-'+owner)) return json({detail:'CSRF'},403);
        const body = req.postDataJSON();
        if (body?.login !== 'synthetic-admin' || body?.password !== 'synthetic-password') return json({detail:'Unauthorized'},401);
        mock.admin = true;
        return json(sessionFor(owner,true));
      }
      if (p === '/api/auth/admin/logout' && method === 'POST') {
        if (!mock.admin || !validCsrf('synthetic-admin-token')) return json({detail:'CSRF'},403);
        mock.admin = false;
        return json(sessionFor(owner));
      }
      if (p === '/api/admin/me' && method === 'GET') return mock.admin ? json(sessionFor(owner,true).admin) : json({detail:'Unauthorized'},401);
      if (p === '/api/preferences/catalog' && method === 'POST') {
        const ids = req.postDataJSON()?.ids;
        if (Array.isArray(ids) && ids.every(id=>items.some(i=>i.id===id))) return json(items.filter(i=>ids.includes(i.id)).map(i=>({...i,description:'Synthetic fixture',legacy_ids:[]})));
      }
      if (p === '/api/ingredients' && method === 'GET') {
        const q = url.searchParams.get('q') || '', kind = url.searchParams.get('kind'), status = url.searchParams.get('status');
        const filtered = items.filter(i=>i.name.toLowerCase().includes(q.toLowerCase()) && kind !== 'additives' && (!status || ['all','unknown'].includes(status)));
        const offset=Number(url.searchParams.get('offset')), limit=Number(url.searchParams.get('limit'));
        return json({items:filtered.slice(offset,offset+limit),total:filtered.length,offset,limit});
      }
      if (method === 'GET' && /^\/api\/ingredients\/[ab]$/.test(p)) return json({...items.find(i=>i.id===p.split('/').pop()),name_en:null,description:null,full_description:null,functions:[],origins:[],aliases:[],rules:[]});
      if (p.startsWith('/api/')) { unexpected.push(method+' '+p); return json({detail:'Unmocked endpoint'},503); }
      if (!['GET','HEAD'].includes(method) || !allowed(p) || p.split('/').includes('..')) { unexpected.push('unexpected local resource '+p); return route.abort(); }
      return route.continue();
    });
    await context.routeWebSocket('**/*', ws => { unexpected.push('websocket'); ws.close(); });
    try { await use(context); } finally { expect(unexpected,'Unexpected requests must be investigated, not silently allowed').toEqual([]); }
  },
});
export { expect };
