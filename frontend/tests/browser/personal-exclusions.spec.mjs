import { test, expect } from '@playwright/test';

test('legacy exclusions are not imported and owner switch clears state', async ({ page }) => {
  let owner = 'A';
  const imported = new Set();
  const imports = [];
  const prefs = () => ({ excludedIngredientIds: [owner + '-marker'], revision: 1, localImported: imported.has(owner), unresolvedIds: [] });
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/auth/session')) return route.fulfill({ json: { user: { id: owner }, csrf: owner, admin: null, admin_csrf: null } });
    if (path.endsWith('/preferences/me/import')) {
      imports.push({ owner, body: route.request().postDataJSON() });
      imported.add(owner);
      return route.fulfill({ json: prefs() });
    }
    if (path.endsWith('/preferences/me')) return route.fulfill({ json: prefs() });
    return route.fulfill({ json: {} });
  });
  await page.addInitScript(() => {
    localStorage.setItem('toxicheck.personal-exclusions', '["legacy-marker"]');
    localStorage.setItem('toxicheck.personal-exclusions.backup', '["backup-marker"]');
  });
  await page.goto('/');
  await page.evaluate(async () => {
    const p = await import('/src/services/personalExclusions.ts');
    await p.loadPersonalPreferences(true);
  });
  expect(imports.every(x => x.body.excludedIngredientIds.length === 0)).toBe(true);
  expect(imports.filter(x => x.owner === 'A')).toHaveLength(1);
  owner = 'B';
  const result = await page.evaluate(async () => {
    const p = await import('/src/services/personalExclusions.ts');
    const s = await import('/src/services/userSession.ts');
    await s.refreshSession();
    const cleared = [...p.personalExclusions.value];
    await p.loadPersonalPreferences();
    await p.loadPersonalPreferences(true);
    return { cleared, current: [...p.personalExclusions.value], a: localStorage.getItem('toxicheck.personal-exclusions.owner.A'), b: localStorage.getItem('toxicheck.personal-exclusions.owner.B') };
  });
  expect(result.cleared).toEqual([]);
  expect(result.current).toEqual(['B-marker']);
  expect(result.a).toBe('["A-marker"]');
  expect(result.b).toBe('["B-marker"]');
  expect(imports.filter(x => x.owner === 'B')).toHaveLength(1);
});

for (const method of ['GET', 'PUT']) {
  test(`late ${method} from A cannot overwrite B or a new A generation`, async ({ page }) => {
    let owner = 'A';
    let hold = false;
    let release;
    let arrived;
    const arrival = new Promise(resolve => { arrived = resolve; });
    const gate = new Promise(resolve => { release = resolve; });
    const payload = id => ({ excludedIngredientIds: [id + '-marker'], revision: 1, localImported: true, unresolvedIds: [] });
    await page.route('**/api/**', async route => {
      const path = new URL(route.request().url()).pathname;
      const id = owner;
      if (path.endsWith('/auth/session')) return route.fulfill({ json: { user: { id }, csrf: id, admin: null, admin_csrf: null } });
      if (path.endsWith('/preferences/me')) {
        if (hold && id === 'A' && route.request().method() === method) {
          hold = false;
          arrived();
          await gate;
          await route.fulfill({ json: { ...payload(id), excludedIngredientIds: ['stale-marker'], revision: 99 } }).catch(() => {});
          return;
        }
        return route.fulfill({ json: payload(id) });
      }
      return route.fulfill({ json: {} });
    });
    await page.goto('/');
    await page.evaluate(async () => { const p = await import('/src/services/personalExclusions.ts'); await p.loadPersonalPreferences(true); });
    hold = true;
    const old = page.evaluate(async method => {
      const p = await import('/src/services/personalExclusions.ts');
      if (method === 'GET') await p.loadPersonalPreferences(true);
      else { p.setPersonalExclusions(['edited-A']); await p.savePersonalPreferences(); }
    }, method);
    try {
      await arrival;
      for (const id of ['B', 'A']) {
        owner = id;
        const result = await page.evaluate(async () => {
          const s = await import('/src/services/userSession.ts');
          const p = await import('/src/services/personalExclusions.ts');
          await s.refreshSession();
          const cleared = [...p.personalExclusions.value];
          await p.loadPersonalPreferences(true);
          return { cleared, ids: [...p.personalExclusions.value] };
        });
        expect(result.cleared).toEqual([]);
        expect(result.ids).toEqual([id + '-marker']);
      }
    } finally { release(); await old; }
    expect(await page.evaluate(async () => [...(await import('/src/services/personalExclusions.ts')).personalExclusions.value])).toEqual(['A-marker']);
  });
}

for (const switchOwner of [false, true]) {
  test(`409 recovery preserves ownership (switch=${switchOwner})`, async ({ page }) => {
    let owner = 'A', conflict = false, puts = 0;
    let release, arrived;
    const gate = new Promise(resolve => { release = resolve; });
    const arrival = new Promise(resolve => { arrived = resolve; });
    await page.route('**/api/**', async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith('/auth/session')) return route.fulfill({ json: { user: { id: owner }, csrf: owner, admin: null, admin_csrf: null } });
      if (path.endsWith('/preferences/me')) {
        if (route.request().method() === 'PUT') {
          puts++;
          if (puts === 1) { conflict = true; arrived(); await gate; return route.fulfill({ status: 409, json: { detail: 'conflict' } }).catch(() => {}); }
          expect(route.request().postDataJSON().revision).toBe(7);
        }
        return route.fulfill({ json: { excludedIngredientIds: owner === 'A' && conflict ? ['edited-A'] : [owner + '-marker'], revision: conflict ? 7 : 1, localImported: true, unresolvedIds: [] } });
      }
      return route.fulfill({ json: {} });
    });
    await page.goto('/');
    await page.evaluate(async () => { const p = await import('/src/services/personalExclusions.ts'); await p.loadPersonalPreferences(true); });
    const old = page.evaluate(async () => { const p = await import('/src/services/personalExclusions.ts'); p.setPersonalExclusions(['edited-A']); await p.savePersonalPreferences(); });
    try {
      await arrival;
      if (switchOwner) {
        owner = 'B';
        await page.evaluate(async () => { const s = await import('/src/services/userSession.ts'); await s.refreshSession(); const p = await import('/src/services/personalExclusions.ts'); await p.loadPersonalPreferences(true); });
      }
    } finally { release(); await old; }
    if (switchOwner) {
      expect(await page.evaluate(async () => [...(await import('/src/services/personalExclusions.ts')).personalExclusions.value])).toEqual(['B-marker']);
      expect(puts).toBe(1);
    } else {
      await page.evaluate(async () => { const p = await import('/src/services/personalExclusions.ts'); p.setPersonalExclusions(['next-A']); await p.savePersonalPreferences(); });
      expect(puts).toBe(2);
    }
  });
}

for (const guest of [false, true]) {
  test(`concurrent session operations (guest=${guest})`, async ({ page }) => {
    let owner = 'A', creates = 0, reads = 0;
    const state = () => ({ user: owner ? { id: owner } : null, csrf: owner, admin: null, admin_csrf: null });
    await page.route('**/api/**', async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith('/auth/session')) { reads++; return route.fulfill({ json: state() }); }
      if (path.endsWith('/auth/guest')) { creates++; owner = 'B'; return route.fulfill({ json: state() }); }
      return route.fulfill({ json: { excludedIngredientIds: [], revision: 1, localImported: true, unresolvedIds: [] } });
    });
    await page.goto('/');
    await page.evaluate(async () => { await (await import('/src/services/personalExclusions.ts')).loadPersonalPreferences(true); });
    if (guest) owner = null;
    const before = reads;
    const result = await page.evaluate(async guest => {
      const s = await import('/src/services/userSession.ts');
      const tasks = guest ? [s.ensureGuestSession(), s.ensureGuestSession(), s.refreshSession()] : [s.refreshSession(), s.refreshSession()];
      return (await Promise.all(tasks)).map(x => x.user?.id);
    }, guest);
    expect(result).toEqual(guest ? ['B', 'B', 'B'] : ['A', 'A']);
    expect(creates).toBe(guest ? 1 : 0);
    expect(reads - before).toBeGreaterThanOrEqual(2);
  });
}

test('owner change observed in another tab clears previous exclusions', async ({ page, context }) => {
  let owner = 'A';
  await context.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/auth/session')) return route.fulfill({ json: { user: { id: owner }, csrf: owner, admin: null, admin_csrf: null } });
    if (path.endsWith('/preferences/me')) return route.fulfill({ json: { excludedIngredientIds: [owner + '-marker'], revision: 1, localImported: true, unresolvedIds: [] } });
    return route.fulfill({ json: {} });
  });
  const second = await context.newPage();
  for (const tab of [second, page]) {
    await tab.goto('/');
    await tab.evaluate(async () => { await (await import('/src/services/personalExclusions.ts')).loadPersonalPreferences(true); });
  }
  expect(await page.evaluate(async () => (await import('/src/services/personalExclusions.ts')).readPersonalExclusions())).toEqual(['A-marker']);
  owner = 'B';
  await second.evaluate(async () => { await (await import('/src/services/userSession.ts')).refreshSession(); });
  await expect.poll(() => page.evaluate(async () => (await import('/src/services/userSession.ts')).browserSession.value?.user?.id)).toBe('B');
  expect(await page.evaluate(async () => (await import('/src/services/personalExclusions.ts')).readPersonalExclusions())).not.toContain('A-marker');
  await page.evaluate(async () => { await (await import('/src/services/personalExclusions.ts')).loadPersonalPreferences(true); });
  expect(await page.evaluate(async () => (await import('/src/services/personalExclusions.ts')).readPersonalExclusions())).toEqual(['B-marker']);
});
