<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router';


type NavigationItemProps = {
  label: string;
  to: RouteLocationRaw;
  variant?: 'default' | 'accent';
  sectionActive?: boolean;
};

const { label, to, variant = 'default', sectionActive = false } = defineProps<NavigationItemProps>();


</script>

<template>
  <RouterLink :to="to" class="navigation-item" :class="[`navigation-item--${variant}`, { 'navigation-item--active': sectionActive }]" :aria-current="sectionActive ? 'location' : undefined"
    active-class="navigation-item--active">

    <span class="navigation-item__icon" aria-hidden="true">
      <slot name="icon" />
    </span>
    <span class="navigation-item__label">
      {{ label }}
    </span>
  </RouterLink>

</template>

<style scoped>
.navigation-item {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-width: 48px;
  min-height: 56px;
  padding: 0;
  color: var(--tc-secondary, #52635b);
  font-size: .75rem;
  line-height: 1;
  text-decoration: none;
  transition: color var(--tc-motion-150, 150ms) ease;
}

.navigation-item__icon {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
}

.navigation-item__icon :deep(svg) {
  width: 22px;
  height: 22px;
  stroke-width: 2;
}

.navigation-item__label {
  text-align: center;
  min-height: 26px;
  line-height: 1.2;
  overflow-wrap: anywhere;
}

.navigation-item--active {
  font-weight: 700;
  color: var(--tc-brand, #25a777);
}

.navigation-item--accent {
  color: var(--tc-brand, #25a777);
}

.navigation-item--accent .navigation-item__icon {
  width: 52px;
  height: 52px;
  margin-top: -28px;
  border-radius: 50%;
  color: var(--tc-on-primary, #ffffff);
  background-color: var(--tc-brand, #25a777);
  box-shadow: 0 4px 12px rgba(37, 167, 119, 0.3);
}

.navigation-item--accent .navigation-item__icon :deep(svg) {
  width: 26px;
  height: 26px;
}

.navigation-item:focus-visible {
  border-radius: 8px;
  outline: 2px solid var(--tc-brand, #25a777);
  outline-offset: 2px;
}
@media (min-width: 1024px) {
  .tc-design .navigation-item { flex-direction: row; justify-content: flex-start; padding: 12px; gap: 12px; }
  .tc-design .navigation-item__label { min-height: 0; text-align: start; }
  .tc-design .navigation-item--accent .navigation-item__icon { margin-top: 0; }
}
@media (prefers-reduced-motion: reduce) { .navigation-item { transition: none; } }
</style>
