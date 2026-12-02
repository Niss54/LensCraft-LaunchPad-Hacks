import { describe, expect, it } from 'vitest'

import {
  collectTechniqueFilters,
  extractShotTechniqueIds,
  formatTechniqueLabel,
} from '@/domain/techniques'

describe('technique filter helpers', () => {
  it('formats snake_case technique identifiers into readable labels', () => {
    expect(formatTechniqueLabel('rule_of_thirds')).toBe('Rule of thirds')
    expect(formatTechniqueLabel('leading_lines')).toBe('Leading lines')
    expect(formatTechniqueLabel('')).toBe('')
  })

  it('deduplicates detected techniques across deep analysis and Quick Read', () => {
    const ids = extractShotTechniqueIds(
      {
        shot: { id: 's1' },
        analysis: {
          techniques: [{ technique_id: 'negative_space' }, { technique_id: 'backlight' }],
        },
        quick_read: { techniques: ['backlight', 'framing'] },
      },
      { techniques: ['framing', 'silhouette'] },
    )
    expect(ids).toEqual(['negative_space', 'backlight', 'framing', 'silhouette'])
  })

  it('aggregates and sorts technique counts across shots', () => {
    const filters = collectTechniqueFilters(
      [
        {
          shot: { id: 's1' },
          analysis: { techniques: [{ technique_id: 'rule_of_thirds' }, { technique_id: 'backlight' }] },
        },
        {
          shot: { id: 's2' },
          analysis: { techniques: [{ technique_id: 'rule_of_thirds' }] },
        },
        {
          shot: { id: 's3' },
          analysis: { techniques: [] },
        },
      ],
      { s3: { quick_read: { techniques: ['leading_lines'] } } },
    )
    expect(filters).toEqual([
      { id: 'rule_of_thirds', label: 'Rule of thirds', count: 2 },
      { id: 'backlight', label: 'Backlight', count: 1 },
      { id: 'leading_lines', label: 'Leading lines', count: 1 },
    ])
  })
})
