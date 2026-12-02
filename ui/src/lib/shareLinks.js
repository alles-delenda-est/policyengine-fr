/**
 * Pure helpers for cross-channel sharing links & Supabase feedback page tags.
 */

export function sanitizeHttpUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== 'string') return ''
  try {
    const parsed = new URL(rawUrl.trim())
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return ''
    return parsed.href
  } catch {
    return ''
  }
}

export function buildShareLinks({ url, title = '', text = '' } = {}) {
  const safeUrl = sanitizeHttpUrl(url)
  const encUrl = encodeURIComponent(safeUrl)
  const encTitle = encodeURIComponent(String(title ?? ''))
  const bodyParts = [String(text ?? '').trim(), safeUrl].filter(Boolean)
  const encBody = encodeURIComponent(bodyParts.join('\n\n'))
  const encXText = encodeURIComponent([String(text ?? '').trim(), safeUrl].filter(Boolean).join(' '))

  return {
    url: safeUrl,
    mailtoUrl: safeUrl ? `mailto:?subject=${encTitle}&body=${encBody}` : '',
    linkedinUrl: safeUrl ? `https://www.linkedin.com/sharing/share-offsite/?url=${encUrl}` : '',
    xUrl: safeUrl ? `https://twitter.com/intent/tweet?text=${encXText}` : '',
  }
}

export function buildFeedbackPageTag(appName, { includeScenario = true, page = '', hash = '' } = {}) {
  const parts = [String(appName || 'app').trim()]
  const cleanPage = String(page || '').trim()
  if (cleanPage) parts.push(cleanPage)
  const cleanHash = String(hash || '').trim()
  if (includeScenario && cleanHash) parts.push(cleanHash)
  const joined = parts.join(' | ')
  return joined.length > 240 ? `${joined.slice(0, 237)}...` : joined
}
