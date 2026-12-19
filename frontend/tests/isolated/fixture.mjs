import { test as base, expect } from '@playwright/test';
const origin = 'http://127.0.0.1:5181';
const items = ['a','b'].map(id => ({id, name: 'Synthetic '+id, code: null, category: null, severity: 'unknown'}));
const sessionFor = id => ({user: id ? {id, role:'user', account_kind:'guest', display_name:null} : null, csrf:id ? 'synthetic-'+id : null, admin:null, admin_csrf:null});
const allowed = p => ['/','/favicon.ico','/@vite/client','/@vite/env','/app/home','/app/history','/app/knowledge','/app/preferences','/app/scan'].includes(p) || /^\/app\/knowledge\/[ab]$/.test(p) || /^\/(src|node_modules\/\.vite\/deps)\/[\w./@-]+$/.test(p);
export const test = base.extend({
  mock: async ({}, use) => {
    await use({owner:null, preferences:{a:['a'],b:['b']}});
  },
  context: async ({context, mock}, use) => {
    const unexpected = [];
    await context.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url()), p = url.pathname, method = req.method();
      const json = (body, status=200) => route.fulfill({status,json:body});
      if (url.origin !== origin) { unexpected.push('external request'); return route.abort(); }
      if (p === '/api/auth/session' && method === 'GET') return json(sessionFor(mock.owner));
      if (p === '/api/auth/guest' && method === 'POST' && req.headers()['x-toxicheck-request'] === '1') {
        mock.owner ??= 'a'; return json(sessionFor(mock.owner));
      }
      if (p === '/api/preferences/me' && method === 'GET' && mock.owner) return json({excludedIngredientIds:mock.preferences[mock.owner],revision:1,localImported:true,unresolvedIds:[]});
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
