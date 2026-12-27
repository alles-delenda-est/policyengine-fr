# Project Review & Assumptions Log — `policyengine-fr`

> **Prepared for:** Patrick (`alles-delenda-est`)
> **Date:** 2026-11-27
> **Active Repository:** `C:\Users\patri\projects\PolicyEngineFR\policyengine-fr` (`https://github.com/alles-delenda-est/policyengine-fr.git`)
> **Mainline & Active PR:** `main` at `4b73099` (squash-merged PR #32) · Active branch `feat/ui-studio` ([PR #33](https://github.com/alles-delenda-est/policyengine-fr/pull/33))
> **Verification Status:** `161` YAML tests + `62` `pytest` tests + `4` Vitest tests (`25/25` live 2024 DGFiP & `openfisca-france` v175.0.45 oracle rows, `0` skips, `ruff==0.17.4` clean, `eslint` clean, `check_doc_currency.py` in sync).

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
- **Rates & Ceilings:** `PASS` = `46,368 €` (2024) / `47,100 €` (2025). Employee per-risk rates: vieillesse `6.90 %` (`1 PASS`) + `0.40 %`, AGIRC-ARRCO `3.15 %` / `8.64 %`, CEG `0.86 %` / `1.08 %`, CET `0.14 %` (`0–8 PASS` when `> 1 PASS`, all employees), APEC `0.024 %` (`0–4 PASS`, `cadre=True`). Employer contributions include 2024/2025 LFSS SMIC bandeaux and Fillon *réduction générale* (`T = 0.3194 / 0.3234` in 2024, `0.3193 / 0.3233` in 2025, full-time `1,820 h/yr` SMIC).

### 4.2 Family & Working-Age Solidarity Benefits (`Bug B3`, `Spec 0002`, `Spec 0009`)

- **AF *Complément dégressif* (`Bug B3`, CSS art. D521-1, al. 3):** Smooths both income thresholds via `max(0, montant_module − depassement / 12)`. Family resources sum current-year `salaire_imposable + pensions_imposables`.
- **RSA (`Spec 0002`, CASF art. L262-1 et s.):** `(age_parent >= 25) | (nb_enfants_charge >= 1)` with dependent children `< 25`; `rsa_montant_forfaitaire` `607.75 / 635.71 / 646.52 €` + R262-1 weights (`+40 %` from 3rd child) and *RSA majoré*; `rsa_base_ressources` counts `/ 12` of net wages, net pensions, alimony received, capital, and net rents, plus unmodulated Tranche-1 base AF (excl. age majoration) and `min(asf, 0.225 × BMAF × nb_enfants)`.
- **Prime d'activité (`Spec 0009`, CSS art. L841-1 et s.):** `595.25 / 622.63 / 633.21 €`, `61 %` activity slope (`59,85 %` from 1 April 2025, décret 2025-292), individual bonification (`59 → 120 × SMIC_horaire` evaluated on Jan 1, max `0.29101 × base`), netting `ppa_non_bonifiee`, `15 €/month` floor.

### 4.3 Retirement Pensions, RFR & Banded CSG/CRDS/CASA (`Specs 0005, 0006`)

- **Statutory RFR Thresholds (CSS art. L136-8 III):** 2024 (`12,230 / 15,988 / 24,813 €` + `3,265 / 4,269 / 6,623 €` per half-part) and 2025 (`12,817 / 16,755 / 26,004 €` + `3,422 / 4,474 / 6,941 €`), rates `0 / 3.8 / 6.6 / 8.3 %` CSG, `0.5 %` CRDS, `0.3 %` CASA.
- **Known Proxy Limitation:** Evaluated on current-year `revenu_fiscal_de_reference` computed with pre-pension-CSG gross `pension_retraite` (after the floored/capped CGI art. 158-5-a 10 % allowance) to avoid circularity in year N. This slightly overstates RFR (and CEHR by `~3 %` of deductible pension CSG) for very high pensions above `250 k€`.
- **Population pension total:** `calibration_targets_fr.json` holds `pensions_brutes_meur = 390,000 M€` (2025). COR June 2026 puts all-in system spending at `422.2 Md€` (`14.1 %` GDP), of which ~`401 Md€` is paid to households. About `11 Md€` of that (estimate) goes to people outside the households simulated, mostly care-home residents. Until 26 December 2026 the target was the whole `422 Md€` (§4.11).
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

### 4.6 Independent Oracle Validation Scope (`25/25` Live 2024 Rows Passing)

All 25 rows in `tests/fixtures/oracle_values.yaml` have `official != null` (`0` skipped) and pass in `tests/test_oracle.py`:

| Module | Oracle Source | Rows | Caveats / Uncovered Modules |
|---|---|---|---|
| `impot_revenu` (2024) | Official DGFiP IR Simulator | 10 (`Δ ≤ 0.52 €`) | Feeds `salaire_declare` directly (bypasses payslip stage). |
| `allocations_familiales` + `asf` (2024) | `openfisca-france` `175.0.45` | 5 (`Δ ≤ 0.02 €`) | Covers tranches 1–3 + differential ASF; *complément dégressif* cross-checked manually (`127.36` vs `127.37 €`). |
| `rsa` (2024) | `openfisca-france` `175.0.45` | 5 (`Δ ≤ 0.01 €`) | Covers 0 € single/couple/single-parent and `6 k€` gross. |
| `prime_activite` (2024) | `openfisca-france` `175.0.45` | 1 (`Δ = 0.00 €`) | Live oracle covers `6 k€`; bonification cases (`15 k€`, `SMIC`) cross-checked in YAML comments. |
| `salaire_net` & `salaire_declare` (2024) | `openfisca-france` `175.0.45` | 3 (`Δ ≤ 1.44 €`) | Covers `30 k€` net and `60 k€` non-cadre / cadre declared. |
| `reduction_generale` (2024) | `openfisca-france` `175.0.45` | 1 (`Δ = 0.00 €`) | Full-time SMIC baseline; gross `cotisations_patronales`, **2025**, pensions/CSG, patrimonial/IFI, and **reforms** have YAML/property tests only (no automated oracle rows yet). |

---

### 4.7 What the population audit does and does not validate

`policyengine_fr.population.runner.audit_calibration` (exported as `calibration_audit` in
`microsim-snapshot.json`) reports three kinds of check:

- **`hard_checks`**: mostly the totals the weights are adjusted to (income tax, CEHR, flat tax,
  wealth tax, land, pay, pensions, tax units by rate). A small error there only shows that the
  adjustment converged. CSG on earnings is not adjusted to; it is a real check.
- **`distributional_checks`** (Gini, poverty rate, D9/D1, measured as Insee does): **not used to
  set anything** since §4.11. They test the population.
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
income groups are held at their level in the file. Weights of richer households move less.
Half of the change factors lie between 0.83 and 1.10.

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
  population 65 % of eligible families claim the RSA, 47 % the prime d'activité (73 % of single
  parents) and 50 % the ASPA (DREES, Études et Résultats n° 1370 and 1379).
- *CSG on pensions* depends on reference income two years earlier. New input `rapport_rfr_n_2`,
  1 by default, 0.883 in 2025 (0.878 in 2024) for tax units with a pension: pensions rose by 7.6 %
  in between, and the model leaves deductible CSG in reference income. It applies to CSG on
  unemployment benefit too, but jobseekers without a pension keep 1: their income two years
  earlier is not known.
- *Untaxed pay.* Profit-sharing, actual work expenses and similar items bear CSG but are not on tax
  returns. New input `autres_deductions_ir` (also deducted for housing benefit and family allowances), 0 by default, 5.5 % of declared pay in the population: this
  brings reference incomes to the total of tax returns. **It is a balancing figure, not an observed one.**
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

## 5. Interactive Studio UI Architecture & Design Assumptions (`feat/ui-studio`, PR #33)

1. **Zero-Extra-Dependency Python Microsimulation Server (`policyengine_fr/studio.py`):**
   - Uses stdlib `http.server.ThreadingHTTPServer` (`MAX_REQUEST_BYTES = 65_536`, localhost-restricted CORS, sanitized `400`/`413` responses) so `policyengine-fr` needs no Flask/FastAPI dependency.
   - Caches compiled composite reform systems (`StudioCombinedReform(BASE_SYSTEM)`) via `@lru_cache(maxsize=64)` and evaluates the **61-point earnings curve** (`salaire_brut` → `revenu_disponible`, stacked benefits/incomes, and `EMTR %`) in a single vectorised `Simulation` pass (measured `~60 ms` warm / `~85 ms` cold on a couple with 2 children, plus `menage`-indexed `salaire_net` extraction).
   - **Couples Limitation:** In the UI household form, `revenus_capital` and `pensions_alimentaires_percues` are entered at the household level and assigned to `adulte_1` in the situation builder.
2. **Cross-Repository UX & Design Reuse (`budget_fr_sim_test` & `LVTShift`):**
   - Reuses the French Civic Editorial palette & typography (`Crimson Pro` + `Inter`, deep marine `#1a2744`, emerald `#1e6b4b`, crimson `#b5281e`, warm stone `#f6f4ef`, `tabular-nums` anti-jitter numerals), `useDeferredValue` + `AbortController` responsive sliders, URL hash state sharing (`#s=...`), `;`-delimited French CSV export with formula-injection protection, and inline `InfoPopover` statutory citations fed from `/api/metadata`.
   - Includes a global **`€ / mois` ↔ `€ / an`** toggle, `2024` ↔ `2025` toggle, 7 one-click presets, collapsible Patrimoine drawer, stacked earnings + EMTR curves (including non-wage income band and APL omission note), and combinable `LVTShift` (`S1`–`S3_IFI`) + `budget_fr_sim_test` (`IR`, `CSG`, `ir_freeze_2024`, `D-P6`) reforms.
