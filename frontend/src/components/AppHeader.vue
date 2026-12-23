<script setup lang="ts">
import {
  BookOpen,
  Braces,
  FileText,
  LogOut,
  Moon,
  RotateCcw,
  ShieldCheck,
  Sun,
  UserRound,
  Users,
} from '@lucide/vue'
import { computed } from 'vue'

const props = defineProps<{
  fileName: string | null
  hasDocument: boolean
  apiStatus: 'checking' | 'online' | 'offline'
  selectedCount: number
  totalCount: number
  theme: 'light' | 'dark'
  userLabel: string
  isAdmin: boolean
}>()

const emit = defineEmits<{
  reset: []
  openJson: []
  openDictionary: []
  openUsers: []
  toggleTheme: []
  logout: []
}>()

const status = computed(() => {
  if (props.apiStatus === 'online') {
    return {
      label: 'API онлайн',
      dot: 'bg-emerald-500',
      pill: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    }
  }
  if (props.apiStatus === 'offline') {
    return {
      label: 'API недоступен',
      dot: 'bg-rose-500',
      pill: 'border-rose-200 bg-rose-50 text-rose-700',
    }
  }
  return {
    label: 'Проверка API',
    dot: 'bg-slate-400 animate-pulse',
    pill: 'border-slate-200 bg-slate-50 text-slate-600',
  }
})
</script>

<template>
  <header
    class="sticky top-0 z-30 border-b border-slate-200/70 bg-white/80 backdrop-blur-xl"
  >
    <div
      class="mx-auto flex h-16 w-full max-w-[1600px] items-center gap-3 px-4 sm:px-6 lg:px-8"
    >
      <div
        class="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-lg shadow-indigo-500/25"
      >
        <ShieldCheck :size="21" :stroke-width="2.1" />
      </div>

      <div class="min-w-0">
        <div class="flex items-center gap-2">
          <h1 class="text-[15px] font-semibold tracking-tight text-slate-900">
            NER Masking
          </h1>
          <span
            class="hidden rounded-full border border-indigo-200 bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-indigo-600 sm:inline"
          >
            beta
          </span>
        </div>
        <p class="hidden text-[11px] text-slate-500 sm:block">
          Поиск и маскирование персональных данных
        </p>
      </div>

      <span
        class="ml-2 hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium md:inline-flex"
        :class="status.pill"
      >
        <span class="h-1.5 w-1.5 rounded-full" :class="status.dot"></span>
        {{ status.label }}
      </span>

      <div class="ml-auto flex items-center gap-2">
        <div
          v-if="hasDocument && fileName"
          class="hidden max-w-[260px] items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 lg:flex"
        >
          <FileText :size="14" class="shrink-0 text-slate-400" />
          <span class="truncate">{{ fileName }}</span>
          <span class="shrink-0 text-slate-400">·</span>
          <span class="shrink-0 font-medium text-slate-700">
            {{ selectedCount }}/{{ totalCount }}
          </span>
        </div>

        <button
          v-if="isAdmin"
          type="button"
          class="inline-flex items-center gap-2 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-medium text-indigo-700 transition hover:bg-indigo-100"
          title="Управление пользователями"
          @click="emit('openUsers')"
        >
          <Users :size="15" />
          <span class="hidden lg:inline">Пользователи</span>
        </button>

        <span
          v-if="userLabel"
          class="hidden items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-slate-600 sm:inline-flex"
        >
          <UserRound :size="14" class="text-slate-400" />
          {{ userLabel }}{{ isAdmin ? ' · admin' : '' }}
        </span>

        <button
          v-if="userLabel"
          type="button"
          class="grid h-9 w-9 place-items-center rounded-lg border border-slate-200 bg-white text-slate-500 transition hover:bg-slate-50 hover:text-slate-800"
          title="Выйти"
          aria-label="Выйти"
          @click="emit('logout')"
        >
          <LogOut :size="16" />
        </button>

        <button
          type="button"
          data-testid="theme-toggle"
          class="grid h-9 w-9 place-items-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50"
          :title="theme === 'dark' ? 'Включить светлый режим' : 'Включить ночной режим'"
          :aria-label="
            theme === 'dark' ? 'Включить светлый режим' : 'Включить ночной режим'
          "
          @click="emit('toggleTheme')"
        >
          <Sun v-if="theme === 'dark'" :size="16" />
          <Moon v-else :size="16" />
        </button>

        <button
          type="button"
          data-testid="dictionary-open"
          class="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
          @click="emit('openDictionary')"
        >
          <BookOpen :size="15" />
          <span class="hidden sm:inline">Справочники</span>
        </button>

        <button
          type="button"
          class="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
          :disabled="!hasDocument"
          @click="emit('openJson')"
        >
          <Braces :size="15" />
          <span class="hidden sm:inline">JSON</span>
        </button>

        <button
          v-if="hasDocument"
          type="button"
          class="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white transition hover:bg-slate-800"
          @click="emit('reset')"
        >
          <RotateCcw :size="15" />
          <span class="hidden sm:inline">Новый документ</span>
        </button>
      </div>
    </div>
  </header>
</template>
