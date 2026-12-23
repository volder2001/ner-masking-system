<script setup lang="ts">
import { Check, Copy, X } from '@lucide/vue'
import { computed, ref } from 'vue'

const props = defineProps<{
  open: boolean
  data: unknown
  fileName?: string | null
}>()

const emit = defineEmits<{
  close: []
}>()

const copied = ref(false)

const json = computed(() => (props.data ? JSON.stringify(props.data, null, 2) : ''))

async function copy() {
  try {
    await navigator.clipboard.writeText(json.value)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 1500)
  } catch {
    copied.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="open"
        class="fixed inset-0 z-50 flex items-center justify-center p-4"
        role="dialog"
        aria-modal="true"
      >
        <div
          class="absolute inset-0 bg-slate-900/50 backdrop-blur-sm"
          @click="emit('close')"
        ></div>

        <div
          class="relative flex max-h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl"
        >
          <div class="flex items-center gap-3 border-b border-slate-100 px-5 py-4">
            <div class="min-w-0">
              <h3 class="text-sm font-semibold text-slate-900">
                Результат анализа (NER JSON)
              </h3>
              <p v-if="fileName" class="truncate text-[11px] text-slate-500">
                {{ fileName }}
              </p>
            </div>
            <div class="ml-auto flex items-center gap-2">
              <button
                type="button"
                class="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
                @click="copy"
              >
                <Check v-if="copied" :size="14" class="text-emerald-600" />
                <Copy v-else :size="14" />
                {{ copied ? 'Скопировано' : 'Копировать' }}
              </button>
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
                aria-label="Закрыть"
                @click="emit('close')"
              >
                <X :size="18" />
              </button>
            </div>
          </div>

          <pre
            class="scrollbar-thin flex-1 overflow-auto bg-slate-950 p-5 text-[12.5px] leading-relaxed text-slate-200"
          >{{ json }}</pre>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.18s ease;
}

.modal-enter-active > div:last-child,
.modal-leave-active > div:last-child {
  transition: transform 0.18s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-from > div:last-child,
.modal-leave-to > div:last-child {
  transform: translateY(8px) scale(0.98);
}
</style>
