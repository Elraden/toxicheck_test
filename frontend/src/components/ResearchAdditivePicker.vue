<script setup lang="ts">
import {computed,ref} from 'vue';
type Additive={code:string;name:string};
const props=defineProps<{modelValue:string[];items:Additive[];disabled:boolean}>();
const emit=defineEmits<{'update:modelValue':[codes:string[]]}>();
const expanded=ref(false),query=ref('');
const normalizeName=(s:string)=>s.trim().toLocaleLowerCase('ru').replace(/ё/g,'е');
const normalizeCode=(s:string)=>s.toUpperCase().replace(/Е/g,'E').replace(/[\s-]/g,'');
const filtered=computed(()=>{
 const name=normalizeName(query.value),code=normalizeCode(query.value);
 return props.items.filter(item=>!name||normalizeName(item.name).includes(name)||normalizeCode(item.code).includes(code));
});
const selected=computed(()=>props.modelValue.map(code=>props.items.find(item=>item.code===code)).filter((item):item is Additive=>!!item));
function toggle(code:string){
 if(props.disabled)return;
 if(props.modelValue.includes(code))emit('update:modelValue',props.modelValue.filter(value=>value!==code));
 else if(props.modelValue.length<100)emit('update:modelValue',[...props.modelValue,code]);
}
</script>
<template>
 <div class="additive-picker">
  <p class="picker-label">Проверяемые E-добавки</p>
  <div v-if="selected.length" class="picked">
   <button v-for="item in selected" :key="item.code" type="button" :disabled="disabled" :aria-label="'Удалить '+item.name+' ('+item.code+')'" @click="toggle(item.code)">{{item.name}} ({{item.code}}) <span aria-hidden="true">×</span></button>
  </div>
  <button type="button" class="picker-toggle" :disabled="disabled" :aria-expanded="expanded&&!disabled" @click="expanded=!expanded">{{expanded?'Свернуть список':'Выбрать E-добавки'}} <span aria-hidden="true">{{expanded?'▴':'▾'}}</span></button>
  <div v-if="expanded&&!disabled" class="picker-panel" @keydown.esc.stop="expanded=false">
   <label>Поиск E-добавок<input v-model="query" type="search" placeholder="Название или E-код" autocomplete="off"></label>
   <p v-if="!filtered.length" role="status">Ничего не найдено.</p>
   <p v-if="modelValue.length>=100" role="status">Можно выбрать не более 100 добавок.</p>
   <div class="picker-options" role="group" aria-label="Список E-добавок">
    <label v-for="item in filtered" :key="item.code" class="research-check">
     <input type="checkbox" :checked="modelValue.includes(item.code)" :disabled="disabled||(!modelValue.includes(item.code)&&modelValue.length>=100)" @change="toggle(item.code)">
     <span>{{item.name}} ({{item.code}})</span>
    </label>
   </div>
  </div>
 </div>
</template>
<style scoped>
.additive-picker{display:grid;gap:8px;min-width:0}
.additive-picker .picker-label{font-size:14px;margin:0}
.picker-toggle{display:flex;justify-content:space-between;align-items:center;text-align:left;width:100%}
.picker-panel{display:grid;gap:8px;border:1px solid #b7cbbf;border-radius:10px;padding:10px;min-width:0}
.picker-options{display:grid;gap:8px;max-height:280px;overflow:auto;overscroll-behavior:contain}
.picker-options label{min-height:36px;padding:6px;cursor:pointer}
.picked{display:flex;flex-wrap:wrap;gap:6px}
.picked button{max-width:100%;text-align:left;overflow-wrap:anywhere}
</style>
