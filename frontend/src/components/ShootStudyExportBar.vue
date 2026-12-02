<script>
import {
  buildShootStudyCard,
  serializeStudyCardHtml,
  serializeStudyCardJson,
  serializeStudyCardMarkdown,
  studyCardFilename,
} from '@/domain/shootStudyCard'
import { downloadText } from '@/downloads'

const EXPORT_FORMATS = [
  {
    id: 'json',
    label: 'Export JSON',
    ext: 'json',
    mime: 'application/json',
    serialize: serializeStudyCardJson,
  },
  {
    id: 'markdown',
    label: 'Export Markdown',
    ext: 'md',
    mime: 'text/markdown',
    serialize: serializeStudyCardMarkdown,
  },
  {
    id: 'html',
    label: 'Study Card (HTML)',
    ext: 'html',
    mime: 'text/html',
    serialize: serializeStudyCardHtml,
  },
]

export default {
  name: 'ShootStudyExportBar',
  props: {
    record: { type: Object, required: true },
    shoot: { type: Object, default: null },
    title: { type: String, default: '' },
    memberViews: { type: Array, default: () => [] },
    profile: { type: Object, default: null },
    techniques: { type: Array, default: () => [] },
    isSampleRecord: { type: Boolean, default: false },
    compact: { type: Boolean, default: false },
  },
  data() {
    return {
      formats: EXPORT_FORMATS,
      previewOpen: false,
      exportNotice: '',
    }
  },
  computed: {
    studyCard() {
      return buildShootStudyCard({
        record: this.record,
        shoot: this.shoot,
        title: this.title,
        memberViews: this.memberViews,
        profile: this.profile,
        techniques: this.techniques,
        isSampleRecord: this.isSampleRecord,
      })
    },
    markdownPreview() {
      return serializeStudyCardMarkdown(this.studyCard)
    },
  },
  methods: {
    exportAs(format) {
      const filename = studyCardFilename(this.studyCard, format.ext)
      const content = format.serialize(this.studyCard)
      downloadText(content, format.mime, filename)
      this.exportNotice = `Downloaded ${filename}`
    },
  },
}
</script>

<template>
  <section
    data-study-export-bar="true"
    :class="compact ? 'mt-5 border-t border-edge pt-4' : 'mt-5 rounded-2xl border border-edge bg-panel-2/50 p-4'"
  >
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <p class="eyebrow text-accent">Shoot Summary · Study Card</p>
        <p class="mt-1 t-meta">
          Save this Shoot's metrics, Scout decision, EXIF telemetry, and Technique notes offline.
        </p>
      </div>
      <button
        type="button"
        data-toggle-study-preview
        :aria-expanded="previewOpen"
        class="tap-target text-[12px] text-accent hover:text-paper"
        @click="previewOpen = !previewOpen"
      >
        {{ previewOpen ? 'Hide study preview' : 'Preview study card' }}
      </button>
    </div>

    <div class="mt-3 flex flex-wrap gap-2">
      <button
        v-for="fmt in formats"
        :key="fmt.id"
        type="button"
        :data-export-study="fmt.id"
        class="btn-quiet px-3.5 text-[12px]"
        @click="exportAs(fmt)"
      >
        {{ fmt.label }}
      </button>
    </div>

    <p v-if="exportNotice" data-export-notice role="status" class="mt-2.5 t-meta text-accent">
      {{ exportNotice }}
    </p>

    <pre
      v-if="previewOpen"
      data-study-preview
      class="mt-3 max-h-64 overflow-auto rounded-xl border border-edge bg-ink/85 p-3 t-num text-[11px] leading-5 text-neutral-200 whitespace-pre-wrap"
    >{{ markdownPreview }}</pre>
  </section>
</template>
