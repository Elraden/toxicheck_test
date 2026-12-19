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

function gate() {
  let started, release;
  const entered = new Promise(resolve => { started = resolve; });
  const pending = new Promise(resolve => { release = resolve; });
  return {entered, started, release:pending, open:release};
}
function observeSettlement(page, delayed) {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  const dispose = () => {
    page.off('requestfinished', finish);
    page.off('requestfailed', fail);
  };
  const finish = request => { if (request === delayed) { dispose(); resolve('finished'); } };
  const fail = request => { if (request === delayed) { dispose(); resolve('failed'); } };
  page.on('requestfinished', finish);
  page.on('requestfailed', fail);
  return {promise, dispose};
}
async function changeOwner(page,mock) {
  mock.owner='b';
  await page.evaluate(()=>{const c=new BroadcastChannel('toxicheck.session.v1'); c.postMessage('changed'); c.close();});
}
const chip = (page,id) => page.getByRole('button',{name:'Убрать исключение: Synthetic '+id});
test('revision conflict through profile restores confirmed selection', async ({page,mock}) => {
  mock.owner='a';
  await page.goto('/app/preferences');
  await expect(chip(page,'a')).toBeVisible();
  mock.revisions.a=2;
  await chip(page,'a').click();
  await expect(page.getByText(/Revision conflict/)).toBeVisible();
  await expect(chip(page,'a')).toBeVisible();
  expect(mock.preferences.a).toEqual(['a']);
  expect(mock.preferences.b).toEqual(['b']);
});
test('old preference read cannot populate new owner profile', async ({page,mock}) => {
  mock.owner='a';
  const hold=gate(); mock.holdRead=hold;
  let settlement;
  try {
    await page.goto('/app/preferences');
    const delayed = await hold.entered;
    settlement = observeSettlement(page, delayed);
    await changeOwner(page,mock);
    await expect.poll(()=>page.evaluate(async()=> (await (await fetch('/api/auth/session')).json()).user.id)).toBe('b');
    await expect.poll(()=>page.evaluate(async()=> (await import('/src/services/userSession.ts')).browserSession.value?.user?.id)).toBe('b');
    await page.evaluate(async()=> (await import('/src/services/personalExclusions.ts')).loadPersonalPreferences(true));
    await expect(chip(page,'b')).toBeVisible();
    await expect(chip(page,'a')).toHaveCount(0);
    hold.open();
    await settlement.promise;
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    await expect(chip(page,'b')).toBeVisible();
    await expect(chip(page,'a')).toHaveCount(0);
  } finally { settlement?.dispose(); hold.open(); }
});
test('old save response cannot replace new owner exclusions', async ({page,mock}) => {
  mock.owner='a';
  await page.goto('/app/preferences');
  await expect(chip(page,'a')).toBeVisible();
  const hold=gate(); mock.holdWrite=hold;
  let settlement;
  try {
    await chip(page,'a').click();
    const delayed = await hold.entered;
    settlement = observeSettlement(page, delayed);
    await changeOwner(page,mock);
    await expect(page.getByText('Настройки пока недоступны. Редактирование отключено.')).toBeVisible();
    await expect.poll(()=>page.evaluate(async()=> (await import('/src/services/userSession.ts')).browserSession.value?.user?.id)).toBe('b');
    await page.evaluate(async()=> (await import('/src/services/personalExclusions.ts')).loadPersonalPreferences(true));
    await expect(chip(page,'b')).toBeVisible();
    await expect(chip(page,'a')).toHaveCount(0);
    hold.open();
    await settlement.promise;
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    await expect(chip(page,'b')).toBeVisible();
    await expect(chip(page,'a')).toHaveCount(0);
    expect(mock.preferences.b).toEqual(['b']);
  } finally { settlement?.dispose(); hold.open(); }
});
test('admin UI login and logout preserve guest owner', async ({page,mock}) => {
  mock.owner='a';
  await page.goto('/app/admin');
  const tools=page.getByRole('navigation',{name:'Административные инструменты'});
  await expect(page.getByLabel('Логин')).toBeVisible();
  await expect(tools).toHaveCount(0);
  await page.getByLabel('Логин').fill('synthetic-admin');
  await page.getByLabel('Пароль').fill('synthetic-password');
  await page.getByRole('button',{name:'Войти',exact:true}).click();
  await expect(tools).toBeVisible();
  await page.getByRole('button',{name:'Выйти',exact:true}).click();
  await expect(tools).toHaveCount(0);
  await expect(page.getByLabel('Логин')).toBeVisible();
  expect(mock.admin).toBe(false);
  expect(mock.owner).toBe('a');
  expect(mock.preferences.a).toEqual(['a']);
});
