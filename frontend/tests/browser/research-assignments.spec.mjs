import {test,expect} from '@playwright/test';
const enrollment='11111111-1111-4111-8111-111111111111';
const participant='22222222-2222-4222-8222-222222222222';
const session={user:{id:'guest',role:'user'},csrf:'test',admin:null,admin_csrf:null};
async function mock(page,completed=false){
 const data={id:enrollment,study_id:'study',study_title:'Проверка этикеток',participant_number:127,exclusions:[{e_code:'E216'}],
  tasks:[1,2].map(n=>({id:'task'+n,position:n,title:'Этикетка '+n,run_id:completed?'run'+n:null,stage:completed?'completed':null})),
  rating:null,rating_available:completed};
 const state={data,ratings:[],starts:[],exchanged:false};
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path==='/api/research/invitations/exchange'){state.exchanged=true;return route.fulfill({json:{enrollment_id:enrollment}});}
  if(path==='/api/research/enrollments/'+enrollment)return route.fulfill({json:data});
  if(path==='/api/ingredients')return route.fulfill({json:{items:[{id:'a',code:'E216',name:'Пропилпарабен',category:'Консервант'},{id:'b',code:'E211',name:'Бензоат натрия',category:'Консервант'},{id:'c',code:'E202',name:'Сорбат калия',category:'Консервант'}],total:3,limit:100,offset:0}});
  if(path.endsWith('/rating')){
   state.ratings.push(route.request().postDataJSON());
   data.rating=state.ratings.at(-1).score;
   for(const task of data.tasks)task.timings={manual_duration_ms:48200,app_duration_ms:19400,ocr_e2e_ms:9200,barcode_e2e_ms:null,barcode_required:true};
   return route.fulfill({json:{saved:true}});
  }
  if(path==='/api/research/runs'&&route.request().method()==='POST'){
   state.starts.push(route.request().postDataJSON());
   return route.fulfill({json:{id:'run1'}});
  }
  if(path==='/api/research/runs/run1')return route.fulfill({json:{id:'run1',participant_id:participant,participant_number:127,enrollment_id:enrollment,
   stage:'manual_ready',scenario:'comparison',revision:0,barcode_required:true,exclusions:[{e_code:'E216'}],attempts:[],photos:[],instruction:'Изучите упаковку'}});
  return route.fulfill({json:[]});
 });
 return state;
}
test('personal link becomes a task list and preserves order and assigned identity',async({page})=>{
 const state=await mock(page);
 await page.goto('/app/research/invitation#token='+'a'.repeat(43));
 await expect(page).toHaveURL('/app/research/tasks/'+enrollment);
 await expect(page.getByText('Участник P-000127')).toBeVisible();
 expect(state.exchanged).toBe(true);
 const buttons=page.getByRole('button',{name:'Начать задание'});
 await expect(buttons.nth(0)).toBeDisabled();
 await page.getByRole('checkbox').check();
 await expect(buttons.nth(0)).toBeEnabled();
 await expect(buttons.nth(1)).toBeDisabled();
 await buttons.nth(0).click();
 await expect(page.getByRole('heading',{name:'Шаг 1 из 4 · Самостоятельная проверка'})).toBeVisible();
 expect(state.starts[0].assignment_id).toBe('task1');
 await page.getByRole('link',{name:'Мои задания и прогресс'}).click();
 await expect(page.getByText('Участник P-000127')).toBeVisible();
});
test('rating is offered once after all tasks and zero can be submitted',async({page})=>{
 const state=await mock(page,true);
 await page.goto('/app/research/tasks/'+enrollment);
 await expect(page.getByRole('button',{name:'Сохранить оценку'})).toBeDisabled();
 await expect(page.getByRole('heading',{name:'Итоговое время'})).toHaveCount(0);
 await page.getByRole('radio',{name:'0',exact:true}).check();
 await expect(page.getByLabel('Что повлияло на вашу оценку?')).toBeVisible();
 await expect(page.getByRole('button',{name:'Сохранить оценку'})).toBeEnabled();
 await page.getByRole('button',{name:'Сохранить оценку'}).click();
 await expect(page.getByText('Ваша оценка удовлетворённости: 0 из 10.',{exact:false})).toBeVisible();
 expect(state.ratings).toEqual([{score:0}]);
 await expect(page.getByText('App E2E OCR: 9.2 с',{exact:true})).toHaveCount(2);
 await expect(page.getByText('App E2E Barcode: Нет замера',{exact:true})).toHaveCount(2);
 await page.reload();
 await expect(page.getByRole('button',{name:'Сохранить оценку'})).toHaveCount(0);
});
test('gallery sends its image to the same OCR endpoint with an explicit source',async({page})=>{
 let submitted=null;
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path.startsWith('/api/preferences/'))return route.fulfill({json:{excludedIngredientIds:[],revision:0,localImported:true,unresolvedIds:[]}});
  if(path==='/api/scan/composition'){
   submitted=route.request().postDataJSON();
   return route.fulfill({json:{status:'needs_retake',requestId:'gallery-test',captureSource:'gallery',
    recognizedText:'Тестовая этикетка',message:'Переснимите этикетку',tokens:[]}});
  }
  return route.fulfill({json:[]});
 });
 await page.goto('/app/scan');
 await page.getByRole('button',{name:'Состав',exact:true}).click();
 await expect(page.getByRole('button',{name:'Выбрать из галереи'})).toBeVisible();
 const png=await page.evaluate(()=>{
  const c=document.createElement('canvas');c.width=640;c.height=480;
  const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,640,480);
  ctx.fillStyle='black';ctx.font='28px sans-serif';ctx.fillText('Состав: вода',20,100);return c.toDataURL('image/png').split(',')[1];
 });
 await page.locator('input[type=file]:not([capture])').setInputFiles({name:'label.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')});
 await expect(page.getByRole('button',{name:'Распознать состав',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Распознать состав',exact:true}).click();
 await expect.poll(()=>submitted?.captureSource).toBe('gallery');
 expect(submitted.imageBase64.length).toBeGreaterThan(100);
});

for(const outcome of ['interrupted','no_code']){
test('Barcode '+outcome+' is saved without a 30-second scan limit and allows labeling',async({page})=>{
 await page.addInitScript(()=>{
  Object.defineProperty(navigator.mediaDevices,'getUserMedia',{configurable:true,value:()=>new Promise(()=>{})});
 });
 await page.clock.install();
 const run={id:'barcode-run',participant_id:participant,participant_number:127,enrollment_id:enrollment,
  stage:'barcode_ready',scenario:'comparison',revision:2,barcode_required:true,barcode_started_at:null,
  exclusions:[{e_code:'E216'}],attempts:[],photos:[],barcode_attempts:[],manual_answers:{E216:'absent'},app_answers:{E216:'present'}};
 const actions=[],timings=[];
 await page.route('**/api/**',async route=>{
  const request=route.request(),path=new URL(request.url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path.endsWith('/barcode/attempts')&&request.method()==='POST'){
   const attempt={...request.postDataJSON(),status:'scanning',detection_ms:null,lookup_ms:null,total_ms:null};
   run.barcode_attempts.push(attempt);return route.fulfill({json:attempt});
  }
  if(path.endsWith('/finish')){
   const item=run.barcode_attempts[0];item.status=request.postDataJSON().outcome;item.total_ms=50;
   return route.fulfill({json:item});
  }
  if(path.endsWith('/timing')){
   timings.push(request.postDataJSON());return route.fulfill({json:{saved:true}});
  }
  if(path.endsWith('/stage')){
   const action=request.postDataJSON();actions.push(action);run.revision++;
   if(action.action==='start_barcode'){run.stage='barcode_active';run.barcode_started_at=new Date().toISOString();}
   else run.stage='labeling';
   return route.fulfill({json:run});
  }
  if(path==='/api/research/runs/barcode-run')return route.fulfill({json:run});
  return route.fulfill({json:[]});
 });
 await page.goto('/app/research/barcode-run');
 await expect(page.getByRole('heading',{name:'Какие добавки присутствуют?'})).toHaveCount(0);
 const finish=page.getByRole('button',{name:'Завершить Barcode и перейти к разметке'});
 await expect(finish).toHaveCount(0);
 await page.getByRole('button',{name:'Начать сканирование штрихкода'}).click();
 await expect.poll(()=>actions[0]?.action).toBe('start_barcode');
 await expect(page.getByRole('button',{name:'Не удалось считать штрихкод'})).toBeVisible();
 await page.clock.fastForward(31000);
 expect(run.barcode_attempts[0].status).toBe('scanning');
 await page.getByRole('button',{name:outcome==='no_code'?'Не удалось считать штрихкод':'Остановить попытку'}).click();
 await expect(page.getByText(outcome==='no_code'?'Код не найден':'Попытка прервана',{exact:true})).toBeVisible();
 await expect(finish).toBeEnabled();
 await finish.click();
 await expect(page.getByRole('heading',{name:'Перенесите состав с этикетки'})).toBeVisible();
 expect(actions.at(-1).action).toBe('finish_barcode');
 expect(timings).toHaveLength(1);
 expect(timings[0].app_e2e_ms).toBeNull();
 expect(timings[0].failure_response_ms).toBeGreaterThanOrEqual(0);
 expect(run.manual_answers).toEqual({E216:'absent'});
 expect(run.barcode_attempts[0].status).toBe(outcome);
});
}

test('participant chooses product and E-codes on starting a new task',async({page})=>{
 const state=await mock(page);
 state.data.scenario='comparison';
 state.data.exclusions=[];
 state.data.tasks=[{id:'task1',position:1,case_id:null,title:null,run_id:null,stage:null}];
 await page.goto('/app/research/tasks/'+enrollment);
 await page.getByRole('checkbox').check();
 const start=page.getByRole('button',{name:'Начать задание'});
 await expect(start).toBeDisabled();
 await page.getByRole('textbox',{name:'Название товара'}).fill('Хлеб ржаной');
 await page.getByRole('button',{name:'Выбрать E-добавки'}).click();
 const search=page.getByRole('searchbox',{name:'Поиск E-добавок'});
 await search.fill('е21');
 await page.getByRole('checkbox',{name:'Пропилпарабен (E216)'}).check();
 await page.getByRole('checkbox',{name:'Бензоат натрия (E211)'}).check();
 await search.fill('СОРБАТ');
 await page.getByRole('checkbox',{name:'Сорбат калия (E202)'}).check();
 await page.getByRole('button',{name:'Удалить Сорбат калия (E202)'}).click();
 await search.fill('e211');
 await expect(page.getByRole('checkbox',{name:'Бензоат натрия (E211)'})).toBeChecked();
 await expect(page.getByText('Консервант',{exact:true})).toHaveCount(0);
 await expect(start).toBeEnabled();
 await start.click();
 await expect.poll(()=>state.starts[0]).toMatchObject({assignment_id:'task1',title:'Хлеб ржаной',exclusion_codes:['E216','E211']});
 await expect(page.getByRole('heading',{name:'Шаг 1 из 4 · Самостоятельная проверка'})).toBeVisible();
});

test('research OCR needs a displayed attempt, not repeated E-additive answers',async({page})=>{
 const run={id:'ocr-run',participant_id:participant,participant_number:127,enrollment_id:enrollment,
  stage:'app_active',scenario:'comparison',revision:2,barcode_required:true,app_started_at:new Date().toISOString(),
  exclusions:[{e_code:'E216'}],attempts:[],photos:[],barcode_attempts:[],manual_answers:{E216:'absent'},app_answers:{E216:'present'}};
 const actions=[];
 await page.route('**/api/**',async route=>{
  const request=route.request(),path=new URL(request.url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path==='/api/research/runs/ocr-run')return route.fulfill({json:run});
  if(path==='/api/research/runs/ocr-run/stage'){
   actions.push(request.postDataJSON());run.stage='barcode_ready';run.revision++;
   return route.fulfill({json:run});
  }
  return route.fulfill({json:[]});
 });
 await page.goto('/app/research/ocr-run');
 const finish=page.getByRole('button',{name:'Завершить проверку и остановить таймер'});
 await expect(page.getByRole('heading',{name:'Какие добавки присутствуют?'})).toHaveCount(0);
 await expect(finish).toBeDisabled();
 const attempt={id:'ocr-attempt',status:'success',displayed_at:null,result:{
  raw_ingredient_text:'E216',matched_restrictions:['E216'],analysis:{
   verdict:{title:'Результат анализа',description:'Найдена добавка'},matched:[],unmatched:[]}}};
 run.attempts=[{id:'obsolete',status:'error',displayed_at:new Date().toISOString(),error:'Старый результат'},attempt];
 await page.reload();
 await expect(page.getByText('Старый результат')).toHaveCount(0);
 await expect(page.getByLabel('Попытка анализа')).toHaveCount(0);
 await expect(page.getByRole('heading',{name:'Результат анализа'})).toBeVisible();
 await expect(finish).toBeDisabled();
 attempt.displayed_at=new Date().toISOString();
 await page.reload();
 await expect(finish).toBeEnabled();
 await finish.click();
 await expect(page.getByRole('button',{name:'Начать сканирование штрихкода'})).toBeVisible();
 expect(actions).toHaveLength(1);
 expect(actions[0]).toMatchObject({action:'finish_app',selected_attempt_id:'ocr-attempt'});
 expect(actions[0]).not.toHaveProperty('answers');
});

test('Manual search question follows the stopped timer and precedes OCR',async({page})=>{
 const run={id:'manual-run',participant_id:participant,participant_number:127,enrollment_id:enrollment,
  stage:'manual_active',scenario:'comparison',revision:2,barcode_required:true,manual_started_at:new Date().toISOString(),
  external_search_used:null,exclusions:[{e_code:'E216'}],attempts:[],photos:[],manual_answers:{},app_answers:{}};
 const actions=[];
 await page.route('**/api/**',async route=>{
  const request=route.request(),path=new URL(request.url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path==='/api/research/runs/manual-run')return route.fulfill({json:run});
  if(path==='/api/research/runs/manual-run/stage'){
   const action=request.postDataJSON();actions.push(action);run.revision++;
   if(action.action==='save_manual')run.manual_answers=action.answers;
   if(action.action==='finish_manual'){run.manual_answers=action.answers;run.manual_duration_ms=42000;run.stage='app_ready';}
   if(action.action==='save_external_search')run.external_search_used=action.external_search_used;
   if(action.action==='start_app'){run.stage='app_active';run.app_started_at=new Date().toISOString();}
   return route.fulfill({json:run});
  }
  return route.fulfill({json:[]});
 });
 await page.goto('/app/research/manual-run');
 await expect(page.getByText('Время задания:',{exact:false})).toBeVisible();
 const question=page.getByLabel('Использовали поиск в интернете или дополнительные справочные источники?');
 await expect(question).toHaveCount(0);
 const finish=page.getByRole('button',{name:'Завершить проверку и остановить таймер'});
 await expect(finish).toBeDisabled();
 await page.getByRole('radio',{name:'Присутствует',exact:true}).check();
 await finish.click();
 await expect(question).toBeVisible();
 await expect(page.getByText('Время задания:',{exact:false})).toHaveCount(0);
 await expect(page.getByText('Ручная проверка завершена. Время зафиксировано: 42.0 с.')).toBeVisible();
 await expect(page.getByRole('button',{name:'Начать проверку ToxiCheck'})).toHaveCount(0);
 expect(actions.find(a=>a.action==='finish_manual')).not.toHaveProperty('external_search_used');
 const continueButton=page.getByRole('button',{name:'Сохранить ответ и продолжить'});
 for(const width of [360,1280]){
  await page.setViewportSize({width,height:800});
  const labelBox=await question.locator('..').boundingBox();
  const buttonBox=await continueButton.boundingBox();
  expect(labelBox).not.toBeNull();
  expect(buttonBox).not.toBeNull();
  expect(buttonBox.y-(labelBox.y+labelBox.height)).toBeGreaterThanOrEqual(12);
 }
 await question.selectOption('false');
 await continueButton.click();
 await expect(page.getByRole('button',{name:'Начать проверку ToxiCheck'})).toBeVisible();
 expect(actions.at(-1)).toMatchObject({action:'save_external_search',external_search_used:false});
 await page.getByRole('button',{name:'Начать проверку ToxiCheck'}).click();
 await expect(page.getByRole('heading',{name:'Фото полного состава'})).toBeVisible();
});

test('optional CSI comment is sent with rating when entered',async({page})=>{
 const state=await mock(page,true);
 await page.goto('/app/research/tasks/'+enrollment);
 await page.getByRole('radio',{name:'8',exact:true}).check();
 await page.getByLabel('Что повлияло на вашу оценку?').fill('Удобно');
 await page.getByRole('button',{name:'Сохранить оценку'}).click();
 await expect.poll(()=>state.ratings[0]).toEqual({score:8,optional_comment:'Удобно'});
});

test('final labeling opens CSI automatically and restart replaces the task',async({page})=>{
 const run={id:'last-run',participant_id:participant,participant_number:127,enrollment_id:enrollment,
  stage:'labeling',scenario:'comparison',revision:5,barcode_required:true,exclusions:[{e_code:'E216'}],attempts:[],photos:[]};
 const data={id:enrollment,study_id:'study',study_title:'Пилот',scenario:'comparison',participant_number:127,
  tasks:[{id:'task1',position:1,case_id:'case',title:'Хлеб',run_id:'last-run',stage:'labeling'}],rating:null,rating_available:false,exclusions:[{e_code:'E216'}]};
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path==='/api/research/runs/last-run')return route.fulfill({json:run});
  if(path.endsWith('/stage')){
   run.stage='completed';data.tasks[0].stage='completed';data.rating_available=true;
   return route.fulfill({json:run});
  }
  if(path==='/api/research/enrollments/'+enrollment)return route.fulfill({json:data});
  if(path.endsWith('/rating')){data.rating=route.request().postDataJSON().score;return route.fulfill({json:{saved:true}});}
  if(path.endsWith('/restart')){
   Object.assign(data.tasks[0],{case_id:null,title:null,run_id:null,stage:null});data.rating=null;data.rating_available=false;data.exclusions=[];
   return route.fulfill({json:{enrollment_id:enrollment}});
  }
  if(path==='/api/ingredients')return route.fulfill({json:{items:[{id:'a',code:'E216',name:'Пропилпарабен'}],total:1,limit:100,offset:0}});
  return route.fulfill({json:[]});
 });
 await page.goto('/app/research/last-run');
 await page.getByLabel('Пропустить разметку').check();
 await page.getByRole('button',{name:'Сохранить и завершить исследование'}).click();
 await expect(page).toHaveURL('/app/research/tasks/'+enrollment);
 await expect(page.getByRole('heading',{name:'Насколько вы удовлетворены использованием ToxiCheck?'})).toBeVisible();
 await page.getByRole('radio',{name:'8',exact:true}).check();
 await page.getByRole('button',{name:'Сохранить оценку'}).click();
 await expect(page.getByText('Ваша оценка удовлетворённости: 8 из 10.',{exact:false})).toBeVisible();
 page.once('dialog',dialog=>dialog.accept());
 await page.getByRole('button',{name:'Пройти заново'}).click();
 await expect(page.getByRole('textbox',{name:'Название товара'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Сохранить оценку'})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Начать задание'})).toBeDisabled();
});

test('research rotates the actual OCR input, permits replacement and displays E2E',async({page})=>{
 const run={id:'photo-run',participant_id:participant,participant_number:127,enrollment_id:enrollment,
  stage:'app_active',scenario:'comparison',revision:2,barcode_required:true,app_started_at:new Date().toISOString(),
  exclusions:[{e_code:'E216'}],attempts:[],photos:[],barcode_attempts:[],manual_answers:{}};
 const submitted=[], attempts=[];
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path==='/api/research/runs/photo-run')return route.fulfill({json:run});
  if(path.endsWith('/photos')){const body=route.request().postDataJSON();submitted.push(body);return route.fulfill({json:{id:body.id}});}
  if(path.endsWith('/attempts')){const body=route.request().postDataJSON();attempts.push(body);return route.fulfill({json:{id:body.id,status:'success',displayed_at:null,app_e2e_ms:null,result:{raw_ingredient_text:'E216',matched_restrictions:[],analysis:{verdict:{title:'Готово',description:'Результат'},matched:[],unmatched:[]}}}});}
  if(path.endsWith('/displayed'))return route.fulfill({json:{saved:true}});
  return route.fulfill({json:[]});
 });
 await page.goto('/app/research/photo-run');
 const png=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=80;c.height=40;return c.toDataURL('image/png').split(',')[1];});
 const input=page.locator('input[type=file]:not([capture])');
 await input.setInputFiles({name:'label.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')});
 await page.getByRole('button',{name:'Повернуть вправо'}).click();
 await expect.poll(()=>page.locator('img.research-photo').evaluate(i=>[i.naturalWidth,i.naturalHeight])).toEqual([40,80]);
 const preview=await page.locator('img.research-photo').getAttribute('src');
 await page.getByRole('button',{name:'Распознать состав'}).click();
 await expect(page.getByText(/App E2E: \d/)).toBeVisible();
 expect(submitted[0].image_base64).toBe('data:image/png;base64,'+png);
 expect(attempts[0].prepared_image_base64).toBe(preview);
 expect(attempts[0].prepared_image_base64).toMatch(/^data:image\/jpeg;base64,/);
 expect(attempts[0].rotation_quarter_turns).toBe(1);
 expect(attempts[0].photo_id).toBe(submitted[0].id);
 await page.getByRole('button',{name:'Заменить фото'}).waitFor({state:'visible'});
 await expect(page.getByRole('button',{name:'Заменить фото'})).toBeEnabled();
 await input.setInputFiles({name:'label.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')});
 await expect.poll(()=>page.locator('img.research-photo').evaluate(i=>[i.naturalWidth,i.naturalHeight])).toEqual([80,40]);
 await expect(page.getByText(/App E2E: \d/)).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Завершить проверку и остановить таймер'})).toBeDisabled();
});

test('ordinary OCR diagnostic measures the final personalized result, not only OCR processing',async({page})=>{
 let analysisRequests=0;
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path.startsWith('/api/preferences/'))return route.fulfill({json:{excludedIngredientIds:[],revision:0,localImported:true,unresolvedIds:[]}});
  if(path==='/api/scan/composition')return route.fulfill({json:{status:'success',requestId:'timing-test',captureSource:'gallery',
   recognizedText:'Состав: вода',ingredientsText:'вода',processingTimeMs:123,tokens:['вода']}});
  if(path==='/api/analysis'){
   analysisRequests++;
   return route.fulfill({json:{verdict:{level:'neutral',title:'Анализ готов',description:'Нет предупреждений',reasons:[]},matched:[],unmatched:[],tokens:['вода']}});
  }
  return route.fulfill({json:[]});
 });
 await page.goto('/app/scan');
 await page.getByRole('button',{name:'Состав',exact:true}).click();
 const png=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=80;c.height=40;return c.toDataURL('image/png').split(',')[1];});
 await page.locator('input[type=file]:not([capture])').setInputFiles({name:'label.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')});
 await page.getByRole('button',{name:'Распознать состав',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Анализ готов'})).toBeVisible();
 await page.getByText('Диагностика OCR',{exact:true}).first().click();
 await expect(page.locator('.ocr-debug__meta')).toContainText('123 мс');
 await expect(page.locator('.ocr-debug__meta')).toContainText(/App E2E\s*\d+\.\d{2} с/);
 expect(analysisRequests).toBeGreaterThan(0);
});

test('research photo selection accepts over 12 MiB and rejects over 32 MiB',async({page})=>{
 const run={id:'large-photo',participant_id:participant,participant_number:127,enrollment_id:enrollment,
  stage:'app_active',scenario:'comparison',revision:2,barcode_required:true,app_started_at:new Date().toISOString(),
  exclusions:[{e_code:'E216'}],attempts:[],photos:[],manual_answers:{}};
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:session});
  if(path==='/api/research/runs/large-photo')return route.fulfill({json:run});
  return route.fulfill({json:[]});
 });
 await page.goto('/app/research/large-photo');
 const input=page.locator('input[type=file]:not([capture])');
 const png=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=80;c.height=40;return c.toDataURL('image/png').split(',')[1];});
 const header=Buffer.from(png,'base64');
 await input.setInputFiles({name:'large.png',mimeType:'image/png',buffer:Buffer.concat([header,Buffer.alloc(13*1024*1024-header.length)])});
 await expect(page.getByRole('button',{name:'Распознать состав'})).toBeEnabled();
 await input.setInputFiles({name:'oversize.png',mimeType:'image/png',buffer:Buffer.alloc(32*1024*1024+1)});
 await expect(page.getByText('Выберите фото размером до 32 МБ.',{exact:false})).toBeVisible();
});


test('historical comparison reference opens blank personal answers and saves them independently',async({page})=>{
 const validation={revision:1,status:'confirmed',ground_truth_e_codes:['E202','E999'],personal_e_answers:null,
  verified_label_text:'Старый текст',comment:'',reviewer_id:'admin',updated_at:'2026-12-01T10:00:00Z'};
 const run={id:'legacy-run',scenario:'comparison',stage:'completed',case_id:'case',case_title:'Старая этикетка',
  study_title:'Проверка рабочей гипотезы',participant_id:participant,participant_number:127,protocol_version:'2',
  exclusions:[{e_code:'E202'},{e_code:'E211'}],photos:[{id:'p'}],attempts:[],audit:[],validation,external_search_used:null};
 const saved=[];
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:{...session,admin:{id:'admin',role:'admin',account_kind:'account',display_name:null},admin_csrf:'admin-test'}});
  if(path==='/api/admin/research/runs')return route.fulfill({json:{items:[{...run,validation_status:validation.status,legacy_validation:!validation.personal_e_answers,photo_count:1,created_at:'2026-12-01T10:00:00Z'}],total:1}});
  if(path==='/api/admin/research/runs/legacy-run')return route.fulfill({json:run});
  if(path==='/api/admin/research/runs/legacy-run/validation'){
   const body=route.request().postDataJSON();saved.push(body);
   if(body.personal_e_answers){
    Object.assign(validation,{revision:validation.revision+1,status:'clarification',ground_truth_e_codes:[],personal_e_answers:body.personal_e_answers});
   }else{
    Object.assign(validation,{revision:validation.revision+1,status:'unreviewed',ground_truth_e_codes:[],legacy_ground_truth_e_codes:body.full_ground_truth_e_codes});
   }
   return route.fulfill({json:run});
  }
  return route.fulfill({json:[]});
 });
 await page.goto('/app/admin/research');
 await page.getByRole('button',{name:/Старая этикетка/}).click();
 await expect(page.getByText('Есть исторический эталон',{exact:false})).toBeVisible();
 await expect(page.getByRole('radio')).toHaveCount(6);
 await expect(page.locator('input[type=radio]:checked')).toHaveCount(0);
 const fullList=page.getByLabel('Все эталонные E-коды через запятую (необязательно)');
 await expect(fullList).toHaveValue('E202, E999');
 await page.getByRole('button',{name:'Очистить список'}).click();
 await expect(fullList).toHaveValue('');
 await page.getByRole('button',{name:'Сохранить список E-кодов'}).click();
 await expect(page.getByText('Дополнительный список E-кодов сохранён.')).toBeVisible();
 expect(saved).toEqual([{revision:1,full_ground_truth_e_codes:[]}]);
 await expect(page.locator('input[type=radio]:checked')).toHaveCount(0);
 const save=page.getByRole('button',{name:'Сохранить эталон'});
 await expect(save).toBeDisabled();
 await page.getByRole('group',{name:'E202',exact:true}).getByRole('radio',{name:'Отсутствует',exact:true}).check();
 await expect(save).toBeDisabled();
 await page.getByRole('group',{name:'E211',exact:true}).getByRole('radio',{name:'Не удалось определить',exact:true}).check();
 await expect(save).toBeEnabled();
 await save.click();
 await expect(page.getByText('Эталон сохранён.',{exact:false})).toBeVisible();
 expect(saved).toEqual([{revision:1,full_ground_truth_e_codes:[]},
  {revision:2,verified_label_text:'Старый текст',comment:'',personal_e_answers:{E202:'absent',E211:'unknown'}}]);
 await page.getByRole('button',{name:'← К списку проверок'}).click();
 await page.getByRole('button',{name:/Старая этикетка/}).click();
 await expect(page.getByRole('group',{name:'E202',exact:true}).getByRole('radio',{name:'Отсутствует',exact:true})).toBeChecked();
 await expect(page.getByRole('group',{name:'E211',exact:true}).getByRole('radio',{name:'Не удалось определить',exact:true})).toBeChecked();
 await expect(fullList).toHaveValue('');
});

test('review arrows preserve filtered order across pages and protect unsaved changes',async({page})=>{
 const validation={revision:1,status:'unreviewed',ground_truth_e_codes:[],personal_e_answers:null,
  verified_label_text:'',comment:'',reviewer_id:null,updated_at:'2026-12-01T10:00:00Z'};
 const runs=Array.from({length:31},(_,i)=>({id:'run-'+i,scenario:'comparison',stage:'completed',case_id:'case-'+i,
  case_title:'Этикетка '+(i+1),study_title:'Проверка рабочей гипотезы',participant_id:participant,participant_number:127,protocol_version:'2',
  exclusions:[{e_code:'E202'}],photos:[{id:'p'}],attempts:[],audit:[],validation,external_search_used:null,
  validation_status:'unreviewed',photo_count:1,created_at:'2026-12-01T10:00:00Z'}));
 let filtered=runs;
 await page.route('**/api/**',async route=>{
  const url=new URL(route.request().url()),path=url.pathname;
  if(path==='/api/auth/session')return route.fulfill({json:{...session,admin:{id:'admin',role:'admin',account_kind:'account',display_name:null},admin_csrf:'admin-test'}});
  if(path==='/api/admin/research/runs'){
   const offset=Number(url.searchParams.get('offset')),limit=Number(url.searchParams.get('limit'));
   const list=url.searchParams.get('validation')==='unreviewed'?filtered:runs;
   return route.fulfill({json:{items:list.slice(offset,offset+limit),total:list.length}});
  }
  const run=runs.find(r=>path==='/api/admin/research/runs/'+r.id);
  if(run)return route.fulfill({json:run});
  if(path==='/api/admin/research/runs/run-29/validation'){
   filtered=filtered.filter(r=>r.id!=='run-29');
   return route.fulfill({json:{...runs[29],validation:{...validation,status:'confirmed',revision:2,personal_e_answers:{E202:'absent'}}}});
  }
  return route.fulfill({json:[]});
 });
 await page.goto('/app/admin/research');
 await page.locator('label').filter({hasText:'Проверка эталона'}).locator('select').selectOption('unreviewed');
 await page.getByRole('button',{name:'Применить фильтры'}).click();
 await page.getByRole('button').filter({has:page.getByText('Этикетка 30',{exact:true})}).click();
 const previous=page.getByRole('button',{name:'← Предыдущая',exact:true});
 const next=page.getByRole('button',{name:'Следующая →',exact:true});
 await expect(page.getByText('30 / 31',{exact:true})).toBeVisible();
 await page.getByLabel('Комментарий').fill('Черновик');
 page.once('dialog',dialog=>dialog.dismiss());
 await next.click();
 await expect(page.getByLabel('Комментарий')).toHaveValue('Черновик');
 await expect(page.getByRole('heading',{name:'Этикетка 30',exact:true})).toBeVisible();
 await page.getByLabel('Комментарий').fill('');
 await page.getByRole('radio',{name:'Отсутствует',exact:true}).check();
 await page.getByRole('button',{name:'Сохранить эталон'}).click();
 await expect(page.getByText('Эталон сохранён.',{exact:false})).toBeVisible();
 await next.click();
 await expect(page.getByRole('heading',{name:'Этикетка 31',exact:true})).toBeVisible();
 await expect(next).toBeDisabled();
 await expect(page.locator('input[type=radio]:checked')).toHaveCount(0);
 await previous.click();
 await expect(page.getByRole('heading',{name:'Этикетка 30',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'← К списку проверок'}).click();
 await expect(page.locator('label').filter({hasText:'Проверка эталона'}).locator('select')).toHaveValue('unreviewed');
 await expect(page.getByText('Найдено проверок: 30')).toBeVisible();
});

test('export exclusion is reversible from the review list',async({page})=>{
 const row={id:'run-1',scenario:'comparison',stage:'completed',case_id:'case',case_title:'Тестовая этикетка',
  study_title:'Проверка рабочей гипотезы',participant_id:participant,participant_number:127,
  validation_status:'confirmed',photo_count:1,created_at:'2026-12-01T10:00:00Z',export_excluded:false,export_exclusion_reason:''};
 await page.route('**/api/**',async route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/auth/session')return route.fulfill({json:{...session,admin:{id:'admin',role:'admin',account_kind:'account',display_name:null},admin_csrf:'admin-test'}});
  if(path==='/api/admin/research/runs')return route.fulfill({json:{items:[row],total:1,excluded:row.export_excluded?1:0}});
  if(path==='/api/admin/research/runs/run-1/export-exclusion'){
   const body=route.request().postDataJSON();
   Object.assign(row,{export_excluded:body.excluded,export_exclusion_reason:body.reason});
   return route.fulfill({json:{export_excluded:row.export_excluded,export_exclusion_reason:row.export_exclusion_reason}});
  }
  return route.fulfill({json:[]});
 });
 await page.goto('/app/admin/research');
 const exclude=page.getByRole('button',{name:'Исключить из выгрузки',exact:true});
 page.once('dialog',dialog=>dialog.dismiss());
 await exclude.click();
 await expect(exclude).toBeVisible();
 page.once('dialog',dialog=>dialog.accept('Тестовый прогон'));
 await exclude.click();
 await expect(page.getByText('Исключено из выгрузки: Тестовый прогон',{exact:true})).toBeVisible();
 await page.reload();
 await page.getByRole('button',{name:'Вернуть в выгрузку',exact:true}).click();
 await expect(exclude).toBeVisible();
 await expect(page.getByText('Исключено из выгрузки: Тестовый прогон',{exact:true})).toHaveCount(0);
});
