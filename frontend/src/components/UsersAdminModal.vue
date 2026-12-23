<script setup lang="ts">
import {
  Check,
  CircleAlert,
  KeyRound,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UserPlus,
  UserRound,
  Users,
  X,
} from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import {
  createUser,
  deleteUser,
  listUsers,
  updateUser,
  type AuthUser,
} from '../api'

const props = defineProps<{
  open: boolean
  currentUserId: string
}>()

const emit = defineEmits<{
  close: []
}>()

const users = ref<AuthUser[]>([])
const loading = ref(false)
const actionId = ref('')
const error = ref('')
const notice = ref('')
const username = ref('')
const password = ref('')
const role = ref<'admin' | 'user'>('user')
const isActive = ref(true)
const creating = ref(false)
const resettingId = ref('')
const resetPassword = ref('')

const adminCount = computed(
  () => users.value.filter((user) => user.role === 'admin' && user.is_active).length,
)

function notify(message: string) {
  notice.value = message
  window.setTimeout(() => {
    if (notice.value === message) notice.value = ''
  }, 3500)
}

function formatDate(value?: string) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    users.value = await listUsers()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Не удалось загрузить пользователей'
  } finally {
    loading.value = false
  }
}

async function submitCreate() {
  if (creating.value) return
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = 'Введите логин и пароль'
    return
  }
  creating.value = true
  try {
    await createUser({
      username: username.value.trim(),
      password: password.value,
      role: role.value,
      is_active: isActive.value,
    })
    username.value = ''
    password.value = ''
    role.value = 'user'
    isActive.value = true
    notify('Пользователь создан')
    await refresh()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Не удалось создать пользователя'
  } finally {
    creating.value = false
  }
}

async function toggleActive(user: AuthUser) {
  if (user.id === props.currentUserId || actionId.value) return
  actionId.value = user.id
  error.value = ''
  try {
    await updateUser(user.id, { is_active: !user.is_active })
    await refresh()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Не удалось изменить статус'
  } finally {
    actionId.value = ''
  }
}

async function changeRole(user: AuthUser, next: 'admin' | 'user') {
  if (user.id === props.currentUserId || actionId.value || user.role === next) return
  actionId.value = user.id
  error.value = ''
  try {
    await updateUser(user.id, { role: next })
    await refresh()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Не удалось изменить роль'
    await refresh()
  } finally {
    actionId.value = ''
  }
}

function startReset(user: AuthUser) {
  if (user.id === props.currentUserId) return
  resettingId.value = resettingId.value === user.id ? '' : user.id
  resetPassword.value = ''
  error.value = ''
}

async function submitReset(user: AuthUser) {
  if (!resetPassword.value || actionId.value) return
  if (resetPassword.value.length < 6) {
    error.value = 'Пароль должен быть не короче 6 символов'
    return
  }
  actionId.value = user.id
  error.value = ''
  try {
    await updateUser(user.id, { password: resetPassword.value })
    resettingId.value = ''
    resetPassword.value = ''
    notify('Пароль обновлён')
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Не удалось обновить пароль'
  } finally {
    actionId.value = ''
  }
}

async function remove(user: AuthUser) {
  if (user.id === props.currentUserId || actionId.value) return
  if (!window.confirm(`Удалить пользователя «${user.username}»?`)) return
  actionId.value = user.id
  error.value = ''
  try {
    await deleteUser(user.id)
    notify('Пользователь удалён')
    await refresh()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Не удалось удалить пользователя'
  } finally {
    actionId.value = ''
  }
}

function close() {
  if (creating.value) return
  emit('close')
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      error.value = ''
      notice.value = ''
      resettingId.value = ''
      void refresh()
    }
  },
)
</script>

<template>
  <Teleport to="body">
    <Transition name="admin-fade">
      <div
        v-if="open"
        class="fixed inset-0 z-[120] flex items-center justify-center overflow-y-auto bg-slate-950/55 p-4 backdrop-blur-sm"
        @click.self="close"
      >
        <section class="my-4 flex max-h-[calc(100vh-2rem)] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
          <header class="flex shrink-0 items-center gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
            <div class="grid h-10 w-10 place-items-center rounded-xl bg-indigo-50 text-indigo-600">
              <Users :size="20" />
            </div>
            <div class="min-w-0">
              <h2 class="text-base font-semibold text-slate-900">Пользователи NER</h2>
              <p class="text-xs text-slate-500">
                Всего {{ users.length }} · активных администраторов {{ adminCount }}
              </p>
            </div>
            <button
              type="button"
              class="ml-auto grid h-9 w-9 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
              aria-label="Закрыть"
              @click="close"
            >
              <X :size="18" />
            </button>
          </header>

          <div class="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-6">
            <div class="mb-5 rounded-2xl border border-slate-200 bg-slate-50/70 p-4">
              <div class="mb-3 flex items-center gap-2">
                <UserPlus :size="16" class="text-indigo-600" />
                <h3 class="text-sm font-semibold text-slate-800">Добавить пользователя</h3>
              </div>
              <form class="grid gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_140px_auto] sm:items-end" @submit.prevent="submitCreate">
                <label class="block">
                  <span class="mb-1 block text-[11px] font-medium text-slate-500">Логин</span>
                  <input
                    v-model="username"
                    autocomplete="off"
                    placeholder="ivan.petrov"
                    class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
                  />
                </label>
                <label class="block">
                  <span class="mb-1 block text-[11px] font-medium text-slate-500">Пароль</span>
                  <input
                    v-model="password"
                    type="password"
                    autocomplete="new-password"
                    placeholder="Минимум 6 символов"
                    class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
                  />
                </label>
                <label class="block">
                  <span class="mb-1 block text-[11px] font-medium text-slate-500">Роль</span>
                  <select
                    v-model="role"
                    class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
                  >
                    <option value="user">Пользователь</option>
                    <option value="admin">Администратор</option>
                  </select>
                </label>
                <button
                  type="submit"
                  :disabled="creating"
                  class="inline-flex h-[38px] items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:cursor-wait disabled:opacity-60"
                >
                  <LoaderCircle v-if="creating" :size="15" class="animate-spin" />
                  <UserPlus v-else :size="15" />
                  Создать
                </button>
                <label class="flex items-center gap-2 text-xs text-slate-600 sm:col-span-4">
                  <input v-model="isActive" type="checkbox" class="h-4 w-4 rounded border-slate-300 text-indigo-600" />
                  Сразу активен
                </label>
              </form>
            </div>

            <div
              v-if="error"
              class="mb-4 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs font-medium text-rose-700"
            >
              <CircleAlert :size="16" class="mt-0.5 shrink-0" />
              {{ error }}
            </div>
            <div
              v-if="notice"
              class="mb-4 flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs font-medium text-emerald-700"
            >
              <Check :size="16" class="mt-0.5 shrink-0" />
              {{ notice }}
            </div>

            <div class="mb-3 flex items-center justify-between">
              <h3 class="text-sm font-semibold text-slate-800">Список пользователей</h3>
              <button
                type="button"
                class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
                :disabled="loading"
                @click="refresh"
              >
                <RefreshCw :size="14" :class="loading ? 'animate-spin' : ''" />
                Обновить
              </button>
            </div>

            <div v-if="loading && users.length === 0" class="grid place-items-center py-12 text-slate-400">
              <LoaderCircle :size="24" class="animate-spin" />
            </div>

            <div v-else class="overflow-hidden rounded-xl border border-slate-200">
              <div
                v-for="user in users"
                :key="user.id"
                class="border-b border-slate-100 last:border-b-0"
              >
                <div class="flex flex-wrap items-center gap-3 px-4 py-3">
                  <div
                    class="grid h-9 w-9 shrink-0 place-items-center rounded-full"
                    :class="user.role === 'admin' ? 'bg-indigo-50 text-indigo-600' : 'bg-slate-100 text-slate-500'"
                  >
                    <ShieldCheck v-if="user.role === 'admin'" :size="17" />
                    <UserRound v-else :size="17" />
                  </div>
                  <div class="min-w-[150px] flex-1">
                    <div class="flex flex-wrap items-center gap-2">
                      <p class="text-sm font-semibold text-slate-900">{{ user.username }}</p>
                      <span
                        v-if="user.id === currentUserId"
                        class="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-500"
                      >
                        это вы
                      </span>
                      <span
                        class="rounded-full px-2 py-0.5 text-[10px] font-semibold"
                        :class="user.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'"
                      >
                        {{ user.is_active ? 'активен' : 'заблокирован' }}
                      </span>
                    </div>
                    <p class="mt-0.5 text-[11px] text-slate-400">
                      Создан {{ formatDate(user.created_at) }}
                    </p>
                  </div>

                  <select
                    :value="user.role"
                    class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 outline-none disabled:cursor-not-allowed disabled:opacity-50"
                    :disabled="user.id === currentUserId || Boolean(actionId)"
                    @change="changeRole(user, ($event.target as HTMLSelectElement).value as 'admin' | 'user')"
                  >
                    <option value="user">Пользователь</option>
                    <option value="admin">Администратор</option>
                  </select>

                  <button
                    type="button"
                    class="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                    :class="user.is_active ? 'text-slate-600' : 'text-emerald-700'"
                    :disabled="user.id === currentUserId || Boolean(actionId)"
                    @click="toggleActive(user)"
                  >
                    {{ user.is_active ? 'Заблокировать' : 'Разблокировать' }}
                  </button>

                  <button
                    type="button"
                    class="grid h-8 w-8 place-items-center rounded-lg border border-slate-200 bg-white text-slate-500 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                    title="Сбросить пароль"
                    :disabled="user.id === currentUserId || Boolean(actionId)"
                    @click="startReset(user)"
                  >
                    <KeyRound :size="15" />
                  </button>

                  <button
                    type="button"
                    class="grid h-8 w-8 place-items-center rounded-lg border border-rose-200 bg-white text-rose-500 transition hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-40"
                    title="Удалить"
                    :disabled="user.id === currentUserId || Boolean(actionId)"
                    @click="remove(user)"
                  >
                    <LoaderCircle v-if="actionId === user.id" :size="15" class="animate-spin" />
                    <Trash2 v-else :size="15" />
                  </button>
                </div>

                <form
                  v-if="resettingId === user.id"
                  class="flex flex-wrap items-center gap-2 border-t border-slate-100 bg-slate-50/70 px-4 py-2.5"
                  @submit.prevent="submitReset(user)"
                >
                  <input
                    v-model="resetPassword"
                    type="password"
                    autocomplete="new-password"
                    placeholder="Новый пароль"
                    class="min-w-[180px] flex-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs outline-none focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
                  />
                  <button
                    type="submit"
                    class="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-60"
                    :disabled="Boolean(actionId)"
                  >
                    Сохранить пароль
                  </button>
                  <button
                    type="button"
                    class="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600"
                    @click="resettingId = ''; resetPassword = ''"
                  >
                    Отмена
                  </button>
                </form>
              </div>
            </div>
          </div>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.admin-fade-enter-active,
.admin-fade-leave-active {
  transition: opacity 0.2s ease;
}
.admin-fade-enter-from,
.admin-fade-leave-to {
  opacity: 0;
}
</style>
