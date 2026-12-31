# Coverage map — what `policyengine-fr` does and doesn't model

> **Human-readable companion to [`policyengine_fr/modelled_policies.yaml`](../policyengine_fr/modelled_policies.yaml).**
> That YAML is the machine-readable modelled / not-modelled boundary (and the
> reviewer-gate's source of truth); this document is the narrative version for
> readers. Keep the two in sync — `bin/check_doc_currency.py` enforces exact
> parity between `simplifications:` and the numbered items under **Partial
> coverage** below.
>
> **State as of 2026-11-27.** Scope: **revenus 2024–2025, France métropolitaine**.

## One-line summary

`policyengine-fr` is a **multi-year (2024–2025) static tax-benefit, labour-cost,
and patrimonial microsimulation model for France métropolitaine**. From true
gross salary (`salaire_brut`), retirement pensions, child support, capital and
rental income, and real-estate / land endowments, it models employee and
employer social contributions (with the *réduction générale*), income tax
(`impot_revenu`, CEHR, PFU, rental and real-estate capital-gains taxes),
property and land taxes (`ifi`, `taxe_fonciere`,
`taxe_habitation_residence_secondaire`, `taxe_valeur_sol`), and major family and
working-age benefits (`allocations_familiales`, `allocation_soutien_familial`,
`rsa`, `prime_activite`), aggregated into household `revenu_disponible` and
employer `cout_du_travail`.

---

## ✅ What is modelled

### Payslip & labour cost — social contributions (URSSAF / AGIRC-ARRCO)

- **Cotisations salariales (`cotisations_salariales`)** — per-risk PASS-bracketed
  employee contributions: vieillesse plafonnée (1 PASS) & déplafonnée,
  AGIRC-ARRCO Tranche 1 & Tranche 2 (1–8 PASS), CEG T1 & T2, CET (0–8 PASS when
  `salaire_brut > 1 PASS`), and APEC (`cadre=True`).
- **CSG / CRDS on salary (`csg`, `crds`)** — 98,25 % assiette capped at 4 PASS
  (100 % above); 6,8 % deductible CSG deducted to form `salaire_declare` (case
  1AJ), and 2,4 % non-deductible CSG + 0,5 % CRDS deducted to form `salaire_net`
  (net perçu avant IR).
- **Cotisations patronales (`cotisations_patronales`), `reduction_generale` &
  `cout_du_travail`** — employer maladie and famille (with 2024–2025 LFSS
  SMIC bandeaux, abolished in 2026), vieillesse, chômage, AGS, FNAL (`< 50` vs `>= 50` employees),
  AT/MP, AGIRC-ARRCO, CEG, CET, APEC, CSA, dialogue social, net of the degressive
  *réduction générale* (ex-Fillon up to 1,6 SMIC in 2024–2025 ; RGDU up to 3,0 SMIC
  with `Tmin = 2 %` and exponent `1,75` from 2026 per Loi n° 2025-199 / Décret
  n° 2026-509), yielding super-brut `cout_du_travail`.

### Retirement pensions & replacement levies (URSSAF / DGFiP)

- **Pensions de retraite (`pension_retraite`)** — RFR-banded replacement CSG
  (0 % / 3,8 % / 6,6 % / 8,3 % per CSS art. L136-8 III), deductible CSG
  (0 % / 3,8 % / 4,2 % / 5,9 %) netted off `pension_retraite_declaree`, CRDS
  (0,5 %), and CASA (0,3 % at median/normal tiers), yielding
  `pension_retraite_nette`.
- **Merged 10 % pension abattement (`pensions_imposables`)** — shared per-person
  floor and per-foyer ceiling across retirement pensions and received child
  support (`pensions_alimentaires_percues`, CGI art. 158, 5, a).

### Income, capital & wealth taxes (DGFiP)

- **Impôt sur le revenu (`impot_revenu`)** — `salaire_imposable` (10 % expenses
  abattement), `pensions_imposables`, `revenus_fonciers_nets` (30 % micro-foncier
  up to 15 000 € or réel) less 6,8 % deductible CSG, minus paid alimony
  (`pensions_alimentaires_versees`) → `revenu_net_imposable` → `nombre_parts`
  (quotient familial + parent isolé) → `impot_brut` →
  `plafonnement_quotient_familial` → `decote` → `impot_revenu`.
- **Revenu fiscal de référence (`revenu_fiscal_de_reference`)** and **CEHR
  (`cehr`)** — non-circular RFR combining taxable wages, capped-abattement
  pensions, net rents after deductible CSG, `revenus_capital`, and
  `plus_values_immobilieres`; 3 % / 4 % high-income surtax (250 k€ / 500 k€
  single; doubled for couples).
- **PFU & patrimonial levies (`pfu_ir`, `prelevements_sociaux_patrimoine`,
  `impot_plus_values_immobilieres`)** — 12,8 % flat IR on `revenus_capital`, 19 %
  IR plus the art. 1609 nonies G surtax on `plus_values_immobilieres` (separate
  IR / social-levy bases from gross gain and holding period), and social levies of 17,2 % in 2024–2025
  (18,6 % on `revenus_capital` from 2026-01-01 per LFSS 2026 art. 12, while
  `revenus_fonciers_nets` and `plus_values_immobilieres` stay at 17,2 %).
- **IFI (`ifi`)** — 30 % principal-residence abatement, strict `> 1 300 000 €`
  entry threshold (CGI art. 964) with progressive brackets from 800 k€, and
  1,3–1,4 M€ décote. `ecart_assiette_ifi` (0 by default) corrects the base in the household
  population only.
- **Local & land taxes (`taxe_fonciere`, `taxe_habitation_residence_secondaire`,
  `droits_mutation_annualises`, `taxe_valeur_sol`)** — local bills (`taxe_fonciere_locale`, `thrs_locale`)
  plus the 3 % State management fee (CGI art. 1641), steady-state annualised DMTO
  on real-estate stock (`3.1 %/yr` turnover × departmental, State fee & communal rates),
  and land-value tax on `valeur_terrain_imposable`, paired with parameterised reforms in
  `policyengine_fr.reforms` (`lvt_shift` S1–S3_IFI — where S3 exempts net rents
  from IR and social levies while retaining them in RFR and means-tests — and
  `budget_levers`).

### Family & solidarity benefits (CNAF)

- **Allocations familiales (`allocations_familiales`)** — base by child count
  (2+ in baseline, or 1+ via `make_af_premier_enfant_reform`), income modulation
  on `salaire_imposable + pensions_imposables` across 3 tranches with the
  statutory **complément dégressif** (CSS art. D521-1, al. 3 ; abolished via
  `make_af_deplafonnement_reform`), and age-14 majoration. Also parameterised
  in `policyengine_fr.reforms.budget_levers`: `make_ir_plafond_qf_reform` (QF
  ceiling / uncap) and `make_rgdu_slope_reform` (2026+ RGDU curve).
- **Allocation de soutien familial (`allocation_soutien_familial`)** — taux
  simple (0,422 BMAF), paid as a *complément différentiel* net of received child
  support for single-parent families.
- **Other family benefits** — `complement_familial` (three children or more: base,
  higher and tapered amounts), `paje_base` (a child under three, full or half rate) and
  `allocation_rentree_scolaire` (children of 6 to 17, tapered above the ceiling).
- **Disability** — `aah`, individual since October 2023, with 80 % then 40 % of earned
  income left out; `pension_invalidite`, taxed and subject to CSG like a retirement pension.
- **Revenu de solidarité active (`rsa`)** — `rsa_montant_forfaitaire` (including
  *RSA majoré* for single parents until the youngest child is three, `majoration_isolement`, and +40 %
  from the 3rd child), `rsa_forfait_logement` (by housing status: §4.21 of `ASSUMPTIONS.md`), `rsa_base_ressources` (pay and unemployment benefit of the
  month, `aah`, `majoration_vie_autonome`, `complement_familial_non_majore`, `paje_base`,
  `pension_retraite_nette`, `pensions_alimentaires_percues`, `revenus_capital`,
  `revenus_fonciers_nets`, AF excluding age majorations per CASF art. R262-11,
  and forfaitised ASF `min(asf, 0,225 BMAF)` per art. R262-10-1), age ≥ 25 or
  dependent-child eligibility (art. L262-4), and 6 €/month minimum payment
  threshold (art. R262-39).
- **Prime d'activité (`prime_activite`)** — `ppa_montant_forfaitaire`, individual
  `ppa_bonification` ramping linearly between 59 and 120 hourly SMIC, 61 % slope (59,85 % from 1 April 2025)
  on professional income, `ppa_forfait_logement` and `majoration_isolement` as for the RSA, netting off non-bonified RSA,
  and 15 €/month minimum payment threshold.
- **Housing benefits (`apl`, `apl_base_ressources`)** — ordinary metropolitan
  rental sector (`loyer`, `zone_apl` 1–3, 2024–2025 schedules up to 1 Oct 2025):
  capped rent `L`, utilities allowance `C`, minimum contribution `P_0 = max(floor,
  8,5 % × (L + C))`, participation rate `T_p = T_F + T_L(L / L_R)`, resource
  allowance `R_0`, Art. 10 high-rent dégressivité, 5 €/month deduction, and
  0,5 % CRDS withholding (no 10 € ALS/ALF minimum threshold).

### Aggregates

- **`revenu_disponible`** (`menage`) — net household disposable income combining
  net wages, net pensions, child support, net capital/rental/gain cashflows, plus
  AF, ASF, other family benefits, RSA, AAH, and Prime d'activité, minus IR, CEHR, PFU, patrimonial PS,
  real-estate CGT, IFI, TFPB, THRS, and LVT.
- **`cout_du_travail`** (`individu`) — total employer cost (`salaire_brut + cotisations_patronales - reduction_generale`).

---

## ⚠️ Partial coverage — caveats *inside* what is modelled

These policies are modelled, with every departure from exact statute explicitly
enumerated below and mirrored 1-for-1 under `simplifications:` in
`policyengine_fr/modelled_policies.yaml`:

1. **Employee cotisations cover full-time private-sector rules and read parameters
   on 1 January.** `cotisations_salariales` models a non-agricultural
   private-sector employee (`cadre=False` by default, `cadre=True` for APEC)
   without mandatory *mutuelle*, exempt overtime, apprenticeship, civil-service
   or Alsace-Moselle rules; activity CSG is flat 9,2 % (98,25 % assiette capped
   at 4 annual PASS, 100 % above), all ceilings reduced in proportion to `mois_travailles`
   but not for part-time work, and `YEAR` parameters are evaluated on
   1 January of the simulated year.
2. **Employer cotisations and *réduction générale* evaluate rates and SMIC on
   1 January without infra-annual proration.** Because `cotisations_patronales`
   and `reduction_generale` are `YEAR` variables, `parameters(period)` reads the
   values in force on 1 January (so mid-year updates such as AGS 0,25 % on
   `2024-07-01`, SMIC 11,88 € on `2024-11-01`, or chômage 4,00 % on `2025-05-01`
   take effect on 1 January of the following year); annual SMIC assumes full-time
   1 820 h, reduced in proportion to `mois_travailles` (CSS art. D241-7), so someone paid less than
   the SMIC for part-time work counts as full-time; it omits local *versement mobilité*, *forfait social*, DFS, and
   geographic exemptions (ZRR, ZFU, JEI, LODEOM).
3. **Pension CSG/CRDS/CASA uses current-year RFR instead of N-2.** The four-tier
   replacement CSG schedule (0 % / 3,8 % / 6,6 % / 8,3 %; CSS art. L136-8 III)
   and 0,3 % CASA (CASF art. L14-10-4) read current-year
   `revenu_fiscal_de_reference` rather than N-2 RFR (the input `rapport_rfr_n_2`,
   1 by default, corrects for the difference) and do not model the
   two-consecutive-year upward-crossing smoothing rule (CSS art. L136-8 III bis).
4. **`revenu_fiscal_de_reference` uses pre-pension-CSG gross pensions to avoid
   same-year circularity and spans modelled incomes only.** RFR (CGI art. 1417,
   IV) sums `salaire_imposable`, `pension_retraite + pensions_alimentaires_percues`
   after the floored and capped 10 % allowance (CGI art. 158, 5, a — evaluated
   before deductible pension CSG so `taux_csg_pension` has no cycle in year N),
   `revenus_fonciers_nets` less 6,8 % deductible CSG, `revenus_capital`, and
   `plus_values_immobilieres`, minus `pensions_alimentaires_versees` (omitting
   life-insurance allowances, retirement-savings deductions, and unmodelled
   exempt incomes).
5. **Shared 10 % pension abattement caps at the foyer total without per-person
   proration.** Individual floors are bounded by each member's combined
   `pension_retraite_declaree + pensions_alimentaires_percues`, and the foyer sum
   is capped at the statutory foyer ceiling (CGI art. 158, 5, a) without
   allocating the cap back across individual declarants.
6. **Paid `pensions_alimentaires_versees` are taken as already deductible.** The
   per-adult-child deduction cap (CGI art. 156, II, 2°) and legal eligibility
   checks are not enforced (matching `openfisca-france`), and
   `revenu_net_imposable` is floored at zero (no multi-year deficit carry-forward).
7. **Widowed parents with dependants receive single-declarant parts.** CGI art.
   194 grants a *veuf/veuve* with dependent children the base parts of a married
   couple (2,5 parts with one child); without a marital-status input, the model
   assigns single-declarant parts (1,5 or 2 with `parent_isole`).
8. **AF means-testing uses current-year (N) `salaire_imposable + pensions_imposables`
   instead of N-2.** Both the 3-tranche modulation and *complément dégressif*
   (CSS art. D521-1) read the current-year `salaire_imposable` and
   `pensions_imposables` of the parents only (allocataire and partner — children's
   own earnings are excluded, as in CSS art. R532-3 / D553-1; the foyer-level
   `pensions_imposables` is shared equally among the foyer's *declarant* parents,
   so a parent attached as *personne à charge* to another foyer counts no pension,
   and a dependent child's own retirement pension inside the parents' foyer is
   still counted) rather than N-2
   *revenu net catégoriel* (omitting rental income). Shared custody (*garde
   alternée*), the age-20 flat allowance, and minimum payment floor are not
   modelled, nor is the dependent-child earnings test (a child earning more than
   55 % of the SMIC × 169 h a month stops being *à charge*, CSS art. R512-2): a
   working child always counts as a dependent.
9. **ASF is computed at the family total on a single-parent proxy.** Eligibility
   is inferred from `nb_parents == 1` and the input `recours_asf`, and the differential offset
   (`max(asf_pleine - pension/12, 0)`) is netted at the family level rather than
   child by child. Orphan *taux majoré*, defaulting parent within a couple, and
   CAF↔debtor recovery are not modelled. The other parent's contribution is an input (`recours_asf`,
   true by default); in the household population it is set on the number of families paid by Caf.
   There, a single parent has the ASF or alimony, never both, so the top-up above low alimony is
   missing, and every child of the family opens the right (3.7 Md€ for 3.3 published).
10. **Family and solidarity benefits are paid gross of 0,5 % CRDS, and AF age-14
    majoration starts on the birthday period.** AF, ASF, and Prime d'activité are
    credited gross in `revenu_disponible`, and the AF age-14 supplement starts on
    the 14th-birthday period rather than the following month.
11. **RSA counts the month's income, reads *forfait logement* from the
    rent entered, and simplifies eligibility.** `rsa_base_ressources` takes the pay and
    unemployment benefit of the month (spread by `mois_travailles`) and divides annual
    `pension_retraite_nette`, `pensions_alimentaires_percues`,
    `revenus_capital`, `revenus_capital_exoneres_ir`, and `revenus_fonciers_nets` by 12 instead of the average of the last
    three months (CASF art. R262-7) and counts AF at its unmodulated Tranche-1
    base; *forfait logement* follows two inputs: without `loyer`, the household is an owner without a loan or
    housed for free (full amount), unless `proprietaire_accedant` is true (nothing); a family
    without the household's reference person or their partner is taken as housed for free, and dependants of 21 to 24,
    whom housing benefit does not count, stay in its size; every
    `ENFANT` under 25 is treated as *à charge* (art. R262-3), even with income of their own
    such as the AAH; single-parent *RSA
    majoré* (arts. L262-9, R262-2) lasts until the youngest child is three; the twelve months after a separation come from
    the input `isolement_recent`, false by default and in the household population; pregnancy, the shorter increase of a late claim (after six months) and a
    partner living abroad are not modelled; *RSA jeune actif* (< 25 with 2
    years of work, art. L262-7-1), the 3 % imputed return on dormant liquid
    savings (art. R132-1), and paid-alimony deductions are not modelled. In the household
    population, the share of entitled families paid the RSA and the prime d'activité (`recours_rsa`,
    `recours_prime_activite`) is fitted by type of family to the number of families paid (Caf and MSA, 2025,
    also used for 2024), capped at 1 for single parents and, for the RSA, couples with children: it is
    not DREES's take-up rate (ER n° 1370 and 1379), and a take-up reform cannot be simulated.
12. **Prime d'activité counts the month's pay, not a quarterly average, reads 1-January SMIC in
    bonification, treats *forfait logement* and isolation as the RSA does, and omits the
    student/apprentice floor.** Monthly activity income (`salaire_net_mensuel`) and
    other resources from `rsa_base_ressources` (including `revenus_capital` and
    `revenus_fonciers_nets`, but not `revenus_capital_exoneres_ir`) are annual figures divided by 12; `ppa_bonification`
    evaluates the hourly SMIC as of 1 January (`period.this_year`); *forfait
    logement* (CSS arts. R844-3, R844-4) and the increase for isolation (art. L842-7) follow the same inputs as the RSA; the rise of the
    bonification on 1 April 2026 (décret 2026-222) is not modelled; disability pensions count as other income, not as
    earned income (CSS art. L842-8); and the ~0,78 SMIC net activity-income
    floor for working students and apprentices (CSS art. L842-2) is not
    enforced (in the household population, students living alone receive none).
13. **Capital, rental, and real-estate CGT apply flat regimes without the
    progressive-barème option or holding-period tapers.** `revenus_capital` is
    taxed at the 12,8 % PFU (no progressive-barème election or 40 % dividend
    allowance) plus 17,2 % social levies in 2024–2025 and 18,6 % from
    `2026-01-01` (*produits de placement* effective date under LFSS 2026 art. 12
    II, whereas roll-assessed securities gains shifted on 2025 income); income
    exempt from income tax (`revenus_capital_exoneres_ir`: PEA, PEL; life
    insurance, whose income tax is deferred) bears social levies only, all at 17,2 % even after 2025 (exact for life
    insurance and housing savings, 1,4 point too low for PEA and employee
    savings); *régime
    réel* rental losses do not offset global income (10 700 € cap, CGI art. 156,
    I, 3°); real-estate gains entered as `plus_value_immobiliere_brute` +
    `duree_detention_plus_value` get separate IR and social-levy bases (CGI art.
    150 VC tapers: exempt after 22 and 30 years) and the art. 1609 nonies G
    surtax, assessed on equal shares between declarants (even for one
    spouse's separate property), assuming one sale per
    year and not distinguishing building land (excluded from the surtax); when
    only the net `plus_values_immobilieres` is entered (synthetic population,
    Studio) it is also used as the social-levy base.
14. **CEHR omits exceptional-income quotient smoothing and IFI omits the 75 % cap.**
    CEHR (CGI art. 223 sexies) is evaluated on current RFR without
    exceptional-income smoothing, and IFI models the 30 % principal-residence
    abatement, strict `> 1 300 000 €` threshold (CGI art. 964), and 1,3–1,4 M€
    décote without charitable-gift reductions (CGI art. 978) or the 75 % income
    cap (*plafonnement*, CGI art. 979). In the household population, bases are set on
    the published tax, net of both (`ecart_assiette_ifi`): they absorb these cuts, which
    then wrongly move with the scale in a reform, and the other errors of the household file on
    this base. Surplus tax units sit just under the threshold: a reform that lowers it cannot be simulated. Property debt entered in
    `dettes_immobilieres` is deducted in full, without the limits of CGI art. 974
    (interest-only and family loans, half of the excess above 60 % beyond 5 M€).
    The tax is computed by tax unit: unmarried partners living together, taxed jointly
    by law (CGI art. 964), are taxed apart if each one's property is entered separately.
    Enter all of it on one tax unit, as the household population does; it also pools, wrongly,
    the property of unrelated people who share a home. The base correction of the household
    population is a fixed amount in euros: it does not follow a reform of the main-home
    abatement. Payers living abroad, counted in the published tax, are not represented.
15. **Local property taxes take household local tax bills as direct inputs.**
    `taxe_fonciere` and `taxe_habitation_residence_secondaire` add the 3 % State
    management fee (CGI art. 1641) to input `taxe_fonciere_locale` and
    `thrs_locale` without computing cadastral rental values or municipal rate
    schedules and without age- or RFR-based reliefs.
16. **Metropolitan France only.** DOM income-tax reductions (30 % / 40 %, CGI
    art. 197, I, 3), overseas benefit schedules (RSA, AF, LODEOM), and
    Alsace-Moselle local rules are not modelled.
17. **ASPA smooths annual incomes (`/ 12`), restricts to `Famille.PARENT`,
    and omits age-62 disability, 3 % dormant savings, and estate recovery.**
    `aspa_base_ressources` counts gross pensions, gross wages (after the CSS
    art. R815-29 0,3 / 0,5 monthly SMIC abatement at 1-January SMIC), and net
    ARE (`allocation_chomage_nette`, matching `openfisca-france`) divided by 12
    on spouses/parents only (excluding children's incomes and dividing
    foyer-level rents/alimony across parent declarants only) net of paid
    alimony ; lowered-age incapacity eligibility (CSS art. R815-1 referring
    to art. L351-1-5 and L351-8, 2°–5°), 3 % imputed return on dormant
    savings (art. R815-25), and estate recovery (art. L815-13) are omitted
    (take-up can be toggled via `recours_aspa`).
18. **ARE omits Unédic SJR rules and the 3 % complementary-pension levy, uses
    same-year pre-CSG RFR (without N-2/N-3 lookback), and tests the SMIC floor
    on ARE alone.** Unédic SJR entitlement and the deductible 3 % AGIRC-ARRCO
    complementary-pension contribution withheld on SJR are not modelled ; CSG
    tiers (0 % / 3,8 % / 6,2 %) read current-year RFR using
    `allocation_chomage_brute` without the N-2/N-3 two-year crossing rule
    (avoiding a cycle with `csg_chomage_deductible`, while raising RFR by
    ~0.9 × `csg_chomage_deductible` — which can be significant in relative
    terms near CEHR 250k/500k and pension-CSG tier thresholds) ; SMIC *écrêtement* compares ARE
    alone to `(mois_chomage / 12) × SMIC` (without *activité partielle*) in
    `openfisca-france`'s retention order (imposable CSG kept first, then
    deductible CSG, then CRDS — caveat: with the default `mois_chomage = 12`,
    short spells totaling < 12 months of SMIC are silently exempted unless
    `mois_chomage` is supplied) ; and the long-term-unemployed higher 10 % IR
    floor (CGI art. 83, 3°) is omitted.
19. **Housing benefits (`apl`, `apl_base_ressources`) cover 2024–2025 (up to
    1 Oct 2025), treat all tenants as *conventionné* (no 10 € ALS/ALF floor),
    and use current-year (N) parental income in the metropolitan ordinary rental
    sector.** Schedules stop at the 1 Oct 2025 IRL uprating (the 1 Oct 2026
    uprating is not yet modelled), and every renting household is treated as
    occupying *conventionné* housing eligible for APL (omitting the 10 €
    minimum payment threshold for ALS/ALF under CCH art. D823-16 and the
    27 September 2019 arrêté).
    `apl_base_ressources` sums current-year (`period.this_year`) net categorical
    incomes across `Famille.PARENT` (`salaire_imposable`, `pensions_imposables`,
    `revenus_capital`, `revenus_fonciers_nets` minus `pensions_alimentaires_versees`),
    rounded up to the next 100 €, rather than the rolling 12-month quarterly R2
    resource window (CCH art. R822-3), and omits income neutralisation for RSA
    recipients, > 2-month uncompensated unemployment/ASS, and parental leave
    (CCH art. R822-15 and R822-17), the 30 % abatement for insured unemployment
    ≥ 2 months (CCH art. R822-14), the double-activity allowance
    (`dar_1`), the student resource floor (`dar_4`), and dependents' own income
    above 1.25 × ASPA ; dependants are restricted to `Famille.ENFANT` under age 21
    (omitting ≥ 65 ascendants and disabled relatives under art. R823-4) ; art. 10
    high-rent dégressivité/suppression (omitting the CCH art. D823-16 disability
    AAH/AEEH exemption) and floor-to-euro net rounding after cent-floored CRDS
    (art. D823-16) are applied, while intermediate `R_L` (2-decimal %) and `T_L`
    (3-decimal %) rounding, the 2/3 rent coefficient for furnished rentals
    (décret 2020-17), the couple scale for isolated pregnant women (art. D823-16),
    the > 30 000 € wealth imputation (art. R822-24),
    roommate/foyer/CROUS, home-ownership accession, DOM, and social-housing RLS
    schedules are omitted ; benefits attach solely to the `personne_de_reference`'s
    family and `zone_apl` values outside `{1, 2, 3}` fall back to Zone 2.
20. **Annualised DMTO (`droits_mutation_annualises`) approximate transaction taxes
    as a steady-state annual flow on property stock.** Departmental (4.50 % in
    2024–2025, 5.00 % from 2026-01-01 under the 1-January convention for LFI 2025
    art. 116), State collection fee (2.37 % of departmental tax, CGI art. 1647 V),
    and communal (1.20 %, CGI art. 1584) rates are multiplied by the `3.1 %/yr`
    average residential turnover rate on `patrimoine_immobilier_residence_principale +
    patrimoine_immobilier_autre`, omitting actual transaction-year timing,
    reduced new-build rates, and first-time-buyer exemptions.

21. **Rents are fixed inputs: first-round statutory incidence only (0 % pass-through
    to rents).** `loyer` is never changed by a reform. A change in APL, or in
    the taxation of landlords' rental income (S3/S3_IFI removal of IR and social
    levies on rents in `policyengine_fr.reforms.lvt_shift`), is therefore assumed to pass 0 % into rents: the whole gain or loss stays with
    the tenant receiving APL or with the landlord. LVTShift's research note
    (`lvtshift-fr/docs/research/apl-rent-incidence.md`) estimates APL-to-rent
    pass-through at 0.45 (range 0.2–0.8) over 3–8 years, and landlord
    rental-income-tax pass-through at 0.10 in the short run, 0.3 at 5 years and
    0.5 in the long run (range 0.25–0.75); the share falling on land rent is
    capitalised into land prices rather than passed into rents, so for a land
    value tax 0 % is the expected result, not a simplification. Beyond the short
    run, decile results overstate tenants' gains (or losses) from an APL reform,
    and understate them for a cut (or rise) in rental-income taxation, whose
    whole effect the model gives to landlords.
22. **Life insurance, PEA and employee savings are a yearly flow bearing social
    levies only (`revenus_capital_exoneres_ir`).** The income tax due when life
    insurance is withdrawn (CGI art. 125-0 A: 4 600 / 9 200 € allowance after
    eight years, then 7,5 % or 12,8 %) is not computed. Social levies on PEA,
    employee savings and unit-linked life insurance fall due at withdrawal; here
    they are paid every year (steady-state approximation).
23. **Deductions on pay are inputs (`heures_supplementaires`, `remunerations_exonerees_ir`,
    `frais_reels`, `versements_epargne_retraite`)**, zero by default. The exempt value-sharing
    bonus should be added back to the RFR; ceilings on retirement savings and the lower
    contributions on overtime are not computed. In the household population, totals and
    numbers of people are those of 2024 tax returns, who gets what is drawn by simple
    rules, and 3.2 % of pay, of unknown nature, is treated as untaxed for everyone.
24. **AAH reads the current year's income.** Annual income divided by 12 replaces the year
    before last or the last three months (CSS art. R821-4 and R821-4-1). Recognition of the
    disability is an input (`handicap_aah`). Allowances for sheltered work and the former
    calculation with the partner's income, kept by some since October 2023, are not modelled.
    By law the AAH stops at retirement age for an incapacity of 50 to 79 % (CSS art. L821-2) and
    tops up the ASPA for others; here it is paid at any age from 20 and excludes the ASPA.
    Income is taken before the 10 % deduction.
    Unemployment benefit counts in full, without the allowances on earnings (openfisca applies them).
    Supplement for independent living (`majoration_vie_autonome`): an incapacity of 80 % or more is an
    input (`incapacite_80_pour_cent`), and a home is taken as independent when it receives housing
    benefit. The older income supplement, closed to newcomers since December 2019, and the supplement
    paid with the disability top-up (ASI) are not modelled. The absence of pay is judged over the year,
    not month by month. Housing benefit goes to the family of the
    household's reference person, so a flatmate who is not that person never gets the supplement. It
    counts in the resources of the RSA and the in-work benefit, but not in those of the ASPA.
25. **Complément familial, PAJE and back-to-school grant read the current year's income**, not
    the year before last, with the ceilings for children born since April 2018. Income is
    that of the parents: taxed wages and pensions, capital income and net rents, less alimony
    paid; children's income and property gains are not counted. Unemployment benefit counts
    towards the test for two earners. All children of
    6 to 17 count as at school. The birth grant, overseas rules and several basic allowances
    after multiple births are not modelled; amounts are gross of 0,5 % CRDS.

---

## ❌ What is missing from the tax-benefit system

- **Differential high-income tax (CDHR)** — *contribution différentielle sur les
  hauts revenus* (20 % minimum rate, CGI art. 224, created by LFI 2025 art. 10
  for 2025 incomes).
- **Income tax reductions & credits** — childcare (*frais de garde*), domestic
  employment (*emploi à domicile*), charitable donations, Pinel/Denormandie.
- **Non-ordinary housing benefit variants** — roommate (*colocation*), student/worker
  *foyers*/CROUS, social home-ownership (*APL accession*), and social-housing RLS
  (ordinary rental sector `apl` is modelled).
- **Other family, disability & solidarity benefits** — birth grant, childcare and
  parental-leave parts of the PAJE, AEEH, ASS, ASI, AAH supplements, Bourses scolaires.
- **Daily sickness/maternity allowances and Unédic SJR rules** (*indemnités
  journalières*, SJR/duration entitlement ; ARE tax-levy chain is modelled from
  input `allocation_chomage_brute`).
- **Self-employed & unincorporated business income** — BIC, BNC, BA,
  *micro-entrepreneurs*.
- **Overseas departments (DOM)** and special / civil-service pension & contribution
  schemes.
