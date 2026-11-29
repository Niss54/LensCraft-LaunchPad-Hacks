import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import HybridEngineStrip from '@/components/HybridEngineStrip.vue'
import ShotsPage from '@/pages/ShotsPage.vue'
import { useShootsStore } from '@/stores/shoots'

const EmptyPage = { template: '<div />' }

describe('Hybrid visibility across Shots and Now', () => {
  let pinia

  beforeEach(() => {
    pinia = createPinia()
    setActivePinia(pinia)
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllEnvs()
  })

  it('renders Quick Read source badges and fallback prompt cleanly on ShotsPage cards', async () => {
    vi.stubEnv('VITE_FIREBASE_API_KEY', 'test-api-key')
    vi.stubEnv('VITE_FIREBASE_PROJECT_ID', 'lenscraft-test')
    vi.stubEnv('VITE_FIREBASE_APP_ID', '1:123:web:abc')

    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/shots', name: 'shots', component: ShotsPage },
        { path: '/shots/:shotId', name: 'shot', component: EmptyPage },
      ],
    })
    await router.push('/shots')
    await router.isReady()

    const store = useShootsStore()
    store.me = { id: 'photographer', record_mode: 'real' }
    store.shots = [
      {
        shot: { id: 's-nano', filename: 'nano.jpg', kind: 'photo', status: 'analyzed', ingested_at: '2026-11-30T10:00:00Z', blobs: { thumb: 't1.jpg' } },
        analysis: { techniques: [] },
        quick_read: { inference_source: 'on_device', model: 'gemini-nano' },
      },
      {
        shot: { id: 's-cloud', filename: 'cloud.jpg', kind: 'photo', status: 'analyzed', ingested_at: '2026-11-30T09:00:00Z', blobs: { thumb: 't2.jpg' } },
        analysis: { techniques: [] },
        quick_read: { inference_source: 'in_cloud', model: 'gemini-3-flash-preview' },
      },
      {
        shot: { id: 's-pending', filename: 'pending.jpg', kind: 'photo', status: 'analyzed', ingested_at: '2026-11-30T08:00:00Z', blobs: { thumb: 't3.jpg' } },
        analysis: { techniques: [] },
      },
    ]

    const wrapper = mount(ShotsPage, { global: { plugins: [pinia, router] } })
    expect(wrapper.text()).toContain('Quick Read: Nano')
    expect(wrapper.text()).toContain('Quick Read: Cloud')
    expect(wrapper.text()).toContain('Tap for Hybrid Read')
  })

  it('renders HybridEngineStrip telemetry on Now when Firebase config is present', async () => {
    vi.stubEnv('VITE_FIREBASE_API_KEY', 'test-api-key')
    vi.stubEnv('VITE_FIREBASE_PROJECT_ID', 'lenscraft-test')
    vi.stubEnv('VITE_FIREBASE_APP_ID', '1:123:web:abc')

    const store = useShootsStore()
    store.me = { id: 'photographer', record_mode: 'real' }
    store.shots = [
      { shot: { id: 's1' }, quick_read: { inference_source: 'on_device' } },
      { shot: { id: 's2' }, quick_read: { inference_source: 'in_cloud' } },
    ]
    const wrapper = mount(HybridEngineStrip, { global: { plugins: [pinia] } })
    expect(wrapper.find('[data-hybrid-strip="true"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Firebase AI Logic · PREFER_ON_DEVICE')
    expect(wrapper.text()).toContain('App Check: reCAPTCHA Enterprise Enforced')
    expect(wrapper.text()).toContain('1 On-device Nano · 1 Cloud Gemini')
  })

  it('only auto-triggers Quick Read for the photographer own image uploads', async () => {
    vi.stubEnv('VITE_FIREBASE_API_KEY', 'test-api-key')
    vi.stubEnv('VITE_FIREBASE_PROJECT_ID', 'lenscraft-test')
    vi.stubEnv('VITE_FIREBASE_APP_ID', '1:123:web:abc')

    const store = useShootsStore()
    const runSpy = vi.spyOn(store, 'runQuickRead').mockResolvedValue({})
    const img = new File(['abc'], 'street.jpg', { type: 'image/jpeg' })
    const vid = new File(['abc'], 'clip.mp4', { type: 'video/mp4' })

    store.maybeAutoQuickRead({ shot_id: 'shot-1' }, img, 'inspiration')
    store.maybeAutoQuickRead({ shot_id: 'shot-2' }, vid, 'mine')
    expect(runSpy).not.toHaveBeenCalled()

    store.maybeAutoQuickRead({ shot_id: 'shot-3' }, img, 'mine')
    expect(runSpy).toHaveBeenCalledTimes(1)
    expect(runSpy).toHaveBeenCalledWith('shot-3', img)
  })
})
