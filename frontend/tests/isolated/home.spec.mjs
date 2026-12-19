import { test, expect } from './fixture.mjs';
for (const [width,height] of [[320,568],[360,800],[390,844],[844,390],[768,1024],[1280,800],[1920,1080]]) {
  for (const colorScheme of ['light','dark']) {
    test('home spotlight '+width+'x'+height+' '+colorScheme, async ({page}) => {
      await page.setViewportSize({width,height});
      await page.emulateMedia({colorScheme,reducedMotion:'reduce'});
      await page.goto('/app/home');
      const opener = page.getByRole('button',{name:'Обзор интерфейса'});
      await expect(opener).toBeVisible();
      await opener.click();
      const dialog = page.getByRole('dialog');
      await expect(dialog).toBeVisible();
      await expect(dialog.getByRole('heading',{name:'Сканирование'})).toBeFocused();
      await dialog.getByRole('button',{name:'Далее'}).click();
      await expect(dialog.getByRole('heading',{name:'Способы проверки'})).toBeFocused();
      await page.keyboard.press('Escape');
      await expect(dialog).toHaveCount(0);
      await expect(opener).toBeFocused();
      await expect(page).toHaveURL(/\/app\/home$/);
      expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    });
  }
}
