# Project Review & Assumptions Log — `policyengine-fr`

> **Prepared for:** Patrick (`alles-delenda-est`)
> **Date:** 2026-11-27
> **Active Repository:** `C:\Users\patri\projects\PolicyEngineFR\policyengine-fr` (`https://github.com/alles-delenda-est/policyengine-fr.git`)
> **Mainline & Active PR:** `main` at `4b73099` (squash-merged PR #32) · Active branch `feat/ui-studio` ([PR #33](https://github.com/alles-delenda-est/policyengine-fr/pull/33))
> **Verification Status at that date** (current counts: `CLAUDE.md`): `161` YAML tests + `62` `pytest` tests + `4` Vitest tests (`25/25` live 2024 DGFiP & `openfisca-france` v175.0.45 oracle rows, `0` skips, `ruff==0.17.4` clean, `eslint` clean, `check_doc_currency.py` in sync).

---

## 1. Objective Confirmation

1. **North-Star Goal:** Build **`policyengine-fr`**, a statute-accurate, open-source French tax-benefit, labour-cost, and patrimonial microsimulation country package on `policyengine-core` (modelled structurally on `policyengine-canada` so it plugs into the multi-country `policyengine.py` / API / web-app stack without forking `policyengine-core`), paired with an accessible French Studio UI.
2. **Engineering & Epistemic Standards:**
   - Mirrored `parameters/` (1-leaf-per-file dated YAML with official Légifrance/BOFiP/URSSAF/BO Santé `reference` links), `variables/` (vectorised `float32`-safe `Variable` formulas), and `tests/` (YAML unit + integration suites).
   - Multi-layer verification: YAML unit tests (`policyengine-core test`), property/invariant tests (`tests/test_properties.py`), golden-master regression (`tests/test_golden_master.py`), cross-repo reform tests (`tests/test_reforms.py`), Studio API tests (`tests/test_studio_api.py`), UI unit tests (`ui/src/lib/format.test.js`), and **independent 2024 oracle validation** (`tests/fixtures/oracle_values.yaml` checked against DGFiP and `openfisca-france` in `../.venv-of312`).
   - **Zero silent scope-narrowings:** Every departure from French statute is explicitly recorded in `policyengine_fr/modelled_policies.yaml` (`simplifications:`) and mirrored 1-for-1 in `docs/coverage.md`, enforced automatically by `bin/check_doc_currency.py`.
3. **Cross-Repository Reuse Mandate:**
   - Reuse and unify validated fiscal mechanisms, statutory constants, calibration data, and policy-lever specifications from:
     - `alles-delenda-est/budget_fr_sim_test` (`review/day0` and `review/day1`, plus local `C:\Users\patri\projects\budget_fr_sim_test`)
     - `alles-delenda-est/LVTShift` (`lvtshift-fr`, local `C:\Users\patri\projects\LVTshiftFR`)

---

## 2. Diagnostic Findings & Review Issues Resolved

| Area | Finding Discovered | Resolution Implemented |
|---|---|---|
| **Workspace topology** | `C:\Users\patri\projects\PolicyEngineFR` contains an older shallow clone (`9f7cec3`, June 17), `.venv-of312` (Python 3.12 `openfisca-france` v175.0.45 oracle env), and `policyengine-fr\` (the canonical inner git repo). | Preserved outer artifacts and `.venv-of312`; always `cd` into `policyengine-fr\` so the outer shallow clone never shadows `policyengine_fr`. |
| **RSA statutory & oracle bugs (`feat/rsa` vs PR #27)** | Local `feat/rsa` failed its OpenFisca check by `−890.27 €` because `statut_occupation_logement` was set only for `2024-01` and to `locataire_vide`. Remote PR #27 left RSA oracle rows `null` and counted full `allocations_familiales` + full `allocation_soutien_familial` (`−1,090.54 €/yr` single-parent error). | Excluded AF age majorations (`LEGIARTI000051258442`), capped counted ASF at `min(asf, 0.225 × BMAF)` (`LEGIARTI000029006452`), used `salaire_net`, enforced `(age >= 25) \| (nb_enfants >= 1)` (L262-4) & `6 €/mo` floor (R262-39), and fixed the OpenFisca housing setup. |
| **2019 AGIRC-ARRCO CET scope bug (PR #27 `Spec 0004`)** | PR #27 restricted CET (`0.14 %`) to `cadre=True` on `1–8 PASS`, producing an `82.56 €` gap vs `openfisca-france`. | Applied CET (`0–8 PASS`, `salaire_brut > 1 PASS`) to all employees (ANI 17 Nov 2017) and isolated APEC (`0.024 %` / `0.036 %`) to `cadre=True`. |
| **PR #28 conflicts, CSG half-part increments & pension leak** | PR #28 was `CONFLICTING`, interpolated CSG thresholds linearly, omitted `0.3 %` CASA, and omitted pensions from RSA and AF resource bases. | Implemented exact statutory 1-part + per-half-part increments (CSS art. L136-8 III) for 2024 & 2025, added `casa_retraite`, merged the 10 % abattement in `pensions_imposables`, and wired pensions into RSA and AF. |
| **`CountryTaxBenefitSystem(reform=...)` & D-P6 / S3 audit bugs** | `CountryTaxBenefitSystem.__init__(self, reform=None)` ignored `reform`; `LVTShift` `S3` neutralized `revenus_fonciers_nets` globally (falsely qualifying landlords for RSA and zeroing their RFR); `D-P6` did not propagate `pension_retraite_effective` into `revenu_fiscal_de_reference`; `assiette_csg_crds_salaire` omitted the `4 PASS` cap on the `1.75 %` abatement; 2025 salary/pension abatement caps were missing. | Wired idempotent `reform` support in `__init__.py` (so both `CountryTaxBenefitSystem(reform=...)` and `Simulation(reform=...)` work without double-apply); exempted rents inside `revenu_net_imposable` under `S3`; wired `pension_retraite_effective` into `D-P6` RFR; added `min(brut, 4 × PASS)` CSG abatement cap; added LFI 2026 2025 abatement parameters (`14,555 / 509 €` & `4,439 / 454 €`). |
| **PR #32 Independent Statute Reviews** | First review (`pullrequestreview-6084243252`) raised 14 P1–P3 items; second review (`pullrequestreview-6084768334`) gave `VERDICT: APPROVE` with 5 minor non-blocking notes (`CDHR` in `not_modelled`, RSA R262-3 / D843-1 refs, 1-Jan SMIC in `ppa_bonification`). | Resolved all P1–P3 items + follow-up notes and squash-merged PR #32 into `main` (`4b73099`). |

---

## 3. Workflow, Git & Governance Assumptions

1. **Human Review Gate (`REVIEW.md`):**
   - Per `REVIEW.md`, PR #32 remained gated until human confirmation, passed all 6 CI checks, and was squash-merged into `main` at Patrick's instruction (`4b73099`).
   - All subsequent UI & audit-fix work lives on branch `feat/ui-studio` ([PR #33](https://github.com/alles-delenda-est/policyengine-fr/pull/33)) for review.
2. **External Governance Decisions (`STRATEGY.md` S1 & S2):**
   - **S1 (Stay independent / PyPI registration):** Per Patrick's decision (2026-12-08), `policyengine-fr` will remain independent rather than transferring to the upstream `PolicyEngine` GitHub org. Historical outreach drafts (`docs/upstream-proposal.md` and `docs/upstream-proposal-body.md`) remain archived in `docs/`.
   - **S2 (Version tagging / PyPI release):** Changelog entries are maintained as `towncrier` fragments in `changelog.d/`.

---

## 4. Policy, Statutory & Cross-Repository Modelling Assumptions

### 4.1 Payslip, Employee Cotisations & Employer Labour Cost (`Specs 0001, 0004, 0008`)

- **True-Gross Input Convention (`salaire_brut`):** Strictly annual gross pay before employee contributions. `salaire_declare` (`1AJ`) deducts `cotisations_salariales` + `csg_deductible`; `salaire_net` deducts `csg` + `crds` on `assiette_csg_crds_salaire = brut − min(brut, 4 × PASS) × 1.75 %` (CSS art. L136-2 I).
- **1-January Annual Parameter Convention (`YEAR` variables):** `cotisations_salariales`, `cotisations_patronales`, and `reduction_generale` read `parameters(period)` on 1 January without infra-annual proration. Mid-year updates (`AGS` `0.25 %` `2024-07-01`, `SMIC` `11.88 €` `2024-11-01`, `chômage` `4.00 %` `2025-05-01`) take effect on 1 January of the following year.
- **Rates & Ceilings:** `PASS` = `46,368 €` (2024) / `47,100 €` (2025). Employee per-risk rates: vieillesse `6.90 %` (`1 PASS`) + `0.40 %`, AGIRC-ARRCO `3.15 %` / `8.64 %`, CEG `0.86 %` / `1.08 %`, CET `0.14 %` (`0–8 PASS` when `> 1 PASS`, all employees), APEC `0.024 %` (`0–4 PASS`, `cadre=True`). Employer contributions include 2024/2025 LFSS SMIC bandeaux and Fillon *réduction générale* (`T = 0.3194 / 0.3234` in 2024, `0.3193 / 0.3233` in 2025, full-time `1,820 h/yr` SMIC). Ceilings (CSS R242-2) and this SMIC (D241-7) are reduced in proportion to `mois_travailles`.

### 4.2 Family & Working-Age Solidarity Benefits (`Bug B3`, `Spec 0002`, `Spec 0009`)

- **AF *Complément dégressif* (`Bug B3`, CSS art. D521-1, al. 3):** Smooths both income thresholds via `max(0, montant_module − depassement / 12)`. Family resources sum current-year `salaire_imposable + pensions_imposables`.
- **RSA (`Spec 0002`, CASF art. L262-1 et s.):** `(age_parent >= 25) | (nb_enfants_charge >= 1)` with dependent children `< 25`; `rsa_montant_forfaitaire` `607.75 / 635.71 / 646.52 €` + R262-1 weights (`+40 %` from 3rd child) and *RSA majoré*; `rsa_base_ressources` counts `/ 12` of net wages, net pensions, alimony received, capital, and net rents, plus unmodulated Tranche-1 base AF (excl. age majoration) and `min(asf, 0.225 × BMAF × nb_enfants)`. Housing deduction and duration of the *RSA majoré*: §4.21.
- **Prime d'activité (`Spec 0009`, CSS art. L841-1 et s.):** `595.25 / 622.63 / 633.21 €`, `61 %` activity slope (`59,85 %` from 1 April 2025, décret 2025-292), individual bonification (`59 → 120 × SMIC_horaire` evaluated on Jan 1, max `0.29101 × base`), netting `ppa_non_bonifiee`, `15 €/month` floor.

### 4.3 Retirement Pensions, RFR & Banded CSG/CRDS/CASA (`Specs 0005, 0006`)

- **Statutory RFR Thresholds (CSS art. L136-8 III):** 2024 (`12,230 / 15,988 / 24,813 €` + `3,265 / 4,269 / 6,623 €` per half-part) and 2025 (`12,817 / 16,755 / 26,004 €` + `3,422 / 4,474 / 6,941 €`), rates `0 / 3.8 / 6.6 / 8.3 %` CSG, `0.5 %` CRDS, `0.3 %` CASA.
- **Known Proxy Limitation:** Evaluated on current-year `revenu_fiscal_de_reference` computed with pre-pension-CSG gross `pension_retraite` (after the floored/capped CGI art. 158-5-a 10 % allowance) to avoid circularity in year N. This slightly overstates RFR (and CEHR by `~3 %` of deductible pension CSG) for very high pensions above `250 k€`.
- **Population pension total:** `pensions_brutes_meur` is 408,000 M€ in 2025 and 395,000 in 2024: all pensions paid to residents of France, those in care homes included (§4.14). COR's 422 Md€ (June 2026) also counts administration and other spending.
- **Pension under-indexation (`-1 %`, `3,900 M€` gross):** income tax falls by `580 M€`, pension CSG/CRDS/CASA by about `435 M€`, ASPA and housing benefit rise by `66 M€`: static saving `r_stat = 2,817 M€`, i.e. a clawback of `28 %`. Second-round VAT (about `0.3 Md€`) is excluded from `r_stat` and from the results by tenth (`_statutory_vat_delta` in `behavioral/aggregator.py`) because `budget_fr_sim_test` already models demand feedback via `m_effective`.

### 4.4 Multi-Year Parameterisation (`Spec 0007`: 2024, 2025 & LFSS 2026 Capital Split)

- **IR 2024 (LFI 2025, +1.8 %)** & **IR 2025 (LFI 2026, Loi n° 2026-103 art. 4, +0.9 %):** 2025 brackets `11,600 / 29,579 / 84,577 / 181,917 €`; QF cap `1,807 €` (`4,262 €` case T); Décote `897 € / 1,483 €`; 10 % salary cap/floor `14,555 / 509 €`; 10 % pension cap/floor `4,439 / 454 €`. (2025 `CDHR` art. 224 CGI is documented in `not_modelled`.)
- **Social & Benefit 2025 Dates:** `PASS = 47,100 €` (`2025-01-01`); `SMIC horaire = 11.88 €` (`2024-11-01`); `BMAF = 474.37 €` (`2025-04-01`, Instruction DSS/2B/2025/38); AF 2025 plafonds `65,473 / 91,627 €` + `6,546 €`/child (Instruction DSS/2B/2024/181).
- **LFSS 2026 Social Levies Split (Loi n° 2025-1403 art. 12):** `taux_global` rises from `17.2 %` to `18.6 %` on `2026-01-01` for `revenus_capital`, while `taux_immobilier` stays at `17.2 %` for bare rents and real-estate gains.

### 4.5 Cross-Repository Reuse Matrix (`budget_fr_sim_test` & `LVTShift`)

| Source Repo & Ref | Actual Source File(s) Reused | Integrated Target in `policyengine-fr` | Notes & Assumptions |
|---|---|---|---|
| `LVTShift` (`de85827`) | `lvtshift-fr/yields.py`, `lvtshift-fr/estimate.py`, `lvtshift-fr/export_web.py`, `lvtshift-fr/METHODOLOGIE.md` | `variables/gov/dgfip/patrimoine_et_hauts_revenus.py` (`ifi`, `impot_plus_values_immobilieres`), `variables/gov/dgfip/fiscalite_locale.py` (`taxe_fonciere`, `taxe_habitation_residence_secondaire`, `droits_mutation_annualises`, `taxe_valeur_sol`) | Exact statutory CGI art. 964–977 IFI (`assiette > 1,300,000 €`, 30 % RP abatement, `1.3–1.4 M€` décote), 3 % State management fee on local TFPB/THRS bills (CGI art. 1641), and steady-state annualised DMTO (`3.1 %/yr` turnover × CGI art. 1594 D / 1584 / 1647 V rates, ~`13.8 Md€` baseline 2025). |
| `LVTShift` (`de85827`) | `lvtshift-fr/site/public/data/yields.json` | `policyengine_fr/data/lvt_yields.json` + `lvt_yields.source.json` (LF-normalized SHA-256) + `policyengine_fr/reforms/lvt_shift.py` (`S1`–`S3_IFI`) | Pinned equal-yield LVT rates (`1.10 %` in `S1` to `1.34 %` in `S3_IFI`). Under `S3`/`S3_IFI`, rental income is removed inside `revenu_net_imposable` and `prelevements_sociaux_patrimoine` without suppressing `rsa_base_ressources` or RFR. All scenarios neutralize `taxe_fonciere`, `taxe_habitation_residence_secondaire`, and `droits_mutation_annualises`. **Not strictly household-revenue-neutral:** the national equal-yield rate is applied to household land while calibrated household `taxe_fonciere` (~`31.13 Md€`), `THRS` (~`2.96 Md€`), and annualised `DMTO` (~`13.32 Md€`) are removed, changing household taxes by `-0.97 Md€` in `S1`, `-0.03 Md€` in `S2`, `-0.68 Md€` in `S2_IFI`, `-4.86 Md€` in `S3` and `-5.50 Md€` in `S3_IFI`, from corporate/household land incidence and S2/S3 base exemptions. |
| `budget_fr_sim_test` (`review/day0`, `day1`) | `app/src/engine/ir-tranches.js`, `app/src/engine/levers.js`, `app/src/engine/params.js` | `cehr`, `pfu_ir`, `prelevements_sociaux_patrimoine`, `revenus_fonciers_nets`, `reforms/budget_levers.py` | CEHR (`3 % / 4 %`), PFU (`12.8 %` IR + `17.2 % / 18.6 %` PS), micro-foncier/réel + `6.8 %` deductible CSG, plus `ir_rate_change`, `ir_freeze_brackets`, and `csg_delta` reforms. |
| `budget_fr_sim_test` (`day1`) | `app/docs/policyengine-fr-linkage.md`, `app/src/engine/params.js` (**Decision D-P6**) | `reforms/budget_levers.py` (`make_d_p6_targeted_pension_underindexation_reform`) + `tests/test_reforms.py` | Under-indexes strictly the excess `max(pension - threshold, 0)` above `threshold_annual` (`24 k€` default) and propagates `pension_retraite_effective` through CSG, CRDS, CASA, IR, RFR, and `revenu_disponible`; confirms mechanical clawback sits in `[0.35, 0.45]` at `48 k€`. |

### 4.6 Independent Oracle Validation Scope (`40/40` Live Rows Passing)

All 40 rows in `tests/fixtures/oracle_values.yaml` have `official != null` (`0` skipped) and pass in `tests/test_oracle.py`:

| Module | Oracle Source | Rows | Caveats / Uncovered Modules |
|---|---|---|---|
| `impot_revenu` (2024) | Official DGFiP IR Simulator | 10 (`Δ ≤ 0.52 €`) | Feeds `salaire_declare` directly (bypasses payslip stage). |
| `allocations_familiales` + `asf` (2024) | `openfisca-france` `175.0.45` | 5 (`Δ ≤ 0.02 €`) | Covers tranches 1–3 + differential ASF; *complément dégressif* cross-checked manually (`127.36` vs `127.37 €`). |
| `rsa` (2024) | `openfisca-france` `175.0.45` | 9 (`Δ ≤ 0.01 €`) | Covers 0 € single/couple/single-parent and `6 k€` gross; tenant without housing benefit or with less than the deduction; single parent without recent separation, youngest child 2 or 8. |
| `prime_activite` (2024) | `openfisca-france` `175.0.45` | 5 (`Δ ≤ 0.01 €`) | Live oracle covers `6 k€`, and `22 k€` in August 2024 (housed for free, tenant with or without housing benefit, single parent). Not a whole year above `6 k€`: openfisca-france averages the three months before, as the law does (CSS art. L843-4), this model computes each month on its own scales (about 70 € a year more at the minimum wage in 2024). Bonification cases (`15 k€`, `SMIC`) cross-checked in YAML comments. |
| `aspa` (January 2024) | `openfisca-france` `175.0.45` | 3 (`Δ ≤ 0.01 €`) | Person alone; couple with a wage and two pensions; couple with one partner under 65. |
| `csg_chomage` + `crds_chomage` (2024, one row 2025) | `openfisca-france` `175.0.45` | 4 (`Δ ≤ 0.01 €`) | CSG: normal, reduced and capped (2025) rates. CRDS: normal rate only. |
| `salaire_net` & `salaire_declare` (2024) | `openfisca-france` `175.0.45` | 3 (`Δ ≤ 1.44 €`) | Covers `30 k€` net and `60 k€` non-cadre / cadre declared. |
| `reduction_generale` (2024) | `openfisca-france` `175.0.45` | 1 (`Δ = 0.00 €`) | Full-time SMIC baseline; gross `cotisations_patronales`, **2025** (except one row of `csg_chomage`), CSG on pensions, patrimonial/IFI, and **reforms** have YAML/property tests only (no automated oracle rows yet). |

---

### 4.7 What the population audit does and does not validate

`policyengine_fr.population.runner.audit_calibration` (exported as `calibration_audit` in
`microsim-snapshot.json`) reports three kinds of check:

- **`hard_checks`**: mostly the totals the weights are adjusted to (income tax, CEHR, flat tax,
  wealth tax, land, pay, pensions, tax units by rate). A small error there only shows that the
  adjustment converged. CSG on earnings is not adjusted to; it is a real check.
- **`distributional_checks`** (Gini, poverty rate, D9/D1, measured as Insee does): **not used to
  set anything** since §4.11. They test the population, and since §4.24 mostly the household file: the weights no longer move types of household between tenths.
- **`comparisons`**: poverty by type of household, benefits and CSG on pensions against published
  figures. Not targets either, and not all good: read them before using a result on one group.
  Two are not tests: property tax (a constant rate on land, whose total is a target) and
  second-home tax (its rate was set on the yield).

### 4.8 Rent incidence: rents held fixed (first-round statutory incidence)

Rents (`loyer`) are inputs that no reform changes. Every reform touching APL or
landlords' taxes is therefore read with **0 % pass-through to rents**: an APL cut
falls wholly on the tenant, and the S3/S3_IFI removal of IR and social levies on
net rents (`policyengine_fr.reforms.lvt_shift`) stays wholly with the landlord.
This is a modelling choice, not an empirical estimate. LVTShift's research note
(`lvtshift-fr/docs/research/apl-rent-incidence.md`, 26 Oct 2026) puts APL-to-rent
pass-through at **0.45 (0.2–0.8)** over 3–8 years (Fack 2005 DD with controls,
Grislain-Letrémy & Trevien, Collinson & Ganong, Nordic and NZ studies), and
landlord rental-income-tax pass-through at **0.10 short run, 0.3 at 5 years,
0.5 long run (0.25–0.75)**, with the land-rent share capitalised into prices.
Beyond the short run, decile results therefore overstate tenants' gains or
losses from an APL reform (landlords capture part of it), and understate tenants'
share of a rental-income tax cut or rise, which the model gives wholly to
landlords. For a land value tax, 0 % pass-through is the expected result (land
rent is capitalised, not shifted), not a simplification. Simplification 21 in `docs/coverage.md`
(cross-repo audit 2026-12-04 §3.3).

### 4.9 Response of taxable income to income tax and CSG

When income tax rises, part of the expected yield is lost because people work less
(real activity) or because income leaves the tax base (avoidance).
`policyengine_fr/behavioral/parameters.yaml` gives both parts for each bracket.
Two corrections were made on 24 December 2026 (figures from the population of that date; the
yield before any response is 12,154 M€ since §4.11):

1. **Same base for the loss and for the yield.** The loss was computed as a share of
   the tax paid by working households, then applied to the tax paid by everyone
   (pensioners and capital income included). For +10 % on all income-tax rates, the
   model booked 7,624 M€ of lost revenue although its own calculation gave 5,826 M€.
   It now books what it calculates.
2. **Top 1 %: 0.35 instead of 0.50** (range 0.20-0.55 instead of 0.20-0.70).
   Piketty, Saez and Stantcheva (2014) split their 0.5 into real activity (0.2 at most),
   avoidance (0) and pay bargaining (at least 0.3). Bargained pay goes to other
   taxpayers or to profits, so it does not leave the tax base. The avoidance part
   (0.20, range 0.10-0.35) is our own estimate. It is close to the French result for the
   top 10 % (0.31 in total) but below studies of the UK 50 % rate: 0.48 for the tax
   authority, 0.31 to 0.95 for Browne and Phillips (2017, IFS W17/12), who warn that part
   of it is timing. With 0.80 for the top 1 %, avoidance would be 36 % of the yield, not 18 %.

| +10 % on all income-tax rates | Before | After |
|---|---|---|
| Yield before any response | 12,451 M€ | 12,451 M€ |
| Share lost, real activity | 33 % | 25 % |
| Share lost, avoidance and departures | 31 % | 18 % |

Households without wages (pensions, capital income) are given no response: they pay
2,937 M€ of the 12,451 M€. Workers' participation in employment is included. The part of avoided income that
later pays other taxes (about 20 %) is **not** deducted here: the budget simulator does it.

### 4.10 Which capital income pays the flat tax

Figures in this section are those of the change it describes. The population was replaced the same
day (§4.11); the capital-income totals and the exempt income described here still apply, the
population settings do not.

Not all capital income that pays social levies pays income tax that year. Gains in a PEA held
for more than five years and housing savings plans opened before 2018 are exempt. Life-insurance
interest pays the social levies each year, but income tax only on withdrawal (CGI art. 125-0 A). Until 26 December 2026 the population had one type of
capital income, set so that CSG on capital reached 17.59 Md€. It then paid the flat tax on
all of it: 20.2 Md€, against 8.43 Md€ in the tax statistics for 2025 income.

There are now two inputs: `revenus_capital` (flat tax and social levies) and
`revenus_capital_exoneres_ir` (social levies only). Income tax on life-insurance withdrawals has no
formula of its own. DGFiP's figure below includes it, so the calibration counts it as flat tax on
`revenus_capital`.

| 2025, Md€ | Before | Now | Tax statistics |
|---|---|---|---|
| Flat tax, income-tax part (12.8 %) | 20.2 | 8.43 | 8.43 (target) |
| of which top 0.1 % | 3.73 | 3.73 | 3.73 (target) |
| of which top 1 % | 12.3 | 5.9 | 6.03 (not a target) |
| of which top 10 % | 16.0 | 7.5 | 7.57 (not a target) |
| CSG on capital | 17.59 | 17.59 | 17.59 (target) |
| Yield of one more point | 1.58 | 0.66 | |

**Source.** DGFiP Statistiques n° 53 (November 2026), table 2, "impôt hors barème". It is
mostly the flat tax, with a few other proportional taxes. Capital income taxed on the
progressive scale by choice is not in it. The two years differ, and each uses its own figures:
2024 was swollen by payments brought forward.

| Md€ | 2024 | 2025 |
|---|---|---|
| Flat tax, income-tax part | 10.24 | 8.43 |
| of which top 0.1 % | 5.60 | 3.73 |
| CEHR (top 0.1 %) | 1.89 | 1.32 |
| CSG on capital | 17.63 | 17.59 |

The 2024 total comes from the 17.7 % fall that n° 53 gives for 2025. The share of the top 0.1 %
(54.7 %) and its CEHR come from n° 41 (November 2025), CSG from the social security accounts
commission (June 2025). Part of the CSG collected in a year is due on the income of the year before,
which these figures do not correct.

**What is estimated.** The exempt income is what remains: CSG on capital ÷ 9.2 %, less rents,
property gains and the flat-tax base. We put in 92 Md€; the calibrated population holds 97 Md€. As a check, the 1.4-point rise in
CSG of 2026, which leaves out life insurance and housing savings, was expected to yield about
1.5 Md€, so its base is about 107 Md€: the 66 Md€ that pay the flat tax plus about 40 Md€ of
exempt income.
Its split between households is less certain. Insee gives the top tenth 58 % of household
financial income in 2023; after removing the flat-tax base, that leaves the top tenth about
36 % of exempt income. This is too low, because Insee also counts regulated savings accounts,
which pay no levy and are spread more evenly. We put in
half (range 36-60 %; 47 % after calibration). The split inside the top tenth is an assumption.

**Rate.** This income has its own rate, `taux_epargne_exoneree_ir`, so that a reform of the levies
on rents does not touch it.

**Effect on the weights.** The former calibration gave the 0.9 % of households below the top
0.1 % three times their number, partly to reach the wealth-tax yield: its "top 1 %" held
885,000 households instead of 317,000. The size of seven income groups is now a constraint, down to the
highest 0.001 % (317 households), and property other than the main home is 1.8 times higher between P99 and P99.9, so that the
wealth-tax yield no longer depends on extra weight. The tenths below P80 are still uneven
(about 2.7 to 4.1 million households instead of 3.17). Holding every tenth at its size also
converges, with a poverty rate of 16.0-16.3 %: within the accepted range since the target was
updated, but not adopted here.

**Side effects.** Poverty rate 15.3 % instead of 14.1 %. The target was 14.4 %, Insee's figure for
2022; it is now 15.4 %, the figure for 2023 and 2024 (Insee Première n° 2117; decided by Patrick
on 26 December 2026). Gini index 0.284 instead of 0.296. The Gini target was
also a 2022 figure; §4.11 updates it. The former Gini was close partly because of the extra weight at the top.

With the richest groups at their real size, several results at the top move:

| 2025 | Before | Now |
|---|---|---|
| Rents and property gains subject to social levies, Md€ | 33.4 | 28.7 |
| Income tax paid by the top 1 %, Md€ | 36.3 | 22.0 |
| Income tax paid by the top tenth, Md€ | 67.9 | 60.8 |
| Net tax cut for households, land value tax S1 / S2 / S3, Md€ | 1.48 / 1.97 / 7.81 | 1.45 / 1.31 / 5.52 |
| Broad wealth tax at 1 % / 2 %, before any response, Md€ | 19.7 / 41.7 | 14.2 / 30.7 |
| Share of the 1 % wealth tax lost to departures | 3.2 % | 3.9 % |

The rate that turns second-home wealth into the second-home tax rises
from 0.315 to 0.360 %, to keep its yield at about 3.0 Md€.

**Benefits.** The RSA and the ASPA count exempt income; the prime d'activité does not (it
counts income subject to income tax, CSS art. L842-4), and nor does housing benefit.

### 4.11 The household population, from census tables

Replaced on 26 December 2026 at Patrick's request. The former population repeated ten types of
household along the income scale. Its poverty rate was right but the wrong people were poor.

**Origin.** `data/census-households.csv.gz` holds 10,500 households simulated by `france-2040-sim`
from Insee's census and projections, pay, unemployment, pension and wealth tables (method:
`docs/HOUSEHOLD_POPULATION.md` in that repository; commit and checksum in
`census-households.source.json`). No line describes a real household. The 1 % with the highest
gross income have 2,500 records.
`population/census.py` turns the file into the model's inputs.

**Weights.** They are adjusted to published totals (income tax before credits 101.7 Md€, CEHR, flat tax
in all and for the top 1 % and 0.1 %, wealth tax, CSG on capital, pay, pensions, unemployment benefit, land) and to the number of tax units taxed at 30 %,
41 % and 45 %. Types of household, ages, retired and working people, owners and the size of 14
income groups are held at their level in the file; since §4.24, types, children and people at work
also within each of the nine lower tenths. Weights of richer households move less.
Half of the change factors lie between 0.82 and 1.10.

**Never fitted: how it compares.** "Former" is the population of the first version of this section
(Gini and poverty then approached through three settings).
These figures were not targets, but we watched them while building: they pointed to errors
in unemployment benefit, single parents' jobs and pay, and pensions, each then corrected with a published source.

| 2025 | Insee, 2024 | Now | Former |
|---|---|---|---|
| Gini | 0.302 | 0.300 | 0.288 |
| Poverty rate | 15.4 % | 15.9 % | 14.9 % |
| D9/D1 | 3.48 | 3.42 | 3.43 |
| Share of the bottom 20 % / top 20 % | 8.4 / 38.8 % | 8.6 / 38.7 % | 9.3 / 38.2 % |
| Median living standard, € a year | 26,740 | 27,280 | 24,710 |
| Poverty: retired people | 10.4 % | 10.7 % | about 35 % |
| Poverty: single-parent families, parent under 65 | 34.0 % | 29.7 % | 2 % |
| Poverty: people under 18 | 22.4 % | 19.2 % | |
| Poverty: living alone, under 65 | 20.2 % | 26.2 % | |
| Poverty: couples without children, under 65 | 6.9 % | 13.0 % | |
| Poverty: living alone / couples, 65 or over | 17.0 / 6.7 % | 19.3 / 4.7 % | |
| People, millions | about 66 | 66.3 | 79 |

"Now" follows Insee's definition: by person, before property taxes, students living alone left
out. The figures in `MicroSimRun.inequality` are after property taxes, so that a reform of them
shows. Mean reference income per tax share is within 10 % of DGFiP's figures (Statistiques n° 53)
for each tenth from the fifth to the top.

**Some details of the law were missing**, and the former population hid them by distorting the weights:

- *Take-up.* Each family of a household decides for itself. New inputs `recours_rsa` and `recours_prime_activite`, true by default. In the
  population 50 % of eligible families claimed the ASPA (by amount since §4.25). For the RSA and the prime d'activité, DREES's take-up
  rates were used first (Études et Résultats n° 1370 and 1379), then replaced on 27 December (§4.16).
- *CSG on pensions* depends on reference income two years earlier. New input `rapport_rfr_n_2`,
  1 by default, 0.883 in 2025 (0.878 in 2024) for tax units with a pension: pensions rose by 7.6 %
  in between, and the model leaves deductible CSG in reference income. It applies to CSG on
  unemployment benefit too, but jobseekers without a pension keep 1: their income two years
  earlier is not known.
- *Untaxed pay.* Replaced on 27 December 2026 by the amounts of tax returns (§4.13).
- *Income tax before credits* is 101.7 Md€ (DGFiP n° 53, as reported by toutsurmesfinances.com), not 100. On the file's own weights the
  model gives about 11 % more; the weights absorb the rest. Not modelled: retirement savings, extra half-shares,
  alimony paid.

**Property.** The file gives property net of loans. About 1,300 Md€ of home loans are added back, by
age of the owner (assumed profile), since local taxes apply to gross values. The wealth tax deducts
them (CGI art. 974, new input `dettes_immobilieres`, 0 by default).

**Effects on published results** (2025, static, Md€)

| | Former | Now |
|---|---|---|
| Income tax +10 % | 12.32 | 12.15 |
| CSG +1 point | 14.73 | 15.00 |
| Pensions -1 % | 2.90 | 2.82 |
| Land value tax S1 / S2 / S3, household taxes | -1.54 / -1.41 / -5.64 | -0.97 / -0.03 / -4.86 |
| Family allowances from the first child | 8.6 | 3.8 |
| Broad wealth tax at 1 % | 13.9 | 21.1 |
| Share spent of a change in pensions / unemployment benefit / VAT | 0.40 / 0.46 / 0.45 | 0.43 / 0.52 / 0.41 |
| Share lost to behaviour: income tax +10 % / CSG +1 point | 43 % / 23 % | 45 % / 14 % (14 to 20 %) |

The wealth tax yields more because savings now sit with fewer, wealthier households instead of
following income. It is a diagnostic, not an estimate. The response on hours and avoidance is now
measured on each household's main earner, not on the reference person: 9 % of working
households would otherwise have had none.

**What depends on the draw.** The same calculations on four random draws of the population:

| | Four draws |
|---|---|
| Income tax +10 %, Md€ | 12.13 to 12.17 |
| CSG +1 point, Md€ | 14.99 to 15.00 |
| Pensions -1 %, Md€ | 2.78 to 2.82 |
| Land value tax S1 / S3, household taxes, Md€ | -1.53 to -0.72 / -5.68 to -4.26 |
| Share lost to behaviour, income tax +10 % / CSG +1 point | 45 to 45.5 % / 14 to 20 % |
| Poverty rate | 15.1 to 15.9 % |
| Effect on poverty, points: pensions -1 % | -0.11, -0.05, -0.01, +0.01 |
| CSG +1 point | -0.46, -0.36, -0.33, -0.32 |
| Income tax +10 % | -0.30, -0.28, -0.28, -0.25 |
| Land value tax S1 | -0.01, +0.02, +0.05, +0.07 |
| Land value tax S3 | +0.04, +0.17, +0.18, +0.31 |

**Do not publish the effect of a small reform on the poverty rate:** for pensions and S1 even the sign is
noise. The poverty line moves with the median, so taxes on the middle lower it. Yields of
income tax, CSG and pensions are stable; the household side of a land value tax is known only
to about half a billion.

**Known errors.**

- RSA 5.2 Md€ against 12, ASPA 0.7 against 3.5, housing benefit 12.4 against 16, prime d'activité 7.3
  against 10, family allowances 11.8 against 14. The model reads a whole year's income where the law reads a
  quarter's, and has no disability benefit (AAH) or disability pensions.
- Too many poor among people living alone and childless couples under 65, too few among single
  parents and children.
- CSG on pensions 26.2 Md€ against 25.4: too few small pensions (13 % of retired people pay none,
  against 29 % in the general scheme).
- 37.7 million tax units against 42.1: students in residences, care-home residents and people
  hosted by others, about 4 % of the population, are left out.
- Rents and property values are those of 2026 in both years.
- Housing-benefit zones and rents are still drawn at random or by simple rules.

**Data.** Insee's targets are those of Insee Première n° 2117 (2024).

**Superseded in part.** The figures of this section are those of 26 December 2026. Sections 4.12 to 4.21
replace the population file, the benefits, the deductions and the pension total.

### 4.12 Benefits, and who has no work

Added on 27 December 2026. The RSA was less than half its official amount. Two causes came first:

- **Benefits were missing**: disability benefit (AAH), disability pensions, complément familial, the
  basic PAJE allowance and the back-to-school grant. Together 34.6 Md€ in 2025 (DREES).
- **Almost nobody was out of work all year** in the household file: 1.5 million people aged 25-64 with
  neither work nor a retirement pension, now 3.9 (0.65 of them receive a disability pension). Corrected in `france-2040-sim`, where months worked now average to
  Insee's employment rates.

The RSA and the prime d'activité now follow the pay of the month (`mois_travailles`), not of the year. So do the ceilings of contributions and the minimum wage used in employers' reliefs: the relief on pay falls from 55.0 to 52.6 Md€.

**Who receives disability benefits.** AAH: Caf's counts by age (June 2025), brought to all schemes
(DREES), less 140,000 people in institutions; 22 % live in a couple (Caf). Disability pensions: 915,000
people (boxes 1AZ to 1DZ, 2024), 12.4 Md€ in 2025 with those of insurers; 27 % at work, the share of the
first category (DREES, EIR 2020). 17 % of AAH recipients work (DREES, end of 2020), *assumed* for low pay. Also *assumed:* ages of people
with a disability pension, around the published mean of 53; spread of their amounts.

**Supplement to the AAH** (majoration pour la vie autonome, 104.77 € a month; added on 31 December 2026). Half of the recipients have an incapacity
of 80 % or more (DREES, end of 2022), drawn at random here. It goes to those on the full rate, with housing benefit and no pay. Taxed interest under 200 € a
year is left out for AAH recipients (*assumed*); otherwise nearly nobody would be on the full rate (the limit was chosen with the 60 % below in mind). The AAH total now includes the supplement, as DREES's does. In 2025:

| | Model | Published |
|---|---|---|
| Recipients on the full rate | 62 % | 60 % (DREES, end of 2023) |
| People with the supplement | 209,000 (a few dozen records) | about 216,000, with the older supplement (a third of those with 80 % or more, DREES) |

| Md€, 2025 | Official (DREES) | Before | Now |
|---|---|---|---|
| AAH | 14.5 | 0 | 14.9 |
| Disability pensions (held) | 12.4 | 0 | 12.4 |
| Allocations familiales | 13.8 | 11.8 | 11.8 |
| Complément familial / PAJE basic / back to school | 2.6 / 2.9 / 2.2 | 0 | 1.6 / 1.9 / 1.6 |
| RSA | 12.3 | 5.2 | 5.3 |
| Prime d'activité | 10.6 | 7.3 | 5.9 |
| Housing benefit | 16.4 | 12.4 | 14.0 |
| ASPA | 4.9 | 0.7 | 0.7 |

Disability pensions are fitted: set on the published total, then held there by the weights. No other amount in
this table is a target. Over four draws of the population, the AAH ranges from 13.9 to 15.2 and the RSA from 5.3 to 6.1.

The AAH income ceiling rises by half for each dependent child (CSS art. D821-2), the amount does not. Family
benefits count wages, pensions, taxed capital income and net rents, less alimony paid.

**Still wrong at that point.** The RSA and the prime d'activité were about half the official amounts: see §4.16.
The ASPA needs small pensions, which are also too few.

### 4.13 Deductions as tax returns show them

Added on 27 December 2026. It replaces the balancing figure of 5.5 % of pay, taken off reference income
for everyone. DGFiP publishes the total and the number of people for each box of the tax return
([« L'impôt sur le revenu : les déclarations nationales »](https://data.economie.gouv.fr/explore/dataset/ir-declarations-2042-nat/),
2024 incomes, file of 7 April 2026).

**Pay that bears CSG but is not taxed, 2024, Md€**

| | |
|---|---|
| Declared pay in the model (base of CSG on earnings, less the rest) | 985.0 |
| On tax returns: wages (1AJ to 1DJ, 1AA to 1DA) | 802.1 |
| Company managers (1GB to 1JB) | 30.7 |
| Self-employed profits (DGFiP Statistiques n° 41) | 85.2 |
| **Gap** | **67.0** |
| of which exempt overtime (1GH to 1JH) | 21.8 |
| Exempt value-sharing bonus (1AD to 1DD) | 2.3 |
| Profit-sharing and top-ups placed (Dares, June 2026) | about 15.3 |
| Unexplained | 27.6 |

The unexplained 2.8 % of pay, plus 4.3 Md€ of allowances for childminders and journalists, is
treated as untaxed for everyone, in the same proportion.

**Deductions, 2024:** actual work expenses 35.3 Md€ for 5.9 million people (instead of the 10 %
allowance), retirement savings 8.1, alimony paid 9.1. Not included: deductible CSG on savings, past
deficits and other charges (about 7 Md€).

**So the 5.5 % was about right for total reference income, for the wrong reasons.** Exempt overtime and
retirement savings count in reference income but not in taxable income: taxable income was overstated.

**Who gets them.** The file gives totals only. Rules, all assumed: overtime among people declaring
6,000 to 60,000 €; placed savings for 6 million people, in proportion to pay; work expenses do not depend on pay, and people claim them
when they exceed the 10 % allowance (their median and spread are set to give both published figures);
retirement savings more often as income rises; alimony by men living alone (minor children) and people of
45 to 67 (adult children).

**Fitted totals.** Overtime, work expenses, retirement savings and alimony are set on the published totals, and
the weights hold them there.

**Test.** On weights not yet adjusted, income tax before credits is 111 Md€ in 2025, 9 % above the
published 101.7. With the former 5.5 %, the same households give 119. On the former population file, the
same change brought it from 107 to 99.5 in 2024, against 98.8 published. Still missing: extra half-shares
(1.4 million people who raised a child alone, 1.6 million with a disability card), which would lower it further.

### 4.14 Care homes, and the pension total

Decided after a question from Patrick on 26 December 2026: people outside ordinary households must be
counted somewhere.

**The total.** Pensions paid, own and survivors': 401.1 Md€ in 2024 and 414.2 in 2025 (DREES, social
protection accounts, items E11-21.1 and E11-22.1, supplementary schemes included), less about 6 paid abroad
(general scheme 4.1 at the end of 2024, supplementary schemes about 2) = **395 and 408 Md€**. The 390 Md€ used on 26 December took
the total of 2024 for that of 2025.

*Check:* tax returns show 374.4 Md€ of retirement pensions in 2024, net of deductible CSG (about 18): 392.

**The residents.** 602,900 people in care homes, by sex and age (DREES, EHPA 2023), at the mean pension of the
widowed, 1,920 € a month at the end of 2024 (the survey does not know their pensions; spread assumed), and 140,000 adults in homes for disabled people.
They receive 14.1 Md€ of pensions in 2025 and pay 0.6 of income tax and 0.8 of CSG.

**How they count.** In every national total, and in the yield of reforms. Not in poverty, inequality or results
by tenth, like Insee. The household weights are adjusted to the national totals less the residents' part.

*Assumed:* half of the residents entitled to the ASPA claim it, the average for people living alone; none receives the RSA.
RSA recipients who are not described by the population were added later (§4.16).

**Left out:** students in residences, workers' hostels, prisons, barracks and religious communities, about 1.5 million people with
the largest households; residents' savings income; housing benefit in homes (about 1 Md€).

### 4.15 Results after sections 4.12 to 4.14

| 2025, measured as Insee does, never fitted | Insee, 2024 | 26 Dec. | Now | Four draws |
|---|---|---|---|---|
| Gini | 0.302 | 0.300 | 0.303 | 0.303 to 0.305 |
| Poverty rate | 15.4 % | 15.9 % | 15.0 % | 14.8 to 15.4 % |
| D9/D1 | 3.48 | 3.42 | 3.44 | 3.44 to 3.50 |
| Poverty: retired people | 10.4 % | 10.7 % | 8.8 % | 8.6 to 9.5 % |
| Poverty: single-parent families, parent under 65 | 34.0 % | 29.7 % | 26.5 % | 26.0 to 28.7 % |
| Poverty: people under 18 | 22.4 % | 19.2 % | 16.7 % | |
| Poverty: living alone, under 65 | 20.2 % | 26.2 % | 29.9 % | |
| Poverty: couples without children, under 65 | 6.9 % | 13.0 % | 13.4 % | |

Insee starts from tax returns, so pay that is not on them (§4.13) is now left out of this measure. With it, the
Gini index is 0.307 and the poverty rate 16.2 %.

**Poverty by type of household has not improved, and is worse for families**: too many poor among people living alone, too few among
families. The total is right partly by compensation.

| 2025, Md€ | 26 Dec. | Now | Four draws |
|---|---|---|---|
| Income tax +10 % | 12.15 | 12.01 | 11.99 to 12.02 |
| CSG +1 point | 15.00 | 15.16 | 15.15 to 15.18 |
| Pensions -1 % | 2.82 | 2.94 | 2.93 to 2.94 |
| Land value tax S1 / S2 / S3, household taxes | -0.97 / -0.03 / -4.86 | -1.60 / -0.76 / -5.75 | S1 -1.60 to -1.08, S3 -5.75 to -4.69 |
| Broad wealth tax at 1 % | 21.1 | 21.0 | |
| Share lost to behaviour: income tax +10 % / CSG +1 point | 45 / 14 % | 45 / 19 % | 45 to 46 / 19 to 27 % |

CSG on pensions is 28.1 Md€ against 25.4 (CCSS): too few small pensions, as before.

These were the results before §4.16.

### 4.16 RSA and prime d'activité: families paid, not take-up rates

**The shares and results of this section were revised with the new household file (§4.17), then with corrected rules (§4.21) and a file with homes by income (§4.22); shares paid set again in §4.23 and §4.24.**

Added on 27 December 2026. With DREES's take-up rates both amounts were about half the official ones. The
two causes differ:

| Millions of families, on average | Entitled here | Entitled, DREES | Paid, DREES |
|---|---|---|---|
| RSA | 1.56 | 1.5 to 1.7 (ordinary housing, end of 2021) | 1.85, all France, end of 2023 |
| Prime d'activité | 4.6 | 6.6 to 7.1 (end of 2021) | 4.8, end of 2024 |

- **RSA: not a shortage specific to this population.** DREES's own simulation, on Insee's survey matched with tax and Caf files,
  finds as many entitled families as here. But that survey sees about 20 % fewer recipients than there are in the same housing (DREES,
  Dossier n° 92, 2018), and the RSA is also paid overseas and to people without ordinary housing. Taking off 35 % for
  non-take-up from a number that is already short counts the shortfall twice.
- **Prime d'activité: too few entitled families here.** Pay is the same in every month worked, whereas
  the benefit follows the last three months. DREES's rate belongs to its larger number.

**What is done.** The share of entitled families that are paid is set by type of family, to come close to the
number of families really paid. The aim starts from Caf's figures (mean of June and December 2025):

- 89.5 % of the RSA and 96 % of the prime d'activité are paid outside the overseas departments (Caf, amounts);
- 90 and 95 % of that in ordinary housing (DREES, Dossier n° 92, table 1, amounts of 2018);
- plus 3 % for overseas households, which the file describes with the rates of the whole country (assumed);
- plus the farmers' scheme (MSA), 1.5 % of the RSA and 3.3 % of the prime d'activité.

| Thousands of families a month | Caf, all | Aim | Entitled here | Share paid | Paid here |
|---|---|---|---|---|---|
| RSA: alone | 1,045 | 880 | 951 | 0.93 | 880 |
| Single parent | 588 | 495 | 409 | 1 (cap) | **409** |
| Couple | 42 | 35 | 84 | 0.40 | 38 |
| Couple with children | 157 | 132 | 118 | 1 (cap) | **118** |
| Prime d'activité: alone | 2,547 | 2,475 | 2,489 | 0.99 | 2,460 |
| Single parent | 973 | 945 | 778 | 1 (cap) | **778** |
| Couple | 250 | 243 | 488 | 0.51 | 242 |
| Couple with children | 778 | 755 | 868 | 0.865 | 759 |

In bold: the aim is not reached, by 11 to 18 %, although every entitled family is paid. The same shares are used for 2024.

**RSA recipients the population does not describe** are added to national totals and to the yield of reforms, like
care homes (§4.14), not to poverty, inequality or results by tenth: overseas departments (1.28 Md€, Caf, less
0.2 already in the file) and people without ordinary housing (10 % of the rest, 1.10 Md€). They are counted as 320,000 people alone without other
income, which gives 2.2 Md€; it is a way to carry the amount, not a number of families. It follows the RSA rate in reforms. The prime d'activité of the same people (about 0.6 Md€) is not added.

| 2025, Md€ | Official (DREES) | Before | Now | Four draws |
|---|---|---|---|---|
| RSA | 12.3 | 5.3 | 9.9 | 9.9 to 10.8 |
| of which described households | about 10.1 | 5.3 | 7.7 | |
| Prime d'activité | 10.6 | 5.9 | 10.2 | |
| of which described households | about 10.0 | 5.9 | 10.2 | |

In 2024: RSA 10.1 (official 12.0), prime d'activité 10.8 (10.6).

The *numbers* of families are now fitted; the amounts are not.

**What this costs.** Taking up a benefit can no longer be simulated: a reform that makes payment automatic
needs DREES's numbers of non-claimants, not these shares. In particular, single parents and couples with children entitled to
the RSA here are all paid, which is not true of the country.

**Effect on results that are never fitted**

| 2025 | Insee, 2024 | Before | Now | Four draws |
|---|---|---|---|---|
| Gini | 0.302 | 0.303 | 0.299 | 0.299 to 0.300 |
| Poverty rate | 15.4 % | 15.0 % | 14.2 % | 13.9 to 14.5 % |
| D9/D1 | 3.48 | 3.44 | 3.35 | 3.35 to 3.40 |
| Poverty: living alone, under 65 | 20.2 % | 29.9 % | 27.2 % | |
| Poverty: single-parent families, parent under 65 | 34.0 % | 26.5 % | 24.4 % | 22.9 to 25.8 % |
| Poverty: people under 18 | 22.4 % | 16.7 % | 15.7 % | |

**Total poverty is now too low by about one point**, and further from Insee for families; the earlier total was
right partly because benefits were too small. Reform yields hardly move: CSG +1 point 15.06 Md€ (15.16), income tax and pensions unchanged. The share
lost to behaviour goes from 45 to 46 % for income tax +10 % and from 19 to 20 % for CSG +1 point.

**Still missing:** about 2.4 Md€ of RSA in described households, for single parents above all; the prime d'activité's
monthly changes of pay; people hosted by relatives (about 17 % of recipients of a minimum income, DREES).

### 4.17 Families: work, child support, and poverty by number of children

Added on 27 December 2026. Poverty hardly depended on the number of children. In France it rises
steeply. Two corrections, neither fitted to poverty:

1. **A new household file** (`france-2040-sim`, commit `5a0bb75`, `docs/HOUSEHOLD_POPULATION.md` there): jobs of parents by number
   and age of children, pay gap between mothers and fathers, diploma, sizes of families with a child under 18,
   owners and social tenants by type of household, all from Insee; capital income at 68 Md€.
2. **Child support.** Every single parent used to receive either child support or the family support allowance (ASF).

Disability benefits (§4.12) now reach the published number of people whatever the draw. Before, the number of
disability pensions varied by about 6 % with the draw. Over four draws the AAH now ranges from 14.3 to 15.0 Md€ (13.9 to 15.2 before).

| Single parents | Before | Now | Published |
|---|---|---|---|
| Paid the ASF, thousands | 1,150 | 930 (set), 884 once weighted | 931 (Caf, June 2025) |
| of which 1 / 2 / 3 children or more | not checked | 448 / 290 / 192 (set) | 450 / 292 / 190 |
| ASF, Md€ a year | 4.0 | 3.7 | 3.3 (271 M€ in June 2025, Caf) |
| Receive alimony, all single parents | 1 in 2 | 1 in 5 (follows from the numbers below) | 1 in 5 (Insee, Occitanie 2015 and Bourgogne-Franche-Comté 2018) |
| with a child under 18 | | 28 % | not published |
| Neither, with a child under 18, thousands | none | about 570 | not published |

- Alimony received: 1.19 million people and 5.2 Md€ (tax returns, boxes 1AO and 1BO, 2024 income), 4.8 Md€ once the weights are adjusted. Half goes to single
  parents, 30 % to couples with children, the rest to others, with amounts by type: Insee, for one region. *Assumed* to hold for the country.
- Between families, alimony follows the reference table of the Ministry of Justice: 13.5 % of the other parent's income for one
  child, 11.5 % each for two, 10 % each for three. The mean of each type of household stays Insee's.
- **The ASF costs 0.4 Md€ too much:** here every child of the family opens the right; in reality some do not.
- New input `recours_asf` (true by default): shared custody without support, agreements, nothing asked for.
- *Assumed:* the ASF and alimony do not depend on income. In reality 13 % of families paid the ASF receive a little
  support as well (Cnaf, 2023); here none do.

**Never fitted: poverty by number of children**

| % | Before | Now | Four draws | Insee, 2021 |
|---|---|---|---|---|
| Single parent, 1 child | 29.0 | 21.5 | 21.0 to 23.2 | 22.7 |
| 2 children or more | 20.1 | 25.1 | 23.7 to 27.1 | 38.6 |
| Couple, 1 child | 12.1 | 9.0 | 8.5 to 9.5 | 7.6 |
| 2 children | 13.4 | 11.6 | 11.3 to 12.5 | 9.0 |
| 3 children or more | 9.5 | 20.8 | 15.5 to 20.8 | 25.5 |

The file in use is at the top of the range for large couples: the mean of the four draws is 17.7.

| | Before | Now | Four draws | Insee, 2024 |
|---|---|---|---|---|
| Poverty rate | 14.2 % | 14.5 % | 14.3 to 14.5 % | 15.4 % |
| People under 18 | 15.7 % | 18.3 % | 16.8 to 18.3 % | 22.4 % |
| All single-parent families, parent under 65 | 24.4 % | **23.4 %** | 23.4 to 24.8 % | 34.0 % |
| Living alone, under 65 | 27.2 % | 28.9 % | 27.1 to 28.9 % | 20.2 % |
| Retired | 8.8 % | 8.6 % | 8.6 to 9.1 % | 10.4 % |
| Gini | 0.299 | 0.301 | 0.300 to 0.301 | 0.302 |
| D9/D1 | 3.35 | 3.36 | 3.34 to 3.39 | 3.48 |

**Single parents as a whole are no closer to Insee.** Poverty now rises with the number of children, but its level for them has not moved.

| Benefits never fitted, Md€, 2025 | Before | Now | Official |
|---|---|---|---|
| Allocations familiales | 11.8 | 13.1 | 13.8 |
| Complément familial | 1.6 | 2.1 | 2.6 |
| Housing benefit | 14.0 | 14.7 | 16.4 |
| AAH (number of people fitted) | 14.9 | 15.0 | 14.5 |
| RSA (numbers of families fitted) | 9.9 | 9.7 | 12.3 |
| Prime d'activité (same) | 10.2 | 10.3 | 10.6 |

**RSA and prime d'activité: new shares of entitled families paid** (§4.16 for the method). There are now more entitled people alone for the RSA, and fewer
families for the prime d'activité.

| Thousands a month | Aim | Entitled | Share paid | Paid |
|---|---|---|---|---|
| RSA: alone / single parent / couple / couple with children | 880 / 495 / 35 / 132 | 1,053 / 391 / 87 / 95 | 0.84 / 1 / 0.36 / 1 | 877 / **390** / 39 / **94** |
| Prime d'activité: same | 2,475 / 945 / 243 / 755 | 2,553 / 835 / 452 / 647 | 0.965 / 1 / 0.54 / 1 | 2,467 / **831** / 246 / **646** |

In bold: below the aim, by 12 to 29 %, although every entitled family is paid.

**Results that move**

| 2025, Md€ | Before | Now | Four draws |
|---|---|---|---|
| Income tax +10 % / CSG +1 point / pensions -1 % | 12.01 / 15.06 / 2.94 | 12.00 / 15.03 / 2.93 | 11.99 to 12.01 / 15.01 to 15.09 / 2.89 to 2.93 |
| Land value tax S1 / S2 / S3, household taxes | -1.60 / -0.75 / -5.75 | -1.19 / -0.26 / -5.03 | S1 -1.28 to -0.73, S3 -5.28 to -4.15 |
| Broad wealth tax at 1 % | 21.0 | 21.1 | |

**Land value tax: the household part is worth 0.4 to 0.7 Md€ more** with this file. As before, it is known only to about half a
billion, so the change is within what another draw can do. The part due to ownership by type of household was not isolated.

**Still wrong.** Poverty is too low for single parents of several children (11 to 15 points) and couples with three or more (5 to 10), too
high for couples with two (2 to 4) and for people living alone (7 to 9): their median living standard is 22,300 € for 25,000 (Insee, 2024).

**Tests.** `tests/test_population_calibration.py`: ASF and alimony against Caf and tax returns; poverty must rise
with the number of children, with no setting for it. Single parents have a limit of their own (12 points, 16 with several children; 10 for
other groups): a known gap, not an accepted result. `france-2040-sim` tests the household file itself, and `Destinie-test-engine`
compares jobs and pay by family with Insee's pension model.

### 4.18 People living alone: students

**Revised in §4.22 (625,000 students instead of 740,000) and §4.23 (610,000).** The figures below are those of 27 December.

> **The "poor students" in plain words.** About 740,000 students living alone are in the population. The model gives all of them an income
> below the poverty line, because it sees neither help from parents nor grants: only wages, a housing benefit, and no RSA, to which they have
> no right. **This says nothing about how students really live.**
>
> | Where | Students living alone |
> |---|---|
> | Poverty rate, Gini, D9/D1 | **Left out**, as Insee leaves out student households. With them, poverty would be 14.8 % instead of 14.3 (14.1 since §4.21) |
> | Results by tenth of income | **Kept.** They are 23 % of the poorest tenth: read that line with care |
> | National totals and yields of reforms | **Kept** |
>
> Their number is an assumption, confirmed by Patrick on 27 December 2026: it brings people living alone to the number in Insee's table, but Insee's survey
> itself leaves out fewer students. With the smaller number, poverty among people living alone would be 28.5 % instead of 25.2.
> The same note, in French, goes with the figures in `microsim-snapshot.json` (`baseline.students_living_alone`).

Added on 27 December 2026. People under 65 living alone were too often poor: 28.9 % (27.1 to 28.9 over four draws) for 20.2 %
(Insee, 2024). Three explanations were tested:

| Explanation | Result |
|---|---|
| Too few students left out; those with a small job counted as poor workers | **Yes, 3 to 4 points,** if the number below is right. Corrected here. |
| Insee's low yearly pay (first decile 6.4 times below the median) applied to household heads only, young people at home added on top | No: 6.3 for everyone with pay, at home or not |
| Pay by age: too low at 25-49 (by 6 %), too high from 55 (by 10 %) against Insee, 2023 | Real, but worth under half a point here. Not corrected. |

**How many students: the assumption that matters.** Insee leaves out of its poverty figures the households whose reference person is a
student. Here only people under 25 with no pay at all were left out (404,000, or 467,000 once weighted). Now 740,000 people are, before and
after weighting: 665,000 under 25 and 75,000 from 25 to 29.

- **What sets the number: a difference.** Insee's poverty table holds 6.57 million people under 65 living alone (1.327 million poor,
  20.2 %). On the same field this population has about 7.31 million, students included: 7.46 less 2 % for the difference in field (66.3 million
  people here, about 65 in ordinary housing in mainland France: an estimate). With 3 %, the number would be 660,000.
- **Cross-check:** 28.7 % of students of mainland France live alone, student residences not included (2022 census), or about 0.8 million, one in ten
  aged 25 or more (one region). Some are apprentices, whom the survey counts as at work.
- **More than Insee's survey itself leaves out:** 6.3 % of people aged 18-24 (2018), about 0.33 million. A likely reason, *not verified*: many students
  who live alone in the census are counted with their parents in the survey. If so, those parents' living standards are lower there than here, a small
  part of the gap for families. Another possible reading is that too many young people live alone here. Either way, Insee's group has 6.57 million
  people, and the rate is compared with that group.

| People left out | Living alone, poor, % | Everyone, poor, % |
|---|---|---|
| None | 32.3 | 14.8 |
| 405,000 (the survey's number, and 75,000 from 25 to 29) | 28.5 | 14.5 |
| 660,000 | 26.1 | 14.4 |
| **740,000** | **25.2** | **14.3** |
| 800,000 | 24.7 | 14.2 |

**Who they are.** People alone who do not work all year, earn less than 78 % of the minimum wage and have neither unemployment nor
disability benefit. Under 25, those without pay first (62 % of students here; about seven in ten have no job in the census), then drawn whatever
their pay; from 25 to 29, drawn. Drawing them all makes no difference (25.3 %). They receive neither the RSA (CASF art. L262-4) nor the
in-work benefit (CSS art. L842-2). 156 records, about 20 of them aged 25 to 29.

Shares of entitled families paid, set again on the same aims: people alone 0.875 for the RSA and 1 for the in-work benefit; the others unchanged. Set again since: §4.21, with the results that follow.

| % | §4.17 | Now | Four draws | Insee |
|---|---|---|---|---|
| Living alone under 65: poor | 28.9 | 25.2 | 24.1 to 25.2 | 20.2 (2024) |
| of whom at work or looking for work | 21.7 | 17.3 | 16 to 17 | 13 (2021) |
| others | 55.7 | 54.7 | 52 to 56 | 41 to 42 (2021) |
| Share neither at work nor looking (not fitted) | 20.9 | 21.3 | 20 to 21 | 20.4 (2021) |
| Median living standard, € | 22,300 | 23,400 | | 24,980 (2024) |
| Everyone: poor | 14.5 | 14.3 | 14.0 to 14.3 | 15.4 (2024) |
| Gini | 0.301 | 0.299 | 0.298 to 0.299 | 0.302 (2024) |
| D9/D1 | 3.36 | 3.33 | 3.31 to 3.37 | 3.48 (2024) |

With the law of 2024: living alone 22.8 %, everyone 14.2 %.

**The overall figures move away from Insee's** (poverty by 0.2 point): too many poor among people living alone was partly making up for too few among families.
Reform yields do not move: CSG +1 point 15.02 Md€, income tax +10 % 12.00, pensions -1 % 2.93, land value tax S1 -1.18.

**Still wrong: 4 to 5 points too many**, a little under half from people neither at work nor looking. Known or likely causes, not corrected:

- the supplement to the AAH for people who live independently was not modelled. Added since (§4.12): 0.2 point fewer poor, no more;
- the number of RSA recipients is set on Caf's files. Insee's survey sees fewer of them (about 20 % in 2018, §4.16), so part of the
  gap may be on its side.

**Ranges are wider than four draws show for small groups.** While testing, a small change in the pay of people over 58 took poverty among single parents of
two children or more from 25 to 30 %, outside the range of §4.17 (23.7 to 27.1).

### 4.19 The property wealth tax (IFI), by bracket

Added on 27 December 2026. The yield was right, but it came from too few people with too much property. The land value tax reforms that
abolish the tax (S2_IFI, S3_IFI) then looked like a much larger gain at the very top than they are.

**What changed.** Payers are the tax units with the most taxable property, in the same order as in the household file. The size of their
base is set so that each bracket has the published number of payers and mean tax (`population/wealth_tax.py`). The weights then hold the
number of payers in each bracket; they still converge (5 steps, factors within 0.25 to 4).

**Only the base of this tax moves.** Property values also carry the yearly transfer duties (DMTO), which all land value tax reforms abolish. The
correction is therefore a separate input, `ecart_assiette_ifi` (0 by default). Land, local taxes and transfer duties do not change.
The diagnostic broad wealth tax does not use it either.

| 2025, taxable property | Published: payers, thousands / mean tax, € | Before | Now |
|---|---|---|---|
| 1.3 to 2.57 M€ | 142.5 / 5,400 | 120.0 / 4,584 | 142.9 / 5,591 |
| 2.57 to 5 M€ | 40.2 / 17,487 *(estimate)* | 19.3 / 22,744 | 40.0 / 17,205 |
| 5 to 10 M€ | 8.6 / 49,194 *(estimate)* | 5.5 / 56,888 | 8.5 / 48,838 |
| over 10 M€ | 2.3 / 189,200 | 3.1 / 332,917 | 2.3 / 187,049 |
| All payers | 193.6 | 147.8 | 193.7 |
| Yield, M€ | 2,332 | 2,332 | 2,332 |

**Sources.** 2024: DGFiP Statistiques n° 33 (186,094 payers, 2,159 M€, shares and mean tax by bracket), as already used in
`france-2040-sim`. The brackets add up to 186,168 because the published shares are rounded. 2025: [n° 45](https://www.impots.gouv.fr/sites/default/files/media/9_statistiques/0_etudes_et_stats/0_publications/dgfip_statistiques/2026/num45_04/dgfip_stat_45_ifi_2025.pdf) (April 2026): 193,600 payers, 2,332 M€; first bracket 33 % of the tax,
5,400 € on average; above 10 M€, 436 M€ and 189,200 €. *Estimate:* the two middle brackets share the rest in their proportions of 2024.

**Checked on 28 December 2026** (search by Gemini, then by Claude). The file of n° 33 still cannot be opened (maintenance), so the mean tax to the euro and the exact number of payers of 2024 were not read again.
What was read agrees:

| | Published | Here |
|---|---|---|
| 2024, all (n° 45, which compares both years) | 186,100 payers; 2,159 M€; 11,600 € on average | 186,094; 2,159; 11,602 |
| 2024, share of payers by bracket ([Vie publique](https://www.vie-publique.fr/en-bref/298327-impot-sur-la-fortune-immobiliere-186-000-foyers-redevables-en-2024), from n° 33) | 74 / 20.5 / 4.4 / 1.1 % | 74.0 / 20.5 / 4.4 / 1.14 % |
| 2024, share of the tax | 34 / 30.8 / 18.5 / 16.6 % | 34.0 / 30.8 / 18.6 / 16.6 % |
| 2024, mean tax, thousands of € | 5 / 17 / 49 / 169 | 5.3 / 17.5 / 49.1 / 168.9 |
| 2025, middle brackets (n° 45): mean tax | over 17,000 / about 49,000 € | 17,487 / 49,194 € |
| 2025, share of the tax: 2.57 to 5 M€ / over 5 M€ | 30 / 37 % | 30.1 / 36.9 % |

One published figure does not fit: n° 33 gives a mean tax of 10,900 € for 2024, as quoted by Vie publique and the press. It does not follow from its own total (2.2 Md€ for 186,000 payers) nor from its shares
by bracket, and n° 45 gives 11,600. It is not used.

The 2024 total was 2,280 M€, with no source; it is now 2,159. The published tax is after gifts and the 75 % cap, which the model does not apply: the
bases absorb them, so the largest are a little too low. They also absorb every other error of the household file on this base. Tax units with more property than the
number of payers allows are placed just under the threshold (1,299,900 €): **a reform that lowers the threshold would tax them all at once, so do not simulate one.**

**Effect on land value tax reforms** (2025, static, gain of households in Md€; groups by living standard)

| | All: before | now | Top 1 %: before | now | Top 0.1 %: before | now |
|---|---|---|---|---|---|---|
| S1 | 1.18 | 1.15 | 0.73 | 0.69 | 0.44 | 0.38 |
| S3 | 5.03 | 4.79 | 3.50 | 3.25 | 2.25 | 1.93 |
| S3_IFI | 5.67 | 5.44 | 5.51 | 5.05 | 3.85 | 2.98 |

S3_IFI is worth 94,100 € a year per household of the top 0.1 %, instead of 121,300. S1 and S3 do not touch this tax; they move because the
weights do. In total, that is less than the gap between draws of the population (§4.15).

**Who the payers are by income: wrong here, largely corrected in §4.22.** This was tested, not fitted.

| | Published | Before | Now |
|---|---|---|---|
| Share paid by the 40,700 tax units with the highest income | **15 %** (2022) | 68 % | **45 %** |
| Tax units both in the top 0.1 % by income and by property, thousands | 6.9 (2022) | 19.9 | 19.3 |
| Mean income of payers, thousands of € | 322 (2025) | 389 | 328 |
| Income below which are 20 / 40 / 60 / 80 % of payers, thousands of € | 62 / 98 / 146 / 257 (2022) | | 80 / 101 / 179 / 340 |
| Mean income by bracket, thousands of € | 208 / 411 / 858 / 2,539 (2022) | | 149 / 472 / 1,197 / 5,684 |
| Share paid by the top 1 % by income | not found | 88 % | 75 % |
| Share paid by the top 1 % / 0.1 % by living standard | not found | 92 / 71 % | 83 / 47 % |

Sources, read directly: National Assembly, inquiry report n° 3056 (2026), pp. 21 and 143-144 (15 %; 6,900); Comité d'évaluation des réformes de la fiscalité du
capital, final report, October 2023, tables A17 and A23 (income of payers, DGFiP). The 322 is DGFiP n° 45: declared income,
where the model has reference income.

*Why:* the household file gives the most property to the people with the most income far more often than in reality. Keeping each household's rank cannot
correct that. It has to be done where the file is made, in `france-2040-sim`, and it bears on land as well.

*What it changes, our calculation:* if the top 0.1 % paid 15 % of the tax instead of 47 %, abolishing it would bring them 0.35 Md€ instead of 1.11,
and S3_IFI about 2.2 Md€ instead of 3.0, before any change in the land they own. The corrected file gives 0.74 Md€ for S3_IFI (§4.22).

**Also left out:** some published payers live abroad; here all are resident households.

### 4.20 The same population in later years

Added on 27 December 2026. `france-2040-sim` ages the household file year by year. A file of a later year can now go through the
law of the base year: `SyntheticFrancePopulation(2025, households=later_file, start=base_population)`. Without these two arguments
nothing changes. This is a projection under assumptions, not a forecast; no published figure exists to check it against.

**How totals are carried forward.** For each tax or income that the weights are adjusted to, the law is applied to both files before any adjustment. The
published total of the base year is multiplied by the ratio of the two results. The weights of the later year are then adjusted as usual. The gap
between model and published figures is therefore assumed to stay the same in proportion.

| What | In a later year |
|---|---|
| Households, pay, pensions, unemployment benefit, property, capital income | Follow the file |
| Taxes, and tax units at 30 % and more | Follow the law applied to the file |
| Home loans | Follow property. Share of owners with a loan: constant at each age |
| Taxed and untaxed capital income | Follow the file's taxed capital income; the split between income groups stays that of the base year |
| Overtime, untaxed pay, work expenses, retirement savings | People: follow the number of earners. Amounts: follow total pay |
| Alimony paid and received | People: follow the number of households. Amount for each: follows pay per earner |
| Families paid the family support allowance (931,000) | Follow the number of single parents with a child under 20 |
| Students living alone (630,000 since §4.25) | Follow the number of people aged 18 to 29 |
| Wealth tax (§4.19) | Bases follow property per household, thresholds follow pay: more property brings more payers and more tax |
| Disability benefit and disability pensions | People: follow the number aged 20 to 64. Amount of a pension: follows pay, as thresholds do |
| Shares of entitled families paid the RSA and the in-work benefit | Constant |
| Share of those entitled who claim the ASPA (§4.25) | Same rule by amount expected |
| Share of income spent, by income group, and its scale | Constant: total consumption is not set again on a published figure |
| People in care homes and homes for disabled people, RSA recipients whom the file does not describe | **Constant, number and amounts** |

**Care homes.** `france-2040-sim` now sends people to a care home at published rates (626,000 residents in 2026, 892,000 in 2056, its run of 28 December)
and takes them out of its households. Poverty and results by tenth therefore leave them out in every year, as Insee does. National totals here
still count the 602,900 residents of the base year: in later years, their pensions and benefits are up to about a third too low, which is about 0.5 %
of all pensions.

**The assumption that matters: thresholds follow average pay.** The law stays that of the base year, in its euros. The caller divides
amounts by the growth of average pay, which amounts to raising every threshold, benefit and rent as fast as pay. In law most of them follow prices.
Over thirty years this matters a great deal:

- if thresholds followed prices, more income would be taxed at higher rates, and benefits would fall behind pay: more tax, less
  spending on benefits and more poverty than shown here;
- to test it, give amounts net of the growth of prices only: thresholds then follow prices, but so do rents and the pay limits below.

**What is wrong with it.**

- Rents paid (330 or 480 € and 80 € a person) and the pay limits used to choose people (executives, overtime, disability benefit) are fixed amounts, so
  they too follow pay. Rents have an index of their own.
- The CSG rate of a pension uses the income of two years earlier, with the growth of pensions of 2023 to 2025, when inflation was high. With lower inflation, some
  pensioners would pay a higher rate.
- Pensions of people in care homes keep pace with pay. In the file, the mean pension falls by about 10 % against pay by 2056: up to about 1.4 Md€ too much, out of 446.
- Behaviour, health and claiming are those of the base year at a given age. The number of students depends only on the number of young people, though
  many more of them live alone in the file of 2040 (2.9 million under 30, for 1.9 in 2026).
- The later file is one random run. Small groups move from one run to the next.

A total which is nothing in one of the two files stops the calculation: its growth has no meaning. A later population cannot serve as the start of another.

### 4.21 RSA and in-work benefit: housing deduction and increase for isolation

Added on 27 December 2026. An expert reviewer checked typical households by hand and found two errors in the in-work benefit. Both were
real, and the RSA had them too.

**1. Housing deduction (forfait logement).** It was taken off every family. The rule now followed, for both benefits:

| Situation | Deducted |
|---|---|
| Tenant with housing benefit | The housing benefit, up to 12, 16 or 16.5 % of the basic amount for 1, 2, 3 people or more |
| Tenant without housing benefit | Nothing |
| Owner still repaying the home loan (new input `proprietaire_accedant`, false by default) | Nothing |
| Owner without a loan, or housed for free | The full amount |

Without a rent, the model still takes a household as owning its home without a loan, or housed for free. **Enter the rent of a tenant, or their in-work benefit
will be too low.** An adult child hosted by parents is taken as housed for free.

**2. Increase for isolation.** Every single parent had it, whatever the age of the children. It is now due until the youngest child is three
(`majoration_isolement`). It is also due for twelve months, within the eighteen that follow a separation, a death or the arrival of a child. The model does
not know that date: new input `isolement_recent`, **false by default and in the household population**. Pregnancy is not modelled.

The model's own example of a single parent (12,000 € gross, child of 6, no rent) loses 1,839 € a year.

**What was read.** Read: the RSA rules in the decree of 15 April 2009 (CASF arts. R262-1, R262-2, R262-9, R262-10), reprinted in
[Unédic circular 2009-20](https://www.unedic.org/ged/documents/circulars/pdf/ci200920.pdf), so in their first version; art. L262-9 in the bill adopted by the
National Assembly in 2008 (text n° 210); the Conseil d'État's summary of its decision n° 488198 (1 October 2024: housing benefit counts up to the full deduction); Service Public,
[RSA](https://www.service-public.gouv.fr/particuliers/vosdroits/F24613) and [in-work benefit](https://www.service-public.gouv.fr/particuliers/vosdroits/F2882)
(checked by them on 1 December 2026: twelve months, eighteen, three years); the Government's answer to
[oral question n° 1642](https://www.assemblee-nationale.fr/dyn/14/questions/QANR5L14QOSD1642.pdf) (2017: no deduction for owners still repaying a loan, for either benefit);
the code of `openfisca-france`, which has the same rules. **Current text, 28 December 2026.** Gemini read the
articles in force on Légifrance and reported them clause by clause, in its own words, at Patrick's request: CASF [R262-9](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048841599) (since 31 December 2023) and
[R262-10](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038928638) (1 September 2019); CSS [R844-3](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048841687) (31 December 2023), [R844-4](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038929265) (1 September 2019),
[L842-7](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000031077047) (1 January 2016) and [R842-5](https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000033979182) (3 February 2017). They match the rules above. Claude could open only R844-4, which says the same;
the others remain a second-hand reading. Three clauses are not modelled:

- people whom housing benefit does not count (dependants of 21 to 24) are left out of the deduction of families paid that benefit (R262-10, R844-4);
- the increase is shorter when it is claimed more than six months after the event (R842-5);
- a parent whose partner lives abroad is not isolated (L842-7).

**Typical households, law of 2025**, disposable income in € a year. Full-time minimum wage: 21,622 € gross, 17,116 net. Tenants at 600 € a month (private) or
400 (social), zone 2: the result is the same at both rents, since both are above the rent ceiling of housing benefit.

| | Before | Now | Change |
|---|---|---|---|
| Alone, minimum wage, tenant (no housing benefit) | 19,154 | 20,062 | +908 |
| Couple, two minimum wages, children of 8 and 10, tenant (same) | 39,484 | 41,732 | +2,248 |
| Mother alone, minimum wage, child of 8, tenant (housing benefit 2,544) | 27,721 | 26,116 | -1,605 |
| Mother alone, minimum wage, child of 1, tenant (same) | 27,295 | 27,295 | 0 |
| Alone, no income, tenant at 600 € (housing benefit) / 900 € (none) | 10,420 / 6,799 | 10,420 / 7,726 | 0 / +927 |
| Mother alone, no income, child of 8, tenant | 17,992 | 16,353 | -1,639 |
| Mother alone, no income, child of 1, tenant | 17,566 | 17,566 | 0 |
| The first three, owners without a loan | 19,154 / 39,484 / 25,177 | 19,154 / 39,484 / 23,572 | 0 / 0 / -1,605 |

By hand, alone at the minimum wage, December 2025: 633.21 + 184.27 - 40.15 % of 1,426.33 = 244.81 € a month, against 168.83 with the deduction.
The reviewer's changes are close (+898, +2,312, -1,654). The reviewer's levels are higher than these, before and after (19,702 before, for the first), so the inputs were not the same.

**In the household population.** Owners with a loan are drawn by age: 91.8 % of owners under 40, 77.8 % at 40-49, 31.0 % at 50-64, 4.3 % from 65 (our calculation from
Insee, *Revenus et patrimoine des ménages* 2024, sheet 2.8, table 2). The draw does not depend on income or on the loans of §4.11.

Shares of entitled families paid, set again on the same aims (§4.16). The new rules make more families entitled, couples with children above all:

| Thousands a month, 2025 | Aim | Entitled: before | now | Share paid: before | now | Paid now |
|---|---|---|---|---|---|---|
| RSA: alone | 880 | 995 | 1,023 | 0.875 | 0.85 | 880 |
| Single parent | 495 | 393 | 357 | 1 | 1 (cap) | **357** |
| Couple | 35 | 89 | 101 | 0.36 | 0.27 | 35 |
| Couple with children | 132 | 96 | 117 | 1 | 1 (cap) | **117** |
| In-work benefit: alone | 2,475 | 2,479 | 2,658 | 1 | 0.93 | 2,471 |
| Single parent | 945 | 831 | 772 | 1 | 1 (cap) | **772** |
| Couple | 243 | 469 | 593 | 0.54 | 0.45 | 236 |
| Couple with children | 755 | 650 | 941 | 1 | 0.80 | 764 |

In bold: below the aim. Couples with children now reach it for the in-work benefit; single parents are further from it, by 28 and 18 %.

**Test, not fitted: families paid the increase for isolation.** Caf publishes them
([RSA](https://data.caf.fr/explore/dataset/rsa_s_type_sitfam_d_nat/), [in-work benefit](https://data.caf.fr/explore/dataset/ppa_s_type_sitfam_d_nat/), mean of June and December 2025,
single parents with a child; pregnant women, about 13,000 and 19,000, left out).

| Thousands a month | Caf, all | Same field as here (§4.16) | Before | Now |
|---|---|---|---|---|
| RSA | 194 | 163 | 393 | 124 |
| In-work benefit | 198 | 192 | 831 | 73 |

Before, two to four times too many; now too few, as expected without recent separations. **Sensitivity, not applied:** if 11.5 % of single parents, drawn at random, were in
their twelve months, the numbers would be 165 and 187, both close to Caf's. The RSA would cost 0.08 Md€ more, the in-work benefit 0.17, and poverty
would be 0.07 point lower (single-parent families: 0.6).

**Results that move**

| 2025 | Published | Before | Now |
|---|---|---|---|
| RSA / in-work benefit, Md€ | 12.3 / 10.6 (DREES) | 9.7 / 10.3 | 9.4 / 10.5 |
| Poverty rate (never fitted) | 15.4 % (Insee, 2024) | 14.3 % | 14.1 % |
| Gini | 0.302 | 0.299 | 0.299 |
| D9/D1 | 3.48 | 3.33 | 3.35 |
| Poverty: single-parent families | 34.0 % | 24.0 % | 26.1 % |
| Couples with one or two children | | 10.7 % | 9.4 % |
| Living alone, under 65 | 20.2 % | 25.2 % | 25.5 % |
| People under 18 | 22.4 % | 18.8 % | 18.5 % |

By number of children (Insee, 2021): single parent with one 22.8 % (21.3 before; 22.7), with several 29.2 (26.4; 38.6); couple with one 7.4 (9.2; 7.6), two 10.7 (11.7; 9.0), three or
more 21.2 (21.3; 25.5). Single parents and couples with one or two children move towards Insee's figures; people alone, people under 18 and total poverty (0.2 point) move away. In 2024: poverty 14.2 % before and now, Gini 0.306,
D9/D1 3.35 then 3.38, RSA 10.0 then 9.7 Md€, in-work benefit 11.0 then 11.2. Reform yields hardly move: CSG +1 point 15.01 Md€ (15.02), income tax +10 % 12.00 and pensions -1 % 2.93, both unchanged.
Not run on the four draws of the population: §4.17 and §4.18 show that small groups can move by several points from one to another.

**In the Studio** neither input can be entered yet: an owner repaying a loan still gets the full deduction, and a parent separated for less than a year no increase.

**Not modelled: the rise of April 2026.** The law here is that of 2025. Since 1 April 2026 (décret n° 2026-222) the individual bonus rises between 59 and 138 hours of minimum wage
instead of 59 and 120, up to 37.7 % of the basic amount instead of 29.1: 240.63 € a month (Service Public), against 184.27. Results for 2026 are therefore too low for people paid around the minimum wage or a little above.

### 4.22 Property and homes by income: the household file of 29 December

Added on 29 December 2026. The file used until now dated from 27 December. It gave the largest properties and the highest incomes to the same households (§4.19), and
`france-2040-sim` has changed since: work before 25, savings by age, care homes, property and financial wealth no longer in the same order. While
bringing it up to date, another fault was found there and corrected (it never reached this repository): one close link between income and wealth left 15 % of owners
in the poorest quarter of households, for 36 % published.

**What changed.** `france-2040-sim` (commit `b0aca6d`, `docs/HOUSEHOLD_POPULATION.md` there) now ties wealth to income loosely for most people and closely at the top.
Households with the most property have more records of their own: 196 above 10 M€ of taxable property, for 2,300 tax units (274 above 10 M€ at market value, for 4,100 households).

| | Published | Before | Now |
|---|---|---|---|
| Owners, from the poorest to the richest quarter, % (here: households ranked by income before tax per consumption unit, in the file) | 36 / 53 / 69 / 82 (Insee, 2015, by living standard) | 37 / 61 / 65 / 75 | 33 / 58 / 64 / 82 |
| Housing benefit, Md€ (never fitted) | 16.4 (2025) | 14.8 | 16.1 |
| Wealth tax paid by the 40,700 tax units with the highest income | 15 % (2022) | 45 % | **23 %** |
| Tax units both in the top 0.1 % by income and by property, thousands | 6.9 (2022) | 18.8 | 5.0 |
| Income below which are 20 / 40 / 60 / 80 % of payers, thousands of € | 62 / 98 / 146 / 257 (2022) | 80 / 101 / 179 / 340 | 66 / 92 / 131 / 212 |
| Mean income of payers, thousands of € | 322 (2025) | 328 | 214 |
| Mean income by bracket, thousands of € | 208 / 411 / 858 / 2,539 (2022) | 149 / 472 / 1,197 / 5,686 | 168 / 248 / 473 / 1,454 |

Owners by quarter and the two lines on the 40,700 were used to set the link in `france-2040-sim`; the three on payers' incomes were not. The link was too close, and is now a little too loose for payers of the upper brackets. It is provisional: one bend in the link between income and wealth cannot fit both the 15 % paid by the highest incomes and the high mean income of payers. Heirs and high earners would have to be described apart.

**What it changes most: the gain of the top 0.1 % from a land value tax.** 2025, static, groups by living standard:

| Gain, Md€ | All: before | now | Top 1 %: before | now | Top 0.1 %: before | now |
|---|---|---|---|---|---|---|
| S1 | 1.15 | 1.29 | 0.69 | 0.29 | 0.38 | 0.10 |
| S3 | 4.79 | 5.43 | 3.25 | 1.48 | 1.93 | 0.54 |
| S3_IFI | 5.44 | 6.07 | 5.05 | 1.98 | 2.98 | 0.74 |

S3_IFI is worth 23,200 € a year per household of the top 0.1 %, instead of 94,100. The warning of §4.19 on this gain no longer applies as written, but the
figure still depends on a link known from few published numbers. The totals move by less than the gap between draws (§4.17).

**Shares of entitled families paid, set again on the same aims (§4.16)**

| Thousands a month, 2025 | Aim | Entitled | Share paid | Paid |
|---|---|---|---|---|
| RSA: alone / single parent / couple / couple with children | 880 / 495 / 35 / 132 | 1,108 / 412 / 109 / 109 | 0.825 / 1 / 0.26 / 1 | 879 / **407** / 37 / **109** |
| Prime d'activité: same | 2,475 / 945 / 243 / 755 | 2,836 / 801 / 602 / 978 | 0.873 / 1 / 0.383 / 0.788 | 2,474 / **798** / 243 / 751 |

In bold: below the aim, by 16 to 18 %.

**Students living alone: 625,000 instead of 740,000.** Since 28 December, more people under 25 work in the file, as Insee's rates by finer age imply, but these
rates are applied alike to those who live alone and to the others. Only 560,000 people under 25 living alone could then be students, for 665,000 needed. 550,000 are taken, and
75,000 from 25 to 29. People under 65 living alone are therefore 4 % more than on Insee's field (6.86 million for 6.57).

**Checked on 30 December against the census: 550,000 is at the low end of what it gives, 665,000 was too many.**

| People of 18-24 living alone | Census and labour force survey (calculation) | Household file, two draws |
|---|---|---|
| Number | 1.14 million | 1.09 and 1.21 |
| Students with no job, or a small one | 550,000 to 620,000 | 560,000 could be |
| Students in work as part of their course, apprentices above all | 165,000 to 185,000 | not told apart: they count as at work |
| At work at a given date | 40 to 47 % | 48 and 49 % |

So too many people under 25 living alone do work here, as we had written, but by 1 to 9 points: 10,000 to 100,000 people, about 50,000 in the middle. **Still to correct in the household file:** work by age
and by type of household together. The 665,000 was a difference with the number of people living alone in Insee's poverty table. What remains of the difference, 0.3 million, is therefore not mainly a
shortage of students: there may be too many people of 25 to 64 living alone here, or young people alone whom the survey counts with their parents. Not settled.

*How:* 28.7 % of students of mainland France live alone (census 2022, Insee 9010481), of 2.8 million students of 18-24 (their share by age in 2024, Insee 8612518): 810,000, or
720,000 if one in ten is taken off, because the 28.7 % covers students of all ages and those of 25 and over live alone more often. 29 % of students who live alone have a job, 23 % as part of their course (Provence-Alpes-Côte d'Azur, census 2022, Insee 8985522: **one region**). Those alone who no longer study
are taken as at work in 67 to 78 % of cases: 67 % is our calculation for all who have left both school and their parents (status in 2024, 8612518; shares living with their parents in 2018, 6047721); 78 % is an assumption, since people alone
work more often than young parents.

In a later year, their number follows people aged 18 to 29 (§4.20), and nearly all those who could be students are already taken. It then falls short, without a warning: 497,000 under 25 in 2040 where 560,000 are asked for (one run; Gemini's review).

**Tests that are never fitted, 2025**

| | Published | Before | Now |
|---|---|---|---|
| RSA / prime d'activité, Md€ | 12.3 / 10.6 | 9.4 / 10.5 | 9.7 / 10.8 |
| Poverty rate | 15.4 % (Insee, 2024) | 14.1 % | 14.1 % (13.5 to 14.5 over five draws) |
| Gini / D9/D1 | 0.302 / 3.48 | 0.299 / 3.35 | 0.300 / 3.37 |
| Poverty: living alone, under 65 | 20.2 % | 25.5 % | 22.8 % |
| Single-parent families | 34.0 % | 26.1 % | 27.4 % |
| Couples without children, under 65 | 6.9 % | 11.8 % | 11.8 % |
| Retired | 10.4 % | 8.8 % | 8.7 % |
| People under 18 | 22.4 % | 18.5 % | 18.6 % |

**Weights.** They now also hold the tax paid above 10 M€ of property: with their number alone held, it fell by 12 % (2025) and 16 % (2024) once the weights were adjusted.

### 4.23 Low pay, part of the year and parents without a job: the household file of 1 January 2027

`france-2040-sim` (`docs/HOUSEHOLD_POPULATION.md` there, 30 December to 1 January) has corrected since §4.22: how couples form and part, ages of mothers and lone parents, pay by age,
work during part of the year (20 % of those at work at 24 to 62 instead of 10), survivors' pensions by sex, and the number of children whose parents have no job. Poverty is not fitted there.

**Tests that are never fitted, 2025**

| | Published | Before | Now |
|---|---|---|---|
| Poverty rate | 15.4 % (Insee, 2024) | 14.1 % | 14.0 % |
| Single-parent families | 34.0 % | 27.3 % | 29.7 % |
| Couples without children, under 65 | 6.9 % | 11.8 % | 10.6 % |
| Living alone, under 65 / 65 and over | 20.2 / 17.0 % | 22.6 / 16.3 % | 22.5 / 17.0 % |
| Couples, 65 and over | 6.7 % | 4.0 % | 4.9 % |
| People under 18 | 22.4 % | 18.6 % | 18.2 % |
| Gini / D9/D1 | 0.302 / 3.48 | 0.300 / 3.37 | 0.299 / 3.34 |
| RSA / prime d'activité, Md€ | 12.3 / 10.6 | 9.7 / 10.8 | 9.7 / **9.8** |
| Housing benefit, Md€ | 16.4 | 16.1 | **14.9** |
| Complément familial / PAJE base, Md€ | 2.6 / 2.9 | 2.2 / 1.9 | **1.9** / 2.1 |

**Better for poverty among single parents, couples without children and people of 65 and over; worse (in bold) for three benefits.** Poverty in all and under 18, the Gini and D9/D1 are also slightly further from Insee. "Before": with the supplement to the AAH and the reliefs by months worked.

**Shares of entitled families paid, set again on the same aims (§4.16)**

| Thousands a month, 2025 | Aim | Entitled | Share paid | Paid |
|---|---|---|---|---|
| RSA: alone / single parent / couple / couple with children | 880 / 495 / 35 / 132 | 1,179 / 352 / 102 / 196 | 0.735 / 1 / 0.328 / 0.724 | 877 / **349** / 33 / 132 |
| Prime d'activité: same | 2,475 / 945 / 243 / 755 | 2,682 / 703 / 420 / 936 | 0.927 / 1 / 0.529 / 0.823 | 2,475 / **698** / 246 / 756 |

In bold: below the aim, by 26 to 29 %. There are fewer single parents with a child under 25 in this file (2.5 million, 2.7 before).
"Paid" is drawn family by family, so it differs a little from entitled × share.

**Students living alone: 610,000.** Of the 550,000 under 25 asked for, the file holds 530,000 who could be students.

### 4.24 Weights that leave families where the file puts them (1 January 2027)

On the file's own weights the model gives 7.5 % more income tax than was paid (108.7 Md€ for 101.1, residents of care homes left out), and the weights absorb the surplus.
They held the number of each type of household and the size of each income group, but each on its own. So they moved families up and people alone down:

| Weight after / before, 2025 | Tenth 1 | 2 | 3 | 6 | 8 |
|---|---|---|---|---|---|
| Couples with three children or more | 0.61 | 0.71 | 0.85 | 1.33 | 1.37 |
| Alone, under 65 | 1.11 | 1.12 | 1.04 | 0.93 | 0.92 |

**In the file, 23 % of people under 18 are poor, as in Insee's survey (22.4 %). After the weights, 18 % were.** Four other draws of the population, in
`france-2040-sim`, show the same.

Now the weights also hold the number of each type of household, of children, of people at work, of owners and of households without any income of their own (no work, pension or
benefit that replaces pay) in each of the nine lower tenths of living standard (`TENTHS_HELD`). All these ratios are then 1. The same totals are met; the factors vary a little more (standard deviation 0.24 instead of 0.19).

**Is this fitting poverty?** No figure of Insee's on poverty is used: the file's own numbers are held. But this keeps poverty by type of household close to what the file gives, and we
saw Insee's figures while choosing. Five other cuts were tried. Holding only the two lowest tenths together is closer to Insee (poverty 15.5 %, under 18 23.3 %),
but it moves the problem to the third tenth (0.63 for large couples). We kept the one cut without such a step.

**Owners and households without income were added a few hours later.** With types, children and work alone (#86), the weights still took households without income and tenants for others in the same
tenth (0.86 and about 0.95). A test showed it: when 5 % of people lose their job, the cost of the RSA hardly rose. It now rises by 12 %. Poverty hardly changes, the RSA and housing benefit come closer to
the published amounts.

| 2025 | Published | §4.23 | Now |
|---|---|---|---|
| Poverty rate | 15.4 % (Insee, 2024) | 14.0 % | 14.6 % |
| People under 18 | 22.4 % | 18.2 % | 21.8 % |
| Living alone, under 65 | 20.2 % | 22.5 % | **17.3 %** |
| - with work or unemployment benefit / with neither | 13 / 41 to 42 % (2021) | 15.4 / 47.7 % | 11.4 / 42.7 % |
| - share with neither | 20.4 % (2021) | 17.6 % | **16.1 %** |
| Single-parent families | 34.0 % | 29.7 % | 30.1 % |
| Couples without children, under 65 | 6.9 % | 10.6 % | **11.2 %** |
| Living alone / couples, 65 and over | 17.0 / 6.7 % | 17.0 / 4.9 % | **12.8 / 4.6 %** |
| Gini / D9/D1 | 0.302 / 3.48 | 0.299 / 3.34 | 0.305 / 3.47 |
| RSA / prime d'activité, Md€ | 12.3 / 10.6 | 9.7 / 9.8 | 9.8 / 9.8 |
| Housing benefit, Md€ | 16.4 | 14.9 | **14.8** |
| School-start allowance / complément familial, Md€ | 2.2 / 2.6 | 1.7 / 1.9 | 1.9 / 2.0 |
| ASPA, Md€ | 4.9 | 0.9 | **0.8** |

In bold: further from the published figure. Poverty of people of 65 and over living alone is measured on few records: it varies by several points between draws of the file.

**Shares of entitled families paid, set again on the same aims (§4.16)**

| Thousands a month, 2025 | Aim | Entitled | Share paid | Paid |
|---|---|---|---|---|
| RSA: alone / single parent / couple / couple with children | 880 / 495 / 35 / 132 | 1,052 / 350 / 102 / 233 | 0.838 / 1 / 0.385 / 0.624 | 885 / **349** / 37 / 132 |
| Prime d'activité: same | 2,475 / 945 / 243 / 755 | 2,552 / 720 / 430 / 1,097 | 0.979 / 1 / 0.523 / 0.705 | 2,474 / **712** / 240 / 753 |

**Still open.** The cause, too much income tax on the file's weights, is only contained (most of it is at the top: in 2024, the 1 % with the highest reference income per share pay 25.7 Md€ on the file's weights, 22.1 after): extra half-shares are one known part (§4.13). Poor couples without children are too many.
The ASPA is far too low: about 250,000 households for 754,000 recipients (DREES, end of 2024). Likely cause: too few people of 65 and over with a very small pension or none (see §4.25).

### 4.25 Small pensions, and who claims the ASPA (1 January 2027)

The ASPA cost 0.8 Md€ here for 4.9 paid. Two causes, each corrected with published figures. No poverty rate was used.

**Too few very small pensions.** For people already retired, the household file now has the shape of DREES's distribution at the end of 2020 (*Les retraités et les retraites* 2025, sheet 5), raised to the
national total of pensions. That total gives a mean a tenth higher than DREES's with legal rises, so small pensions are still a little too few: 41 % of women and 13 % of men are under 1,000 € of 2020, for 49 and 15 %.
Before, 24 and 5 % were under 1,000 € of today. Method, sources and what is assumed below 500 €: `docs/HOUSEHOLD_POPULATION.md` of `france-2040-sim`, "Small pensions".

**People entitled to little rarely claim.** About half of single people entitled do not claim: 77 % when they would get less than 100 € a month, 22 % at 500 to 600 € (sheet 27, 2016). A straight line between these two
points replaces the flat 50 %, for couples too [assumption]. The amount that decides is the ceiling less the family's pensions, pay, unemployment benefit, savings income and rents. It is close to what the law pays, not
equal: it leaves out the allowance on pay, alimony, the AAH and the cap when one partner is under 65. Result, not fitted: 39 % of single people entitled claim, and those who claim are due 428 € a month, the others 239 € (DREES: 337 and 205 € in 2016).
People in care homes keep the flat 50 %.

| 2025 | Published | §4.24 | Now |
|---|---|---|---|
| ASPA, Md€ | 4.9 | 0.8 | 1.7 |
| Poverty rate | 15.4 % (Insee, 2024) | 14.6 % | 15.4 % |
| Living alone / couples, 65 and over | 17.0 / 6.7 % | 12.8 / 4.6 % | 16.3 / 7.1 % |
| Retired people | 10.4 % | 7.7 % | 9.9 % |
| Living alone, under 65 | 20.2 % | 17.3 % | 18.2 % |
| - with neither work nor unemployment benefit | 41 to 42 % (2021) | 42.7 % | **52.4 %** |
| Couples without children, under 65 | 6.9 % | 11.2 % | **12.1 %** |
| Single-parent families | 34.0 % | 30.1 % | 30.5 % |
| People under 18 | 22.4 % | 21.8 % | 22.5 % |
| Gini / D9/D1 | 0.302 / 3.48 | 0.305 / 3.47 | **0.307** / 3.47 |
| RSA / prime d'activité, Md€ | 12.3 / 10.6 | 9.8 / 9.8 | **9.3** / 10.1 |
| Housing benefit, Md€ | 16.4 | 14.8 | 15.1 |

In bold: further from the published figure. **Only lines on people of 65 and over, and part of the total, are due to this change.** When incomes change, the 10,500 records are drawn again, and small groups move: in four files
built on the same day, single-parent families went from 27.9 to 30.5 %, and the RSA from 9.3 to 9.5 Md€.

**Shares of entitled families paid, set again (§4.16):** RSA 0.867 / 1 / 0.419 / 0.935, prime d'activité 0.945 / 1 / 0.510 / 0.824. Still too few single parents: 327,000 for 495,000 on the RSA, 715,000 for 945,000
on the prime d'activité.

**Still open.** The ASPA is a third of what is paid. In DREES's figures 14 % of recipients have no pension of their own; the file has few such people.

## 5. Interactive Studio UI Architecture & Design Assumptions (`feat/ui-studio`, PR #33)

1. **Zero-Extra-Dependency Python Microsimulation Server (`policyengine_fr/studio.py`):**
   - Uses stdlib `http.server.ThreadingHTTPServer` (`MAX_REQUEST_BYTES = 65_536`, localhost-restricted CORS, sanitized `400`/`413` responses) so `policyengine-fr` needs no Flask/FastAPI dependency.
   - Caches compiled composite reform systems (`StudioCombinedReform(BASE_SYSTEM)`) via `@lru_cache(maxsize=64)` and evaluates the **61-point earnings curve** (`salaire_brut` → `revenu_disponible`, stacked benefits/incomes, and `EMTR %`) in a single vectorised `Simulation` pass (measured `~60 ms` warm / `~85 ms` cold on a couple with 2 children, plus `menage`-indexed `salaire_net` extraction).
   - **Couples Limitation:** In the UI household form, `revenus_capital` and `pensions_alimentaires_percues` are entered at the household level and assigned to `adulte_1` in the situation builder.
2. **Cross-Repository UX & Design Reuse (`budget_fr_sim_test` & `LVTShift`):**
   - Reuses the French Civic Editorial palette & typography (`Crimson Pro` + `Inter`, deep marine `#1a2744`, emerald `#1e6b4b`, crimson `#b5281e`, warm stone `#f6f4ef`, `tabular-nums` anti-jitter numerals), `useDeferredValue` + `AbortController` responsive sliders, URL hash state sharing (`#s=...`), `;`-delimited French CSV export with formula-injection protection, and inline `InfoPopover` statutory citations fed from `/api/metadata`.
   - Includes a global **`€ / mois` ↔ `€ / an`** toggle, `2024` ↔ `2025` toggle, 7 one-click presets, collapsible Patrimoine drawer, stacked earnings + EMTR curves (including non-wage income band and APL omission note), and combinable `LVTShift` (`S1`–`S3_IFI`) + `budget_fr_sim_test` (`IR`, `CSG`, `ir_freeze_2024`, `D-P6`) reforms.
