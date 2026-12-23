<script setup lang="ts">
import {
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  Download,
  FileText,
  Info,
  RefreshCw,
  RotateCcw,
  RotateCw,
  SquareDashed,
  X,
} from '@lucide/vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { analyzeDocument, currentUser, logout, pingApi, type AuthUser } from './api'
import AppHeader from './components/AppHeader.vue'
import DictionaryModal from './components/DictionaryModal.vue'
import DocumentViewer from './components/DocumentViewer.vue'
import EntitySidebar from './components/EntitySidebar.vue'
import JsonModal from './components/JsonModal.vue'
import LoadingPanel from './components/LoadingPanel.vue'
import LoginScreen from './components/LoginScreen.vue'
import SidebarIntro from './components/SidebarIntro.vue'
import TextModal from './components/TextModal.vue'
import UploadDropzone from './components/UploadDropzone.vue'
import UsersAdminModal from './components/UsersAdminModal.vue'
import { downloadDocumentText } from './lib/downloads'
import type {
  AnalyzeResponse,
  BBox,
  DocumentPage,
  Entity,
  SubjectMoneyPair,
} from './types'

type ToastType = 'success' | 'error' | 'info'

interface Toast {
  id: number
  type: ToastType
  message: string
}

interface AnalyzeOptions {
  preserveManual?: boolean
  preservePage?: boolean
  preserveMasks?: boolean
  isRefresh?: boolean
}

type Theme = 'light' | 'dark'
const THEME_STORAGE_KEY = 'ner-masking-theme'

function getInitialTheme(): Theme {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY)
    if (saved === 'light' || saved === 'dark') return saved
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

const response = ref<AnalyzeResponse | null>(null)
const pages = ref<DocumentPage[]>([])
const entities = ref<Entity[]>([])
const pairs = ref<SubjectMoneyPair[]>([])
const fileName = ref<string | null>(null)
const currentPage = ref(1)
const manualMode = ref(false)
const loading = ref(false)
const exporting = ref(false)
const rotatingPage = ref(false)
const error = ref<string | null>(null)
const hoveredId = ref<string | null>(null)
const apiStatus = ref<'checking' | 'online' | 'offline'>('checking')
const jsonOpen = ref(false)
const dictionaryOpen = ref(false)
const usersAdminOpen = ref(false)
const dictionaryDirty = ref(false)
const textOpen = ref(false)
const lastFile = ref<File | null>(null)
const theme = ref<Theme>(getInitialTheme())
const toasts = ref<Toast[]>([])
const authUser = ref<AuthUser | null>(null)
const authChecking = ref(true)

let abortController: AbortController | null = null
let toastId = 0

const pageCount = computed(() => pages.value.length)
const total = computed(() => entities.value.length)
const selected = computed(() => entities.value.filter((entity) => entity.is_masked).length)
const hasDocument = computed(() => response.value !== null)

const currentPageData = computed(() => {
  return (
    pages.value.find((page) => page.page === currentPage.value) ??
    pages.value[0] ??
    null
  )
})
const currentImage = computed(() => currentPageData.value?.image_base64 ?? '')
const currentPageEntities = computed(() =>
  entities.value.filter((entity) => entity.page === currentPage.value),
)
const currentPageIndex = computed(
  () => pages.value.findIndex((page) => page.page === currentPage.value) + 1,
)

const workingJson = computed(() => {
  if (!response.value) return null
  return {
    document_id: response.value.document_id,
    filename: response.value.filename,
    page_count: pages.value.length,
    total_page_count: response.value.total_page_count,
    truncated: response.value.truncated,
    entities_count: entities.value.length,
    selected_count: selected.value,
    pages: pages.value.map((page) => ({
      page: page.page,
      width: page.width,
      height: page.height,
      entities: entities.value.filter((entity) => entity.page === page.page),
      subject_money_pairs: pairs.value.filter((pair) => pair.page === page.page),
    })),
  }
})

function makeId() {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID()
  return `id-${Math.random().toString(36).slice(2)}`
}

function pushToast(message: string, type: ToastType = 'info') {
  const id = ++toastId
  toasts.value.push({ id, type, message })
  window.setTimeout(() => {
    toasts.value = toasts.value.filter((toast) => toast.id !== id)
  }, 4600)
}

function dismissToast(id: number) {
  toasts.value = toasts.value.filter((toast) => toast.id !== id)
}

function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark'
}

watch(
  theme,
  (value) => {
    document.documentElement.classList.toggle('dark', value === 'dark')
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, value)
    } catch {
      /* localStorage may be unavailable */
    }
  },
  { immediate: true },
)

function normalizeEntity(entity: Entity, page: number): Entity {
  return {
    ...entity,
    page: entity.page ?? page,
    id: entity.id || makeId(),
    is_masked: entity.is_masked ?? true,
  }
}

function entityMaskKey(entity: Entity) {
  const box = entity.bbox
  return `${entity.page}|${entity.type}|${entity.text}|${box.x},${box.y},${box.w},${box.h}`
}

function toggleEntity(id: string) {
  const entity = entities.value.find((item) => item.id === id)
  if (entity) entity.is_masked = !entity.is_masked
}

function setEntities(ids: string[], value: boolean) {
  const target = new Set(ids)
  for (const entity of entities.value) {
    if (target.has(entity.id)) entity.is_masked = value
  }
}

function removeEntity(id: string) {
  entities.value = entities.value.filter((entity) => entity.id !== id)
  if (hoveredId.value === id) hoveredId.value = null
}

function goToPage(page: number) {
  if (page < 1 || page > pageCount.value) return
  hoveredId.value = null
  currentPage.value = page
}

function rotateBBox(box: BBox, oldWidth: number, oldHeight: number, direction: 1 | -1): BBox {
  if (direction === 1) {
    return {
      x: oldHeight - (box.y + box.h),
      y: box.x,
      w: box.h,
      h: box.w,
    }
  }
  return {
    x: box.y,
    y: oldWidth - (box.x + box.w),
    w: box.h,
    h: box.w,
  }
}

async function rotateCurrentPage(direction: 1 | -1) {
  if (rotatingPage.value || loading.value) return
  const page = currentPageData.value
  if (!page?.image_base64) {
    pushToast('Страница недоступна для поворота', 'info')
    return
  }

  rotatingPage.value = true
  try {
    const image = await loadImage(page.image_base64)
    const width = image.naturalWidth
    const height = image.naturalHeight
    const canvas = document.createElement('canvas')
    canvas.width = height
    canvas.height = width

    const context = canvas.getContext('2d')
    if (!context) throw new Error('Canvas недоступен в этом браузере')

    context.translate(canvas.width / 2, canvas.height / 2)
    context.rotate((direction * Math.PI) / 2)
    context.drawImage(image, -width / 2, -height / 2)

    const pageNumber = page.page
    const rotatedImage = canvas.toDataURL('image/jpeg', 0.92)
    pages.value = pages.value.map((item) =>
      item.page === pageNumber
        ? {
            ...item,
            width: canvas.width,
            height: canvas.height,
            image_base64: rotatedImage,
          }
        : item,
    )
    entities.value = entities.value.map((entity) =>
      entity.page === pageNumber
        ? {
            ...entity,
            bbox: rotateBBox(entity.bbox, width, height, direction),
          }
        : entity,
    )
    pushToast(`Страница ${pageNumber} повернута`, 'success')
  } catch (err) {
    pushToast(err instanceof Error ? err.message : 'Не удалось повернуть страницу', 'error')
  } finally {
    rotatingPage.value = false
  }
}

function createManual(bbox: BBox) {
  const entity: Entity = {
    id: makeId(),
    page: currentPage.value,
    type: 'MANUAL',
    text: 'Ручная область',
    normal_form: '',
    bbox,
    is_masked: true,
    manual: true,
  }
  entities.value.push(entity)
  hoveredId.value = entity.id
  pushToast('Добавлена ручная область', 'success')
}

function reset() {
  abortController?.abort()
  abortController = null
  response.value = null
  pages.value = []
  entities.value = []
  pairs.value = []
  fileName.value = null
  currentPage.value = 1
  manualMode.value = false
  error.value = null
  loading.value = false
  hoveredId.value = null
  jsonOpen.value = false
  dictionaryDirty.value = false
  textOpen.value = false
  lastFile.value = null
}

async function handleFile(file: File, options: AnalyzeOptions = {}) {
  if (loading.value) return

  const manualEntities = options.preserveManual
    ? entities.value.filter((entity) => entity.manual).map((entity) => ({ ...entity }))
    : []
  const previousMasks = options.preserveMasks
    ? new Map(
        entities.value.map((entity) => [entityMaskKey(entity), entity.is_masked]),
      )
    : null
  const previousPage = options.preservePage ? currentPage.value : 1

  abortController?.abort()
  const controller = new AbortController()
  abortController = controller

  loading.value = true
  error.value = null
  response.value = null
  pages.value = []
  entities.value = []
  pairs.value = []
  fileName.value = file.name
  lastFile.value = file
  currentPage.value = 1
  manualMode.value = false
  hoveredId.value = null

  try {
    const data = await analyzeDocument(file, controller.signal)
    response.value = data
    fileName.value = data.filename || file.name

    const rawPages: DocumentPage[] =
      data.pages && data.pages.length > 0
        ? data.pages
        : data.image_base64
          ? [
              {
                page: 1,
                width: 0,
                height: 0,
                image_base64: data.image_base64,
                entities: data.entities ?? [],
                entities_count: data.entities_count,
                subject_money_pairs: data.subject_money_pairs ?? [],
              },
            ]
          : []

    pages.value = rawPages.map((page) => ({
      ...page,
      page: page.page || 1,
      entities: [],
      subject_money_pairs: [],
    }))

    const flatEntities: Entity[] = []
    const flatPairs: SubjectMoneyPair[] = []
    for (const page of rawPages) {
      for (const entity of page.entities ?? []) {
        flatEntities.push(normalizeEntity(entity, page.page))
      }
      for (const pair of page.subject_money_pairs ?? []) {
        flatPairs.push({ ...pair, page: pair.page ?? page.page })
      }
    }

    if (previousMasks) {
      for (const entity of flatEntities) {
        const previous = previousMasks.get(entityMaskKey(entity))
        if (previous !== undefined) entity.is_masked = previous
      }
    }

    const mergedEntities = [...flatEntities]
    if (manualEntities.length > 0) {
      const validPages = new Set(pages.value.map((page) => page.page))
      for (const manual of manualEntities) {
        if (validPages.has(manual.page)) mergedEntities.push(manual)
      }
    }

    entities.value = mergedEntities
    pairs.value = flatPairs

    const firstWithImage = pages.value.find((page) => page.image_base64)
    const pageStillExists = pages.value.some((page) => page.page === previousPage)
    currentPage.value = pageStillExists
      ? previousPage
      : (firstWithImage?.page ?? 1)

    const failedPages = rawPages.filter((page) => page.error).length
    if (data.truncated) {
      pushToast(
        `Обработаны первые ${pages.value.length} стр. из ${data.total_page_count}`,
        'info',
      )
    }
    if (failedPages > 0) {
      pushToast(`Не удалось распознать страниц: ${failedPages}`, 'error')
    }

    if (options.isRefresh) {
      pushToast(`Документ обновлён: сущностей ${mergedEntities.length}`, 'success')
    } else if (flatEntities.length === 0) {
      pushToast('Сущности не найдены — попробуйте другой документ', 'info')
    } else {
      pushToast(
        `Найдено сущностей: ${flatEntities.length} на ${pages.value.length} стр.`,
        'success',
      )
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') return
    const message = err instanceof Error ? err.message : 'Неизвестная ошибка'
    error.value = message
    pushToast(message, 'error')
  } finally {
    if (abortController === controller) abortController = null
    loading.value = false
  }
}

function reanalyze() {
  if (!lastFile.value || loading.value) return
  void handleFile(lastFile.value, {
    preserveManual: true,
    preservePage: true,
    preserveMasks: true,
    isRefresh: true,
  })
}

function onDictionaryClose() {
  dictionaryOpen.value = false
  if (dictionaryDirty.value && hasDocument.value) {
    pushToast(
      'Справочник обновлён. Нажмите «Обновить», чтобы применить изменения к документу.',
      'info',
    )
  }
  dictionaryDirty.value = false
}

function downloadTxt() {
  if (downloadDocumentText(pages.value, fileName.value)) {
    pushToast('TXT с текстовым слоем скачан', 'success')
  } else {
    pushToast('Текст не распознан', 'info')
  }
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => resolve(image)
    image.onerror = () => reject(new Error('Не удалось загрузить изображение документа'))
    image.src = src
  })
}

function maskedBaseName(name: string) {
  return name.replace(/\.[^.]+$/, '') || 'document'
}

async function renderMaskedCanvas(page: DocumentPage): Promise<HTMLCanvasElement> {
  if (!page.image_base64) throw new Error('Страница недоступна для экспорта')

  const image = await loadImage(page.image_base64)
  const canvas = document.createElement('canvas')
  canvas.width = image.naturalWidth
  canvas.height = image.naturalHeight

  const context = canvas.getContext('2d')
  if (!context) throw new Error('Canvas недоступен в этом браузере')

  context.fillStyle = '#ffffff'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.drawImage(image, 0, 0)

  context.fillStyle = '#000000'
  const base = Math.min(canvas.width, canvas.height)
  const pad = Math.max(1, Math.round(base * 0.0015))

  for (const entity of entities.value) {
    if (entity.page !== page.page || !entity.is_masked) continue
    context.fillRect(
      Math.max(0, entity.bbox.x - pad),
      Math.max(0, entity.bbox.y - pad),
      entity.bbox.w + pad * 2,
      entity.bbox.h + pad * 2,
    )
  }

  return canvas
}

async function exportMasked() {
  if (!response.value || selected.value === 0) return

  const validPages = pages.value.filter((page) => page.image_base64)
  if (validPages.length === 0) {
    pushToast('Нет страниц для экспорта', 'error')
    return
  }

  exporting.value = true
  const baseName = maskedBaseName(response.value.filename || fileName.value || 'document')

  try {
    if (validPages.length === 1) {
      const canvas = await renderMaskedCanvas(validPages[0])
      const blob = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob(resolve, 'image/png'),
      )
      if (!blob) throw new Error('Не удалось сформировать PNG')

      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `${baseName}-masked.png`
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 2000)
      pushToast('Маскированный PNG готов', 'success')
      return
    }

    const { jsPDF } = await import('jspdf')
    const A4_SHORT = 595.28
    const A4_LONG = 841.89
    let pdf: InstanceType<typeof jsPDF> | null = null

    for (let index = 0; index < validPages.length; index += 1) {
      const canvas = await renderMaskedCanvas(validPages[index])
      const landscape = canvas.width > canvas.height
      const orientation = landscape ? 'landscape' : 'portrait'
      const pageWidth = landscape ? A4_LONG : A4_SHORT
      const pageHeight = landscape ? A4_SHORT : A4_LONG
      const fit = Math.min(pageWidth / canvas.width, pageHeight / canvas.height)
      const drawWidth = canvas.width * fit
      const drawHeight = canvas.height * fit
      const offsetX = (pageWidth - drawWidth) / 2
      const offsetY = (pageHeight - drawHeight) / 2
      const imageData = canvas.toDataURL('image/jpeg', 0.92)

      if (!pdf) {
        pdf = new jsPDF({
          unit: 'pt',
          format: 'a4',
          orientation,
          compress: true,
        })
      } else {
        pdf.addPage('a4', orientation)
      }
      pdf.addImage(imageData, 'JPEG', offsetX, offsetY, drawWidth, drawHeight)
    }

    pdf?.save(`${baseName}-masked.pdf`)
    pushToast(`Маскированный PDF готов (${validPages.length} стр.)`, 'success')
  } catch (err) {
    pushToast(err instanceof Error ? err.message : 'Ошибка экспорта', 'error')
  } finally {
    exporting.value = false
  }
}

watch(hoveredId, (id) => {
  if (!id) return
  const entity = entities.value.find((item) => item.id === id)
  if (entity && entity.page !== currentPage.value) {
    currentPage.value = entity.page
  }
})

async function refreshApiStatus() {
  apiStatus.value = (await pingApi()) ? 'online' : 'offline'
}

function onAuthenticated(user: AuthUser) {
  authUser.value = user
  refreshApiStatus()
}

async function handleLogout() {
  await logout()
  authUser.value = null
  usersAdminOpen.value = false
  response.value = null
  pages.value = []
  entities.value = []
  pairs.value = []
  fileName.value = null
  lastFile.value = null
}

onMounted(async () => {
  try {
    authUser.value = await currentUser()
  } catch {
    authUser.value = null
  } finally {
    authChecking.value = false
  }
  if (authUser.value) {
    await refreshApiStatus()
  }
})

onBeforeUnmount(() => {
  abortController?.abort()
})
</script>

<template>
  <div class="relative min-h-screen text-slate-900">
    <div class="theme-background pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div class="absolute -left-40 -top-40 h-96 w-96 rounded-full bg-indigo-200/40 blur-3xl"></div>
      <div
        class="absolute -right-48 top-1/3 h-[30rem] w-[30rem] rounded-full bg-violet-200/40 blur-3xl"
      ></div>
      <div class="absolute bottom-0 left-1/3 h-72 w-72 rounded-full bg-sky-100/50 blur-3xl"></div>
    </div>

    <div
      v-if="authChecking"
      class="fixed inset-0 z-[100] grid place-items-center bg-slate-950/40 backdrop-blur-sm"
    >
      <div class="h-10 w-10 animate-spin rounded-full border-4 border-white/30 border-t-white"></div>
    </div>

    <LoginScreen
      v-else-if="!authUser"
      @authenticated="onAuthenticated"
    />

    <AppHeader
      :file-name="fileName"
      :has-document="hasDocument"
      :api-status="apiStatus"
      :selected-count="selected"
      :total-count="total"
      :theme="theme"
      :user-label="authUser?.username || ''"
      :is-admin="authUser?.role === 'admin'"
      @reset="reset"
      @open-json="jsonOpen = true"
      @open-dictionary="dictionaryOpen = true"
      @open-users="usersAdminOpen = true"
      @toggle-theme="toggleTheme"
      @logout="handleLogout"
    />

    <main class="mx-auto w-full max-w-[1600px] px-4 pb-10 pt-6 sm:px-6 lg:px-8">
      <div class="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_400px] xl:grid-cols-[minmax(0,1fr)_440px]">
        <section
          class="flex min-h-[520px] flex-col overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm lg:h-[calc(100vh-112px)]"
        >
          <template v-if="loading">
            <LoadingPanel :file-name="fileName" />
          </template>

          <template v-else-if="!response">
            <UploadDropzone :error="error" @file="handleFile" />
          </template>

          <template v-else>
            <div
              class="flex flex-wrap items-center gap-3 border-b border-slate-100 px-4 py-3"
            >
              <div class="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-slate-100 text-slate-500">
                <FileText :size="17" />
              </div>
              <div class="min-w-0">
                <p class="truncate text-sm font-medium text-slate-800">{{ fileName }}</p>
                <p class="text-[11px] text-slate-500">
                  Страниц {{ pageCount }} · сущностей {{ total }} · выбрано {{ selected }}
                </p>
              </div>

              <div class="ml-auto flex flex-wrap items-center gap-2">
                <div
                  v-if="pageCount > 1"
                  class="flex items-center rounded-lg border border-slate-200 bg-white"
                >
                  <button
                    type="button"
                    data-testid="page-prev"
                    class="grid h-8 w-8 place-items-center rounded-l-lg text-slate-500 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-30"
                    :disabled="currentPageIndex <= 1"
                    aria-label="Предыдущая страница"
                    @click="goToPage(currentPage - 1)"
                  >
                    <ChevronLeft :size="16" />
                  </button>
                  <span class="px-1 text-[11px] font-medium text-slate-600">
                    {{ currentPageIndex }} / {{ pageCount }}
                  </span>
                  <button
                    type="button"
                    data-testid="page-next"
                    class="grid h-8 w-8 place-items-center rounded-r-lg text-slate-500 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-30"
                    :disabled="currentPageIndex >= pageCount"
                    aria-label="Следующая страница"
                    @click="goToPage(currentPage + 1)"
                  >
                    <ChevronRight :size="16" />
                  </button>
                </div>

                <div class="flex items-center rounded-lg border border-slate-200 bg-white">
                  <button
                    type="button"
                    class="grid h-8 w-8 place-items-center rounded-l-lg text-slate-500 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-30"
                    :disabled="rotatingPage || !currentImage"
                    aria-label="Повернуть страницу против часовой стрелки"
                    title="Повернуть страницу против часовой стрелки"
                    @click="rotateCurrentPage(-1)"
                  >
                    <RotateCcw :size="15" />
                  </button>
                  <button
                    type="button"
                    class="grid h-8 w-8 place-items-center rounded-r-lg text-slate-500 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-30"
                    :disabled="rotatingPage || !currentImage"
                    aria-label="Повернуть страницу по часовой стрелке"
                    title="Повернуть страницу по часовой стрелке"
                    @click="rotateCurrentPage(1)"
                  >
                    <RotateCw :size="15" />
                  </button>
                </div>

                <button
                  type="button"
                  data-testid="refresh-analysis"
                  class="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                  :disabled="loading || !lastFile"
                  title="Повторить анализ с текущим справочником"
                  @click="reanalyze"
                >
                  <RefreshCw :size="15" :class="loading ? 'animate-spin' : ''" />
                  Обновить
                </button>

                <button
                  type="button"
                  data-testid="open-text"
                  class="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
                  @click="textOpen = true"
                >
                  <FileText :size="15" />
                  Текст
                </button>

                <button
                  type="button"
                  data-testid="download-txt"
                  class="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
                  @click="downloadTxt"
                >
                  <Download :size="15" />
                  Скачать TXT
                </button>

                <button
                  type="button"
                  data-testid="manual-toggle"
                  class="inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition"
                  :class="
                    manualMode
                      ? 'border-indigo-600 bg-indigo-600 text-white shadow-sm'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                  "
                  @click="manualMode = !manualMode; hoveredId = null"
                >
                  <SquareDashed :size="15" />
                  {{ manualMode ? 'Выделение включено' : 'Выделить вручную' }}
                </button>
              </div>
            </div>

            <DocumentViewer
              v-if="currentImage"
              :image-src="currentImage"
              :entities="currentPageEntities"
              :hovered-id="hoveredId"
              :manual-mode="manualMode"
              @toggle="toggleEntity"
              @hover="hoveredId = $event"
              @create-manual="createManual"
            />

            <div v-else class="flex flex-1 items-center justify-center px-6 py-16 text-center">
              <div>
                <CircleAlert :size="28" class="mx-auto text-amber-500" />
                <p class="mt-3 text-sm font-medium text-slate-700">
                  Страница не отрисована
                </p>
                <p class="mt-1 text-xs text-slate-500">
                  {{ currentPageData?.error || 'Попробуйте открыть другую страницу' }}
                </p>
              </div>
            </div>
          </template>
        </section>

        <aside class="min-w-0">
          <EntitySidebar
            v-if="response"
            :entities="entities"
            :pairs="pairs"
            :current-page="currentPage"
            :page-count="pageCount"
            :exporting="exporting"
            :hovered-id="hoveredId"
            @toggle="toggleEntity"
            @set-entities="setEntities"
            @hover="hoveredId = $event"
            @remove="removeEntity"
            @focus-page="goToPage"
            @export="exportMasked"
          />
          <SidebarIntro v-else />
        </aside>
      </div>
    </main>

    <JsonModal
      :open="jsonOpen"
      :data="workingJson"
      :file-name="fileName"
      @close="jsonOpen = false"
    />

    <DictionaryModal
      :open="dictionaryOpen"
      @close="onDictionaryClose"
      @changed="dictionaryDirty = true"
    />

    <UsersAdminModal
      :open="usersAdminOpen"
      :current-user-id="authUser?.id || ''"
      @close="usersAdminOpen = false"
    />

    <TextModal
      :open="textOpen"
      :pages="pages"
      :file-name="fileName"
      :current-page="currentPage"
      @close="textOpen = false"
    />

    <div
      class="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2"
    >
      <TransitionGroup name="toast">
        <div
          v-for="toast in toasts"
          :key="toast.id"
          class="pointer-events-auto flex items-start gap-2.5 rounded-xl border bg-white p-3 shadow-lg"
          :class="{
            'border-emerald-200': toast.type === 'success',
            'border-rose-200': toast.type === 'error',
            'border-slate-200': toast.type === 'info',
          }"
        >
          <CircleCheck
            v-if="toast.type === 'success'"
            :size="18"
            class="mt-0.5 shrink-0 text-emerald-600"
          />
          <CircleAlert
            v-else-if="toast.type === 'error'"
            :size="18"
            class="mt-0.5 shrink-0 text-rose-600"
          />
          <Info v-else :size="18" class="mt-0.5 shrink-0 text-slate-500" />
          <p class="flex-1 text-[13px] leading-snug text-slate-700">{{ toast.message }}</p>
          <button
            type="button"
            class="grid h-6 w-6 shrink-0 place-items-center rounded-md text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
            aria-label="Закрыть уведомление"
            @click="dismissToast(toast.id)"
          >
            <X :size="14" />
          </button>
        </div>
      </TransitionGroup>
    </div>
  </div>
</template>

<style scoped>
.toast-enter-active,
.toast-leave-active {
  transition: all 0.22s ease;
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateX(16px);
}
</style>
