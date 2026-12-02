import { describe, expect, it } from 'vitest'
import { buildFeedbackPageTag, buildShareLinks, sanitizeHttpUrl } from './shareLinks.js'

describe('shareLinks helpers', () => {
  it('validates http/https URLs and rejects javascript:/data: schemes', () => {
    expect(sanitizeHttpUrl('https://policyengine-fr-studio.onrender.com/#/test?a=1')).toBe(
      'https://policyengine-fr-studio.onrender.com/#/test?a=1'
    )
    expect(sanitizeHttpUrl('javascript:alert(1)')).toBe('')
    expect(sanitizeHttpUrl('data:text/html,hi')).toBe('')
    expect(sanitizeHttpUrl('not a url')).toBe('')
  })

  it('builds encoded mailto, LinkedIn, and X URLs cleanly', () => {
    const links = buildShareLinks({
      url: 'https://policyengine-fr-studio.onrender.com/#s=abc',
      title: 'PolicyEngine France',
      text: 'Simulation socio-fiscale',
    })
    expect(links.url).toBe('https://policyengine-fr-studio.onrender.com/#s=abc')
    expect(links.mailtoUrl).toContain('mailto:?subject=PolicyEngine%20France&body=')
    expect(links.linkedinUrl).toContain('https://www.linkedin.com/sharing/share-offsite/?url=')
    expect(links.linkedinUrl).toContain('%23s%3Dabc')
    expect(links.xUrl).toContain('https://twitter.com/intent/tweet?text=')
  })

  it('returns empty links when share URL is unsafe', () => {
    const links = buildShareLinks({ url: 'javascript:alert(1)', title: 'Test' })
    expect(links).toEqual({ url: '', mailtoUrl: '', linkedinUrl: '', xUrl: '' })
  })

  it('builds concise app-prefixed feedback tags respecting opt-in scenario & length cap', () => {
    expect(buildFeedbackPageTag('policyengine-fr', { includeScenario: true, hash: '#s=xyz' })).toBe(
      'policyengine-fr | #s=xyz'
    )
    expect(buildFeedbackPageTag('policyengine-fr', { includeScenario: false, hash: '#s=xyz' })).toBe(
      'policyengine-fr'
    )
    const longHash = `#${'a'.repeat(300)}`
    const tagged = buildFeedbackPageTag('budget-fr', { includeScenario: true, page: 'budget', hash: longHash })
    expect(tagged.length).toBe(240)
    expect(tagged.startsWith('budget-fr | budget | #')).toBe(true)
    expect(tagged.endsWith('...')).toBe(true)
  })
})
