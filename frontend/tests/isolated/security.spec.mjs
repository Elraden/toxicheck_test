import { test, expect } from './fixture.mjs';

test('profile mock enforces owner CSRF and revision', async ({page,mock}) => {
  mock.owner='a';
  await page.goto('/app/preferences');
  await expect(page.getByRole('button',{name:'Убрать исключение: Synthetic a'})).toBeVisible();
  const put = (token,revision) => page.evaluate(async ({token,revision}) => {
    const r=await fetch('/api/preferences/me',{method:'PUT',headers:{'Content-Type':'application/json','X-ToxiCheck-Request':'1','X-CSRF-Token':token},body:JSON.stringify({excludedIngredientIds:[],revision})});
    return r.status;
  },{token,revision});
  expect(await put('synthetic-b',1)).toBe(403);
  expect(await put('synthetic-a',0)).toBe(409);
  expect(mock.preferences.a).toEqual(['a']);
  await page.getByRole('button',{name:'Убрать исключение: Synthetic a'}).click();
  await expect.poll(()=>mock.preferences.a).toEqual([]);
  await expect(page.getByText('Сохранено в профиле',{exact:true})).toBeVisible();
  expect(mock.revisions.a).toBe(2);
  expect(mock.preferences.b).toEqual(['b']);
});

test('admin mock separates guest and admin tokens', async ({page,mock}) => {
  mock.owner='a';
  await page.goto('/app/preferences');
  await expect(page.getByRole('button',{name:'Убрать исключение: Synthetic a'})).toBeVisible();
  const post = (path,token,body) => page.evaluate(async ({path,token,body}) => {
    const r=await fetch('/api/auth/admin/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-ToxiCheck-Request':'1','X-CSRF-Token':token},body:JSON.stringify(body)});
    return {status:r.status,data:await r.json()};
  },{path,token,body});
  const credentials={login:'synthetic-admin',password:'synthetic-password'};
  expect((await post('login','synthetic-b',credentials)).status).toBe(403);
  const login=await post('login','synthetic-a',credentials);
  expect(login.status).toBe(200);
  expect(login.data.user.id).toBe('a');
  expect(login.data.admin.id).toBe('synthetic-admin');
  expect((await post('logout','synthetic-a',{})).status).toBe(403);
  const logout=await post('logout','synthetic-admin-token',{});
  expect(logout.status).toBe(200);
  expect(logout.data.admin).toBeNull();
  expect(logout.data.user.id).toBe('a');
  expect(mock.preferences.a).toEqual(['a']);
});
