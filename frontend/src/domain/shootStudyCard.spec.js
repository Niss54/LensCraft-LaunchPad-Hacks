import { describe, expect, it } from 'vitest'

import {
  buildShootStudyCard,
  serializeStudyCardHtml,
  serializeStudyCardJson,
  serializeStudyCardMarkdown,
  studyCardFilename,
} from '@/domain/shootStudyCard'

describe('shoot study card export builder and serializers', () => {
  const sampleInput = {
    record: {
      shoot_id: 'shoot-42',
      revision: 3,
      settled_at: '2026-11-30T15:00:00Z',
      shot_ids: ['shot-1', 'shot-2'],
      unreadable_shot_ids: [],
      receipt: {
        shot_count: 2,
        readable_shot_count: 2,
        scene_count: 1,
        keeper_shot_ids: ['shot-1'],
        repeated: ['Framing stayed consistent around the lower third.'],
        varied: ['Light shifted from open shade to late sun.'],
        blind_spots: ['Only two frames were recorded in this outing.'],
        summary: 'Two frames read across one street scene.',
      },
      scout: { route: 'explore' },
    },
    shoot: { id: 'shoot-42', started_at: '2026-11-30T14:20:00Z' },
    title: 'Sunday, Nov 30',
    memberViews: [
      {
        shot: {
          id: 'shot-1',
          filename: 'alley_<script>alert(1)</script>.jpg',
          kept_at: '2026-11-30T15:05:00Z',
          exif: { f_number: 2.0, exposure_time_s: 1 / 250, iso: 100, focal_length_35mm: 28 },
        },
        analysis: { techniques: [{ technique_id: 'rule_of_thirds' }] },
        teaching: { keep_title: 'Clean subject separation', try_text: 'Step half a meter left.' },
      },
      {
        shot: { id: 'shot-2', filename: 'corner.jpg', exif: {} },
        analysis: { techniques: [] },
        teaching: {},
      },
    ],
    profile: { shots: 14, keepers: 4, scenes: 5 },
    techniques: [
      { technique_id: 'rule_of_thirds', name: 'Rule of thirds', status: 'recurring', distinct_shoots: 3, corroborated_shots: 6 },
    ],
    isSampleRecord: false,
    exportedAt: '2026-12-02T16:00:00Z',
  }

  it('assembles complete Study Card JSON with EXIF telemetry and Journey context', () => {
    const card = buildShootStudyCard(sampleInput)
    expect(studyCardFilename(card, 'md')).toBe('LensCraft-shoot-42-r3-study-card.md')
    expect(card.schema_version).toBe('lenscraft.study_card.v1')
    expect(card.shoot.keeper_count).toBe(1)
    expect(card.shots[0].exposure_summary).toBe('f/2 · 1/250 s · ISO 100 · 28 mm')
    expect(card.shots[0].ev100).toBe(10)
    expect(card.shots[0].techniques).toEqual(['Rule of thirds'])
    expect(card.shots[1].exposure_summary).toBe('No EXIF recorded')
    expect(card.journey_context.recurring_techniques).toHaveLength(1)

    const parsed = JSON.parse(serializeStudyCardJson(card))
    expect(parsed.shoot.shoot_id).toBe('shoot-42')
    expect(parsed.shots).toHaveLength(2)
  })

  it('serializes readable Markdown and escapes HTML entities strictly in Study Card HTML', () => {
    const card = buildShootStudyCard(sampleInput)
    const md = serializeStudyCardMarkdown(card)
    expect(md).toContain('# LensCraft Shoot Study Card — Sunday, Nov 30')
    expect(md).toContain('## What Stayed')
    expect(md).toContain('## Shots Breakdown')
    expect(md).toContain('f/2 · 1/250 s · ISO 100 · 28 mm')
    expect(md).toContain('Rule of thirds')

    const html = serializeStudyCardHtml(card)
    expect(html).toContain('<!doctype html>')
    expect(html).not.toContain('<script>alert(1)</script>')
    expect(html).toContain('&lt;script&gt;alert(1)&lt;/script&gt;')
    expect(html).toContain('Longitudinal Recurring Techniques')
  })
})
