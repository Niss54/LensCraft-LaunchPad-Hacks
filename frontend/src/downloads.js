export function storyPageFilename(draftId, index) {
  const id = String(draftId || 'story').replace(/[^a-zA-Z0-9_-]/g, '_')
  return `LensCraft-${id}-${String(index + 1).padStart(2, '0')}.jpg`
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.hidden = true
  document.body.appendChild(link)
  try {
    link.click()
  } finally {
    link.remove()
    // Keep the bytes available while the browser hands the request to its downloader.
    setTimeout(() => URL.revokeObjectURL(url), 30000)
  }
  return filename
}

export function downloadText(content, mimeType, filename) {
  const blob = new Blob([content], { type: `${mimeType};charset=utf-8` })
  return downloadBlob(blob, filename)
}

/** Request separate downloads. The browser, not the app, decides whether to save them. */
export async function downloadImages(images) {
  for (const [index, { blob, filename }] of images.entries()) {
    downloadBlob(blob, filename)
    if (index < images.length - 1) {
      await new Promise((resolve) => setTimeout(resolve, 200))
    }
  }
  return images.length
}
