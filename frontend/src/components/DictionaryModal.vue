<script setup lang="ts">
import {
  BookOpen,
  Check,
  CircleAlert,
  CircleCheck,
  Download,
  LoaderCircle,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Upload,
  X,
} from '@lucide/vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  addDictionaryEntry,
  deleteDictionaryEntry,
  fetchDictionary,
  reloadDictionary,
  replaceDictionary,
  updateDictionaryEntry,
} from '../api'
import type { DictionaryResponse } from '../types'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  close: []
  changed: []
}>()

const CATEGORY_INFO: Record<string, { hint: string }> = {
  SUBJECT: { hint: 'Маскируются' },
  NOT_SUBJECT: { hint: 'Исключения' },
}

const data = ref<DictionaryResponse | null>(null)
const activeCategory = ref('SUBJECT')
const search = ref('')
const phraseToAdd = ref('')
const editing = ref<string | null>(null)
const editValue = ref('')
const pendingDelete = ref<string | null>(null)
const loading = ref(false)
const saving = ref(false)
const reloading = ref(false)
const importing = ref(false)
const errorText = ref<string | null>(null)
const notice = ref<string | null>(null)
const importInput = ref<HTMLInputElement | null>(null)

const categories = computed(() => data.value?.categories ?? [])

const phrases = computed(() => {
  if (!data.value) return []
  return data.value.dictionary[activeCategory.value] ?? []
})

const filteredPhrases = computed(() => {
  const query = search.value.trim().toLowerCase()
  if (!query) return phrases.value
  return phrases.value.filter((phrase) => phrase.toLowerCase().includes(query))
})

const total = computed(() => data.value?.total ?? 0)

const categoryCount = (category: string) =>
  data.value?.dictionary[category]?.length ?? 0

function categoryHint(category: string) {
  return CATEGORY_INFO[category]?.hint ?? 'Пользовательская категория'
}

function formatUpdated(value: string | null) {
  if (!value) return '—'
  try {
    return new Date(value).toLocaleString('ru-RU', {
      dateStyle: 'short',
      timeStyle: 'short',
    })
  } catch {
    return value
  }
}

function ensureActiveCategory() {
  const list = categories.value
  if (!list.includes(activeCategory.value)) {
    activeCategory.value = list.includes('SUBJECT') ? 'SUBJECT' : (list[0] ?? '')
  }
}

function setNotice(message: string) {
  notice.value = message
  errorText.value = null
}

function setError(message: string) {
  errorText.value = message
  notice.value = null
}

function clearMessages() {
  errorText.value = null
  notice.value = null
}

async function load() {
  if (loading.value) return
  loading.value = true
  errorText.value = null
  try {
    data.value = await fetchDictionary()
    ensureActiveCategory()
  } catch (error) {
    setError(error instanceof Error ? error.message : 'Не удалось загрузить справочник')
  } finally {
    loading.value = false
  }
}

async function addPhrase() {
  const phrase = phraseToAdd.value.trim()
  if (!phrase || saving.value) return
  saving.value = true
  clearMessages()
  try {
    data.value = await addDictionaryEntry(activeCategory.value, phrase)
    phraseToAdd.value = ''
    setNotice(`Добавлено: ${phrase}`)
    emit('changed')
  } catch (error) {
    setError(error instanceof Error ? error.message : 'Не удалось добавить фразу')
  } finally {
    saving.value = false
  }
}

function startEdit(phrase: string) {
  editing.value = phrase
  editValue.value = phrase
  pendingDelete.value = null
  nextTick(() =>
    document.querySelector<HTMLInputElement>('[data-edit-input]')?.focus(),
  )
}

function cancelEdit() {
  editing.value = null
  editValue.value = ''
}

async function saveEdit() {
  if (!editing.value || saving.value) return
  const newPhrase = editValue.value.trim()
  if (!newPhrase) {
    setError('Фраза не может быть пустой')
    return
  }
  if (newPhrase === editing.value) {
    cancelEdit()
    return
  }

  const oldPhrase = editing.value
  saving.value = true
  clearMessages()
  try {
    data.value = await updateDictionaryEntry(
      activeCategory.value,
      oldPhrase,
      newPhrase,
    )
    cancelEdit()
    setNotice(`Сохранено: ${newPhrase}`)
    emit('changed')
  } catch (error) {
    setError(error instanceof Error ? error.message : 'Не удалось сохранить фразу')
  } finally {
    saving.value = false
  }
}

function askDelete(phrase: string) {
  pendingDelete.value = phrase
  editing.value = null
}

async function confirmDelete(phrase: string) {
  if (saving.value) return
  saving.value = true
  clearMessages()
  try {
    data.value = await deleteDictionaryEntry(activeCategory.value, phrase)
    pendingDelete.value = null
    setNotice(`Удалено: ${phrase}`)
    emit('changed')
  } catch (error) {
    setError(error instanceof Error ? error.message : 'Не удалось удалить фразу')
  } finally {
    saving.value = false
  }
}

async function reload() {
  if (reloading.value || saving.value) return
  reloading.value = true
  clearMessages()
  try {
    data.value = await reloadDictionary()
    ensureActiveCategory()
    setNotice('Справочник перечитан из файла')
    emit('changed')
  } catch (error) {
    setError(error instanceof Error ? error.message : 'Не удалось перечитать справочник')
  } finally {
    reloading.value = false
  }
}

function exportJson() {
  if (!data.value) return
  const blob = new Blob([JSON.stringify(data.value.dictionary, null, 2)], {
    type: 'application/json;charset=utf-8',
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  const date = new Date().toISOString().slice(0, 10)
  link.href = url
  link.download = `ner-dictionary-${date}.json`
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 2000)
}

function triggerImport() {
  importInput.value?.click()
}

async function onImport(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  clearMessages()
  importing.value = true
  try {
    const parsed: unknown = JSON.parse(await file.text())
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      throw new Error('Ожидается объект вида {"SUBJECT": ["фраза"]}')
    }

    const cleaned: Record<string, string[]> = {}
    for (const [category, values] of Object.entries(parsed)) {
      if (!Array.isArray(values)) {
        throw new Error(`Категория «${category}»: ожидается массив строк`)
      }
      cleaned[category] = values.map((value) => String(value))
    }

    data.value = await replaceDictionary(cleaned)
    ensureActiveCategory()
    setNotice('Справочник импортирован')
    emit('changed')
  } catch (error) {
    setError(error instanceof Error ? error.message : 'Не удалось импортировать JSON')
  } finally {
    importing.value = false
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && props.open) emit('close')
}

watch(
  () => props.open,
  (open) => {
    document.body.style.overflow = open ? 'hidden' : ''
    if (open) {
      search.value = ''
      phraseToAdd.value = ''
      editing.value = null
      pendingDelete.value = null
      clearMessages()
      void load()
    }
  },
)

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <Transition name="dict-modal">
      <div
        v-if="open"
        class="fixed inset-0 z-[60] flex items-center justify-center p-4"
        data-testid="dictionary-modal"
        role="dialog"
        aria-modal="true"
      >
        <div
          class="absolute inset-0 bg-slate-900/50 backdrop-blur-sm"
          @click="emit('close')"
        ></div>

        <div
          class="relative flex max-h-[88vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl"
        >
          <div class="flex items-start gap-3 border-b border-slate-100 px-5 py-4">
            <div class="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-indigo-50 text-indigo-600">
              <BookOpen :size="20" />
            </div>
            <div class="min-w-0">
              <h2 class="text-sm font-semibold tracking-tight text-slate-900">
                Справочники NER
              </h2>
              <p class="mt-0.5 text-[11px] leading-relaxed text-slate-500">
                Фразы, по которым ищутся статьи долга. SUBJECT маскируются,
                NOT_SUBJECT — исключения.
              </p>
            </div>
            <div class="ml-auto flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-40"
                title="Перечитать файл"
                aria-label="Перечитать справочник из файла"
                :disabled="reloading"
                @click="reload"
              >
                <RefreshCw :size="16" :class="reloading ? 'animate-spin' : ''" />
              </button>
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-40"
                title="Экспорт JSON"
                aria-label="Экспортировать справочник в JSON"
                :disabled="!data"
                @click="exportJson"
              >
                <Download :size="16" />
              </button>
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-40"
                title="Импорт JSON"
                aria-label="Импортировать справочник из JSON"
                :disabled="importing"
                @click="triggerImport"
              >
                <LoaderCircle v-if="importing" :size="16" class="animate-spin" />
                <Upload v-else :size="16" />
              </button>
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                aria-label="Закрыть"
                @click="emit('close')"
              >
                <X :size="18" />
              </button>
              <input
                ref="importInput"
                type="file"
                accept="application/json,.json"
                class="hidden"
                @change="onImport"
              />
            </div>
          </div>

          <div class="space-y-3 border-b border-slate-100 px-5 py-3">
            <div class="flex flex-wrap items-center gap-1 rounded-xl bg-slate-100 p-1">
              <button
                v-for="category in categories"
                :key="category"
                type="button"
                :data-testid="`dictionary-tab-${category}`"
                class="flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold transition"
                :class="
                  activeCategory === category
                    ? 'bg-white text-slate-900 shadow-sm'
                    : 'text-slate-500 hover:text-slate-700'
                "
                @click="activeCategory = category; editing = null; pendingDelete = null"
              >
                {{ category }}
                <span
                  class="rounded-full px-1.5 text-[10px]"
                  :class="
                    activeCategory === category
                      ? 'bg-indigo-100 text-indigo-700'
                      : 'bg-slate-200 text-slate-600'
                  "
                >
                  {{ categoryCount(category) }}
                </span>
                <span
                  class="hidden text-[10px] font-normal text-slate-400 sm:inline"
                >
                  {{ categoryHint(category) }}
                </span>
              </button>
            </div>

            <form class="flex items-center gap-2" @submit.prevent="addPhrase">
              <div class="relative flex-1">
                <Plus
                  :size="15"
                  class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
                />
                <input
                  v-model="phraseToAdd"
                  data-testid="dictionary-input"
                  type="text"
                  maxlength="300"
                  placeholder="Новая фраза, например «комиссия за перевод»"
                  class="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-[13px] text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-2 focus:ring-indigo-500/20"
                />
              </div>
              <button
                type="submit"
                data-testid="dictionary-add"
                class="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                :disabled="!phraseToAdd.trim() || saving"
              >
                <LoaderCircle v-if="saving" :size="14" class="animate-spin" />
                <Plus v-else :size="14" />
                Добавить
              </button>
            </form>

            <div class="relative">
              <Search
                :size="15"
                class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              />
              <input
                v-model="search"
                type="text"
                placeholder="Поиск по фразам"
                class="w-full rounded-lg border border-slate-200 bg-white py-2 pl-9 pr-3 text-[13px] text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-2 focus:ring-indigo-500/20"
              />
            </div>

            <div
              v-if="errorText"
              class="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-[12px] text-rose-700"
            >
              <CircleAlert :size="15" class="mt-0.5 shrink-0" />
              <span>{{ errorText }}</span>
            </div>
            <div
              v-else-if="notice"
              class="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-[12px] text-emerald-700"
            >
              <CircleCheck :size="15" class="mt-0.5 shrink-0" />
              <span>{{ notice }}</span>
            </div>
          </div>

          <div class="scrollbar-thin min-h-[220px] flex-1 overflow-y-auto px-3 py-2">
            <div v-if="loading" class="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
              <LoaderCircle :size="18" class="animate-spin text-indigo-600" />
              Загружаем справочник…
            </div>

            <div
              v-else-if="filteredPhrases.length === 0"
              class="py-16 text-center text-sm text-slate-400"
            >
              <template v-if="search">Ничего не найдено</template>
              <template v-else>В этой категории пока нет фраз</template>
            </div>

            <template v-else>
              <div
                v-for="phrase in filteredPhrases"
                :key="phrase"
                class="group flex items-center gap-2 rounded-lg px-2.5 py-2 transition hover:bg-slate-50"
                :data-dictionary-phrase="phrase"
              >
                <template v-if="editing === phrase">
                  <input
                    v-model="editValue"
                    data-edit-input
                    type="text"
                    maxlength="300"
                    class="min-w-0 flex-1 rounded-md border border-indigo-300 bg-white px-2 py-1 text-[13px] text-slate-800 outline-none focus:ring-2 focus:ring-indigo-500/20"
                    @keydown.enter.prevent="saveEdit"
                    @keydown.esc.prevent="cancelEdit"
                  />
                  <button
                    type="button"
                    class="grid h-7 w-7 place-items-center rounded-md bg-emerald-50 text-emerald-600 transition hover:bg-emerald-100 disabled:opacity-40"
                    aria-label="Сохранить фразу"
                    :disabled="saving"
                    @click="saveEdit"
                  >
                    <Check :size="14" />
                  </button>
                  <button
                    type="button"
                    class="grid h-7 w-7 place-items-center rounded-md text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
                    aria-label="Отменить редактирование"
                    @click="cancelEdit"
                  >
                    <X :size="14" />
                  </button>
                </template>

                <template v-else-if="pendingDelete === phrase">
                  <span class="min-w-0 flex-1 truncate text-[13px] text-rose-700">
                    Удалить «{{ phrase }}»?
                  </span>
                  <button
                    type="button"
                    class="inline-flex items-center gap-1 rounded-md bg-rose-600 px-2 py-1 text-[11px] font-semibold text-white transition hover:bg-rose-700 disabled:opacity-40"
                    :disabled="saving"
                    @click="confirmDelete(phrase)"
                  >
                    <LoaderCircle v-if="saving" :size="12" class="animate-spin" />
                    <Trash2 v-else :size="12" />
                    Удалить
                  </button>
                  <button
                    type="button"
                    class="grid h-7 w-7 place-items-center rounded-md text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
                    aria-label="Отменить удаление"
                    @click="pendingDelete = null"
                  >
                    <X :size="14" />
                  </button>
                </template>

                <template v-else>
                  <span class="min-w-0 flex-1 break-words text-[13px] leading-snug text-slate-700">
                    {{ phrase }}
                  </span>
                  <button
                    type="button"
                    class="grid h-7 w-7 shrink-0 place-items-center rounded-md text-slate-400 opacity-0 transition hover:bg-white hover:text-indigo-600 group-hover:opacity-100"
                    :aria-label="`Редактировать фразу ${phrase}`"
                    @click="startEdit(phrase)"
                  >
                    <Pencil :size="13" />
                  </button>
                  <button
                    type="button"
                    class="grid h-7 w-7 shrink-0 place-items-center rounded-md text-slate-400 opacity-0 transition hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                    :aria-label="`Удалить фразу ${phrase}`"
                    @click="askDelete(phrase)"
                  >
                    <Trash2 :size="13" />
                  </button>
                </template>
              </div>
            </template>
          </div>

          <div
            class="flex flex-wrap items-center gap-3 border-t border-slate-100 px-5 py-3 text-[11px] text-slate-500"
          >
            <span>Всего фраз: <strong class="text-slate-700">{{ total }}</strong></span>
            <span class="text-slate-300">·</span>
            <span>Обновлено: {{ formatUpdated(data?.updated_at ?? null) }}</span>
            <span class="ml-auto text-slate-400">
              Изменения применятся к следующему анализу
            </span>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.dict-modal-enter-active,
.dict-modal-leave-active {
  transition: opacity 0.18s ease;
}

.dict-modal-enter-active > div:last-child,
.dict-modal-leave-active > div:last-child {
  transition: transform 0.18s ease;
}

.dict-modal-enter-from,
.dict-modal-leave-to {
  opacity: 0;
}

.dict-modal-enter-from > div:last-child,
.dict-modal-leave-to > div:last-child {
  transform: translateY(8px) scale(0.98);
}
</style>
