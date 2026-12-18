<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { ArrowLeft, LogIn, LogOut, ShieldCheck } from 'lucide-vue-next';
import { browserSession, loginAdmin, logoutAdmin, refreshSession, type SessionUser } from '@/services/userSession';
import { request } from '@/services/http';

const login = ref('');
const password = ref('');
const busy = ref(false);
const checking = ref(true);
const error = ref('');
const admin = ref<SessionUser | null>(null);
async function check() {
  checking.value = true;
  error.value = '';
  admin.value = null;
  try {
    const session = await refreshSession();
    if (session.admin) admin.value = await request<SessionUser>('/admin/me', { cache: 'no-store' });
  } catch (reason) { error.value = reason instanceof Error ? reason.message : 'Не удалось проверить сессию'; }
  finally { checking.value = false; }
}
async function submit() {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  try {
    await loginAdmin(login.value.trim(), password.value);
    password.value = '';
    await check();
  } catch (reason) { error.value = reason instanceof Error ? reason.message : 'Не удалось войти'; }
  finally { busy.value = false; password.value = ''; }
}
async function logout(all = false) {
  busy.value = true;
  error.value = '';
  try { await logoutAdmin(all); admin.value = null; }
  catch (reason) { error.value = reason instanceof Error ? reason.message : 'Не удалось завершить сессию'; }
  finally { busy.value = false; if (!browserSession.value?.admin) admin.value = null; }
}
onMounted(() => { void check(); });
</script>

<template>
  <main class="admin-screen">
    <header><RouterLink :to="{ name: 'preferences' }" aria-label="Назад" title="Назад"><ArrowLeft /></RouterLink><h1>{{ admin ? 'Админ-режим' : 'Вход администратора' }}</h1></header>
    <p v-if="checking" class="session-state" role="status">Проверяем сессию...</p>
    <section v-else-if="admin" class="admin-profile">
      <ShieldCheck :size="28" aria-hidden="true" /><h2>{{ admin.display_name || 'Администратор' }}</h2>
      <nav class="admin-tools" aria-label="Административные инструменты"><h3>Рабочие инструменты</h3><RouterLink :to="{ name: 'research-admin' }">Исследования: проверки, эталоны и выгрузка →</RouterLink>
      <RouterLink :to="{ name: 'orchestration' }">Экспериментальный стенд: Photo / Video →</RouterLink>
      <RouterLink :to="{name: 'ocr-review'}">Проверка OCR и разметка для обучения →</RouterLink></nav>
      <dl><dt>Роль</dt><dd>Администратор</dd><dt>Статус</dt><dd>Вход выполнен</dd></dl>
      <button type="button" :disabled="busy" @click="logout()"><LogOut :size="18" aria-hidden="true" />Выйти</button>
      <button type="button" class="secondary" :disabled="busy" @click="logout(true)">Выйти на всех устройствах</button>
    </section>
    <form v-else @submit.prevent="submit" :aria-busy="busy"><p class="session-hint">Для доступа к административным инструментам требуется авторизация.</p>
      <label for="admin-login">Логин</label><input id="admin-login" v-model="login" autocomplete="username" maxlength="100" required :disabled="busy">
      <label for="admin-password">Пароль</label><input id="admin-password" v-model="password" type="password" autocomplete="current-password" maxlength="256" required :disabled="busy">
      <button type="submit" :disabled="busy"><LogIn :size="18" aria-hidden="true" />{{ busy ? 'Входим...' : 'Войти' }}</button>
    </form>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </main>
</template>

<style scoped>
.admin-screen { max-width: 1120px; margin-inline: auto; padding: clamp(16px, 3vw, 32px); color: var(--tc-text); background: var(--tc-canvas); }
header { display: flex; align-items: center; gap: 12px; margin-bottom: 24px; }
header a { display: grid; place-items: center; min-width: 48px; min-height: 48px; flex-shrink: 0; color: inherit; }
h1 { font: var(--tc-font-large-title); margin: 0; overflow-wrap: anywhere; }
h2, h3 { font: var(--tc-font-title2); margin: 0; overflow-wrap: anywhere; }
form, .admin-profile, .session-state { display: grid; gap: 16px; padding: var(--tc-space-16); border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-card); background: var(--tc-card); }
form { max-width: 480px; margin-inline: auto; }
label, .session-hint { font: var(--tc-font-callout); color: var(--tc-secondary); }
input { box-sizing: border-box; min-width: 0; width: 100%; min-height: 48px; padding: 12px; border: 1px solid var(--tc-secondary); border-radius: var(--tc-radius-input); background: var(--tc-canvas); color: var(--tc-text); font: inherit; }
button { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; min-height: 48px; padding: 12px; border: 1px solid transparent; border-radius: var(--tc-radius-button); background: var(--tc-brand); color: var(--tc-on-primary); font: var(--tc-font-callout); cursor: pointer; }
button:disabled { opacity: .6; cursor: default; }
.secondary { color: var(--tc-restricted); background: var(--tc-card); border-color: var(--tc-restricted); }
.admin-profile > svg { color: var(--tc-brand); }
.admin-tools { display: grid; gap: 12px; }
.admin-tools h3 { grid-column: 1 / -1; }
.admin-tools a { display: flex; align-items: center; min-height: 48px; padding: 12px; border: 1px solid var(--tc-subtle-border); border-radius: var(--tc-radius-input); color: var(--tc-brand); overflow-wrap: anywhere; }
dl { display: grid; grid-template-columns: minmax(0,1fr) minmax(0,2fr); gap: 10px 18px; font: var(--tc-font-callout); padding-block: 18px; border-block: 1px solid var(--tc-subtle-border); }
dd { margin: 0; overflow-wrap: anywhere; }
dt { color: var(--tc-secondary); }
.error { margin-top: 18px; color: var(--tc-restricted); font: var(--tc-font-callout); overflow-wrap: anywhere; }
:is(a, button, input):focus-visible { outline: 2px solid var(--tc-focus); outline-offset: 3px; }
@media (min-width: 600px) { .admin-tools { grid-template-columns: repeat(2,minmax(0,1fr)); } }
</style>
