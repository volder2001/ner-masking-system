<script setup lang="ts">
import {
  ArrowRight,
  ChevronDown,
  Download,
  EyeOff,
  Layers,
  Link2,
  LoaderCircle,
  Trash2,
} from '@lucide/vue'
import { computed, reactive, ref, watch } from 'vue'
import {
  groupEntities,
  isPairMasked,
  pairEntityIds,
  type EntityGroup,
} from '../lib/entities'
import type { Entity, SubjectMoneyPair } from '../types'

const props = defineProps<{
  entities: Entity[]
  pairs: SubjectMoneyPair[]
  currentPage: number
  pageCount: number
  exporting: boolean
  hoveredId: string | null
}>()

const emit = defineEmits<{
  toggle: [id: string]
  setEntities: [ids: string[], value: boolean]
  hover: [id: string | null]
  remove: [id: string]
  focusPage: [page: number]
  export: []
}>()

const activeTab = ref<'entities' | 'pairs'>('entities')
const scope = ref<'page' | 'all'>('page')
const collapsed = reactive(new Set<string>())
const expandedPairs = reactive(new Set<number>())

const effectiveScope = computed(() => (props.pageCount > 1 ? scope.value : 'all'))

const visibleEntities = computed(() =>
  effectiveScope.value === 'page'
    ? props.entities.filter((entity) => entity.page === props.currentPage)
    : props.entities,
)

const visiblePairs = computed(() =>
  effectiveScope.value === 'page'
    ? props.pairs.filter((pair) => pair.page === props.currentPage)
    : props.pairs,
)

const visibleTotal = computed(() => visibleEntities.value.length)
const visibleSelected = computed(
  () => visibleEntities.value.filter((entity) => entity.is_masked).length,
)
const globalSelected = computed(
  () => props.entities.filter((entity) => entity.is_masked).length,
)
const allSelected = computed(
  () => visibleTotal.value > 0 && visibleSelected.value === visibleTotal.value,
)
const groups = computed<EntityGroup[]>(() => groupEntities(visibleEntities.value))

watch(
  () => props.currentPage,
  () => {
    expandedPairs.clear()
  },
)

const exportLabel = computed(() =>
  props.pageCount > 1
    ? `Скачать PDF · ${props.pageCount} стр.`
    : `Скачать PNG (${globalSelected.value})`,
)

function groupSelected(group: EntityGroup) {
  return group.items.filter((entity) => entity.is_masked).length
}

function groupState(group: EntityGroup): 'all' | 'none' | 'partial' {
  const count = groupSelected(group)
  if (count === 0) return 'none'
  if (count === group.items.length) return 'all'
  return 'partial'
}

function toggleCollapse(key: string) {
  if (collapsed.has(key)) collapsed.delete(key)
  else collapsed.add(key)
}

function onSelectAll(event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  emit(
    'setEntities',
    visibleEntities.value.map((entity) => entity.id),
    checked,
  )
}

function onGroupToggle(group: EntityGroup, event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  emit(
    'setEntities',
    group.items.map((entity) => entity.id),
    checked,
  )
}

function onPairToggle(pair: SubjectMoneyPair, event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  emit('setEntities', pairEntityIds(pair, props.entities), checked)
}

function togglePairExpand(index: number) {
  if (expandedPairs.has(index)) expandedPairs.delete(index)
  else expandedPairs.add(index)
}

function onPairClick(pair: SubjectMoneyPair, index: number) {
  if (props.pageCount > 1) emit('focusPage', pair.page)
  togglePairExpand(index)
}
</script>

<template>
  <div
    class="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm lg:sticky lg:top-[88px] lg:max-h-[calc(100vh-108px)]"
  >
    <div class="space-y-3 border-b border-slate-100 p-4">
      <div class="flex items-start justify-between gap-3">
        <div>
          <h2 class="text-sm font-semibold tracking-tight text-slate-900">
            Кандидаты на маскирование
          </h2>
          <p class="mt-0.5 text-[11px] text-slate-500">
            Клик по рамке или чекбоксу переключает статус
          </p>
        </div>
        <span
          class="shrink-0 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700 ring-1 ring-indigo-100"
        >
          {{ visibleSelected }}/{{ visibleTotal }}
        </span>
      </div>

      <div class="grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1">
        <button
          type="button"
          class="flex items-center justify-center gap-2 rounded-lg px-2 py-2 text-xs font-semibold transition"
          :class="
            activeTab === 'entities'
              ? 'bg-white text-slate-900 shadow-sm'
              : 'text-slate-500 hover:text-slate-700'
          "
          @click="activeTab = 'entities'"
        >
          <Layers :size="14" />
          Сущности
          <span
            class="rounded-full px-1.5 text-[10px]"
            :class="activeTab === 'entities' ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-200 text-slate-600'"
          >
            {{ visibleTotal }}
          </span>
        </button>
        <button
          type="button"
          class="flex items-center justify-center gap-2 rounded-lg px-2 py-2 text-xs font-semibold transition"
          :class="
            activeTab === 'pairs'
              ? 'bg-white text-slate-900 shadow-sm'
              : 'text-slate-500 hover:text-slate-700'
          "
          @click="activeTab = 'pairs'"
        >
          <Link2 :size="14" />
          Пары
          <span
            class="rounded-full px-1.5 text-[10px]"
            :class="activeTab === 'pairs' ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-200 text-slate-600'"
          >
            {{ visiblePairs.length }}
          </span>
        </button>
      </div>

      <div
        v-if="pageCount > 1"
        class="grid grid-cols-2 gap-1 rounded-lg border border-slate-200 p-0.5"
      >
        <button
          type="button"
          data-testid="scope-page"
          class="rounded-md px-2 py-1.5 text-[11px] font-medium transition"
          :class="
            scope === 'page'
              ? 'bg-slate-900 text-white'
              : 'text-slate-500 hover:bg-slate-50'
          "
          @click="scope = 'page'"
        >
          Страница {{ currentPage }}
        </button>
        <button
          type="button"
          data-testid="scope-all"
          class="rounded-md px-2 py-1.5 text-[11px] font-medium transition"
          :class="
            scope === 'all'
              ? 'bg-slate-900 text-white'
              : 'text-slate-500 hover:bg-slate-50'
          "
          @click="scope = 'all'"
        >
          Все страницы
        </button>
      </div>

      <label
        class="flex cursor-pointer items-center gap-3 rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2.5"
      >
        <input
          type="checkbox"
          class="h-4 w-4 rounded accent-indigo-600"
          :checked="allSelected"
          :indeterminate="!allSelected && visibleSelected > 0"
          :disabled="visibleTotal === 0"
          @change="onSelectAll"
        />
        <span class="flex-1 text-xs font-medium text-slate-700">Выбрать все</span>
        <button
          v-if="visibleSelected > 0"
          type="button"
          class="rounded-md px-1.5 py-0.5 text-[11px] font-medium text-slate-500 transition hover:bg-white hover:text-indigo-600"
          @click.prevent.stop="
            emit(
              'setEntities',
              visibleEntities.map((entity) => entity.id),
              false,
            )
          "
        >
          Снять
        </button>
        <span v-else class="text-[11px] font-medium text-slate-400">{{ visibleTotal }}</span>
      </label>
    </div>

    <div class="scrollbar-thin min-h-0 flex-1 overflow-y-auto">
      <template v-if="activeTab === 'entities'">
        <div v-if="groups.length === 0" class="px-6 py-16 text-center">
          <p class="text-sm text-slate-400">Сущности не найдены</p>
        </div>

        <div v-for="group in groups" :key="group.key" class="px-2 py-1">
          <div class="flex items-center gap-1">
            <button
              type="button"
              class="flex min-w-0 flex-1 items-center gap-2 rounded-lg px-2 py-2 text-left transition hover:bg-slate-50"
              @click="toggleCollapse(group.key)"
            >
              <ChevronDown
                :size="14"
                class="shrink-0 text-slate-400 transition-transform"
                :class="collapsed.has(group.key) ? '-rotate-90' : ''"
              />
              <component
                :is="group.meta.icon"
                :size="15"
                class="shrink-0"
                :style="{ color: group.meta.color }"
              />
              <span class="truncate text-xs font-semibold text-slate-700">
                {{ group.meta.label }}
              </span>
              <span
                class="shrink-0 rounded-full bg-slate-100 px-1.5 text-[10px] font-semibold text-slate-500"
              >
                {{ groupSelected(group) }}/{{ group.items.length }}
              </span>
            </button>
            <input
              type="checkbox"
              class="mr-1 h-4 w-4 rounded accent-indigo-600"
              :checked="groupState(group) === 'all'"
              :indeterminate="groupState(group) === 'partial'"
              :aria-label="`Переключить группу ${group.meta.label}`"
              @change="onGroupToggle(group, $event)"
            />
          </div>

          <div v-show="!collapsed.has(group.key)" class="mt-0.5 space-y-0.5 pb-1">
            <label
              v-for="entity in group.items"
              :key="entity.id"
              class="flex cursor-pointer items-start gap-2.5 rounded-lg px-2.5 py-2 transition"
              :class="[
                hoveredId === entity.id
                  ? 'bg-indigo-50 ring-1 ring-indigo-200'
                  : 'hover:bg-slate-50',
                entity.is_masked ? '' : 'opacity-60',
              ]"
              @mouseenter="emit('hover', entity.id)"
              @mouseleave="emit('hover', null)"
            >
              <input
                type="checkbox"
                class="mt-0.5 h-4 w-4 shrink-0 rounded accent-indigo-600"
                :checked="entity.is_masked"
                @change="emit('toggle', entity.id)"
              />
              <span class="min-w-0 flex-1 text-[13px] leading-snug text-slate-700">
                {{ entity.text }}
                <span
                  v-if="entity.manual"
                  class="mt-0.5 block text-[10px] text-slate-400"
                >
                  область {{ Math.round(entity.bbox.w) }}×{{ Math.round(entity.bbox.h) }} px
                </span>
              </span>
              <button
                v-if="effectiveScope === 'all' && pageCount > 1"
                type="button"
                class="shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-medium text-slate-400 transition hover:bg-white hover:text-indigo-600"
                @click.prevent.stop="emit('focusPage', entity.page)"
              >
                стр. {{ entity.page }}
              </button>
              <button
                v-if="entity.manual"
                type="button"
                class="shrink-0 rounded-md p-1 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                aria-label="Удалить ручную область"
                @click.prevent.stop="emit('remove', entity.id)"
              >
                <Trash2 :size="14" />
              </button>
              <EyeOff
                v-else-if="entity.is_masked"
                :size="14"
                class="mt-0.5 shrink-0 text-slate-400"
              />
            </label>
          </div>
        </div>
      </template>

      <template v-else>
        <div class="px-4 pb-2 pt-3">
          <p class="text-[11px] leading-relaxed text-slate-500">
            Связанные пары «предмет → сумма». Отметьте пару, чтобы скрыть обе
            сущности. Клик по карточке раскрывает контекст.
          </p>
        </div>

        <div v-if="visiblePairs.length === 0" class="px-6 py-16 text-center">
          <p class="text-sm text-slate-400">Связанные пары не найдены</p>
        </div>

        <div v-else class="space-y-2 px-3 pb-3">
          <div
            v-for="(pair, index) in visiblePairs"
            :key="index"
            class="overflow-hidden rounded-xl border bg-white transition"
            :class="
              isPairMasked(pair, entities)
                ? 'border-slate-200'
                : 'border-slate-200 opacity-60'
            "
          >
            <div class="flex items-start gap-2.5 p-3">
              <input
                type="checkbox"
                class="mt-0.5 h-4 w-4 shrink-0 rounded accent-indigo-600"
                :checked="isPairMasked(pair, entities)"
                :aria-label="`Переключить пару ${pair.subject.text}`"
                @change="onPairToggle(pair, $event)"
              />
              <button
                type="button"
                class="min-w-0 flex-1 text-left"
                @click="onPairClick(pair, index)"
              >
                <span class="block truncate text-[13px] font-semibold text-violet-700">
                  {{ pair.subject.text }}
                </span>
                <span class="mt-0.5 flex items-center gap-1.5 text-[13px] text-emerald-700">
                  <ArrowRight :size="13" class="shrink-0 text-emerald-500" />
                  <span class="truncate">{{ pair.money.text }}</span>
                </span>
              </button>
              <span
                v-if="effectiveScope === 'all' && pageCount > 1"
                class="shrink-0 rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500"
              >
                стр. {{ pair.page }}
              </span>
              <ChevronDown
                v-if="pair.context"
                :size="15"
                class="mt-0.5 shrink-0 text-slate-400 transition-transform"
                :class="expandedPairs.has(index) ? 'rotate-180' : ''"
              />
            </div>

            <div
              v-if="pair.context && expandedPairs.has(index)"
              class="border-t border-slate-800 bg-slate-950 px-3.5 py-3"
            >
              <p
                class="mb-1 text-[10px] font-semibold uppercase tracking-wide text-slate-500"
              >
                Контекст
              </p>
              <p
                class="whitespace-pre-wrap font-mono text-[11.5px] leading-relaxed text-slate-300"
              >
                {{ pair.context }}
              </p>
            </div>
          </div>
        </div>
      </template>
    </div>

    <div class="space-y-2 border-t border-slate-100 p-4">
      <button
        type="button"
        data-testid="download"
        class="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-600/20 transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:shadow-none"
        :disabled="exporting || globalSelected === 0"
        @click="emit('export')"
      >
        <LoaderCircle v-if="exporting" :size="18" class="animate-spin" />
        <Download v-else :size="18" />
        <span v-if="exporting">Формируем файл…</span>
        <span v-else>{{ exportLabel }}</span>
      </button>
      <p class="text-center text-[11px] text-slate-400">
        Плашки наносятся локально · выбрано {{ globalSelected }} из {{ entities.length }}
      </p>
    </div>
  </div>
</template>
