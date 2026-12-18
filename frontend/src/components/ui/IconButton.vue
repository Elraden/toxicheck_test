<script setup lang="ts">
import Button from './Button.vue';
defineProps<{ label: string; disabled?: boolean; loading?: boolean }>();
</script>
<template><Button class="tc-icon-button" variant="secondary" :aria-label="label" :disabled="disabled" :loading="loading"><slot /></Button></template>
<style scoped>.tc-icon-button { min-width: var(--tc-touch); padding: var(--tc-space-8); }</style>
