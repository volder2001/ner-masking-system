<script setup lang="ts">
import { LoaderCircle, ScanLine, Sparkles } from '@lucide/vue'

defineProps<{
  fileName: string | null
}>()
</script>

<template>
  <div class="flex flex-1 flex-col items-center justify-center px-6 py-20">
    <div class="relative w-full max-w-md">
      <div
        class="relative overflow-hidden rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div class="space-y-3">
          <div class="h-3 w-2/3 animate-pulse rounded-full bg-slate-200"></div>
          <div class="h-3 w-full animate-pulse rounded-full bg-slate-100"></div>
          <div class="h-3 w-5/6 animate-pulse rounded-full bg-slate-100"></div>
          <div class="h-3 w-1/2 animate-pulse rounded-full bg-slate-200"></div>
        </div>
        <div class="mt-6 space-y-2">
          <div class="h-2 w-full rounded-full bg-slate-100"></div>
          <div class="h-2 w-3/4 rounded-full bg-slate-100"></div>
        </div>

        <div
          class="animate-scan pointer-events-none absolute inset-x-0 top-0 h-16 bg-gradient-to-b from-transparent via-indigo-500/15 to-indigo-500/40"
        >
          <div class="absolute inset-x-0 bottom-0 h-px bg-indigo-500/70"></div>
        </div>
      </div>
    </div>

    <div class="mt-8 flex items-center gap-2 text-slate-700">
      <LoaderCircle :size="18" class="animate-spin text-indigo-600" />
      <p class="text-sm font-medium">Распознаём документ…</p>
    </div>
    <p v-if="fileName" class="mt-1 max-w-md truncate text-xs text-slate-400">
      {{ fileName }}
    </p>

    <div class="mt-6 flex flex-wrap items-center justify-center gap-2">
      <span
        class="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-slate-600"
      >
        <ScanLine :size="13" class="text-sky-500" /> OCR
      </span>
      <span
        class="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-slate-600"
      >
        <Sparkles :size="13" class="text-violet-500" /> NER
      </span>
      <span
        class="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-slate-600"
      >
        <LoaderCircle :size="13" class="text-emerald-500" /> Привязка координат
      </span>
    </div>
  </div>
</template>
