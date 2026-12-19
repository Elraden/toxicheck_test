import {test,expect} from './fixture.mjs';
const enrollment='11111111-1111-4111-8111-111111111111';
const participant='22222222-2222-4222-8222-222222222222';
async function setup(mockApi,completed=false){
 const data={id:enrollment,study_id:'study',study_title:'Проверка этикеток',participant_number:127,exclusions:[{e_code:'E216'}],
  tasks:[1,2].map(n=>({id:'task'+n,position:n,title:'Этикетка '+n,run_id:completed?'run'+n:null,stage:completed?'completed':null})),
  rating:null,rating_available:completed};
 const state={data,ratings:[],starts:[],exchanged:false};
 mockApi.owner='a';
 mockApi.handlers.set('POST /api/research/invitations/exchange',(_req,json)=>{state.exchanged=true;return json({enrollment_id:enrollment});});
 mockApi.handlers.set('GET /api/research/enrollments/'+enrollment,(_req,json)=>json(data));
 mockApi.handlers.set('POST /api/research/enrollments/'+enrollment+'/rating',(req,json)=>{
   state.ratings.push(req.postDataJSON());
   data.rating=state.ratings.at(-1).score;
   for(const task of data.tasks)task.timings={manual_duration_ms:48200,app_duration_ms:19400,ocr_e2e_ms:9200,barcode_e2e_ms:null,barcode_required:true};
   return json({saved:true});
 });
 mockApi.handlers.set('POST /api/research/runs',(req,json)=>{state.starts.push(req.postDataJSON());return json({id:'run1'});});
 mockApi.handlers.set('GET /api/research/runs/run1',(_req,json)=>json({id:'run1',participant_id:participant,participant_number:127,enrollment_id:enrollment,stage:'manual_ready',scenario:'comparison',revision:0,barcode_required:true,exclusions:[{e_code:'E216'}],attempts:[],photos:[],instruction:'Изучите упаковку'}));
 return state;
}
test('personal link becomes a task list and preserves order and assigned identity',async({page,mock})=>{
 const state=await setup(mock);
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
test('rating is offered once after all tasks and zero can be submitted',async({page,mock})=>{
 const state=await setup(mock,true);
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
