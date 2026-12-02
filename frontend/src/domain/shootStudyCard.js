import { humanizeLegacyText, scoutStory, shootSummary } from '@/domain/copy'
import { exposureTriangle } from '@/domain/exposure'
import { extractShotTechniqueIds, formatTechniqueLabel } from '@/domain/techniques'

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function escapeMdCell(value) {
  return String(value ?? '—').replace(/\|/g, '\\|').replace(/\r?\n/g, ' ').trim() || '—'
}

function formatShortDate(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return String(iso)
  return date.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}

/**
 * Assemble a deterministic, inspectable Shoot Summary / Study Card from the
 * settled Shoot Record, member Shot views, EXIF telemetry, and optional Journey profile.
 */
export function buildShootStudyCard({
  record = null,
  shoot = null,
  title = '',
  memberViews = [],
  profile = null,
  techniques = [],
  isSampleRecord = false,
  exportedAt = new Date().toISOString(),
} = {}) {
  const receipt = record?.receipt || {}
  const views = (memberViews || []).filter(Boolean)
  const shootTitle =
    title ||
    (shoot?.started_at ? formatShortDate(shoot.started_at) : '') ||
    (record?.settled_at ? formatShortDate(record.settled_at) : '') ||
    'Settled Shoot'

  const shots = views.map((view, index) => {
    const shot = view.shot || {}
    const triangle = exposureTriangle(shot.exif)
    const techniqueLabels = extractShotTechniqueIds(view).map(formatTechniqueLabel)
    return {
      index: index + 1,
      shot_id: shot.id || '',
      filename: shot.filename || `Shot ${index + 1}`,
      captured_at: shot.captured_at || shot.ingested_at || '',
      kept: Boolean(shot.kept_at),
      exposure_summary: triangle.summaryLine || 'No EXIF recorded',
      ev100: triangle.ev100,
      light_band: triangle.lightLabel || '',
      techniques: techniqueLabels,
      keep_title: view.teaching?.keep_title || '',
      notice_title: view.teaching?.notice_title || '',
      try_text: view.teaching?.try_text || '',
    }
  })

  const repeated = (receipt.repeated || []).map(humanizeLegacyText).filter(Boolean)
  const varied = (receipt.varied || []).map(humanizeLegacyText).filter(Boolean)
  const blindSpots = (receipt.blind_spots || []).map(humanizeLegacyText).filter(Boolean)
  const recurring = (techniques || [])
    .filter((item) => item.status === 'recurring')
    .slice(0, 5)
    .map((item) => ({
      id: item.technique_id,
      name: item.name || formatTechniqueLabel(item.technique_id),
      distinct_shoots: item.distinct_shoots || 0,
      corroborated_shots: item.corroborated_shots || item.corroborated || 0,
    }))

  const shotCount = receipt.shot_count ?? (record?.shot_ids?.length || shots.length)
  const unreadableCount = record?.unreadable_shot_ids?.length || 0
  const readableCount = receipt.readable_shot_count ?? Math.max(0, shotCount - unreadableCount)

  return {
    schema_version: 'lenscraft.study_card.v1',
    exported_at: exportedAt,
    source_mode: isSampleRecord ? 'sample' : 'real',
    shoot: {
      shoot_id: record?.shoot_id || shoot?.id || 'shoot',
      revision: Number(record?.revision || shoot?.current_record_revision || 1),
      title: shootTitle,
      started_at: shoot?.started_at || '',
      settled_at: record?.settled_at || '',
      summary: humanizeLegacyText(shootSummary(receipt)),
      shot_count: shotCount,
      readable_shot_count: readableCount,
      scene_count: receipt.scene_count ?? 0,
      keeper_count: shots.filter((item) => item.kept).length || (receipt.keeper_shot_ids?.length || 0),
    },
    findings: {
      repeated,
      varied,
      blind_spots: blindSpots,
    },
    scout: {
      route: record?.scout?.route || 'silence',
      decision_note: isSampleRecord
        ? 'Hand-authored Scout layout (sample fixture).'
        : scoutStory(record?.scout),
    },
    journey_context: profile?.shots || recurring.length
      ? {
          archive_shots: profile?.shots || 0,
          archive_keepers: profile?.keepers || 0,
          archive_scenes: profile?.scenes || 0,
          recurring_techniques: recurring,
        }
      : null,
    shots,
  }
}

export function studyCardFilename(card, ext) {
  const safeId = String(card?.shoot?.shoot_id || 'shoot').replace(/[^a-zA-Z0-9_-]/g, '_')
  const rev = Number(card?.shoot?.revision || 1)
  return `LensCraft-${safeId}-r${rev}-study-card.${ext}`
}

export function serializeStudyCardJson(card) {
  return `${JSON.stringify(card, null, 2)}\n`
}

export function serializeStudyCardMarkdown(card) {
  const lines = [
    `# LensCraft Shoot Study Card — ${card.shoot.title}`,
    '',
    `- **Shoot ID:** \`${card.shoot.shoot_id}\` (rev ${card.shoot.revision})`,
    `- **Mode:** ${card.source_mode === 'sample' ? 'Sample fixture' : 'Verified Shoot Record'}`,
    `- **Exported:** ${formatShortDate(card.exported_at)}`,
    `- **Metrics:** ${card.shoot.shot_count} Shots (${card.shoot.readable_shot_count} readable) · ${card.shoot.scene_count} Scenes · ${card.shoot.keeper_count} Keepers`,
    '',
    '## Shoot Summary',
    card.shoot.summary || 'No summary text recorded.',
    '',
  ]

  const appendList = (heading, items) => {
    if (!items?.length) return
    lines.push(`## ${heading}`)
    for (const item of items) lines.push(`- ${item}`)
    lines.push('')
  }

  appendList('What Stayed', card.findings.repeated)
  appendList('What Varied', card.findings.varied)
  appendList('What This Record Cannot Prove', card.findings.blind_spots)

  lines.push('## Companion Scout Decision')
  lines.push(`- **Route:** \`${card.scout.route}\``)
  lines.push(`- **Note:** ${card.scout.decision_note}`)
  lines.push('')

  if (card.journey_context?.recurring_techniques?.length) {
    lines.push('## Longitudinal Journey Context')
    for (const item of card.journey_context.recurring_techniques) {
      lines.push(`- **${item.name}**: corroborated in ${item.corroborated_shots} Shots across ${item.distinct_shoots} Shoots`)
    }
    lines.push('')
  }

  if (card.shots.length) {
    lines.push('## Shots Breakdown')
    lines.push('| # | File | Keeper | Exposure & EXIF | EV100 | Techniques | Keep / Move |')
    lines.push('| --- | --- | --- | --- | --- | --- | --- |')
    for (const shot of card.shots) {
      const notes = [shot.keep_title, shot.try_text].filter(Boolean).join(' -> ')
      lines.push(
        `| ${shot.index} | ${escapeMdCell(shot.filename)} | ${shot.kept ? 'Keeper' : '—'} | ${escapeMdCell(shot.exposure_summary)} | ${shot.ev100 ?? '—'} | ${escapeMdCell(shot.techniques.join(', '))} | ${escapeMdCell(notes)} |`,
      )
    }
    lines.push('')
  }

  return `${lines.join('\n').trim()}\n`
}

export function serializeStudyCardHtml(card) {
  const listHtml = (title, items) => {
    if (!items?.length) return ''
    return `<section class="card"><h2>${escapeHtml(title)}</h2><ul>${items
      .map((item) => `<li>${escapeHtml(item)}</li>`)
      .join('')}</ul></section>`
  }

  const shotsHtml = card.shots.length
    ? `<section class="card"><h2>Shots Breakdown</h2><table><thead><tr><th>#</th><th>File</th><th>Status</th><th>Exposure &amp; EXIF</th><th>Techniques</th><th>Teaching Note</th></tr></thead><tbody>${card.shots
        .map((shot) => {
          const notes = [shot.keep_title, shot.try_text].filter(Boolean).join(' -> ') || '—'
          return `<tr><td>${shot.index}</td><td>${escapeHtml(shot.filename)}</td><td>${
            shot.kept ? '<span class="badge">Keeper</span>' : '—'
          }</td><td>${escapeHtml(shot.exposure_summary)}${
            shot.ev100 !== null ? ` <small>(EV ${escapeHtml(shot.ev100)})</small>` : ''
          }</td><td>${escapeHtml(shot.techniques.join(', ') || '—')}</td><td>${escapeHtml(notes)}</td></tr>`
        })
        .join('')}</tbody></table></section>`
    : ''

  const journeyHtml = card.journey_context?.recurring_techniques?.length
    ? `<section class="card"><h2>Longitudinal Recurring Techniques</h2><ul>${card.journey_context.recurring_techniques
        .map(
          (item) =>
            `<li><strong>${escapeHtml(item.name)}</strong> — ${escapeHtml(item.corroborated_shots)} corroborated Shots across ${escapeHtml(item.distinct_shoots)} Shoots</li>`,
        )
        .join('')}</ul></section>`
    : ''

  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>LensCraft Study Card — ${escapeHtml(card.shoot.title)}</title>
<style>
  :root { color-scheme: dark light; }
  body { font-family: system-ui, -apple-system, Segoe UI, sans-serif; margin: 0; padding: 32px 20px; background: #0b0b0d; color: #f5f0e7; line-height: 1.55; }
  .wrap { max-width: 880px; margin: 0 auto; display: grid; gap: 18px; }
  .card { background: #151519; border: 1px solid #29282e; border-radius: 16px; padding: 20px; }
  .eyebrow { font-size: 11px; letter-spacing: .12em; text-transform: uppercase; color: #f0b429; font-weight: 700; margin: 0 0 6px; }
  h1 { margin: 0 0 8px; font-size: 26px; }
  h2 { margin: 0 0 10px; font-size: 15px; text-transform: uppercase; letter-spacing: .08em; color: #aaa59c; }
  .stats { display: flex; flex-wrap: wrap; gap: 18px; font-size: 13px; color: #d6d1c8; margin-top: 12px; }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 999px; background: rgba(240,180,41,.16); color: #f0b429; font-size: 11px; font-weight: 600; }
  ul { margin: 0; padding-left: 18px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { border-top: 1px solid #29282e; padding: 9px 8px; text-align: left; vertical-align: top; }
  th { color: #aaa59c; font-weight: 600; font-size: 11px; text-transform: uppercase; }
  @media print { body { background: #fff; color: #111; } .card { background: #fff; border-color: #ddd; } }
</style>
</head>
<body>
<main class="wrap">
  <header class="card">
    <p class="eyebrow">LensCraft · Shoot Study Card (${escapeHtml(card.source_mode)})</p>
    <h1>${escapeHtml(card.shoot.title)}</h1>
    <p>${escapeHtml(card.shoot.summary)}</p>
    <div class="stats">
      <span><strong>${escapeHtml(card.shoot.shot_count)}</strong> Shots (${escapeHtml(card.shoot.readable_shot_count)} readable)</span>
      <span><strong>${escapeHtml(card.shoot.scene_count)}</strong> Scenes</span>
      <span><strong>${escapeHtml(card.shoot.keeper_count)}</strong> Keepers</span>
      <span>Revision <strong>${escapeHtml(card.shoot.revision)}</strong></span>
    </div>
  </header>
  ${listHtml('What Stayed', card.findings.repeated)}
  ${listHtml('What Varied', card.findings.varied)}
  ${listHtml('What This Record Cannot Prove', card.findings.blind_spots)}
  <section class="card"><h2>Companion Scout</h2><p>${escapeHtml(card.scout.decision_note)}</p></section>
  ${journeyHtml}
  ${shotsHtml}
</main>
</body>
</html>
`
}
