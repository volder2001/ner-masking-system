<script setup lang="ts">
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  FileText,
  X,
} from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { downloadDocumentText } from '../lib/downloads'
import type { DocumentPage } from '../types'

const props = defineProps<{
  open: boolean
  pages: DocumentPage[]
  fileName: string | null
  currentPage: number
}>()

const emit = defineEmits<{
  close: []
}>()

const pageIndex = ref(0)
const copied = ref(false)

const current = computed(() => props.pages[pageIndex.value] ?? null)
const text = computed(() => current.value?.text ?? '')
const hasText = computed(() => text.value.trim().length > 0)
const hasAnyText = computed(() =>
  props.pages.some((page) => (page.text ?? '').trim().length > 0),
)
const pageLabel = computed(() => current.value?.page ?? pageIndex.value + 1)

watch(
  () => props.open,
  (open) => {
    if (!open) return
    const index = props.pages.findIndex((page) => page.page === props.currentPage)
    pageIndex.value = index >= 0 ? index : 0
    copied.value = false
  },
)

function goPrev() {
  if (pageIndex.value > 0) pageIndex.value -= 1
}

function goNext() {
  if (pageIndex.value < props.pages.length - 1) pageIndex.value += 1
}

async function copyText() {
  if (!hasText.value) return
  try {
    await navigator.clipboard.writeText(text.value)
    copied.value = true
    window.setTimeout(() => {
      copied.value = false
    }, 1500)
  } catch {
    copied.value = false
  }
}

function download() {
  downloadDocumentText(props.pages, props.fileName)
}
</script>

<template>
  <Teleport to="body">
    <Transition name="text-modal">
      <div
        v-if="open"
        class="fixed inset-0 z-[60] flex items-center justify-center p-4"
        data-testid="text-modal"
        role="dialog"
        aria-modal="true"
      >
        <div
          class="absolute inset-0 bg-slate-900/50 backdrop-blur-sm"
          @click="emit('close')"
        ></div>

        <div
          class="relative flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl"
        >
          <div class="flex items-start gap-3 border-b border-slate-100 px-5 py-4">
            <div class="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-indigo-50 text-indigo-600">
              <FileText :size="20" />
            </div>
            <div class="min-w-0">
              <h2 class="text-sm font-semibold tracking-tight text-slate-900">
                Текстовый слой (OCR)
              </h2>
              <p class="mt-0.5 truncate text-[11px] text-slate-500">
                {{ fileName || 'Документ' }} · текст, по которому искались сущности
              </p>
            </div>
            <button
              type="button"
              class="ml-auto grid h-8 w-8 shrink-0 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
              aria-label="Закрыть"
              @click="emit('close')"
            >
              <X :size="18" />
            </button>
          </div>

          <div class="flex flex-wrap items-center gap-2 border-b border-slate-100 px-5 py-3">
            <div
              v-if="pages.length > 1"
              class="flex items-center rounded-lg border border-slate-200 bg-white"
            >
              <button
                type="button"
                data-testid="text-prev"
                class="grid h-8 w-8 place-items-center rounded-l-lg text-slate-500 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-30"
                :disabled="pageIndex <= 0"
                aria-label="Предыдущая страница"
                @click="goPrev"
              >
                <ChevronLeft :size="16" />
              </button>
              <span class="px-1 text-[11px] font-medium text-slate-600">
                Стр. {{ pageLabel }} / {{ pages.length }}
              </span>
              <button
                type="button"
                data-testid="text-next"
                class="grid h-8 w-8 place-items-center rounded-r-lg text-slate-500 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-30"
                :disabled="pageIndex >= pages.length - 1"
                aria-label="Следующая страница"
                @click="goNext"
              >
                <ChevronRight :size="16" />
              </button>
            </div>

            <span class="text-[11px] text-slate-500">
              Символов: {{ text.length }}
            </span>

            <div class="ml-auto flex items-center gap-2">
              <button
                type="button"
                data-testid="text-copy"
                class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                :disabled="!hasText"
                @click="copyText"
              >
                <Check v-if="copied" :size="14" class="text-emerald-600" />
                <Copy v-else :size="14" />
                {{ copied ? 'Скопировано' : 'Копировать' }}
              </button>
              <button
                type="button"
                data-testid="text-download"
                class="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                :disabled="!hasAnyText"
                @click="download"
              >
                <Download :size="14" />
                Скачать TXT
              </button>
            </div>
          </div>

          <pre
            data-testid="text-content"
            class="scrollbar-thin flex-1 overflow-auto whitespace-pre-wrap break-words bg-slate-50 p-5 font-mono text-[12.5px] leading-relaxed text-slate-700"
          >{{ text || 'Текст не распознан' }}</pre>

          <div class="border-t border-slate-100 px-5 py-2.5 text-[11px] text-slate-500">
            OCR-текст в порядке чтения: строки, абзацы и блоки как на скане.
            Скачивается весь документ с разделителями страниц.
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.text-modal-enter-active,
.text-modal-leave-active {
  transition: opacity 0.18s ease;
}

.text-modal-enter-active > div:last-child,
.text-modal-leave-active > div:last-child {
  transition: transform 0.18s ease;
}

.text-modal-enter-from,
.text-modal-leave-to {
  opacity: 0;
}

.text-modal-enter-from > div:last-child,
.text-modal-leave-to > div:last-child {
  transform: translateY(8px) scale(0.98);
}
</style>
