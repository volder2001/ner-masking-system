<script setup lang="ts">
import { CircleAlert, CloudUpload, FileText, Image as ImageIcon, ScanText } from '@lucide/vue'
import { ref } from 'vue'

defineProps<{
  error: string | null
}>()

const emit = defineEmits<{
  file: [file: File]
}>()

const input = ref<HTMLInputElement | null>(null)
const dragging = ref(false)

function pick() {
  input.value?.click()
}

function emitFile(files: FileList | null) {
  const file = files?.[0]
  if (file) emit('file', file)
}

function onChange(event: Event) {
  const target = event.target as HTMLInputElement
  emitFile(target.files)
  target.value = ''
}

function onDrop(event: DragEvent) {
  dragging.value = false
  emitFile(event.dataTransfer?.files ?? null)
}
</script>

<template>
  <div class="flex flex-1 flex-col p-4 sm:p-6 lg:p-8">
    <div
      class="group relative flex flex-1 cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50/60 px-6 py-16 text-center transition-all duration-200 hover:border-indigo-400 hover:bg-indigo-50/40"
      :class="dragging ? 'border-indigo-500 bg-indigo-50 ring-4 ring-indigo-500/10' : ''"
      role="button"
      tabindex="0"
      @click="pick"
      @keydown.enter.prevent="pick"
      @keydown.space.prevent="pick"
      @dragenter.prevent="dragging = true"
      @dragover.prevent="dragging = true"
      @dragleave.prevent="dragging = false"
      @drop.prevent="onDrop"
    >
      <div
        class="grid h-20 w-20 place-items-center rounded-3xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-xl shadow-indigo-500/25 transition-transform duration-200"
        :class="dragging ? 'scale-110' : 'group-hover:scale-105'"
      >
        <CloudUpload :size="36" :stroke-width="1.8" />
      </div>

      <h2 class="mt-6 text-xl font-semibold tracking-tight text-slate-900 sm:text-2xl">
        Перетащите документ сюда
      </h2>
      <p class="mt-2 max-w-md text-sm text-slate-500">
        или нажмите, чтобы выбрать файл. Система распознает текст, найдёт
        персональные данные и покажет их прямо на документе.
      </p>

      <div class="mt-6 flex flex-wrap items-center justify-center gap-2">
        <span
          class="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600"
        >
          <FileText :size="13" class="text-rose-500" />
          PDF
        </span>
        <span
          class="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600"
        >
          <ImageIcon :size="13" class="text-sky-500" />
          JPG
        </span>
        <span
          class="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600"
        >
          <ImageIcon :size="13" class="text-emerald-500" />
          PNG
        </span>
      </div>

      <div
        class="mt-8 flex items-start gap-2 rounded-xl border border-slate-200 bg-white/80 px-4 py-2.5 text-left text-[11px] leading-relaxed text-slate-500"
      >
        <ScanText :size="15" class="mt-px shrink-0 text-indigo-500" />
        <span>
          Обрабатываются все страницы PDF. Первый запуск может занять дольше —
          загружаются модели распознавания.
        </span>
      </div>

      <input
        ref="input"
        type="file"
        class="hidden"
        accept=".pdf,image/png,image/jpeg,image/webp,image/tiff,image/bmp"
        @change="onChange"
      />
    </div>

    <div
      v-if="error"
      class="mt-4 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"
    >
      <CircleAlert :size="18" class="mt-0.5 shrink-0" />
      <p>{{ error }}</p>
    </div>
  </div>
</template>
