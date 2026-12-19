import {test,expect} from './fixture.mjs';
const enrollment='11111111-1111-4111-8111-111111111111';
const participant='22222222-2222-4222-8222-222222222222';
test('gallery sends its image to the same OCR endpoint with an explicit source',async({page,mock})=>{
 let submitted=null;
 mock.owner='a';
 mock.preferences.a=[];
 mock.handlers.set('POST /api/scan/composition',(req,json)=>{
   submitted=req.postDataJSON();
   return json({status:'needs_retake',requestId:'gallery-test',captureSource:'gallery',recognizedText:'Тестовая этикетка',message:'Переснимите этикетку',tokens:[]});
 });
 await page.addInitScript(()=>{navigator.mediaDevices.getUserMedia=async()=>{throw new DOMException('Synthetic denial','NotAllowedError')}});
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
test('Barcode '+outcome+' is saved without a 30-second scan limit and allows labeling',async({page,mock})=>{
 await page.addInitScript(()=>{
  Object.defineProperty(navigator.mediaDevices,'getUserMedia',{configurable:true,value:()=>new Promise(()=>{})});
 });
 await page.clock.install();
 const run={id:'barcode-run',participant_id:participant,participant_number:127,enrollment_id:enrollment,
  stage:'barcode_ready',scenario:'comparison',revision:2,barcode_required:true,barcode_started_at:null,
  exclusions:[{e_code:'E216'}],attempts:[],photos:[],barcode_attempts:[],manual_answers:{E216:'absent'},app_answers:{E216:'present'}};
 const actions=[],timings=[];
 mock.owner='a';
 const handler=(request,json)=>{
  const path=new URL(request.url()).pathname;
  if(path.endsWith('/barcode/attempts')&&request.method()==='POST'){
   const attempt={...request.postDataJSON(),status:'scanning',detection_ms:null,lookup_ms:null,total_ms:null};
   run.barcode_attempts.push(attempt);
   for(const suffix of ['finish','timing']) mock.handlers.set('POST /api/research/runs/barcode-run/barcode/attempts/'+attempt.id+'/'+suffix,handler);
   return json(attempt);
  }
  if(path.endsWith('/finish')){
   const item=run.barcode_attempts[0];item.status=request.postDataJSON().outcome;item.total_ms=50;
   return json(item);
  }
  if(path.endsWith('/timing')){
   timings.push(request.postDataJSON());return json({saved:true});
  }
  if(path.endsWith('/stage')){
   const action=request.postDataJSON();actions.push(action);run.revision++;
   if(action.action==='start_barcode'){run.stage='barcode_active';run.barcode_started_at=new Date().toISOString();}
   else run.stage='labeling';
   return json(run);
  }
  if(path==='/api/research/runs/barcode-run')return json(run);

  throw new Error('Unexpected barcode route');
 };
 mock.handlers.set('GET /api/research/runs/barcode-run',handler);
 mock.handlers.set('POST /api/research/runs/barcode-run/barcode/attempts',handler);
 mock.handlers.set('POST /api/research/runs/barcode-run/stage',handler);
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

