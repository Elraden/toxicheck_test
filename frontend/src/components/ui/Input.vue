<script setup lang="ts">
import { useId, useAttrs } from 'vue';
defineOptions({ inheritAttrs: false });
const props = withDefaults(defineProps<{ modelValue: string; label: string; error?: string; type?: 'text' | 'search' | 'email' | 'password' | 'tel'; disabled?: boolean }>(), { type: 'text' });
const emit = defineEmits<{ 'update:modelValue': [value: string] }>();
const id = useId();
const attrs = useAttrs();
function describedBy() { return [attrs["aria-describedby"], errorId()].filter(Boolean).join(" ") || undefined; }
function errorId() { return props.error ? id + "-error" : undefined; }
</script>
<template>
  <div class="tc-field"><label :for="id">{{ label }}</label><input v-bind="$attrs" :id="id" :type="type" :value="modelValue" :disabled="disabled" :aria-invalid="!!error" :aria-describedby="describedBy()" @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)" /><span v-if="error" :id="id + '-error'" role="alert">{{ error }}</span></div>
</template>
<style scoped>
.tc-field { display: grid; gap: var(--tc-space-4); font: var(--tc-font-subhead); }
input { box-sizing: border-box; width: 100%; min-width: 0; min-height: var(--tc-touch); padding: var(--tc-space-12); border: 1px solid var(--tc-secondary); border-radius: var(--tc-radius-input); background: var(--tc-card); color: var(--tc-text); font: var(--tc-font-body); }
input[aria-invalid="true"] { border-color: var(--tc-restricted); }
input:disabled { opacity: .6; }
[role="alert"] { color: var(--tc-restricted); }
</style>
