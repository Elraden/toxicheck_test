import { readFileSync } from 'node:fs';
import { test, expect } from '@playwright/test';

const catalog = [
  ['E249', 'Нитрит калия'], ['E250', 'Нитрит натрия'],
  ['E251', 'Нитрат натрия'], ['E252', 'Нитрат калия'],
  ['E621', 'Глутамат натрия'], ['E965', 'Мальтит'], ['E965(i)', 'Мальтитол'],
].map(([code, name], i) => ({ id: String(i + 1), code, name, category: '', severity: 'neutral' }));

async function setup(page, initial = [], ingredients = catalog) {
  let profile = { excludedIngredientIds: initial, localImported: true, revision: 1 };
  await page.route('**/api/**', route => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.pathname.endsWith('/auth/session'))
      return route.fulfill({ json: { user: { id: 'guest' }, csrf: 'token' } });
    if (url.pathname.endsWith('/preferences/me')) {
      if (req.method() === 'PUT') {
        const { excludedIngredientIds, revision } = req.postDataJSON();
        expect(revision).toBe(profile.revision);
        expect(new Set(excludedIngredientIds).size).toBe(excludedIngredientIds.length);
        profile = { ...profile, excludedIngredientIds, revision: revision + 1 };
      }
      return route.fulfill({ json: profile });
    }
    if (url.pathname.endsWith('/preferences/catalog')) return route.fulfill({ json: ingredients });
    return route.fulfill({ json: { items: catalog, total: catalog.length, offset: 0 } });
  });
  await page.goto('/app/preferences');
  await expect(page.getByText('Сохранено в профиле')).toBeVisible();
  return () => profile.excludedIngredientIds;
}

test('multiple groups, partial selection, persistence and clear', async ({ page }) => {
  const ids = await setup(page);
  const group = page.getByRole('checkbox', { name: /Нитриты и нитраты/ });
  const count = page.getByLabel('Количество исключений');
  await page.getByRole('button', { name: 'Состав: Нитриты и нитраты' }).click();
  await expect(count).toHaveText('0');
  await group.check();
  await expect(count).toHaveText('4');
  await page.getByRole('checkbox', { name: /Сахарные спирты · 1 добавка/ }).check();
  await page.locator('.members').getByRole('checkbox', { name: /E250/ }).uncheck();
  await expect(group).toHaveJSProperty('indeterminate', true);
  await expect.poll(() => ids().slice().sort()).toEqual(['1', '3', '4', '6']);
  await page.reload();
  await expect(group).toHaveJSProperty('indeterminate', true);
  await expect(count).toHaveText('4');
  await page.getByRole('button', { name: 'Очистить' }).click();
  await expect.poll(ids).toEqual([]);
  await expect(group).not.toBeChecked();
});

test('old profile, manual addition, overlapping category and removal', async ({ page }) => {
  const ids = await setup(page, ['5']);
  await expect(page.getByRole('checkbox', { name: /Усилители вкуса/ })).toBeChecked();
  const manual = page.locator('.ingredients-list').getByRole('checkbox', { name: /E250/ });
  const group = page.getByRole('checkbox', { name: /Нитриты и нитраты/ });
  await manual.click();
  await expect(group).toHaveJSProperty('indeterminate', true);
  await group.check();
  await expect.poll(() => ids().length).toBe(5);
  await group.uncheck();
  await expect.poll(() => ids().slice().sort()).toEqual(['2', '5']);
  await manual.click();
  await expect.poll(ids).toEqual(['5']);
  await expect(group).toHaveJSProperty('indeterminate', false);
});

test('catalog counts and unique IDs on a narrow screen', async ({ page }) => {
  const snapshot = JSON.parse(readFileSync(new URL('../../../toxicheck_catalog.json', import.meta.url), 'utf8'));
  const ingredients = snapshot.ingredients.filter(i => i.is_active && i.e_code)
    .map(i => ({ id: i.id, code: i.e_code, name: i.canonical_name_ru }));
  const has964 = ingredients.some(item => item.code === 'E964');
  await page.setViewportSize({ width: 320, height: 720 });
  const ids = await setup(page, [], ingredients);
  const groups = page.locator('.category-row');
  await expect(groups).toHaveCount(8);
  const counts = [12, 16, 7, 8, 4, 9, 9, has964 ? 8 : 7];
  for (const [index, count] of counts.entries()) {
    const row = groups.nth(index);
    await expect(row).toContainText('· ' + count);
    await row.getByRole('checkbox').check();
  }
  await expect.poll(() => ids().length).toBe(has964 ? 73 : 72);
  await page.getByRole('button', { name: /Состав: Фосфаты/ }).click();
  await expect(page.locator('.members')).toContainText('E450');
  await expect(page.locator('.members')).not.toContainText('E450(i)');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
});
