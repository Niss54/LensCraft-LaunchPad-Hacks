<script>
import { exposureTriangle } from '@/domain/exposure'

const TRIANGLE_VERTICES = {
  aperture: { x: 110, y: 18 },
  shutter: { x: 28, y: 132 },
  iso: { x: 192, y: 132 },
}
const CENTROID = { x: 110, y: 94 }

export default {
  name: 'ExposureTriangle',
  props: {
    exif: { type: Object, default: null },
    video: { type: Object, default: null },
  },
  data() {
    return {
      selectedAxisId: 'aperture',
    }
  },
  computed: {
    triangle() {
      return exposureTriangle(this.exif)
    },
    shown() {
      return this.triangle.hasAny
    },
    polygonPoints() {
      return this.triangle.axes
        .map((axis) => {
          const vertex = TRIANGLE_VERTICES[axis.id]
          const r = axis.recorded ? Math.max(0.18, axis.ratio) : 0.12
          const x = CENTROID.x + (vertex.x - CENTROID.x) * r
          const y = CENTROID.y + (vertex.y - CENTROID.y) * r
          return `${x.toFixed(1)},${y.toFixed(1)}`
        })
        .join(' ')
    },
    axisPoints() {
      return this.triangle.axes.map((axis) => {
        const vertex = TRIANGLE_VERTICES[axis.id]
        const r = axis.recorded ? Math.max(0.18, axis.ratio) : 0.12
        return {
          id: axis.id,
          label: axis.label,
          recorded: axis.recorded,
          vx: vertex.x,
          vy: vertex.y,
          px: CENTROID.x + (vertex.x - CENTROID.x) * r,
          py: CENTROID.y + (vertex.y - CENTROID.y) * r,
        }
      })
    },
    activeAxis() {
      return (
        this.triangle.axes.find((axis) => axis.id === this.selectedAxisId) ||
        this.triangle.axes.find((axis) => axis.recorded) ||
        this.triangle.axes[0]
      )
    },
    stopsText() {
      if (this.triangle.stopsFromSunny16 === null) return ''
      const stops = this.triangle.stopsFromSunny16
      if (Math.abs(stops) < 0.2) return 'at sunny-16'
      return `${Math.abs(stops).toFixed(1)} stops ${stops < 0 ? 'below' : 'above'} sunny-16`
    },
  },
  watch: {
    exif: {
      immediate: true,
      handler() {
        const firstRecorded = this.triangle.axes.find((axis) => axis.recorded)
        if (firstRecorded) this.selectedAxisId = firstRecorded.id
      },
    },
  },
  methods: {
    selectAxis(id) {
      this.selectedAxisId = id
    },
  },
}
</script>

<template>
  <section v-if="shown" data-exposure-triangle="true" class="surface p-4 sm:p-5">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="eyebrow">EXIF Exposure Triangle</p>
      <span v-if="triangle.ev100 !== null" class="t-num text-[11px] text-accent">
        EV100 {{ triangle.ev100 }} · {{ triangle.lightLabel }}
      </span>
      <span v-else class="t-meta">Partial EXIF tags</span>
    </div>

    <div class="mt-4 grid gap-4 sm:grid-cols-[180px_minmax(0,1fr)] sm:items-center">
      <div class="mx-auto w-[180px] shrink-0 rounded-xl border border-edge bg-panel-2/60 p-2">
        <svg viewBox="0 0 220 154" class="h-auto w-full" role="img" aria-label="Exposure triangle diagram">
          <polygon
            points="110,18 28,132 192,132"
            fill="none"
            stroke="rgba(255,255,255,0.14)"
            stroke-width="1.5"
          />
          <line x1="110" y1="94" x2="110" y2="18" stroke="rgba(255,255,255,0.08)" stroke-dasharray="3 3" />
          <line x1="110" y1="94" x2="28" y2="132" stroke="rgba(255,255,255,0.08)" stroke-dasharray="3 3" />
          <line x1="110" y1="94" x2="192" y2="132" stroke="rgba(255,255,255,0.08)" stroke-dasharray="3 3" />
          <polygon
            :points="polygonPoints"
            fill="rgba(240,180,41,0.18)"
            stroke="#f0b429"
            stroke-width="2"
            stroke-linejoin="round"
          />
          <circle
            v-for="pt in axisPoints"
            :key="pt.id"
            :cx="pt.px"
            :cy="pt.py"
            :r="selectedAxisId === pt.id ? 5 : 3.5"
            :fill="pt.recorded ? '#f0b429' : '#6b7280'"
          />
          <text x="110" y="11" text-anchor="middle" fill="#aaa59c" font-size="9">APERTURE</text>
          <text x="24" y="148" text-anchor="start" fill="#aaa59c" font-size="9">SHUTTER</text>
          <text x="196" y="148" text-anchor="end" fill="#aaa59c" font-size="9">ISO</text>
        </svg>
      </div>

      <div class="grid grid-cols-3 gap-2">
        <button
          v-for="axis in triangle.axes"
          :key="axis.id"
          type="button"
          :data-exposure-axis="axis.id"
          :aria-pressed="selectedAxisId === axis.id"
          class="rounded-xl border px-3 py-2.5 text-left transition"
          :class="selectedAxisId === axis.id
            ? 'border-accent/65 bg-accent/10 text-paper'
            : 'border-edge bg-panel-2/50 text-neutral-300 hover:border-edge-strong'"
          @click="selectAxis(axis.id)"
        >
          <span class="block text-[10px] font-semibold tracking-[0.12em] text-muted uppercase">{{ axis.label }}</span>
          <span class="mt-1 block t-num text-[14px] font-semibold" :class="axis.recorded ? 'text-paper' : 'text-muted'">
            {{ axis.valueText }}
          </span>
        </button>
      </div>
    </div>

    <div v-if="activeAxis" class="mt-3 rounded-xl border border-edge bg-panel-2/40 px-3.5 py-2.5">
      <p data-exposure-detail class="text-[12px] leading-5 text-neutral-200">{{ activeAxis.explanation }}</p>
      <div class="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 t-meta">
        <span v-if="triangle.handheld" :class="triangle.handheld.ok === false ? 'text-bad' : 'text-neutral-300'">
          {{ triangle.handheld.label }}
        </span>
        <span v-if="stopsText">{{ stopsText }}</span>
        <span v-if="triangle.cameraModel">{{ triangle.cameraModel }}</span>
        <span v-if="video">{{ video.width }}×{{ video.height }} · {{ video.fps }} fps</span>
      </div>
    </div>
  </section>
</template>
