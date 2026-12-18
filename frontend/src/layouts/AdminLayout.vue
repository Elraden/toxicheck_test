<script setup lang="ts">
import '@/design/tokens.css';
import WorkspaceLayout from './WorkspaceLayout.vue';
</script>
<template>
  <WorkspaceLayout class="tc-design" data-theme="light" title="Административная зона"><slot /></WorkspaceLayout>
</template>
