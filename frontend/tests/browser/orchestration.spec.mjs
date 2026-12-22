import {test,expect} from '@playwright/test';

test.afterEach(async({page})=>{
  await page.evaluate(()=>document.querySelectorAll('video').forEach(v=>v.srcObject?.getTracks().forEach(t=>t.stop()))).catch(()=>{});
  await page.goto('about:blank',{timeout:5000}).catch(()=>{});
});

// Only this test intercepts API traffic. Production keeps real OCR/OFF services.
async function fixture(page,{video=false,missingRunId=null}={}){
 const item={id:'11111111-1111-4111-8111-111111111111',product_label:'Тестовая этикетка',label_layout:'different_side'};
 const state={runs:[],events:[],images:[],finish:null,ocr:null,admin:true};
 await page.route('**/api/**',async route=>{
   const req=route.request(),url=new URL(req.url()),path=url.pathname,method=req.method();
   let body={};
   if(missingRunId&&path.endsWith('/runs/'+missingRunId)&&method==='GET'){
     await route.fulfill({status:404,json:{detail:'Запуск не найден.'}});
     return;
   }
   if(path==='/api/auth/session')body={user:null,admin:state.admin?{id:'admin',role:'admin'}:null,admin_csrf:'test'};
   else if(path.endsWith('/cases'))body=[item];
   else if(path.endsWith('/summary'))body={groups:[],n_total:state.runs.length,n_excluded:state.runs.filter(r=>r.excluded_from_analysis).length};
   else if(path.endsWith('/runs')&&method==='POST'){
     body={...req.postDataJSON(),status:'running',protocol_version:'live-v3.0',summary:{},started_at:new Date().toISOString(),excluded_from_analysis:false,tasks:[],events:[]};
     state.runs.push(body);
   }
   else if(method==='DELETE'&&path.includes('/runs/')){
     const id=path.split('/').at(-1),index=state.runs.findIndex(run=>run.id===id);
     if(index<0)throw new Error('Mock run not found');
     state.runs.splice(index,1);
     body={deleted:true,id};
   }
   else if(path.endsWith('/runs')){
     const status=url.searchParams.get('exclusion_status');
     const items=state.runs.filter(r=>status==='all'||(status==='excluded'?r.excluded_from_analysis:!r.excluded_from_analysis));
     body={items,total:items.length};
   }
   else if(path.endsWith('/events')){state.events.push(...req.postDataJSON().events);body={saved:true};}
   else if(path.endsWith('/finish')){state.finish=req.postDataJSON();Object.assign(state.runs.at(-1),state.finish,{status:'finished'});body=state.runs.at(-1);}
   else if(path.endsWith('/lookup')){
     body={...req.postDataJSON(),kind:'lookup',status:'finished',sufficient:true,result:{ingredientsText:'вода'},metrics:{}};
   }
   else if(path.endsWith('/ocr')){
     state.images.push(req.postDataJSON().image_base64);
     state.ocr={...req.postDataJSON(),kind:'ocr',status:'running',sufficient:false,metrics:{}};
     body=state.ocr;
   }
   else if(path.includes('/tasks/')&&!path.endsWith('/cancel')){
     body=video?state.ocr:{...state.ocr,status:'finished',sufficient:true,result:{compositionText:'Вода, сахар, соль'},metrics:{}};
   }
   else if(path.endsWith('/exclusion')){
     expect(req.headers()['x-csrf-token']).toBe('test');
     const id=path.split('/').at(-2),run=state.runs.find(r=>r.id===id),payload=req.postDataJSON();
     Object.assign(run,{excluded_from_analysis:payload.excluded,exclusion_reason:payload.reason,exclusion_comment:payload.comment});body=run;
   }
   else if(path.endsWith('/cancel'))body={acknowledged:true};
   else body={...state.runs.at(-1),case:item};
   await route.fulfill({json:body});
 });
 await page.goto('/app/admin/orchestration');
 await expect(page.getByRole('tab',{name:'Настройки',exact:true})).toHaveAttribute('aria-selected','true');
 return state;
}
async function configure(page,mode){
 await page.locator('#lab-panel-settings').getByLabel('Режим',{exact:false}).selectOption(mode);
 await page.getByText('Настройки пилота, мс',{exact:true}).click();
 await page.getByLabel('Поиск штрихкода',{exact:true}).fill('15000');
 await page.getByLabel('Подсказка фото',{exact:true}).fill('0');
 await page.getByLabel('Ранний OCR',{exact:true}).fill('0');
 await page.getByLabel('Весь запуск',{exact:true}).fill('120000');
 await page.getByRole('tab',{name:'Камера',exact:true}).click();
 await page.locator('#lab-panel-camera').getByLabel('На разных сторонах упаковки',{exact:true}).check();
}
test('canvas rotation preserves colored corner pixels and derives every preview from the original',async({page})=>{
 await fixture(page);
 const result=await page.evaluate(async()=>{
   const {rotateCanvas,photoImage}=await import('/src/research/orchestration/capture.ts');
   const results=[];
   for(const [w,h] of [[640,480],[480,640],[641,479]]){
     const source=document.createElement('canvas');source.width=w;source.height=h;
     const ctx=source.getContext('2d');
     ctx.fillStyle='#ffffff';ctx.fillRect(0,0,w,h);
     const colors=['#ff0000','#00ff00','#0000ff','#ffff00'];
     for(const [i,[x,y]] of [[0,0],[w-16,0],[w-16,h-16],[0,h-16]].entries()){
       ctx.fillStyle=colors[i];ctx.fillRect(x,y,16,16);
     }
     const previews=[];
     for(const angle of [0,90,180,270,360]){
       const canvas=rotateCanvas(source,angle),c=canvas.getContext('2d');
       const corners=[[4,4],[canvas.width-5,4],[canvas.width-5,canvas.height-5],[4,canvas.height-5]]
         .map(([x,y])=>Array.from(c.getImageData(x,y,1,1).data));
       results.push({angle,w,h,width:canvas.width,height:canvas.height,corners});
       previews.push(photoImage(source,angle));
     }
     if(previews[0]!==previews[4])throw new Error('Repeated rotations degraded original');
   }
   return results;
 });
 const original=[[255,0,0,255],[0,255,0,255],[0,0,255,255],[255,255,0,255]];
 for(const r of result){
   const turns=r.angle/90%4;
   expect(r.width).toBe(turns%2?r.h:r.w);expect(r.height).toBe(turns%2?r.w:r.h);
   expect(r.corners).toEqual(original.map((_,i)=>original[(i-turns+4)%4]));
 }
});
test('capture and confirmation stay visible over the camera on a phone-sized screen',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await fixture(page);
 await configure(page,'photo_adaptive');
 await page.getByRole('button',{name:'Начать эксперимент',exact:true}).click();
 const camera=page.locator('.camera-frame');
 const capture=camera.getByRole('button',{name:'Сфотографировать состав',exact:true});
 await expect(capture).toBeVisible();
 await expect(capture).toBeInViewport({ratio:1});
 await capture.click();
 const confirm=camera.getByRole('button',{name:'Подтвердить фото',exact:true});
 const retake=camera.getByRole('button',{name:'Переснять',exact:true});
 await expect(confirm).toBeVisible();
 await expect(confirm).toBeInViewport({ratio:1});
 await expect(retake).toBeVisible();
 await retake.click();
 await expect(capture).toBeVisible();
 await expect(confirm).toHaveCount(0);
});
test('completed experiment can be excluded or permanently deleted after explicit confirmation',async({page})=>{
 const state=await fixture(page);
 await configure(page,'photo_adaptive');
 await page.getByRole('button',{name:'Начать эксперимент',exact:true}).click();
 await page.getByRole('button',{name:'Сфотографировать состав',exact:true}).click();
 await page.getByRole('button',{name:'Подтвердить фото',exact:true}).click();
 await expect(page.getByText('Получен пригодный состав',{exact:true})).toBeVisible();
 await expect.poll(()=>state.finish?.outcome).toBe('valid_ocr');
 await page.getByRole('tab',{name:'История',exact:true}).click();
 await expect(page.getByRole('button',{name:'Исключить из анализа',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Удалить',exact:true}).click();
 const dialog=page.getByRole('dialog',{name:'Удалить запуск навсегда?'});
 await expect(dialog).toBeVisible();
 const irreversible=dialog.getByRole('button',{name:'Удалить навсегда',exact:true});
 await expect(irreversible).toBeDisabled();
 await dialog.getByRole('textbox',{name:/Введите УДАЛИТЬ для подтверждения/}).fill('УДАЛИТЬ');
 await irreversible.click();
 await expect(dialog).toBeHidden();
 await expect(page.getByRole('button',{name:'Удалить',exact:true})).toHaveCount(0);
 expect(state.runs).toHaveLength(0);
});
test('photo preview exactly matches submitted bytes; orientation events retain the run',async({page})=>{
 const state=await fixture(page);
 await configure(page,'photo_adaptive');
 await page.getByRole('button',{name:'Начать эксперимент',exact:true}).click();
 await page.getByRole('button',{name:'Сфотографировать состав',exact:true}).click();
 const preview=page.getByAltText('Подтверждение фотографии состава');
 const first=await preview.getAttribute('src');
 for(let n=0;n<4;n++)await page.getByRole('button',{name:/Повернуть превью/}).click();
 await expect(preview).toHaveAttribute('src',first);
 await page.getByRole('button',{name:/Повернуть превью/}).click();
 const rotated=await preview.getAttribute('src');
 expect(rotated).not.toBe(first);
 await page.getByRole('button',{name:'Подтвердить фото',exact:true}).click();
 await expect(page.getByText('Получен пригодный состав',{exact:true})).toBeVisible();
 await expect.poll(()=>state.finish?.outcome).toBe('valid_ocr');
 expect(state.images).toEqual([rotated]);expect(state.runs).toHaveLength(1);
 expect(state.events.filter(e=>e.event_name==='preview_rotation_changed').map(e=>e.details.angle)).toEqual([180,270,0,90,180]);
 expect(state.runs[0].environment.initial_frame_rotation).toBe(0);
});
test('video rotation preserves stream, timer and in-flight request limits',async({page})=>{
 // Stable high-detail test source: Chromium's moving fake camera is deliberately
 // rejected by the real motion/contrast gate on some browser versions.
 await page.addInitScript(()=>{
   navigator.mediaDevices.getUserMedia=async()=>{
     const canvas=document.createElement('canvas');canvas.width=640;canvas.height=480;
     const ctx=canvas.getContext('2d');
     for(let y=0;y<480;y+=20)for(let x=0;x<640;x+=20){
       ctx.fillStyle=(x+y)%40?'#333333':'#dddddd';ctx.fillRect(x,y,20,20);
     }
     const stream=canvas.captureStream(10);
     const timer=setInterval(()=>ctx.fillRect(0,0,1,1),100);
     stream.getVideoTracks()[0].addEventListener('ended',()=>clearInterval(timer));
     return stream;
   };
 });
 const state=await fixture(page,{video:true});
 await configure(page,'video_parallel');
 await page.getByRole('button',{name:'Начать эксперимент',exact:true}).click();
 await expect.poll(()=>page.locator('video').evaluate(v=>v.readyState)).toBeGreaterThanOrEqual(2);
 const stream=await page.locator('video').evaluate(v=>({id:v.srcObject.id,track:v.srcObject.getVideoTracks()[0].id}));
 await expect(page.getByLabel('Ориентация области камеры')).toHaveCount(0);
 await expect(page.getByRole('button',{name:/Повернуть кадр/})).toHaveCount(0);
 await page.setViewportSize({width:844,height:390});
 await expect.poll(()=>page.locator('video').evaluate(v=>v.getBoundingClientRect().width>v.getBoundingClientRect().height)).toBe(true);
 await expect.poll(()=>state.images.length,{timeout:15000}).toBe(1);
 await page.setViewportSize({width:390,height:844});
 await expect.poll(()=>page.locator('video').evaluate(v=>v.getBoundingClientRect().width<v.getBoundingClientRect().height)).toBe(true);
 await page.waitForTimeout(2000);
 expect(state.images).toHaveLength(1);
 expect(await page.locator('video').evaluate(v=>({id:v.srcObject.id,track:v.srcObject.getVideoTracks()[0].id}))).toEqual(stream);
 expect(state.runs).toHaveLength(1);
 await page.getByRole('button',{name:'Остановить запуск',exact:true}).click();
 await expect.poll(()=>state.finish?.outcome).toBe('cancelled');
 expect(state.events.filter(e=>e.event_name==='run_started')).toHaveLength(1);
 expect(state.events.some(e=>e.event_name==='orientation_selected')).toBe(true);
 expect(state.events.filter(e=>e.event_name==='orientation_selected').map(e=>e.details.layout)).toEqual(['landscape','portrait']);
});
test('tabs, mobile widths, exclusion confirmation, filters and restoration',async({page},testInfo)=>{
 const state=await fixture(page);
 state.runs.push({id:'finished',mode:'photo_sequential',status:'finished',outcome:'timeout',started_at:new Date().toISOString(),excluded_from_analysis:false});
 await expect(page.getByRole('heading',{name:'История и выгрузка'})).not.toBeVisible();
 for(const width of [320,390,1440]){
   await page.setViewportSize({width,height:844});
   expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 }
 await page.setViewportSize({width:390,height:844});
 await page.getByRole('tab',{name:'История',exact:true}).click();
 await page.getByText('Фильтры и экспорт',{exact:true}).click();
 await page.getByRole('button',{name:'Применить',exact:true}).click();
 await page.getByRole('button',{name:'Исключить из анализа',exact:true}).click();
 const dialog=page.getByRole('dialog');
 await expect(dialog).toBeVisible();
 await page.screenshot({path:testInfo.outputPath('exclusion-mobile.png')});
 await dialog.getByLabel('Причина',{exact:false}).selectOption('other');
 await dialog.getByRole('button',{name:'Подтвердить',exact:true}).click();
 await expect(dialog).toBeVisible();expect(state.runs[0].excluded_from_analysis).toBe(false);
 await dialog.getByLabel('Комментарий',{exact:true}).fill('Неверно выбран режим');
 await dialog.getByRole('button',{name:'Подтвердить',exact:true}).click();
 await expect(dialog).not.toBeVisible();
 await expect(page.getByText('Всего: 1 · Исключено: 1 · В анализе: 0',{exact:true})).toBeVisible();
 await page.getByLabel('Показать запуски',{exact:false}).selectOption('excluded');
 await page.getByRole('button',{name:'Применить',exact:true}).click();
 await page.getByRole('button',{name:'Вернуть в анализ',exact:true}).click();
 await dialog.getByRole('button',{name:'Подтвердить',exact:true}).click();
 await expect(page.getByText('Всего: 1 · Исключено: 0 · В анализе: 1',{exact:true})).toBeVisible();
 expect(state.runs[0].outcome).toBe('timeout');
 await page.screenshot({path:testInfo.outputPath('history-mobile.png'),fullPage:true});
});

test('stale empty recovery record is cleared without attempting to access deleted run',async({page})=>{
 const id='22222222-2222-4222-8222-222222222222';
 const key='toxicheck-orchestration-pending-v3';
 await page.addInitScript(({key,id})=>sessionStorage.setItem(key,JSON.stringify({id,events:[],finish:null})),{key,id});
 let requestedMissing=false;
 page.on('request',request=>{if(request.url().endsWith('/runs/'+id))requestedMissing=true;});
 await fixture(page,{missingRunId:id});
 await expect(page.getByRole('alert')).toHaveCount(0);
 expect(requestedMissing).toBe(false);
 expect(await page.evaluate(key=>sessionStorage.getItem(key),key)).toBeNull();
});

test('missing server run preserves pending events until backup and explicit discard',async({page})=>{
 const id='33333333-3333-4333-8333-333333333333';
 const key='toxicheck-orchestration-pending-v3';
 const event={seq:0,event_name:'run_started',relative_ms:0,details:{mode:'video_parallel'}};
 await page.addInitScript(({key,id,event})=>sessionStorage.setItem(key,
   JSON.stringify({id,events:[event],finish:{outcome:'cancelled',summary:{interruption:'page_reloaded'}}})),{key,id,event});
 await fixture(page,{missingRunId:id});
 await expect(page.getByRole('alert')).toContainText('Сервер не находит запуск');
 await expect(page.getByRole('alert')).toContainText('1 событий');
 const backup=page.waitForEvent('download');
 await page.getByRole('button',{name:'Сохранить резервный JSON'}).click();
 expect((await backup).suggestedFilename()).toContain(id);
 expect(JSON.parse(await page.evaluate(key=>sessionStorage.getItem(key),key)).events).toEqual([event]);
 page.once('dialog',dialog=>dialog.accept());
 await page.getByRole('button',{name:'Очистить локальную очередь'}).click();
 await expect(page.getByRole('alert')).toHaveCount(0);
 expect(await page.evaluate(key=>sessionStorage.getItem(key),key)).toBeNull();
 await page.getByRole('tab',{name:'Камера',exact:true}).click();
 await expect(page.getByRole('button',{name:'Начать эксперимент'})).toBeEnabled();
});

test('camera fits narrow and landscape phones, crops OCR and freezes the shot',async({page},info)=>{
 const state=await fixture(page);
 await configure(page,'photo_adaptive');
 await page.getByRole('button',{name:'Начать эксперимент'}).click();
 const panel=page.locator('.camera-frame');
 const shoot=panel.getByRole('button',{name:'Сфотографировать состав'});
 await expect(shoot).toBeEnabled();
 await panel.getByRole('button',{name:/Обрезать OCR/}).click();
 for(const [width,height] of [[320,568],[844,390],[568,320]]){
   await page.setViewportSize({width,height});
   for(const el of [shoot,panel.locator('video'),panel.getByRole('button',{name:'Остановить запуск'})]){
     await expect(el).toBeInViewport({ratio:0.99});
   }
   await expect.poll(()=>panel.locator('video').evaluate(v=>Math.abs(v.clientWidth/v.clientHeight-v.videoWidth/v.videoHeight))).toBeLessThan(.025);
   await page.screenshot({path:info.outputPath('camera-'+width+'.png')});
 }
 const ratio=await panel.locator('video').evaluate(v=>v.videoWidth/v.videoHeight);
 await shoot.click();
 const preview=panel.locator('img');
 await expect.poll(()=>preview.evaluate(img=>img.naturalWidth/img.naturalHeight)).toBeCloseTo(ratio*2,1);
 const src=await preview.getAttribute('src');
 await page.setViewportSize({width:390,height:844});
 const confirm=panel.getByRole('button',{name:'Подтвердить фото'});
 await expect(confirm).toBeInViewport({ratio:1});
 await confirm.click();
 await expect.poll(()=>state.images.length).toBe(1);
 expect(state.images[0]).toBe(src);
});

test('preflight selects main camera, manual choice survives, tracks stop',async({page})=>{
 await page.addInitScript(()=>{
   window.tracks=[];
   const devices=navigator.mediaDevices;
   const real=devices.getUserMedia.bind(devices);
   devices.enumerateDevices=async()=>['Back Ultra Wide Camera','Back Camera'].map((label,i)=>({kind:'videoinput',label,deviceId:String(i)}));
   devices.getUserMedia=async constraints=>{
     const stream=await real({video:true});
     window.tracks.push({track:stream.getVideoTracks()[0],id:constraints.video.deviceId.exact});
     return stream;
   };
 });
 const state=await fixture(page);
 await configure(page,'photo_adaptive');
 await page.getByRole('button',{name:'Проверить камеру'}).click();
 const selector=page.getByLabel('Выбрать объектив');
 await expect(selector).toBeEnabled();
 await selector.selectOption('0');
 await expect(selector).toBeEnabled();
 await page.getByRole('button',{name:'Готово'}).click();
 expect(state.runs).toHaveLength(0);
 await page.getByRole('button',{name:'Начать эксперимент'}).click();
 await expect(page.getByRole('button',{name:'Сфотографировать состав'})).toBeEnabled();
 await page.getByRole('button',{name:'Остановить запуск'}).click();
 expect(await page.evaluate(()=>window.tracks.map(({id,track})=>[id,track.readyState]))).toEqual([['1','ended'],['0','ended'],['0','ended']]);
});

// EAN-13 4006381333931, leading 4 selects LGLLGG parity.
const source = [0,0,6,3,8,1,3,3,3,9,3,1];
for(const scenario of ['normal','sideways','resize']){
 test('real EAN-13 decoding: '+scenario,async({page})=>{
 await page.addInitScript(({scenario,source})=>{
  navigator.mediaDevices.getUserMedia=async()=>{
    const c=document.createElement('canvas'),ctx=c.getContext('2d');
    c.width=scenario==='resize'?720:1280;c.height=scenario==='resize'?1280:720;
    const L=['0001101','0011001','0010011','0111101','0100011','0110001','0101111','0111011','0110111','0001011'];
    const bits='101'+source.map((d,i)=>{
      const inv=L[d].replace(/[01]/g,v=>v==='1'?'0':'1');
      return (i===6?'01010':'')+(i>=6?inv:'LGLLGG'[i]==='G'?[...inv].reverse().join(''):L[d]);
    }).join('')+'101';
    const start=performance.now();
    const draw=()=>{
      const elapsed=performance.now()-start;
      if(scenario==='resize'&&elapsed>900&&c.width===720){c.width=1280;c.height=720;}
      ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);
      if(elapsed<900)return;
      ctx.save();ctx.translate(scenario==='resize'?970:640,360);
      if(scenario==='sideways')ctx.rotate(Math.PI/2);
      ctx.fillStyle='black';[...bits].forEach((v,i)=>{if(v==='1')ctx.fillRect(i*4-190,-85,4,170)});
      ctx.restore();
    };draw();setInterval(draw,100);return c.captureStream(10);
  };
 },{scenario,source});
 const state=await fixture(page);
 await configure(page,'photo_sequential');
 await page.getByRole('button',{name:'Начать эксперимент'}).click();
 await expect.poll(()=>page.locator('video').evaluate(v=>v.readyState)).toBeGreaterThanOrEqual(2);
 await expect.poll(()=>state.finish?.outcome,{timeout:5000}).toBe('valid_barcode');
 expect(state.events.filter(e=>e.event_name==='barcode_detected').map(e=>e.details.code)).toEqual(['4006381333931']);
 expect(state.images).toHaveLength(0);
 });
}
