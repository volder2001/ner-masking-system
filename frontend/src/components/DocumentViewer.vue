<script setup lang="ts">
import { PenLine } from '@lucide/vue'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getCategoryMeta } from '../lib/entities'
import type { BBox, Entity } from '../types'

const props = defineProps<{
  imageSrc: string
  entities: Entity[]
  hoveredId: string | null
  manualMode: boolean
}>()

const emit = defineEmits<{
  toggle: [id: string]
  hover: [id: string | null]
  createManual: [bbox: BBox]
}>()

const imgEl = ref<HTMLImageElement | null>(null)
const wrapperEl = ref<HTMLElement | null>(null)
const scale = ref(1)
let observer: ResizeObserver | null = null

interface DragRect {
  x0: number
  y0: number
  x1: number
  y1: number
}

const drawing = ref(false)
const dragRect = ref<DragRect | null>(null)

function recalc() {
  const img = imgEl.value
  if (img && img.naturalWidth > 0) {
    scale.value = img.clientWidth / img.naturalWidth
  }
}

function onLoad() {
  recalc()
  if (imgEl.value && !observer) {
    observer = new ResizeObserver(recalc)
    observer.observe(imgEl.value)
  }
}

watch(
  () => props.imageSrc,
  () => {
    scale.value = 1
  },
)

watch(
  () => props.manualMode,
  (active) => {
    if (!active) {
      drawing.value = false
      dragRect.value = null
    }
  },
)

onMounted(() => {
  if (imgEl.value && imgEl.value.complete) onLoad()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
})

interface PositionedBox {
  entity: Entity
  color: string
  style: Record<string, string>
}

function buildBoxes(): PositionedBox[] {
  const seen = new Map<string, number>()
  return props.entities.map((entity) => {
    const key = `${entity.bbox.x}_${entity.bbox.y}`
    const duplicateIndex = seen.get(key) ?? 0
    seen.set(key, duplicateIndex + 1)

    const meta = getCategoryMeta(entity.type)
    const offset = duplicateIndex * 2
    const s = scale.value

    return {
      entity,
      color: meta.color,
      style: {
        left: `${entity.bbox.x * s + offset}px`,
        top: `${entity.bbox.y * s + offset}px`,
        width: `${entity.bbox.w * s}px`,
        height: `${entity.bbox.h * s}px`,
        borderColor: entity.is_masked ? '#0f172a' : meta.color,
        backgroundColor: entity.is_masked ? 'rgba(15, 23, 42, 0.92)' : `${meta.color}14`,
      },
    }
  })
}

function boxTitle(entity: Entity) {
  return `${getCategoryMeta(entity.type).label}: ${entity.text}`
}

function relativePoint(event: PointerEvent) {
  const rect = wrapperEl.value?.getBoundingClientRect()
  if (!rect) return null
  return {
    x: Math.min(Math.max(event.clientX - rect.left, 0), rect.width),
    y: Math.min(Math.max(event.clientY - rect.top, 0), rect.height),
    rect,
  }
}

function onPointerDown(event: PointerEvent) {
  if (!props.manualMode || event.button !== 0) return
  const point = relativePoint(event)
  if (!point) return
  event.preventDefault()
  drawing.value = true
  dragRect.value = { x0: point.x, y0: point.y, x1: point.x, y1: point.y }
  try {
    ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
  } catch {
    /* synthetic events may not have an active pointer */
  }
}

function onPointerMove(event: PointerEvent) {
  if (!drawing.value) return
  const point = relativePoint(event)
  if (!point || !dragRect.value) return
  dragRect.value = { ...dragRect.value, x1: point.x, y1: point.y }
}

function onPointerUp(event: PointerEvent) {
  if (!drawing.value || !dragRect.value) return
  const point = relativePoint(event)
  const rect = point?.rect ?? wrapperEl.value?.getBoundingClientRect()
  const image = imgEl.value
  const drag = dragRect.value

  drawing.value = false
  dragRect.value = null

  if (!rect || !image || image.naturalWidth === 0) return

  const left = Math.min(drag.x0, drag.x1)
  const top = Math.min(drag.y0, drag.y1)
  const width = Math.abs(drag.x1 - drag.x0)
  const height = Math.abs(drag.y1 - drag.y0)

  if (width < 6 || height < 6) return

  const sx = image.naturalWidth / rect.width
  const sy = image.naturalHeight / rect.height

  const x = Math.min(Math.max(Math.round(left * sx), 0), image.naturalWidth)
  const y = Math.min(Math.max(Math.round(top * sy), 0), image.naturalHeight)
  const w = Math.max(1, Math.round(width * sx))
  const h = Math.max(1, Math.round(height * sy))

  emit('createManual', {
    x,
    y,
    w: Math.min(w, image.naturalWidth - x),
    h: Math.min(h, image.naturalHeight - y),
  })
}

function dragPreview() {
  const drag = dragRect.value
  if (!drag) return null
  return {
    left: `${Math.min(drag.x0, drag.x1)}px`,
    top: `${Math.min(drag.y0, drag.y1)}px`,
    width: `${Math.abs(drag.x1 - drag.x0)}px`,
    height: `${Math.abs(drag.y1 - drag.y0)}px`,
  }
}
</script>

<template>
  <div class="scrollbar-thin relative min-h-0 flex-1 overflow-auto bg-slate-100/70">
    <div class="bg-grid absolute inset-0 opacity-60"></div>
    <div class="relative flex min-h-full items-start justify-center p-4 sm:p-6">
      <div class="relative inline-block">
        <div
          ref="wrapperEl"
          class="relative inline-block overflow-hidden rounded-sm bg-white shadow-xl ring-1 ring-slate-900/10"
        >
          <img
            ref="imgEl"
            :src="imageSrc"
            alt="Анализируемый документ"
            class="block h-auto max-w-full select-none"
            draggable="false"
            @load="onLoad"
          />

          <button
            v-for="box in buildBoxes()"
            :key="box.entity.id"
            type="button"
            class="absolute rounded-[3px] border-2 transition-[box-shadow,opacity] duration-150"
            :class="[
              box.entity.is_masked ? 'shadow-sm hover:opacity-90' : 'hover:bg-white/20',
              hoveredId === box.entity.id
                ? 'z-20 ring-2 ring-indigo-500 ring-offset-1'
                : 'z-10',
              manualMode ? 'pointer-events-none opacity-50' : '',
            ]"
            :style="box.style"
            :data-entity-id="box.entity.id"
            :data-manual="box.entity.manual ? 'true' : undefined"
            :title="boxTitle(box.entity)"
            :aria-label="boxTitle(box.entity)"
            @click.stop="emit('toggle', box.entity.id)"
            @mouseenter="emit('hover', box.entity.id)"
            @mouseleave="emit('hover', null)"
          ></button>

          <div
            v-if="manualMode"
            data-testid="draw-layer"
            class="absolute inset-0 z-30 cursor-crosshair touch-none bg-indigo-500/5"
            @pointerdown="onPointerDown"
            @pointermove="onPointerMove"
            @pointerup="onPointerUp"
            @pointercancel="onPointerUp"
            @dragstart.prevent
          >
            <div
              v-if="dragRect"
              class="pointer-events-none absolute rounded-[2px] border-2 border-indigo-600 bg-indigo-500/20"
              :style="dragPreview() ?? undefined"
            ></div>

            <div
              class="pointer-events-none absolute left-3 top-3 inline-flex items-center gap-1.5 rounded-full bg-slate-900/85 px-3 py-1.5 text-[11px] font-medium text-white shadow-lg"
            >
              <PenLine :size="13" />
              Обведите область для маскирования
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
