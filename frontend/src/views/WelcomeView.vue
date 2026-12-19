<script setup lang="ts">
import TrainingGuide from "@/components/TrainingGuide.vue";
import { useDesignTheme } from '@/design/theme';
import '@/design/tokens.css';
const { resolved } = useDesignTheme();

import IngredientSafetyBadge from '@/components/IngredientSafetyBadge.vue';
import ToxiCheckLogo from '@/components/ToxiCheckLogo.vue';
import { ref } from 'vue';
const showGuide = ref(false);
import { ScanLine, Filter, FileText } from 'lucide-vue-next';
</script>

<template>
  <main class="welcome tc-design" :data-theme="resolved">
    <header class="welcome__header">
      <ToxiCheckLogo color-bg="#E9F6F1" color-shield="#E9F6F1" shield-stroke="#25A777" />

      <h1 class="welcome__title">
        Знай, что покупаешь
      </h1>

      <p class="welcome__description">
        Проверяй состав по штрихкоду, фотографии этикетки или введённому тексту.
      </p>
    </header>

    <section class="welcome__features" aria-label="Возможности приложения">
      <article class="welcome-card">
        <div class="welcome-card__icon">
          <ScanLine :size="24" aria-hidden="true" />
        </div>

        <div class="welcome-card__content">
          <h2 class="welcome-card__title">
            Сканируй штрихкод
          </h2>

          <p class="welcome-card__description">
            Проверяй продукты прямо у полки
          </p>
        </div>
      </article>

      <article class="welcome-card">
        <div class="welcome-card__icon"><FileText :size="24" aria-hidden="true" /></div>
        <div class="welcome-card__content"><h2 class="welcome-card__title">Проверяй состав</h2><p class="welcome-card__description">Сфотографируй этикетку, выбери фото или введи текст вручную.</p></div>
      </article>
      <article class="welcome-card">
        <div class="welcome-card__icon">
          <Filter :size="24" aria-hidden="true" />
        </div>

        <div class="welcome-card__content">
          <h2 class="welcome-card__title">
            Настрой под себя
          </h2>

          <p class="welcome-card__description">
            Личные исключения по ингредиентам
          </p>
        </div>
      </article>
    </section>
    <section class="welcome__guide" aria-label="Как читать результаты">
      <button type="button" class="welcome__button welcome__button--secondary" :aria-expanded="showGuide" aria-controls="welcome-guide" @click="showGuide = !showGuide">{{ showGuide ? 'Скрыть подсказку' : 'Как читать результаты' }}</button>
      <div v-if="showGuide" id="welcome-guide">
        <TrainingGuide @close="showGuide = false" />
        <p>Оценка ингредиента и ваши личные ограничения отображаются отдельно. Читайте текст статуса и пояснения, а не только цвет.</p>
        <ul class="welcome__legend">
          <li><IngredientSafetyBadge severity="neutral" /> Зелёный: нет предупреждений по имеющейся оценке.</li>
          <li><IngredientSafetyBadge severity="attention" /> Жёлтый: прочитайте пояснения.</li>
          <li><IngredientSafetyBadge severity="avoid" /> Красный: имеются ограничения.</li>
          <li><IngredientSafetyBadge severity="unknown" /> Оценки нет: данных недостаточно для вывода.</li>
        </ul>
        <p>Личные исключения учитываются отдельно. Отсутствие предупреждений не гарантирует безопасность для каждого человека.</p>
        <p>Доступ к камере запрашивается при сканировании. Без камеры можно выбрать фотографию или ввести данные вручную.</p>
        <button type="button" class="welcome__button welcome__button--secondary" @click="showGuide = false">Закрыть обучение</button>
      </div>
    </section>
    <nav class="welcome__actions" aria-label="Начало работы">
      <RouterLink class="welcome__button welcome__button--primary" to="/home">
        Продолжить без аккаунта
      </RouterLink>

      <p>Гостевой режим доступен без регистрации. Для поиска и анализа требуется подключение к сети.</p>
    </nav>
  </main>
</template>

<style scoped>
.welcome {
  min-height: 100dvh;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  padding: 48px 24px 32px;
}

.welcome__header {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

.welcome__title {
  margin: 24px 0 12px;
  color: #17201d;
  font-size: 28px;
  line-height: 1.2;
}

.welcome__description {
  margin: 0;
  color: #66736e;
  font-size: 15px;
  line-height: 1.5;
}

.welcome__features {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 32px;
}

.welcome-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px;
  border-radius: 12px;
  background-color: #e9f6f1;
}

.welcome-card__icon {
  flex-shrink: 0;
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  border-radius: 10px;
  color: #25a777;
  background-color: #ffffff;
}

.welcome-card__content {
  min-width: 0;
}

.welcome-card__title {
  margin: 0 0 4px;
  color: #17201d;
  font-size: 16px;
  line-height: 1.3;
}

.welcome-card__description {
  margin: 0;
  color: #66736e;
  font-size: 14px;
  line-height: 1.4;
}

.welcome__actions {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: auto;
  padding-top: 32px;
}

.welcome__button {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 48px;
  box-sizing: border-box;
  border: 1px solid #25a777;
  border-radius: 10px;
  font-size: 16px;
  font-weight: 600;
  text-decoration: none;
  transition:
    background-color 0.2s ease,
    color 0.2s ease;
}

.welcome__button--primary {
  color: #ffffff;
  background-color: #25a777;
}

.welcome__button--secondary {
  color: #25a777;
  background-color: #ffffff;
}

.welcome__button--primary:hover {
  background-color: #20976b;
}

.welcome__button--secondary:hover {
  background-color: #e9f6f1;
}
.welcome { padding: max(32px, env(safe-area-inset-top)) 24px max(32px, env(safe-area-inset-bottom)); }
.welcome__header, .welcome__features, .welcome__actions { width: 100%; max-width: 720px; margin-inline: auto; }
.welcome__title { color: var(--tc-text); font: var(--tc-font-large-title); }
.welcome__description, .welcome-card__description { color: var(--tc-secondary); font: var(--tc-font-body); }
.welcome-card { background: var(--tc-card); border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-card); }
.welcome-card__icon { color: var(--tc-brand); background: var(--tc-elevated); }
.welcome-card__title { color: var(--tc-text); font: var(--tc-font-headline); }
.welcome__button { min-height: var(--tc-primary-height); border-radius: var(--tc-radius-button); border-color: var(--tc-brand); font: var(--tc-font-headline); padding: 12px; transition-duration: var(--tc-motion-150); }
.welcome__button--primary, .welcome__button--primary:hover { background: var(--tc-brand); color: var(--tc-on-primary); }
.welcome__button--secondary, .welcome__button--secondary:hover { background: var(--tc-card); color: var(--tc-brand); }
.welcome__button:hover { text-decoration: underline; }
@media (min-width: 600px) { .welcome__features { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.welcome__guide { width: 100%; max-width: 720px; margin: 24px auto 0; }
.welcome__guide button { width: 100%; cursor: pointer; }
.welcome__guide p { color: var(--tc-secondary); font: var(--tc-font-body); }
.welcome__legend { display: grid; gap: 12px; padding-inline-start: 20px; }
.welcome__legend li { overflow-wrap: anywhere; }
.welcome__button:focus-visible { outline: 2px solid var(--tc-focus); outline-offset: 3px; }
.welcome-card__content, .welcome__actions { overflow-wrap: anywhere; }
@media (prefers-reduced-motion: reduce) { .welcome__button { transition: none; } }
</style>
