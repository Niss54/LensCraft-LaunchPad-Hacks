<script>
import { mapState } from 'pinia'

import { isHybridConfigured, probeEdgeHybridAvailability } from '@/firebase'
import { useShootsStore } from '@/stores/shoots'

/** Compact front-page visibility of Firebase AI Logic (edge + App Check fallback). */
export default {
  name: 'HybridEngineStrip',
  data() {
    return {
      edgeDetail: '',
      edgeReady: false,
    }
  },
  computed: {
    ...mapState(useShootsStore, ['shots', 'hybridReads', 'me', 'accountReady']),
    hybridConfigured() {
      return isHybridConfigured()
    },
    isSampleRecord() {
      return this.me?.record_mode === 'sample'
    },
    quickReadStats() {
      let onDevice = 0
      let inCloud = 0
      for (const view of this.shots) {
        const source =
          view.quick_read?.inference_source ||
          this.hybridReads[view.shot?.id]?.quick_read?.inference_source ||
          ''
        if (source === 'on_device') onDevice += 1
        else if (source === 'in_cloud') inCloud += 1
      }
      return { onDevice, inCloud, total: onDevice + inCloud }
    },
  },
  async mounted() {
    if (!this.hybridConfigured || this.isSampleRecord) return
    const probe = await probeEdgeHybridAvailability()
    this.edgeReady = Boolean(probe?.edgeReady)
    this.edgeDetail = probe?.detail || ''
  },
}
</script>

<template>
  <section
    v-if="accountReady && hybridConfigured && !isSampleRecord"
    data-hybrid-strip="true"
    class="page-shell mt-5"
  >
    <div class="rounded-2xl border border-edge bg-panel px-4 py-3 sm:px-5">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <span class="h-2 w-2 shrink-0 rounded-full" :class="edgeReady ? 'bg-accent' : 'bg-edge-strong'" />
          <p class="eyebrow text-accent">Firebase AI Logic · PREFER_ON_DEVICE</p>
        </div>
        <span class="t-meta">App Check integration · enforcement managed in Firebase</span>
      </div>
      <div class="mt-1.5 flex flex-wrap items-center justify-between gap-2">
        <p v-if="edgeDetail" class="t-meta text-neutral-300">{{ edgeDetail }}</p>
        <p v-if="quickReadStats.total" class="t-meta">
          {{ quickReadStats.onDevice }} On-device Nano · {{ quickReadStats.inCloud }} Cloud Gemini
        </p>
      </div>
    </div>
  </section>
</template>
