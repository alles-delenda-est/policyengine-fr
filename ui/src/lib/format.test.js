import { describe, expect, it } from 'vitest'
import {
  buildStudioCsv,
  countActiveReforms,
  decodeStudioState,
  encodeStudioState,
  fmtEur,
  fmtPct,
  parseFrenchNumber,
  scalePeriod,
  unscalePeriod,
} from './format.js'
import { DEFAULT_HOUSEHOLD, DEFAULT_REFORMS, PRESETS } from './presets.js'

describe('Studio formatting & URL state helpers', () => {
  it('scales annual and monthly amounts accurately', () => {
    expect(scalePeriod(24000, 'month')).toBe(2000)
    expect(scalePeriod(24000, 'year')).toBe(24000)
    expect(unscalePeriod(2000, 'month')).toBe(24000)
    expect(unscalePeriod(30000, 'year')).toBe(30000)
  })

  it('formats French euros and signed deltas cleanly', () => {
    expect(fmtEur(2500)).toMatch(/2[\s\u202f]500 €/)
    expect(fmtEur(-120, { signed: true })).toBe('−120 €')
    expect(fmtEur(120, { signed: true })).toBe('+120 €')
    expect(fmtPct(18.6, { decimals: 1 })).toBe('18,6 %')
  })

  it('encodes compact diff-only hashes, round-trips presets/custom/legacy links cleanly', () => {
    // Default state -> empty hash (0 chars)
    expect(
      encodeStudioState({
        year: '2024',
        periodMode: 'month',
        household: DEFAULT_HOUSEHOLD,
        reforms: DEFAULT_REFORMS,
      })
    ).toBe('')

    // Preset + reforms -> short human-readable diff hash
    const state = {
      year: '2025',
      periodMode: 'year',
      household: PRESETS[4].household,
      reforms: {
        ...DEFAULT_REFORMS,
        lvt_scenario: 'S2_IFI',
        dp6_underindex_pct: 2.5,
      },
    }
    const hash = encodeStudioState(state)
    expect(hash.length).toBeLessThan(70)
    expect(hash).toBe('#y=2025&m=y&p=couple_retraites&lvt=S2_IFI&dp6=2.5')

    const decoded = decodeStudioState(hash)
    expect(decoded.year).toBe('2025')
    expect(decoded.periodMode).toBe('year')
    expect(decoded.household.couple).toBe(true)
    expect(decoded.household.adults[0].pension_retraite).toBe(32000)
    expect(decoded.reforms.lvt_scenario).toBe('S2_IFI')
    expect(decoded.reforms.dp6_underindex_pct).toBe(2.5)
    expect(countActiveReforms(decoded.reforms)).toBe(2)

    // Custom household with children & patrimoine
    const customHash = encodeStudioState({
      year: '2025',
      periodMode: 'month',
      household: {
        ...DEFAULT_HOUSEHOLD,
        couple: true,
        parent_isole: false,
        adults: [
          { ...DEFAULT_HOUSEHOLD.adults[0], salaire_brut: 48000, cadre: true },
          { ...DEFAULT_HOUSEHOLD.adults[1], age: 35, salaire_brut: 24000 },
        ],
        children: [{ age: 4 }, { age: 9 }],
        patrimoine: { ...DEFAULT_HOUSEHOLD.patrimoine, valeur_terrain_imposable: 120000 },
      },
      reforms: { ...DEFAULT_REFORMS, ir_rate_change_pct: 10 },
    })
    expect(customHash.length).toBeLessThan(120)
    const customDecoded = decodeStudioState(customHash)
    expect(customDecoded.household.couple).toBe(true)
    expect(customDecoded.household.adults[0].cadre).toBe(true)
    expect(customDecoded.household.adults[1].salaire_brut).toBe(24000)
    expect(customDecoded.household.children).toEqual([{ age: 4 }, { age: 9 }])
    expect(customDecoded.household.patrimoine.valeur_terrain_imposable).toBe(120000)
    expect(customDecoded.reforms.ir_rate_change_pct).toBe(10)

    // Backward compatibility with legacy `#s=<base64>` share links
    const legacyB64 = btoa(
      encodeURIComponent(
        JSON.stringify({ y: '2025', m: 'y', h: PRESETS[4].household, r: { lvt_scenario: 'S1' } })
      )
    )
    const legacyDecoded = decodeStudioState(`#s=${legacyB64}`)
    expect(legacyDecoded.year).toBe('2025')
    expect(legacyDecoded.household.adults[0].pension_retraite).toBe(32000)
    expect(legacyDecoded.reforms.lvt_scenario).toBe('S1')

    const fallback = decodeStudioState('#s=not-valid-base64')
    expect(fallback.year).toBe('2024')
    expect(fallback.household.adults[0].salaire_brut).toBe(
      DEFAULT_HOUSEHOLD.adults[0].salaire_brut
    )
  })

  it('exports semicolon CSV with comma decimals and formula-injection guard', () => {
    const csv = buildStudioCsv({
      year: '2024',
      url: 'https://example.test/#s=abc',
      result: {
        reform_active: true,
        baseline: { revenu_disponible: 24000 },
        reform: { revenu_disponible: 25200 },
      },
      rows: [
        { section: '=Injected', label: ' =SUM(A1)', key: 'revenu_disponible' },
        { section: '\n=1+1', label: ' +CMD', key: 'revenu_disponible' },
        { section: '@HYPERLINK', label: '\t-2+3', key: 'revenu_disponible' },
      ],
    })
    expect(csv).toContain("'=Injected;' =SUM(A1);revenu_disponible;24000,00;2000,00;25200,00;2100,00;1200,00")
    expect(csv).toContain('"\'\n=1+1";\' +CMD;revenu_disponible;')
    expect(csv).toContain("'@HYPERLINK;'\t-2+3;revenu_disponible;")
  })
})

describe('Logement (APL) share-link state', () => {
  it('round-trips rent and zone, and keeps short default links', () => {
    const base = { year: '2024', periodMode: 'month', reforms: DEFAULT_REFORMS }
    expect(encodeStudioState({ ...base, household: DEFAULT_HOUSEHOLD })).not.toMatch(/lo=|za=/)

    const household = { ...DEFAULT_HOUSEHOLD, logement: { loyer_mensuel: 650, zone_apl: 1 } }
    const hash = encodeStudioState({ ...base, household })
    expect(hash).toMatch(/lo=650/)
    expect(hash).toMatch(/za=1/)
    const decoded = decodeStudioState(hash)
    expect(decoded.household.logement).toEqual({ loyer_mensuel: 650, zone_apl: 1 })
  })

  it('sanitises tampered rent and zone values', () => {
    const decoded = decodeStudioState('#lo=-40&za=9')
    expect(decoded.household.logement.loyer_mensuel).toBe(0)
    expect(decoded.household.logement.zone_apl).toBe(2)
    const huge = decodeStudioState('#lo=99999999&za=3')
    expect(huge.household.logement.loyer_mensuel).toBe(10000)
    expect(huge.household.logement.zone_apl).toBe(3)
  })
})

describe('parseFrenchNumber (household inputs typed in French)', () => {
  it.each([
    ['1234,56', 1234.56],
    ['1234.56', 1234.56],
    ['1 234,56', 1234.56],
    ['1 234,56', 1234.56],
    ['30 000', 30000],
    ['1.234,56', 1234.56],
    ['1,234.56', 1234.56],
    ['  21622 ', 21622],
    ['-500', -500],
    ['−500', -500],
    ['0', 0],
  ])('parses %j as %d', (raw, expected) => {
    expect(parseFrenchNumber(raw)).toBeCloseTo(expected, 6)
  })

  it.each([['1.234.567,89', 1234567.89], ['12,5', 12.5], ['1234,5678', 1234.5678]])(
    'parses grouped/long forms %j as %d',
    (raw, expected) => {
      expect(parseFrenchNumber(raw)).toBeCloseTo(expected, 6)
    }
  )

  it.each(['', '   ', 'abc', '12a', '1e12', '--5', '1.2.3', ',', null, undefined,
    '1,5.', '1.5,', '1.500', '1,234', '12.34.5', '1.23,4', '.5', '5,'])(
    'rejects %j',
    (raw) => {
      expect(parseFrenchNumber(raw)).toBeNull()
    }
  )
})
