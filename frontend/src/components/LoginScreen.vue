<script setup lang="ts">
import { ArrowRight, LockKeyhole, ShieldCheck, UserPlus } from '@lucide/vue'
import { ref } from 'vue'
import { login, register, type AuthUser } from '../api'

const emit = defineEmits<{
  authenticated: [user: AuthUser]
}>()

const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const confirmPassword = ref('')
const loading = ref(false)
const error = ref('')

function switchMode(next: 'login' | 'register') {
  if (loading.value) return
  mode.value = next
  password.value = ''
  confirmPassword.value = ''
  error.value = ''
}

async function submit() {
  if (loading.value) return
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = 'Введите логин и пароль'
    return
  }
  if (mode.value === 'register' && password.value !== confirmPassword.value) {
    error.value = 'Пароли не совпадают'
    return
  }
  loading.value = true
  try {
    const user =
      mode.value === 'login'
        ? await login(username.value.trim(), password.value)
        : await register(username.value.trim(), password.value)
    emit('authenticated', user)
  } catch (err) {
    error.value =
      err instanceof Error
        ? err.message
        : mode.value === 'login'
          ? 'Не удалось войти'
          : 'Не удалось зарегистрироваться'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="fixed inset-0 z-[100] flex items-center justify-center overflow-auto bg-slate-950/60 p-4 backdrop-blur-md">
    <section class="w-full max-w-[430px] rounded-3xl border border-white/20 bg-white p-7 shadow-2xl sm:p-9">
      <div class="mb-6 flex items-start gap-4">
        <div class="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-lg shadow-indigo-500/25">
          <ShieldCheck :size="25" :stroke-width="2.1" />
        </div>
        <div>
          <h1 class="text-xl font-semibold tracking-tight text-slate-900">
            {{ mode === 'login' ? 'Вход в NER' : 'Регистрация в NER' }}
          </h1>
          <p class="mt-1 text-sm leading-relaxed text-slate-500">
            Поиск и маскирование персональных данных в документах.
          </p>
        </div>
      </div>

      <div class="mb-5 grid grid-cols-2 rounded-xl bg-slate-100 p-1 text-xs font-semibold">
        <button
          type="button"
          class="rounded-lg px-3 py-2 transition"
          :class="mode === 'login' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'"
          @click="switchMode('login')"
        >
          Вход
        </button>
        <button
          type="button"
          class="rounded-lg px-3 py-2 transition"
          :class="mode === 'register' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'"
          @click="switchMode('register')"
        >
          Регистрация
        </button>
      </div>

      <form class="space-y-4" @submit.prevent="submit">
        <label class="block">
          <span class="mb-1.5 block text-xs font-medium text-slate-600">Логин</span>
          <input
            v-model="username"
            name="username"
            autocomplete="username"
            placeholder="Например, ivan.petrov"
            class="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 outline-none transition focus:border-indigo-400 focus:bg-white focus:ring-4 focus:ring-indigo-100"
          />
        </label>
        <label class="block">
          <span class="mb-1.5 block text-xs font-medium text-slate-600">Пароль</span>
          <div class="relative">
            <LockKeyhole
              :size="16"
              class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"
            />
            <input
              v-model="password"
              name="password"
              type="password"
              :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
              placeholder="Минимум 6 символов"
              class="w-full rounded-xl border border-slate-200 bg-slate-50 py-2.5 pl-10 pr-3.5 text-sm text-slate-900 outline-none transition focus:border-indigo-400 focus:bg-white focus:ring-4 focus:ring-indigo-100"
            />
          </div>
        </label>
        <label v-if="mode === 'register'" class="block">
          <span class="mb-1.5 block text-xs font-medium text-slate-600">Повторите пароль</span>
          <div class="relative">
            <LockKeyhole
              :size="16"
              class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"
            />
            <input
              v-model="confirmPassword"
              name="confirm-password"
              type="password"
              autocomplete="new-password"
              class="w-full rounded-xl border border-slate-200 bg-slate-50 py-2.5 pl-10 pr-3.5 text-sm text-slate-900 outline-none transition focus:border-indigo-400 focus:bg-white focus:ring-4 focus:ring-indigo-100"
            />
          </div>
        </label>

        <p v-if="error" class="rounded-lg bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">
          {{ error }}
        </p>

        <button
          type="submit"
          :disabled="loading"
          class="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-wait disabled:opacity-60"
        >
          {{ loading ? 'Подождите…' : mode === 'login' ? 'Войти' : 'Зарегистрироваться' }}
          <UserPlus v-if="mode === 'register' && !loading" :size="16" />
          <ArrowRight v-else-if="!loading" :size="16" />
        </button>
      </form>

      <p class="mt-5 text-center text-[11px] text-slate-400">
        {{
          mode === 'login'
            ? 'Нет аккаунта? Перейдите на вкладку регистрации.'
            : 'Новый пользователь получит доступ к NER без прав администратора.'
        }}
      </p>
    </section>
  </div>
</template>
