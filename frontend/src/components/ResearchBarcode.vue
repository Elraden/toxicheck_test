<script setup lang="ts">
import {computed,nextTick,onBeforeUnmount,ref,watch} from 'vue';
import {useCameraScanner} from '@/composables/useCameraScanner';
import {researchWrite,duration,type BarcodeAttempt} from '@/services/research';
import {barcodeDisplayTiming,type BarcodeDisplayTiming} from '@/research/barcodeTiming';
const props=defineProps<{runId:string;attempts:BarcodeAttempt[];begin:()=>Promise<boolean>}>();
const emit=defineEmits<{updated:[];busyChange:[value:boolean]}>();
const {videoElement,startBarcodeScanning,stopCamera}=useCameraScanner();
const current=ref<BarcodeAttempt|null>(null),error=ref(''),working=ref(false),scanning=ref(false),now=ref(performance.now());
let started=0,decoded:number|null=null,localAttemptId:string|null=null,generation=0;
const pendingTiming=ref<{id:string;payload:BarcodeDisplayTiming}|null>(null);
watch(()=>working.value||pendingTiming.value!==null,value=>emit('busyChange',value),{flush:'sync'});
const ticker=setInterval(()=>now.value=performance.now(),500);
const names:Record<string,string>={scanning:'Поиск кода',lookup:'Загрузка товара',success:'Состав получен',
 product_not_found:'Товар не найден',composition_missing:'Товар найден без состава',no_code:'Код не найден',
 camera_denied:'Доступ к камере запрещён',camera_error:'Камера недоступна',network_error:'Ошибка сети',
 service_error:'Ошибка сервиса',timeout:'Время ожидания истекло',interrupted:'Попытка прервана'};
// Display only the most recent attempt; previous responses are not selectable.
const visibleAttempts=computed(()=>{
 const latest=props.attempts.at(-1);
 if(working.value&&!current.value)return [];
 const item=current.value && (working.value || !latest || latest.id===current.value.id || !props.attempts.some(a=>a.id===current.value!.id))
   ? current.value : latest;
 return item?[item]:[];
});
const blocked=computed(()=>props.attempts.some(a=>['scanning','lookup'].includes(a.status)));
function stop(){stopCamera();scanning.value=false;}
async function saveTiming(){
 const timing=pendingTiming.value;
 if(!timing)return;
 await researchWrite('/runs/'+props.runId+'/barcode/attempts/'+timing.id+'/timing',timing.payload);
 if(current.value?.id===timing.id)current.value={...current.value,...timing.payload,displayed_at:new Date().toISOString()};
 pendingTiming.value=null;
}
async function retryTiming(){
 if(working.value||!pendingTiming.value)return;
 working.value=true;error.value='';
 try{await saveTiming();emit('updated');}
 catch(e){error.value=e instanceof Error?e.message:String(e);}
 finally{working.value=false;}
}
async function displayed(value:BarcodeAttempt){
 current.value=value;await nextTick();
 if(localAttemptId!==value.id||value.displayed_at||['scanning','lookup'].includes(value.status))return;
 const version=generation;
 await new Promise<void>(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())));
 if(version!==generation||localAttemptId!==value.id)return;
 const payload=barcodeDisplayTiming(started,decoded,performance.now(),value.status,!!value.result?.analysis);
 if(!payload)return;
 pendingTiming.value={id:value.id,payload};
 await saveTiming();
}
async function confirmSeen(item:BarcodeAttempt){
 if(working.value||pendingTiming.value)return;
 working.value=true;error.value='';
 try{
  await nextTick();await new Promise<void>(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())));
  await researchWrite('/runs/'+props.runId+'/barcode/attempts/'+item.id+'/seen');
  if(current.value?.id===item.id)current.value={...current.value,displayed_at:new Date().toISOString()};
  emit('updated');
 }catch(e){error.value=e instanceof Error?e.message:String(e);}
 finally{working.value=false;}
}
async function finish(outcome:string,id=current.value?.id){
 if(!id)return;
 generation++;stop();working.value=true;error.value='';
 try{
  const result=await researchWrite<BarcodeAttempt>('/runs/'+props.runId+'/barcode/attempts/'+id+'/finish',{outcome});
  if(current.value?.id===id)await displayed(result);
  emit('updated');
 }catch(e){error.value=e instanceof Error?e.message:String(e);}
 finally{working.value=false;}
}
async function start(){
 if(working.value||blocked.value||pendingTiming.value)return;
 const version=++generation;
 working.value=true;error.value='';started=performance.now();decoded=null;localAttemptId=null;current.value=null;
 try{
  if(!await props.begin()){working.value=false;return;}
  if(version!==generation)return;
  current.value=await researchWrite<BarcodeAttempt>('/runs/'+props.runId+'/barcode/attempts',{id:crypto.randomUUID()});
  if(version!==generation)return;
  localAttemptId=current.value.id;
  scanning.value=true;await nextTick();
  if(version!==generation)return;
  await startBarcodeScanning(async code=>{
   if(version!==generation)return;
   decoded=performance.now(); // monotonic clock starts at handoff of the decoded code
   const detectionMs=Math.round(decoded-started);
   generation++;stop();
   try{
    const result=await researchWrite<BarcodeAttempt>('/runs/'+props.runId+'/barcode/attempts/'+current.value!.id+'/lookup',{barcode:code,client_detection_ms:detectionMs});
    await displayed(result);emit('updated');
   }catch(e){error.value=e instanceof Error?e.message:String(e);emit('updated');}
   finally{working.value=false;}
  });
  if(version!==generation)stopCamera();
 }catch(e){
  if(version!==generation)return;
  if(current.value)await finish(e instanceof DOMException&&e.name==='NotAllowedError'?'camera_denied':'camera_error');
  else{error.value=e instanceof Error?e.message:String(e);working.value=false;emit('updated');}
 }
}
onBeforeUnmount(()=>{generation++;stop();clearInterval(ticker);});
</script>
<template>
 <section class="research-card">
  <h2>Проверка штрихкода</h2>
  <p>Результаты ручной проверки и OCR уже зафиксированы. При необходимости поверните телефон горизонтально и поместите штрихкод в рамку.</p>
  <p>Если считать штрихкод не получается, отметьте это кнопкой ниже. При завершении будет сохранён только итоговый результат проверки. Время задания включает повторы.</p>
  <div v-show="scanning" class="barcode-camera">
   <video ref="videoElement" autoplay muted playsinline></video>
   <div class="barcode-guide" aria-hidden="true"></div>
  </div>
  <p v-if="working">Время попытки: {{duration(now-started)}}</p>
  <button :disabled="working||blocked||!!pendingTiming" class="research-primary" @click="start">Начать сканирование штрихкода</button>
  <div v-if="scanning" class="research-actions"><button @click="finish('no_code')">Не удалось считать штрихкод</button><button @click="finish('interrupted')">Остановить попытку</button></div>
  <p v-if="error" class="research-error" role="alert">{{error}}</p>
  <button v-if="pendingTiming" :disabled="working" @click="retryTiming">Повторить сохранение замера</button>
  <article v-for="item in visibleAttempts" :key="item.id" class="research-card">
   <strong>{{names[item.status]||item.status}}</strong><p v-if="item.barcode">Код: {{item.barcode}}</p>
   <p v-if="item.error">{{item.error}}</p>
   <p>Считывание: {{duration(item.client_detection_ms)}} · Запрос на сервере: {{duration(item.lookup_ms)}} · App E2E: {{duration(item.app_e2e_ms)}}</p>
   <p v-if="item.failure_response_ms!=null">Время до сообщения о неуспешной проверке: {{duration(item.failure_response_ms)}}</p>
   <p v-if="item.client_e2e_ms!=null">Исторический замер (включает поиск кода): {{duration(item.client_e2e_ms)}}</p>
   <p v-if="item.status==='success'&&!item.result?.analysis">Персонализированный результат не получен.</p>
   <button v-if="['scanning','lookup'].includes(item.status)" :disabled="working" @click="finish('interrupted',item.id)">Отметить прерывание после потери связи</button>
   <button v-else-if="!item.displayed_at&&!pendingTiming" :disabled="working" @click="confirmSeen(item)">Подтвердить просмотр сохранённого результата</button>
   <template v-if="item.result"><p>{{item.result.productName||item.result.message}}</p><p>{{item.result.ingredientsText}}</p>
    <p v-if="item.result.analysis">{{item.result.analysis.verdict.title}}. {{item.result.analysis.verdict.description}}</p>
    <p v-if="item.result.matched_restrictions?.length" class="research-error">Найдены ингредиенты из ваших исключений: {{item.result.matched_restrictions.join(', ')}}</p></template>
  </article>
 </section>
</template>

<style scoped>
/* Overlay is guidance, not an ROI restriction: ZXing sees the full stream. */
.barcode-camera{position:relative;width:100%;aspect-ratio:4/3;max-height:55vh;overflow:hidden;border-radius:12px;background:#111}
.barcode-camera video{display:block;width:100%;height:100%;object-fit:cover}
.barcode-guide{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(82%,440px);height:min(32%,115px);border:3px solid #f0fff8;border-radius:12px;box-shadow:0 0 0 100vmax rgba(0,0,0,.22);pointer-events:none}
@media (orientation:landscape){.barcode-camera{aspect-ratio:16/9;max-height:65vh}.barcode-guide{width:min(70%,520px);height:min(38%,120px)}}
</style>
