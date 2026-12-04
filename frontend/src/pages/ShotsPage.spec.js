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
    expect(wrapper.text()).toContain('App Check integration · enforcement managed in Firebase')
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

  it('filters Shots across Shoot and date groups by detected Technique and resets cleanly', async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/shots', name: 'shots', component: ShotsPage },
        { path: '/shots/:shotId', name: 'shot', component: EmptyPage },
        { path: '/shoots/:shootId/records/:revision', name: 'shoot-record', component: EmptyPage },
      ],
    })
    await router.push('/shots')
    await router.isReady()

    const store = useShootsStore()
    store.me = { id: 'photographer', record_mode: 'real' }
    store.mobile = {
      latest_shoot: {
        id: 'shoot-1',
        status: 'settled',
        current_record_revision: 1,
        started_at: '2026-11-30T10:00:00Z',
        ordered_shot_ids: ['s1', 's2'],
      },
      latest_shoot_record: {
        shoot_id: 'shoot-1',
        revision: 1,
      },
    }
    store.shots = [
      {
        shot: { id: 's1', filename: 'street_thirds.jpg', kind: 'photo', status: 'analyzed', ingested_at: '2026-11-30T10:00:00Z', blobs: { thumb: 't1.jpg' } },
        analysis: { techniques: [{ technique_id: 'rule_of_thirds' }, { technique_id: 'backlight' }] },
      },
      {
        shot: { id: 's2', filename: 'alley_negative.jpg', kind: 'photo', status: 'analyzed', ingested_at: '2026-11-30T09:55:00Z', blobs: { thumb: 't2.jpg' } },
        analysis: { techniques: [{ technique_id: 'negative_space' }] },
      },
      {
        shot: { id: 's3', filename: 'earlier_thirds.jpg', kind: 'photo', status: 'analyzed', ingested_at: '2026-11-28T11:00:00Z', blobs: { thumb: 't3.jpg' } },
        analysis: { techniques: [] },
        quick_read: { inference_source: 'on_device', techniques: ['rule_of_thirds'] },
      },
    ]

    const wrapper = mount(ShotsPage, { global: { plugins: [pinia, router] } })
    const filterBar = wrapper.get('[data-technique-filter-bar="true"]')
    expect(filterBar.text()).toContain('All Shots · 3')
    expect(filterBar.text()).toContain('Rule of thirds · 2')
    expect(filterBar.text()).toContain('Negative space · 1')
    expect(filterBar.text()).toContain('Backlight · 1')
    expect(wrapper.findAll('a[href^="/shots/"]')).toHaveLength(3)

    await filterBar.get('[data-technique-filter="negative_space"]').trigger('click')
    expect(filterBar.get('[data-technique-filter="negative_space"]').attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('[data-filter-status]').text()).toContain('Showing 1 of 3 · Negative space')
    const filteredLinks = wrapper.findAll('a[href^="/shots/"]')
    expect(filteredLinks).toHaveLength(1)
    expect(filteredLinks[0].attributes('href')).toBe('/shots/s2')

    await filterBar.get('[data-technique-filter="rule_of_thirds"]').trigger('click')
    expect(wrapper.get('[data-filter-status]').text()).toContain('Showing 2 of 3 · Rule of thirds')
    expect(wrapper.findAll('a[href^="/shots/"]').map((el) => el.attributes('href'))).toEqual(['/shots/s1', '/shots/s3'])

    await filterBar.get('[data-technique-filter="all"]').trigger('click')
    expect(wrapper.findAll('a[href^="/shots/"]')).toHaveLength(3)
    expect(wrapper.find('[data-filter-status]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('collapses overflow technique filter pills cleanly behind +N more toggle', async () => {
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
        shot: { id: 's-many', filename: 'many.jpg', kind: 'photo', status: 'analyzed', ingested_at: '2026-11-30T10:00:00Z', blobs: { thumb: 't1.jpg' } },
        analysis: {
          techniques: [
            'rule_of_thirds', 'leading_lines', 'negative_space', 'symmetry', 'reflections',
            'layering', 'silhouette', 'minimalism', 'backlight', 'warm_cool',
          ].map((id) => ({ technique_id: id })),
        },
      },
    ]

    const wrapper = mount(ShotsPage, { global: { plugins: [pinia, router] } })
    const toggle = wrapper.get('[data-toggle-techniques="true"]')
    expect(toggle.text()).toBe('+ 2 more')
    expect(wrapper.findAll('[data-technique-filter]')).toHaveLength(9) // All + 8 top

    await toggle.trigger('click')
    expect(toggle.text()).toBe('Show fewer')
    expect(wrapper.findAll('[data-technique-filter]')).toHaveLength(11) // All + 10
    wrapper.unmount()
  })
})
