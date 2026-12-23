<script setup lang="ts">
import { MousePointerClick, ScanText, ShieldCheck, Sparkles } from '@lucide/vue'
import { getCategoryMeta } from '../lib/entities'

const categories = [
  'NAME',
  'PASSPORT',
  'DATE',
  'MONEY_RUB',
  'SUBJECT',
  'INN',
  'OGRN',
  'BANK_ACCOUNT',
].map((type) => getCategoryMeta(type))

const steps = [
  {
    icon: ScanText,
    title: 'Распознавание текста',
    text: 'OCR извлекает слова и их координаты на странице.',
    accent: 'bg-sky-50 text-sky-600',
  },
  {
    icon: Sparkles,
    title: 'Поиск сущностей',
    text: 'NER находит ФИО, суммы, даты, паспорт и статьи долга.',
    accent: 'bg-violet-50 text-violet-600',
  },
  {
    icon: MousePointerClick,
    title: 'Проверка и экспорт',
    text: 'Снимите лишние плашки и скачайте маскированный PNG.',
    accent: 'bg-indigo-50 text-indigo-600',
  },
]
</script>

<template>
  <div
    class="flex flex-col gap-5 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm lg:sticky lg:top-[88px]"
  >
    <div class="flex items-center gap-3">
      <div class="grid h-10 w-10 place-items-center rounded-xl bg-indigo-50 text-indigo-600">
        <ShieldCheck :size="20" />
      </div>
      <div>
        <h2 class="text-sm font-semibold tracking-tight text-slate-900">
          Как это работает
        </h2>
        <p class="text-[11px] text-slate-500">Три шага от файла до готового PNG</p>
      </div>
    </div>

    <ol class="space-y-3">
      <li v-for="(step, index) in steps" :key="step.title" class="flex gap-3">
        <span class="text-[11px] font-semibold text-slate-300">
          0{{ index + 1 }}
        </span>
        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <span class="grid h-6 w-6 place-items-center rounded-md" :class="step.accent">
              <component :is="step.icon" :size="14" />
            </span>
            <p class="text-xs font-semibold text-slate-800">{{ step.title }}</p>
          </div>
          <p class="mt-1 pl-8 text-[11.5px] leading-relaxed text-slate-500">
            {{ step.text }}
          </p>
        </div>
      </li>
    </ol>

    <div class="border-t border-slate-100 pt-4">
      <p class="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
        Что находим
      </p>
      <div class="flex flex-wrap gap-1.5">
        <span
          v-for="category in categories"
          :key="category.key"
          class="inline-flex items-center gap-1.5 rounded-full px-2 py-1 text-[11px] font-medium ring-1"
          :class="category.badgeClass"
        >
          <component :is="category.icon" :size="12" />
          {{ category.label }}
        </span>
      </div>
    </div>

    <div class="rounded-xl border border-indigo-100 bg-indigo-50/60 p-3 text-[11.5px] leading-relaxed text-indigo-900/80">
      Своя область: включите «Выделить вручную» над документом и обведите нужный
      фрагмент — он появится в списке, его можно скрыть или удалить.
    </div>

    <div class="rounded-xl bg-slate-50 p-3 text-[11.5px] leading-relaxed text-slate-500">
      Загрузите документ — он останется на вашем устройстве, а на сервер уйдёт
      только на время распознавания.
    </div>
  </div>
</template>
