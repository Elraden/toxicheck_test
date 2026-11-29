<script setup lang="ts">
import {onMounted,ref} from 'vue';
import {request} from '@/services/http';
import {researchWrite,type Study} from '@/services/research';
const props=defineProps<{studies:Study[]}>();
type Person={id:string;participant_number:number};
type Enrollment={id:string;title:string;participant_number:number;finished_count:number;task_count:number;score:number|null};
type Detail={exclusions:{e_code:string}[];tasks:{id:string;title:string|null;stage:string|null}[]};
const people=ref<Person[]>([]),rows=ref<Enrollment[]>([]);
const participant=ref(''),study=ref(''),personQuery=ref('');
const details=ref<Record<string,Detail>>({});
const error=ref(''),busy=ref(false),link=ref(''),offset=ref(0);
let creationId=crypto.randomUUID();
const number=(n:number)=>'P-'+String(n).padStart(6,'0');
async function task(fn:()=>Promise<void>){
 if(busy.value)return;busy.value=true;error.value='';
 try{await fn();}catch(e){error.value=e instanceof Error?e.message:String(e);}
 finally{busy.value=false;}
}
async function load(){rows.value=await request<Enrollment[]>('/admin/research/enrollments?offset='+offset.value);}
async function searchPeople(){people.value=await request<Person[]>('/admin/research/participants?q='+encodeURIComponent(personQuery.value));}
async function invite(id:string){
 const value=await researchWrite<{token:string}>('/enrollments/'+id+'/invitation',{},true);
 link.value=new URL('/app/research/invitation#token='+encodeURIComponent(value.token),window.location.origin).href;
}
async function create(){
 const value=await researchWrite<{id:string}>('/enrollments',{id:creationId,study_id:study.value,
  participant_id:participant.value||null,case_ids:[],exclusion_codes:[]},true);
 creationId=crypto.randomUUID();await load();await searchPeople();await invite(value.id);
}
async function revoke(id:string){await researchWrite('/enrollments/'+id+'/invitation',{},true,'DELETE');link.value='';}
onMounted(()=>task(async()=>{await load();await searchPeople();}));
</script>
<template>
 <details class="research-card">
  <summary>Участники, задания и персональные ссылки</summary>
  <p>Назначьте исследование участнику. Название товара и проверяемые E-добавки он укажет перед началом задания.</p>
  <p v-if="error" class="research-error" role="alert">{{error}}</p>
  <form class="research-form" @submit.prevent="task(create)">
   <label>Исследование<select v-model="study" required><option value="" disabled>Выберите</option><option v-for="s in props.studies" :key="s.id" :value="s.id">{{s.title}} {{s.is_open?'':'(закрыто)'}}</option></select></label>
   <label>Поиск участника по номеру<input v-model="personQuery" placeholder="P-000127"></label>
   <button type="button" :disabled="busy" @click="task(searchPeople)">Найти участника</button>
   <label>Участник<select v-model="participant"><option value="">Создать нового с новым номером</option><option v-for="p in people" :key="p.id" :value="p.id">{{number(p.participant_number)}}</option></select></label>
   <button class="research-primary" :disabled="busy||!study">Назначить и получить ссылку</button>
  </form>
  <label v-if="link">Персональная ссылка (сохраните и отправьте участнику)<input :value="link" readonly @focus="($event.target as HTMLInputElement).select()"></label>
  <p v-if="link">Ссылка открывает только этот набор. Перевыпуск отзывает предыдущую ссылку и выданный по ней доступ.</p>
  <h2>Назначения и прогресс</h2>
  <article v-for="r in rows" :key="r.id" class="research-card">
   <strong>{{number(r.participant_number)}} · {{r.title}}</strong>
   <p>Завершено или прервано: {{r.finished_count}} / {{r.task_count}} · Оценка: {{r.score===null?'ещё нет':r.score+'/10'}}</p>
   <details @toggle="($event.target as HTMLDetailsElement).open && task(async()=>{details[r.id]=await request('/admin/research/enrollments/'+r.id);})">
    <summary>Назначенные задания</summary>
    <template v-if="details[r.id]">
     <p>E-добавки: {{details[r.id]!.exclusions.map(x=>x.e_code).join(', ')||'Участник ещё не выбрал'}}</p>
     <ol><li v-for="t in details[r.id]!.tasks" :key="t.id">{{t.title||'Товар ещё не выбран'}} — {{t.stage||'Не начато'}}</li></ol>
    </template>
   </details>
   <button :disabled="busy" @click="task(()=>invite(r.id))">Выдать новую ссылку</button>
   <button :disabled="busy" @click="task(()=>revoke(r.id))">Отозвать доступ</button>
  </article>
  <div class="research-actions"><button :disabled="busy||offset===0" @click="offset-=50;task(load)">Назад</button><button :disabled="busy||rows.length<50" @click="offset+=50;task(load)">Далее</button><button :disabled="busy" @click="task(load)">Обновить прогресс</button></div>
 </details>
</template>
