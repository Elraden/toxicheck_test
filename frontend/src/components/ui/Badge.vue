<script setup lang="ts">
withDefaults(defineProps<{ tone?: 'neutral' | 'positive' | 'caution' | 'restricted' }>(), { tone: 'neutral' });
</script>
<template><span class="tc-badge" :class="'tc-badge--' + tone"><slot /></span></template>
<style scoped>
.tc-badge { display: inline-flex; align-items: center; gap: var(--tc-space-4); padding: var(--tc-space-4) var(--tc-space-8); border: 1px solid currentColor; border-radius: 999px; background: var(--tc-card); color: var(--tc-secondary); font: var(--tc-font-caption); overflow-wrap: anywhere; }
.tc-badge--positive { color: var(--tc-positive); }.tc-badge--caution { color: var(--tc-caution); }.tc-badge--restricted { color: var(--tc-restricted); }
</style>
