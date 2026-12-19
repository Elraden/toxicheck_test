<script setup lang="ts">
import { ref, computed, nextTick } from 'vue';
const emit = defineEmits<{ close: [] }>();
const index = ref(0);
const heading = ref<HTMLElement | null>(null);
const steps = [
  { title: 'Главная', text: 'Выберите способ проверки продукта на главном экране.' },
  { title: 'Сканирование', text: 'Штрихкод ищет продукт, а фотография или введённый текст позволяют проверить состав. Камера не нужна для этого обучения.' },
  { title: 'История', text: 'Раздел истории предусмотрен, но сохранение проверок пока недоступно.' },
  { title: 'Каталог', text: 'Ищите ингредиенты по названию или E-коду, используйте фильтры и открывайте карточки.' },
  { title: 'Личные исключения', text: 'Добавляйте ингредиенты в исключения через карточку или профиль. Они не меняют регуляторную оценку.' },
  { title: 'Оценка', text: 'Читайте текст статуса: нет предупреждений, внимание, ограничения или оценки нет. Личные ограничения учитываются отдельно. Отсутствие предупреждений не гарантирует индивидуальную безопасность.' }
];
const step = computed(() => steps[index.value]!);
async function move(delta: number) { index.value += delta; await nextTick(); heading.value?.focus(); }
</script>
<template>
  <section class="training" aria-label="Обучение ToxiCheck">
    <p>Шаг {{ index + 1 }} из {{ steps.length }} · Учебный пример</p>
    <div class="training__highlight"><h2 ref="heading" tabindex="-1">{{ step.title }}</h2><p>{{ step.text }}</p></div>
    <div class="training__actions">
      <button type="button" @click="emit('close')">Пропустить</button>
      <button v-if="index > 0" type="button" @click="move(-1)">Назад</button>
      <button v-if="index < steps.length - 1" type="button" @click="move(1)">Далее</button>
      <button v-else type="button" @click="emit('close')">Завершить</button>
    </div>
  </section>
</template>
<style scoped>
.training { padding: 16px; margin-block: 16px; background: var(--tc-elevated); color: var(--tc-text); border-radius: var(--tc-radius-card); overflow-wrap: anywhere; }
.training__highlight { padding: 16px; border: 2px solid var(--tc-brand); border-radius: var(--tc-radius-card); background: var(--tc-card); }
.training__highlight h2 { margin-top: 0; }
.training__actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.training button { min-height: 48px; padding: 8px 12px; background: var(--tc-card); color: var(--tc-text); border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-button); font: inherit; }
.training button:focus-visible, .training h2:focus-visible { outline: 2px solid var(--tc-focus); outline-offset: 3px; }
</style>
