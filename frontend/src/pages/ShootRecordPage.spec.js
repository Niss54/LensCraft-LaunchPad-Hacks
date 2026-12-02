import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ShootRecordPage from '@/pages/ShootRecordPage.vue'
import { useShootsStore } from '@/stores/shoots'

let wrapper

describe('ShootRecordPage downloadable Study Card integration', () => {
  let pinia
  let router

  beforeEach(async () => {
    pinia = createPinia()
    setActivePinia(pinia)
    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', name: 'now', component: { template: '<div />' } },
        { path: '/shots/:shotId', name: 'shot', component: { template: '<div />' } },
        { path: '/shoots/:shootId/records/:revision', name: 'shoot-record', component: ShootRecordPage, props: true },
      ],
    })
    await router.push('/shoots/shoot-101/records/2')
    await router.isReady()
  })

  afterEach(() => {
    wrapper?.unmount()
    vi.restoreAllMocks()
  })

  it('exports JSON, Markdown, and HTML Study Cards and toggles inline preview', async () => {
    const store = useShootsStore()
    store.me = { id: 'photographer', record_mode: 'real' }
    store.shots = [
      {
        shot: {
          id: 'shot-1',
          filename: 'alley_01.jpg',
          kept_at: '2026-11-30T15:10:00Z',
          blobs: { thumb: 't1.jpg' },
          exif: { f_number: 2.0, exposure_time_s: 1 / 250, iso: 100, focal_length_35mm: 28 },
        },
        analysis: { techniques: [{ technique_id: 'rule_of_thirds' }] },
        teaching: { keep_title: 'Strong foreground layer', try_text: 'Hold one pace wider.' },
      },
    ]
    store.mobile = {
      latest_shoot: {
        id: 'shoot-101',
        started_at: '2026-11-30T14:00:00Z',
        current_record_revision: 2,
      },
      latest_shoot_record: {
        shoot_id: 'shoot-101',
        revision: 2,
        settled_at: '2026-11-30T16:00:00Z',
        shot_ids: ['shot-1'],
        unreadable_shot_ids: [],
        run_outcomes: { 'shot-1': 'completed' },
        receipt: {
          shot_count: 1,
          readable_shot_count: 1,
          scene_count: 1,
          keeper_shot_ids: ['shot-1'],
          repeated: ['Consistent lower-third anchoring across the lane.'],
          varied: ['Changed viewing distance between steps.'],
          blind_spots: ['Single outing without night comparison.'],
          summary: 'Focused street sequence with clean separation.',
        },
        scout: { route: 'explore' },
      },
    }

    const blobs = []
    vi.spyOn(URL, 'createObjectURL').mockImplementation((blob) => {
      blobs.push(blob)
      return `blob:mock-${blobs.length}`
    })
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    wrapper = mount(ShootRecordPage, {
      props: { shootId: 'shoot-101', revision: 2 },
      global: { plugins: [pinia, router] },
    })

    const bar = wrapper.get('[data-study-export-bar="true"]')
    await bar.get('[data-toggle-study-preview]').trigger('click')
    expect(bar.get('[data-study-preview]').text()).toContain('# LensCraft Shoot Study Card')
    expect(bar.get('[data-study-preview]').text()).toContain('f/2 · 1/250 s · ISO 100 · 28 mm')

    await bar.get('[data-export-study="json"]').trigger('click')
    expect(bar.get('[data-export-notice]').text()).toBe('Downloaded LensCraft-shoot-101-r2-study-card.json')
    expect(blobs[0].type).toContain('application/json')
    const jsonPayload = JSON.parse(await blobs[0].text())
    expect(jsonPayload.shots[0].filename).toBe('alley_01.jpg')
    expect(jsonPayload.shots[0].ev100).toBe(10)

    await bar.get('[data-export-study="markdown"]').trigger('click')
    expect(bar.get('[data-export-notice]').text()).toBe('Downloaded LensCraft-shoot-101-r2-study-card.md')
    expect(await blobs[1].text()).toContain('## What Stayed')

    await bar.get('[data-export-study="html"]').trigger('click')
    expect(bar.get('[data-export-notice]').text()).toBe('Downloaded LensCraft-shoot-101-r2-study-card.html')
    const htmlPayload = await blobs[2].text()
    expect(htmlPayload).toContain('<!doctype html>')
    expect(htmlPayload).toContain('Strong foreground layer')
    expect(clickSpy).toHaveBeenCalledTimes(3)
  })
})
