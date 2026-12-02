/**
 * Helpers for normalizing and counting detected photography Techniques across
 * deep multi-agent analysis and Firebase AI Logic Quick Reads.
 */

export function formatTechniqueLabel(techniqueId) {
  const clean = String(techniqueId || '').trim()
  if (!clean) return ''
  const spaced = clean.replace(/_/g, ' ')
  return spaced.charAt(0).toUpperCase() + spaced.slice(1)
}

export function extractShotTechniqueIds(shotView, extraQuickRead = null) {
  const seen = new Set()
  const ordered = []

  const add = (raw) => {
    const id = String(typeof raw === 'string' ? raw : raw?.technique_id || '').trim()
    if (!id || seen.has(id)) return
    seen.add(id)
    ordered.push(id)
  }

  for (const item of shotView?.analysis?.techniques || []) add(item)
  for (const id of shotView?.quick_read?.techniques || []) add(id)
  for (const id of extraQuickRead?.techniques || []) add(id)
  return ordered
}

export function collectTechniqueFilters(shots, hybridReads = {}) {
  const counts = new Map()
  for (const view of shots || []) {
    const ids = extractShotTechniqueIds(view, hybridReads[view?.shot?.id]?.quick_read)
    for (const id of ids) {
      counts.set(id, (counts.get(id) || 0) + 1)
    }
  }
  return [...counts.entries()]
    .map(([id, count]) => ({
      id,
      label: formatTechniqueLabel(id),
      count,
    }))
    .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label))
}
