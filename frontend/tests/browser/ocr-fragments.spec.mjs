import {test, expect} from '@playwright/test'

test('OCR keeps neighbouring matches when two gaps in one token are edited', async ({page}) => {
  const raw = '🧀 шум соль мусор E536'
  const first = '🧀 шум'
  const second = 'мусор'
  const fragment = (text, kind) => {
    const start = Array.from(raw.slice(0, raw.indexOf(text))).length
    return {raw_text:text, token_index:0, start, end:start + Array.from(text).length, kind}
  }
  const analysis = {
    tokens:[raw], unmatched:[first, second],
    fragments:[fragment(first,'unknown'),fragment(second,'unknown')],
    matched:[
      {ingredient_id:'salt',name:'Соль',matched_by:'alias',rules:[],severity:'unknown'},
      {ingredient_id:'e536',name:'Ферроцианид калия',code:'E536',matched_by:'e_code',rules:[],severity:'unknown'},
      {ingredient_id:'water',name:'Вода',matched_by:'similarity',raw_text:'водда',rules:[],severity:'unknown'}
    ],
    verdict:{level:'unknown',title:'Недостаточно данных для оценки',description:'',reasons:[]}
  }
  let submitted, correction
  await page.route('**/api/**', route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (path === '/api/auth/session') return route.fulfill({json:{user:{id:'guest'},csrf:'local'}})
    if (path === '/api/preferences/me') return route.fulfill({json:{excludedIngredientIds:['milk'],revision:1,localImported:true}})
    if (path === '/api/scan/composition') {
      submitted = request.postDataJSON()
      return route.fulfill({json:{status:'success',ingredientsText:raw,recognizedText:raw,tokens:[raw],analysis,
        outsideCompositionCodes:['E509']}})
    }
    if (path === '/api/analysis') return route.fulfill({json:analysis})
    if (path === '/api/scan/corrections') {
      correction = request.postDataJSON()
      return route.fulfill({json:{saved:1,ingredientsText:'молоко соль сахар E536',analysis}})
    }
    return route.fulfill({json:{items:[]}})
  })
  await page.goto('/app/scan')
  await page.getByRole('button',{name:'Состав',exact:true}).click()
  const png = await page.evaluate(() => document.createElement('canvas').toDataURL().split(',')[1])
  await page.locator('input[type=file]:not([capture])').setInputFiles({
    name:'composition.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')
  })
  await page.getByRole('button',{name:'Распознать состав',exact:true}).click()
  await expect(page.locator('.ingredient-card')).toHaveCount(3)
  expect(submitted.preferences.excludedIngredientIds).toEqual(['milk'])
  await expect(page.locator('.composition--possible')).toContainText('водда')
  await expect(page.getByText(/За пределами состава/)).toContainText('E509')
  await expect(page.getByText('Нераспознанных фрагментов нет')).toHaveCount(0)
  const inputs = page.locator('.correction-row input')
  await expect(inputs).toHaveCount(2)
  await inputs.nth(0).fill('молоко')
  await inputs.nth(1).fill('сахар')
  await page.locator('.corrections__save').click()
  await expect(page.locator('.correction-saved')).toBeVisible()
  expect(correction.corrections).toEqual([expect.objectContaining({
    tokenRaw:raw,tokenIndex:0,correctedText:'молоко соль сахар E536'
  })])
})
