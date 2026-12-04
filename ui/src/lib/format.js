import { DEFAULT_HOUSEHOLD, DEFAULT_LOGEMENT, DEFAULT_PATRIMOINE, DEFAULT_REFORMS, PRESETS } from './presets.js'

const NF_INT = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 })
const NF_DEC1 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const NF_DEC2 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function scalePeriod(annualValue, periodMode = 'month') {
  const x = Number(annualValue) || 0
  return periodMode === 'month' ? x / 12 : x
}

export function unscalePeriod(displayValue, periodMode = 'month') {
  const x = Number(displayValue) || 0
  return periodMode === 'month' ? Math.round(x * 12) : Math.round(x)
}

export function fmtEur(value, { decimals = 0, signed = false } = {}) {
  const x = Number(value)
  if (!Number.isFinite(x)) return '—'
  const absVal = Math.abs(x) < 0.005 ? 0 : Math.abs(x)
  const nf = decimals === 2 ? NF_DEC2 : decimals === 1 ? NF_DEC1 : NF_INT
  const formatted = nf.format(absVal)
  const sign = x < -0.005 ? '−' : signed && x > 0.005 ? '+' : ''
  return `${sign}${formatted} €`
}

export function fmtPct(value, { decimals = 1, signed = false } = {}) {
  const x = Number(value)
  if (!Number.isFinite(x)) return '—'
  const absVal = Math.abs(x) < 0.005 ? 0 : Math.abs(x)
  const nf = decimals === 2 ? NF_DEC2 : decimals === 1 ? NF_DEC1 : NF_INT
  const sign = x < -0.005 ? '−' : signed && x > 0.005 ? '+' : ''
  return `${sign}${nf.format(absVal)} %`
}

export function countActiveReforms(reforms) {
  if (!reforms) return 0
  let n = 0
  if (reforms.lvt_scenario && reforms.lvt_scenario !== 'OFF') n += 1
  if (Math.abs(Number(reforms.ir_rate_change_pct) || 0) > 0.001) n += 1
  if (reforms.ir_freeze_2024) n += 1
  if (Math.abs(Number(reforms.csg_delta_pts) || 0) > 0.001) n += 1
  if ((Number(reforms.dp6_underindex_pct) || 0) > 0.001) n += 1
  return n
}

export function countPatrimoineInputs(patrimoine) {
  if (!patrimoine) return 0
  const numericKeys = [
    'revenus_capital',
    'revenus_fonciers_bruts',
    'plus_values_immobilieres',
    'patrimoine_immobilier_residence_principale',
    'patrimoine_immobilier_autre',
    'taxe_fonciere_locale',
    'thrs_locale',
    'valeur_terrain_imposable',
    'pensions_alimentaires_percues',
    'pensions_alimentaires_versees',
  ]
  return numericKeys.filter((k) => (Number(patrimoine[k]) || 0) > 0).length
}

function clampNum(v, fallback, lo, hi) {
  const n = Number(v)
  if (!Number.isFinite(n)) return fallback
  return Math.min(Math.max(n, lo), hi)
}

const VALID_LVT = ['OFF', 'S1', 'S2', 'S2_IFI', 'S3', 'S3_IFI']

const ADULT_FIELDS = [
  ['age', 'a'],
  ['salaire_brut', 's'],
  ['pension_retraite', 'p'],
  ['cadre', 'k'],
  ['effectif_entreprise', 'e'],
]

const PAT_FIELDS = [
  ['revenus_capital', 'cap'],
  ['revenus_fonciers_bruts', 'fon'],
  ['charges_foncieres_reelles', 'cf'],
  ['regime_micro_foncier', 'mf'],
  ['plus_values_immobilieres', 'pv'],
  ['patrimoine_immobilier_residence_principale', 'rp'],
  ['patrimoine_immobilier_autre', 'pa'],
  ['taxe_fonciere_locale', 'tf'],
  ['thrs_locale', 'th'],
  ['valeur_terrain_imposable', 'sol'],
  ['pensions_alimentaires_percues', 'pap'],
  ['pensions_alimentaires_versees', 'pav'],
]

function childrenKey(children) {
  return Array.isArray(children) ? children.map((c) => Number(c?.age) || 0).join(',') : ''
}

function logementOf(h) {
  return { ...DEFAULT_LOGEMENT, ...(h?.logement || {}) }
}

function householdsMatch(a, b) {
  if (!a || !b) return false
  const la = logementOf(a)
  const lb = logementOf(b)
  if (Number(la.loyer_mensuel) !== Number(lb.loyer_mensuel)) return false
  if (Number(la.zone_apl) !== Number(lb.zone_apl)) return false
  if (Boolean(a.couple) !== Boolean(b.couple)) return false
  if (!a.couple && Boolean(a.parent_isole) !== Boolean(b.parent_isole)) return false
  if (childrenKey(a.children) !== childrenKey(b.children)) return false
  const indices = a.couple ? [0, 1] : [0]
  for (const idx of indices) {
    const adA = a.adults?.[idx] || {}
    const adB = b.adults?.[idx] || {}
    for (const [field] of ADULT_FIELDS) {
      if (adA[field] !== adB[field]) return false
    }
  }
  const patA = a.patrimoine || {}
  const patB = b.patrimoine || {}
  for (const [field] of PAT_FIELDS) {
    if ((patA[field] ?? DEFAULT_PATRIMOINE[field]) !== (patB[field] ?? DEFAULT_PATRIMOINE[field])) {
      return false
    }
  }
  return true
}

export function encodeStudioState({ year, periodMode, household, reforms }) {
  const parts = []
  const push = (k, v) => parts.push(`${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)

  if (year === '2025') push('y', '2025')
  if (periodMode === 'year') push('m', 'y')

  const h = household || DEFAULT_HOUSEHOLD
  const matchedPreset = PRESETS.find((p) => householdsMatch(h, p.household))
  const baseH = matchedPreset ? matchedPreset.household : DEFAULT_HOUSEHOLD
  if (matchedPreset) push('p', matchedPreset.id)

  const couple = Boolean(h.couple)
  if (couple !== Boolean(baseH.couple)) push('c', couple ? '1' : '0')
  if (Boolean(h.parent_isole) !== Boolean(baseH.parent_isole)) {
    push('pi', h.parent_isole ? '1' : '0')
  }

  const chCur = childrenKey(h.children)
  const chBase = childrenKey(baseH.children)
  if (chCur !== chBase) {
    parts.push(`ch=${chCur || '-'}`)
  }

  const emitAdult = (idx) => {
    const ad = h.adults?.[idx] || DEFAULT_HOUSEHOLD.adults[idx]
    const bAd = baseH.adults?.[idx] || DEFAULT_HOUSEHOLD.adults[idx]
    for (const [field, shortKey] of ADULT_FIELDS) {
      const val = ad[field]
      const bVal = bAd[field]
      if (typeof bVal === 'boolean') {
        if (Boolean(val) !== bVal) push(`${shortKey}${idx + 1}`, val ? '1' : '0')
      } else if (Number(val) !== Number(bVal)) {
        push(`${shortKey}${idx + 1}`, Number(val) || 0)
      }
    }
  }
  emitAdult(0)
  if (couple) emitAdult(1)

  const pat = h.patrimoine || DEFAULT_PATRIMOINE
  const bPat = baseH.patrimoine || DEFAULT_PATRIMOINE
  for (const [field, shortKey] of PAT_FIELDS) {
    const val = pat[field] ?? DEFAULT_PATRIMOINE[field]
    const bVal = bPat[field] ?? DEFAULT_PATRIMOINE[field]
    if (typeof bVal === 'boolean') {
      if (Boolean(val) !== bVal) push(shortKey, val ? '1' : '0')
    } else if (Number(val) !== Number(bVal)) {
      push(shortKey, Number(val) || 0)
    }
  }

  const lo = logementOf(h)
  const bLo = logementOf(baseH)
  if (Number(lo.loyer_mensuel) !== Number(bLo.loyer_mensuel)) push('lo', Number(lo.loyer_mensuel) || 0)
  if (Number(lo.zone_apl) !== Number(bLo.zone_apl)) push('za', Number(lo.zone_apl) || 2)

  const r = reforms || DEFAULT_REFORMS
  if (r.lvt_scenario && r.lvt_scenario !== DEFAULT_REFORMS.lvt_scenario) push('lvt', r.lvt_scenario)
  if (r.lvt_custom_rate !== null && r.lvt_custom_rate !== undefined && r.lvt_custom_rate !== '') {
    push('lvtr', r.lvt_custom_rate)
  }
  if (Number(r.ir_rate_change_pct) !== DEFAULT_REFORMS.ir_rate_change_pct) {
    push('ir', r.ir_rate_change_pct)
  }
  if (Boolean(r.ir_freeze_2024) !== DEFAULT_REFORMS.ir_freeze_2024) {
    push('irf', r.ir_freeze_2024 ? '1' : '0')
  }
  if (Number(r.csg_delta_pts) !== DEFAULT_REFORMS.csg_delta_pts) {
    push('csg', r.csg_delta_pts)
  }
  if (Number(r.dp6_underindex_pct) !== DEFAULT_REFORMS.dp6_underindex_pct) {
    push('dp6', r.dp6_underindex_pct)
  }
  if (
    r.dp6_threshold_annual !== undefined &&
    Number(r.dp6_threshold_annual) !== DEFAULT_REFORMS.dp6_threshold_annual
  ) {
    push('dp6t', r.dp6_threshold_annual)
  }

  return parts.length ? `#${parts.join('&')}` : ''
}

function normalizeDecoded(parsed) {
  const h = parsed.h || {}
  const r = parsed.r || {}
  const a1 = h.adults?.[0] || {}
  const a2 = h.adults?.[1] || {}
  const children = Array.isArray(h.children)
    ? h.children.slice(0, 8).map((c) => ({ age: Math.round(clampNum(c?.age, 8, 0, 24)) }))
    : []
  const loIn = h.logement || {}
  const zone = Math.round(Number(loIn.zone_apl))
  const logement = {
    loyer_mensuel: clampNum(loIn.loyer_mensuel, 0, 0, 10000),
    zone_apl: [1, 2, 3].includes(zone) ? zone : 2,
  }
  const patIn = h.patrimoine || {}
  const pat = { ...DEFAULT_PATRIMOINE }
  for (const k of Object.keys(DEFAULT_PATRIMOINE)) {
    if (typeof DEFAULT_PATRIMOINE[k] === 'boolean') {
      pat[k] = patIn[k] === undefined ? DEFAULT_PATRIMOINE[k] : Boolean(patIn[k])
    } else {
      pat[k] = clampNum(patIn[k], 0, 0, 1e8)
    }
  }
  return {
    year: parsed.y === '2025' ? '2025' : '2024',
    periodMode: parsed.m === 'y' ? 'year' : 'month',
    household: {
      couple: Boolean(h.couple),
      parent_isole: h.parent_isole === undefined ? true : Boolean(h.parent_isole),
      adults: [
        {
          age: Math.round(clampNum(a1.age, 32, 18, 110)),
          salaire_brut: clampNum(a1.salaire_brut, 30000, 0, 2000000),
          pension_retraite: clampNum(a1.pension_retraite, 0, 0, 2000000),
          cadre: Boolean(a1.cadre),
          effectif_entreprise: Math.round(clampNum(a1.effectif_entreprise, 10, 1, 100000)),
        },
        {
          age: Math.round(clampNum(a2.age, 32, 18, 110)),
          salaire_brut: clampNum(a2.salaire_brut, 0, 0, 2000000),
          pension_retraite: clampNum(a2.pension_retraite, 0, 0, 2000000),
          cadre: Boolean(a2.cadre),
          effectif_entreprise: Math.round(clampNum(a2.effectif_entreprise, 10, 1, 100000)),
        },
      ],
      children,
      patrimoine: pat,
      logement,
    },
    reforms: {
      lvt_scenario: VALID_LVT.includes(r.lvt_scenario) ? r.lvt_scenario : 'OFF',
      lvt_custom_rate:
        r.lvt_custom_rate === null || r.lvt_custom_rate === undefined || r.lvt_custom_rate === ''
          ? null
          : clampNum(r.lvt_custom_rate, 0.01, 0, 0.1),
      ir_rate_change_pct: clampNum(r.ir_rate_change_pct, 0, -50, 50),
      ir_freeze_2024: Boolean(r.ir_freeze_2024),
      csg_delta_pts: clampNum(r.csg_delta_pts, 0, -5, 5),
      dp6_underindex_pct: clampNum(r.dp6_underindex_pct, 0, 0, 20),
      dp6_threshold_annual: clampNum(r.dp6_threshold_annual, 24000, 0, 200000),
    },
  }
}

export function decodeStudioState(hash) {
  const fallback = {
    year: '2024',
    periodMode: 'month',
    household: structuredClone(DEFAULT_HOUSEHOLD),
    reforms: { ...DEFAULT_REFORMS },
  }
  if (!hash || typeof hash !== 'string') return fallback
  const body = hash.replace(/^#/, '')
  if (!body) return fallback

  // Backward compatibility with legacy base64-encoded JSON share URLs (`#s=...`)
  if (body.startsWith('s=')) {
    try {
      const rawParam = body.slice(2).split('&')[0]
      if (!rawParam) return fallback
      return normalizeDecoded(JSON.parse(decodeURIComponent(atob(rawParam))))
    } catch {
      return fallback
    }
  }

  try {
    const q = new URLSearchParams(body)
    const preset = PRESETS.find((x) => x.id === q.get('p'))
    const h = structuredClone(preset ? preset.household : DEFAULT_HOUSEHOLD)
    const r = { ...DEFAULT_REFORMS }

    if (q.has('c')) h.couple = q.get('c') === '1'
    if (q.has('pi')) h.parent_isole = q.get('pi') === '1'

    if (q.has('ch')) {
      const chRaw = q.get('ch')
      if (chRaw === '-' || chRaw === '') {
        h.children = []
      } else {
        h.children = chRaw
          .split(',')
          .slice(0, 8)
          .map((x) => ({ age: Math.round(clampNum(x, 8, 0, 24)) }))
      }
    }

    for (const idx of [0, 1]) {
      for (const [field, shortKey] of ADULT_FIELDS) {
        const key = `${shortKey}${idx + 1}`
        if (!q.has(key)) continue
        const raw = q.get(key)
        h.adults[idx][field] = typeof DEFAULT_HOUSEHOLD.adults[idx][field] === 'boolean' ? raw === '1' : Number(raw)
      }
    }

    for (const [field, shortKey] of PAT_FIELDS) {
      if (!q.has(shortKey)) continue
      const raw = q.get(shortKey)
      h.patrimoine[field] = typeof DEFAULT_PATRIMOINE[field] === 'boolean' ? raw === '1' : Number(raw)
    }

    if (q.has('lo') || q.has('za')) {
      h.logement = { ...DEFAULT_LOGEMENT, ...(h.logement || {}) }
      if (q.has('lo')) h.logement.loyer_mensuel = Number(q.get('lo'))
      if (q.has('za')) h.logement.zone_apl = Number(q.get('za'))
    }

    if (q.has('lvt')) r.lvt_scenario = q.get('lvt')
    if (q.has('lvtr')) r.lvt_custom_rate = q.get('lvtr')
    if (q.has('ir')) r.ir_rate_change_pct = q.get('ir')
    if (q.has('irf')) r.ir_freeze_2024 = q.get('irf') === '1'
    if (q.has('csg')) r.csg_delta_pts = q.get('csg')
    if (q.has('dp6')) r.dp6_underindex_pct = q.get('dp6')
    if (q.has('dp6t')) r.dp6_threshold_annual = q.get('dp6t')

    return normalizeDecoded({
      y: q.get('y') === '2025' ? '2025' : '2024',
      m: q.get('m') === 'y' ? 'y' : 'm',
      h,
      r,
    })
  } catch {
    return fallback
  }
}

function safeCsvCell(text) {
  const s = String(text ?? '')
  // Defend against CWE-1236 formula injection even when preceded by whitespace/CR/LF.
  const out = /^[ \t\r\n]*[=+\-@]|^[\t\r\n]/.test(s) ? `'${s}` : s
  if (out.includes(';') || out.includes('"') || out.includes('\n') || out.includes('\r')) {
    return `"${out.replace(/"/g, '""')}"`
  }
  return out
}

function frCsvNum(val) {
  const n = Number(val)
  if (!Number.isFinite(n)) return ''
  return n.toFixed(2).replace('.', ',')
}

export function buildStudioCsv({ year, result, rows, url, household }) {
  const lo = logementOf(household)
  const headerMeta = [
    ['# PolicyEngine France — Export de simulation ménage'],
    ['# Année fiscale et sociale', year],
    ['# Loyer mensuel hors charges (€)', frCsvNum(Number(lo.loyer_mensuel) || 0)],
    ['# Zone APL', lo.zone_apl],
    ['# Lien du scénario', url || ''],
    [],
    [
      'Catégorie',
      'Indicateur',
      'Variable',
      'Droit courant (€/an)',
      'Droit courant (€/mois)',
      ...(result?.reform_active
        ? ['Après réforme (€/an)', 'Après réforme (€/mois)', 'Écart (€/an)']
        : []),
    ],
  ]

  const dataLines = rows.map((r) => {
    const b = Number(result?.baseline?.[r.key] ?? 0)
    const baseCols = [r.section, r.label, r.key, frCsvNum(b), frCsvNum(b / 12)]
    if (result?.reform_active && result?.reform) {
      const ref = Number(result.reform[r.key] ?? 0)
      baseCols.push(frCsvNum(ref), frCsvNum(ref / 12), frCsvNum(ref - b))
    }
    return baseCols
  })

  return [...headerMeta, ...dataLines]
    .map((line) => line.map(safeCsvCell).join(';'))
    .join('\r\n')
}

export function downloadCsv(csvContent, filename) {
  const blob = new Blob([`\uFEFF${csvContent}`], { type: 'text/csv;charset=utf-8;' })
  const link = document.createElement('a')
  const url = URL.createObjectURL(blob)
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

/**
 * Parse a number typed the French way (or the English way) into a JS number.
 * Accepts "1234,56", "1 234,56" (normal, no-break or narrow no-break spaces),
 * "1.234,56", "1,234.56", "1234.56", "-500". Returns null for anything else
 * (letters, empty, several signs…) so callers can keep the last valid value.
 */
export function parseFrenchNumber(raw) {
  if (raw === null || raw === undefined) return null
  const s = String(raw).trim().replace(/[\s\u00a0\u202f']/g, '').replace(/^\u2212/, '-')
  if (s === '') return null
  // Plain integer or a single decimal separator with 1-2 (or 4+) decimals.
  // A single separator followed by exactly 3 digits ("1.500", "1,234") is
  // ambiguous between French thousands and a decimal, so it is rejected.
  let m = s.match(/^(-?\d+)(?:[.,](\d+))?$/)
  if (m) {
    if (m[2] !== undefined && m[2].length === 3) return null
    const x = Number(m[2] === undefined ? m[1] : `${m[1]}.${m[2]}`)
    return Number.isFinite(x) ? x : null
  }
  // Grouped thousands with an explicit, different decimal separator:
  // "1.234,56" / "1,234.56" / "1.234.567,8" (groups of exactly 3 digits).
  m = s.match(/^(-?\d{1,3}(?:([.,])\d{3})+)(?:([.,])(\d+))?$/)
  if (m && m[3] !== undefined && m[3] !== m[2]) {
    const x = Number(`${m[1].split(m[2]).join('')}.${m[4]}`)
    return Number.isFinite(x) ? x : null
  }
  return null
}
