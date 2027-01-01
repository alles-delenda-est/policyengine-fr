"""Household population drawn from Insee's census tables, as inputs for the model.

``data/census-households.csv.gz`` is produced by ``france-2040-sim`` (its origin is in
``census-households.source.json``): 10,500 simulated households, more of them at the top. This
module turns it into individuals, tax units, families and households, brings pay, pensions,
unemployment benefit and land to the totals of the year of the law (rents and property values stay
those of the file) and shares out capital income. The weights are then adjusted in ``runner.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
import gzip
from pathlib import Path
from typing import Any

import numpy as np

from .draws import weighted_rank
from .disability import AAH_SMALL_INTEREST_EUR, draw_disability
from .tax_returns import (
    DECLARED_WAGES_2024_MEUR,
    draw_alimony_paid,
    draw_pay_deductions,
    draw_retirement_savings,
)
from .wealth_tax import published_bases

HOUSEHOLDS_FILE = (
    Path(__file__).resolve().parent.parent / "data" / "census-households.csv.gz"
)
MAX_CHILDREN = 5
# Totals of the file, M€ of 2026, against which each year's targets are read
FILE_DECLARED_WAGES_MEUR = 1_045_000.0
OWN_TAX_UNIT_AGE = (
    20  # children at home file their own return from this age if they work,
)
ATTACHED_UNTIL = (
    25  # and from this one in any case (CGI art. 6, 3°: students stay attached)
)
OWN_FAMILY_AGE = 25  # and count as a family of their own for RSA and in-work benefit

# Property: other property earns 3.6 % rent; land is taxed at the present average rate; second
# homes at a rate that gives the known yield (docs/ASSUMPTIONS.md §4.2)
RENT_YIELD = 0.036
PROPERTY_TAX_ON_LAND = 0.00716
SECOND_HOME_TAX = 0.0055
CAPITAL_GAINS_ON_OTHER_PROPERTY = 0.012  # a year, above 100,000 €
# The file gives property net of loans; local taxes and transfer duties apply to gross values.
# About 1,300 Md€ of home loans are added back to owners, relative to their main home by age
# (assumed profile). The wealth tax deducts them.
HOME_LOANS_MEUR = 1_300_000.0
LOAN_AGES = (18, 40, 50, 60, 70)
LOAN_WEIGHTS = np.array([1.0, 0.6, 0.25, 0.08, 0.02])
# Owners still repaying the loan on their main home, by age (under 40, 40-49, 50-64, 65 and over):
# our calculation from Insee, Revenus et patrimoine des ménages 2024, sheet 2.8, table 2 (survey of
# 2020-2021). 37.8 % of owners have a loan; 35.7 % of them are under 40, for 14.7 % of all owners, etc.
OWNERS_WITH_LOAN_AGES = (40, 50, 65)
OWNERS_WITH_LOAN = (0.918, 0.778, 0.310, 0.043)
EXECUTIVE_WAGE_EUR = 46_000.0

# Shares of entitled families that are paid the RSA and the in-work benefit, by type of family:
# alone, single parent, couple, couple with children. They aim at the numbers of families paid (Caf,
# mean of June and December 2025, and MSA), brought to the households described here. Where the
# share is capped at 1, about 30 % of these families are missing (§4.24, §4.25).
# They are NOT take-up rates: DREES finds that 33 to 37 % of entitled families do not claim the
# RSA and 48 to 52 % the in-work benefit (ER n° 1370 and 1379), but surveys, and this population,
# miss as many entitled families (docs/ASSUMPTIONS.md §4.16).
RSA_DEPENDANT_AGE = 25
PAID_RSA = (0.867, 1.00, 0.419, 0.935)
PAID_PPA = (0.945, 1.00, 0.510, 0.824)
# ASPA: half of single people entitled to it do not claim. They are entitled to little: 77 % of those
# who would get less than 100 euros a month do not claim, 22 % at 500 to 600 (DREES, Les retraités et les
# retraites 2025, sheet 27, 2016 data). Straight line between the two; same rule for couples
ASPA_AMOUNTS_EUR = (50.0, 550.0)
ASPA_CLAIMED = (0.23, 0.78)
# Single parents paid the family support allowance (Caf, June 2025: 449,581 with one child, 291,784
# with two, 189,908 with more). The same families do not receive child support here; in reality
# 13 % of them receive a little (Cnaf, June 2023).
SUPPORT_ALLOWANCE_FAMILIES = (449_581.0, 291_784.0, 189_908.0)
# Alimony received: people and amount, boxes 1AO and 1BO of tax returns, 2024 income (DGFiP)
ALIMONY_PEOPLE, ALIMONY_MEUR = 1_188_000.0, 5_231.0
# Who receives it, and how much a month in 2018 (Insee Analyses Bourgogne-Franche-Comté n° 91; one
# region, the only split found): single parents, couples with children, people alone, childless
# couples, others. One single parent in five receives some, there as in Occitanie (Insee, 4241048).
ALIMONY_SPLIT = (0.485, 0.302, 0.128, 0.028, 0.057)
ALIMONY_MONTHLY_EUR = (280.0, 270.0, 420.0, 340.0, 330.0)
# Between families, by number of children: 13.5 % of the other parent's income for one, 11.5 % each for
# two, 10 % each for three, 8.8 and 8 % beyond (reference table of the Ministry of Justice)
ALIMONY_BY_CHILDREN = (
    1.0,
    1.0,
    2 * 11.5 / 13.5,
    3 * 10 / 13.5,
    4 * 8.8 / 13.5,
    5 * 8 / 13.5,
)

# Students living alone, left out of poverty and inequality figures: under 25, and 25 to 29. Set as
# a difference: Insee's poverty table for 2024 holds 6.57 million people living alone under 65
# (Insee Première n° 2117: 1.327 million poor, 20.2 %), 0.74 million fewer than there are here on the
# same field. Insee's survey itself leaves out fewer students; the 2022 census gives about 0.8
# million living alone, one in ten aged 25 or more (docs/ASSUMPTIONS.md §4.18). That difference asks
# for 665,000 under 25. 550,000 are taken: a calculation from the census (job
# shares: one region) gives 550,000 to 620,000 with no job or a small one; the others are mostly
# apprentices, who count as at work (§4.22). The file of 1 January 2027 holds only 530,000 (§4.23).
STUDENTS_ALONE = (550_000.0, 75_000.0)
# Above 78 % of the minimum wage (21,622 € a year gross in 2025), a student has a right to the
# in-work benefit (CSS art. L842-2); nobody above it is taken as a student
STUDENT_MAX_PAY_EUR = 0.78 * 21_622.0

# The CSG rate of a pension follows reference income two years earlier. Pensions rose by 7.6 %
# from 2023 to 2025 and 8.2 % from 2022 to 2024, and the model leaves about 5 % of deductible CSG
# in reference income. Tax units without a pension keep 1: a jobseeker's income two years
# earlier is not known, and may have been higher.
RFR_TWO_YEARS_EARLIER = {2024: 0.878, 2025: 0.883}

# Capital income by group of households ranked by income per consumption unit (bottom 90 %, next
# 9 %, next 0.9 %, top 0.1 %) and by year, M€, before the weights are adjusted.
CAPITAL_GROUP_BOUNDS = (0.9, 0.99, 0.999)
CAPITAL_INCOME_BY_GROUP_MEUR: dict[int, dict[str, tuple[float, ...]]] = {
    2025: {
        # Tax outside the scale (DGFiP Statistiques n° 53, Nov. 2026, table 2: 8.43 Md€ in
        # all, 7.57 for the top tenth, 6.03 for the top 1 %, 3.73 for the top 0.1 %) ÷ 12.8 %.
        "revenus_capital": tuple(t / 0.128 for t in (860.0, 1_540.0, 2_300.0, 3_730.0)),
        # Total: CSG on capital 17.59 Md€ ÷ 9.2 % = 191.2 Md€, less rents, property gains and
        # 65.9 of flat-tax base. Top tenth: half (estimate, plausible range 36-60 %, see
        # docs/ASSUMPTIONS.md §4.10). Split inside the top tenth: assumed.
        "revenus_capital_exoneres_ir": (46_000.0, 31_200.0, 11_000.0, 3_700.0),
    },
    2024: {
        # Same sources for 2024 income: 10.24 Md€ in all; 92 % for the top tenth and 54.7 %
        # for the top 0.1 % (n° 41); 8.05 for the top 1 % (iFRAP, from n° 41 and n° 53).
        "revenus_capital": tuple(t / 0.128 for t in (820.0, 1_370.0, 2_450.0, 5_600.0)),
        # 17.63 Md€ of CSG on capital ÷ 9.2 %, less rents, gains and flat-tax base: about 83,
        # shared out as in 2025.
        "revenus_capital_exoneres_ir": (41_500.0, 28_200.0, 9_900.0, 3_400.0),
    },
}


@dataclass(frozen=True)
class PopulationArrays:
    """Contiguous arrays for every household, family, tax unit and individual."""

    year: int
    n_households: int
    n_foyers: int
    n_familles: int
    n_individus: int

    # Households
    prior_weights: np.ndarray
    p_mid: np.ndarray  # share of households with a lower living standard
    uc: np.ndarray  # OECD-modified consumption units
    foyers_per_hh: np.ndarray
    is_owner: np.ndarray
    nb_children: np.ndarray  # children at home, any age
    has_partner: np.ndarray
    household_type: np.ndarray  # index in HOUSEHOLD_TYPES
    persons: np.ndarray
    is_student: np.ndarray  # lives alone, under 30: left out by Insee

    # Who belongs to what
    ind_to_hh: np.ndarray
    ind_to_ff: np.ndarray
    ind_to_fam: np.ndarray
    ind_to_men: np.ndarray
    ff_to_hh: np.ndarray
    fam_to_hh: np.ndarray
    role_ff: np.ndarray
    role_fam: np.ndarray
    role_men: np.ndarray
    is_retired: np.ndarray  # individuals drawing a pension of their own

    # Model inputs: individuals
    age: np.ndarray
    salaire_brut: np.ndarray
    pension_retraite: np.ndarray
    pension_invalidite: np.ndarray
    handicap_aah: np.ndarray
    incapacite_80: np.ndarray
    allocation_chomage_brute: np.ndarray
    mois_chomage: np.ndarray
    mois_travailles: np.ndarray
    cadre: np.ndarray
    revenus_capital: np.ndarray
    revenus_capital_exoneres_ir: np.ndarray
    pensions_alimentaires_percues: np.ndarray
    heures_supplementaires: np.ndarray
    remunerations_exonerees_ir: np.ndarray
    frais_reels: np.ndarray
    # Tax units
    parent_isole: np.ndarray
    versements_epargne_retraite: np.ndarray
    pensions_alimentaires_versees: np.ndarray
    rapport_rfr_n_2: np.ndarray
    revenus_fonciers_bruts: np.ndarray
    regime_micro_foncier: np.ndarray
    charges_foncieres_reelles: np.ndarray
    plus_values_immobilieres: np.ndarray
    patrimoine_immobilier_rp: np.ndarray
    patrimoine_immobilier_autre: np.ndarray
    dettes_immobilieres: np.ndarray
    ecart_assiette_ifi: np.ndarray
    wealth_tax_bracket: np.ndarray  # 0 without wealth tax, then 1 to 4
    # Families
    recours_aspa: np.ndarray
    recours_asf: np.ndarray
    recours_rsa: np.ndarray
    recours_prime_activite: np.ndarray
    # Households
    taxe_fonciere_locale: np.ndarray
    thrs_locale: np.ndarray
    valeur_terrain_imposable: np.ndarray
    loyer: np.ndarray  # monthly, 0 for owners
    proprietaire_accedant: np.ndarray  # owner still repaying the loan
    zone_apl: np.ndarray


# Insee's types (Insee Première n° 2117, poverty by type of household), reference person's age
HOUSEHOLD_TYPES = (
    "personne_seule_moins_65",
    "famille_monoparentale",
    "couple_sans_enfant_moins_65",
    "couple_1_ou_2_enfants",
    "couple_3_enfants_ou_plus",
    "autre_menage",
    "personne_seule_65_plus",
    "couple_65_plus",
    "autre_menage_65_plus",  # with children at home, mostly adult
)


@lru_cache(maxsize=1)
def load_households() -> dict[str, np.ndarray]:
    """The columns of the file (2026 euros a year). Do not modify them in place."""
    with gzip.open(HOUSEHOLDS_FILE, "rt", encoding="ascii") as fh:
        names = fh.readline().strip().split(",")
        values = np.loadtxt(fh, delimiter=",", ndmin=2)
    out = {name: values[:, j] for j, name in enumerate(names)}
    for column in out.values():
        column.setflags(write=False)
    return out


def _share_out(
    total_by_group: tuple[float, ...], key: np.ndarray, p: np.ndarray, w: np.ndarray
) -> np.ndarray:
    """Euros per household: each group's total (M€) shared in proportion to ``key``."""
    group = np.searchsorted(CAPITAL_GROUP_BOUNDS, p, side="right")
    mass = np.bincount(group, weights=w * key, minlength=len(total_by_group))
    return key * (np.asarray(total_by_group) * 1e6 / mass)[group]


def _household_types(
    partner: np.ndarray, unrelated: np.ndarray, n_children: np.ndarray, age: np.ndarray
) -> np.ndarray:
    couple, old = partner & ~unrelated, age >= 65
    return np.select(
        [
            unrelated,
            old & (n_children > 0),
            ~partner & (n_children > 0),
            ~partner & old,
            ~partner,
            couple & (n_children >= 3),
            couple & (n_children > 0),
            couple & old,
        ],
        [5, 8, 1, 6, 0, 4, 3, 7],
        default=2,
    ).astype(np.int32)


@dataclass(frozen=True)
class Growth:
    """How far the same population has moved some years later: 1 for no change.

    Amounts first, then numbers of people: numbers published for the base year are kept in proportion
    to the group they are drawn from (docs/ASSUMPTIONS.md §4.20)."""

    households: float = 1.0
    wages: float = 1.0
    pensions: float = 1.0
    unemployment_benefits: float = 1.0
    land: float = 1.0
    capital_income: float = 1.0
    earners: float = 1.0
    young_adults: float = 1.0  # 18 to 29
    working_age: float = 1.0  # 20 to 64
    single_parents: float = 1.0  # with a child under 20

    @property
    def pay(self) -> float:
        """Pay per earner."""
        return self.wages / self.earners


def growth_between(
    start: dict[str, np.ndarray], later: dict[str, np.ndarray]
) -> Growth:
    """Growth of each total from one household file to another, in the files' own amounts."""
    children = range(1, MAX_CHILDREN + 1)
    wages = ("wage_a", "wage_b", *(f"child_wage_{j}" for j in children))
    pensions = ("pension_a", "pension_b", *(f"child_pension_{j}" for j in children))
    child_ages = tuple(f"child_age_{j}" for j in children)
    ages = ("age_a", "age_b", *child_ages)

    def totals(c: dict[str, np.ndarray]) -> dict[str, float]:
        def aged(low: int, high: int, names: tuple[str, ...] = ages) -> np.ndarray:
            a = np.stack([c[x] for x in names])
            return np.sum((a >= low) & (a < high), axis=0)

        by_household = {
            "households": 1.0,
            "wages": sum(c[x] for x in wages),
            "pensions": sum(c[x] for x in pensions),
            "unemployment_benefits": c["jobless_a"] + c["jobless_b"],
            "land": c["property"],
            "capital_income": c["capital_income"],
            "earners": np.sum([c[x] > 0.0 for x in wages], axis=0),
            "young_adults": aged(18, 30),
            "working_age": aged(20, 65),
            "single_parents": (c["age_b"] < 0)
            & (aged(0, OWN_TAX_UNIT_AGE, child_ages) > 0),
        }
        return {k: float(np.sum(c["weight"] * x)) for k, x in by_household.items()}

    before, after = totals(start), totals(later)
    for name, amount in before.items():
        if (amount > 0.0) != (after[name] > 0.0):
            raise ValueError(f"{name}: nothing in one of the two files, growth unknown")
    return Growth(**{k: after[k] / x if x > 0.0 else 1.0 for k, x in before.items()})


def _child_support(
    single_parent: np.ndarray,
    couple: np.ndarray,
    minors: np.ndarray,
    age: np.ndarray,
    draw: np.ndarray,
    w: np.ndarray,
    growth: Growth = Growth(),
) -> tuple[np.ndarray, np.ndarray]:
    """Who is paid the family support allowance, and alimony received by household (euros a year).

    A single parent has one, or the other, or neither: shared custody, nothing asked for, nothing
    paid. ``minors``: children counted for family benefits, under 20."""
    has_minor = minors > 0
    parent = single_parent & has_minor

    def place(who: np.ndarray) -> np.ndarray:
        """Rank of the draw among these households: totals are met whatever the draw."""
        out = np.full(w.size, np.nan)
        if who.any():
            out[who] = weighted_rank(draw[who], w[who])
        return out

    allowance = np.zeros(w.size, dtype=bool)
    for size, families in enumerate(SUPPORT_ALLOWANCE_FAMILIES, start=1):
        who = parent & (np.minimum(minors, 3) == size)
        if who.any():
            allowance |= place(who) < families * growth.single_parents / np.sum(w[who])
    kinds = (
        parent,
        couple & has_minor,
        ~single_parent & ~couple & (age < 65),
        couple & ~has_minor & (age < 65),
        single_parent & ~has_minor,
    )
    people = ALIMONY_PEOPLE * growth.households
    support = np.zeros(w.size)
    size = np.array(ALIMONY_BY_CHILDREN)[minors]
    for who, part, monthly in zip(kinds, ALIMONY_SPLIT, ALIMONY_MONTHLY_EUR):
        # Among those who are not paid the allowance
        free = who & ~allowance
        if not free.any():
            continue
        receives = place(free) >= 1.0 - part * people / np.sum(w[free])
        if not receives.any():
            continue
        mean = np.average(size[receives], weights=w[receives])
        support[receives] = 12.0 * monthly * size[receives] / mean
    received = np.sum(w * support)
    amount = ALIMONY_MEUR * 1e6 * growth.households * growth.pay
    return allowance, support * (amount / received if received else 0.0)


def _owners_with_loan(
    owner: np.ndarray, age: np.ndarray, draw: np.ndarray, w: np.ndarray
) -> np.ndarray:
    """Owners who still repay their home loan: the published share of each age group."""
    group = np.searchsorted(OWNERS_WITH_LOAN_AGES, age, side="right")
    out = np.zeros(w.size, dtype=bool)
    for g, share in enumerate(OWNERS_WITH_LOAN):
        who = owner & (group == g)
        if who.any():
            out[who] = weighted_rank(draw[who], w[who]) < share
    return out


def _students_alone(
    age: np.ndarray,
    no_pay: np.ndarray,
    may_study: np.ndarray,
    draw: np.ndarray,
    w: np.ndarray,
    young_adults: float = 1.0,
) -> np.ndarray:
    """Students among ``may_study``, people living alone who do not work all year and have no
    benefit of their own. Under 25, those without pay first (seven students in ten have no job);
    the others, at any age, are drawn whatever their pay. ``young_adults``: growth of their number."""
    student = np.zeros(w.size, dtype=bool)
    young = may_study & (age < 25)
    older = may_study & (age >= 25) & (age < 30)
    first = np.where(no_pay, 0, 1)
    for who, turn, people in (
        (young, first, STUDENTS_ALONE[0]),
        (older, np.zeros(w.size), STUDENTS_ALONE[1]),
    ):
        if who.any():
            order = np.flatnonzero(who)[np.lexsort((draw[who], turn[who]))]
            middle = np.cumsum(w[order]) - 0.5 * w[order]
            student[order[middle < people * young_adults]] = True
    return student


def build_population_arrays(
    year: int = 2025,
    *,
    households: dict[str, np.ndarray] | None = None,
    growth: Growth = Growth(),
    menages_total: float,
    declared_wages_meur: float,
    pensions_meur: float,
    unemployment_benefits_meur: float,
    land_meur: float,
    work_expense_allowance: tuple[float, float, float],
    aspa_ceilings: tuple[float, float],
    wealth_tax_brackets: list[dict[str, Any]],
    wealth_tax_due: Callable[[np.ndarray], np.ndarray],
    main_home_abatement: float,
) -> PopulationArrays:
    """The population for the law of ``year``. The arguments are that year's published totals and
    the rules needed to draw it.

    ``households``: another file in the same format, for example the same population some years later;
    ``growth`` then says how far each total has moved from the base-year file."""
    c = load_households() if households is None else households
    menages_total *= growth.households
    pensions_meur *= growth.pensions
    unemployment_benefits_meur *= growth.unemployment_benefits
    land_meur *= growth.land
    wealth_tax_brackets = [
        bracket | {"payers": bracket["payers"] * growth.households}
        for bracket in wealth_tax_brackets
    ]
    n = c["weight"].size
    hh = np.arange(n)
    w = c["weight"] * (menages_total / c["weight"].sum())

    def total(x: np.ndarray) -> float:
        return float(np.sum(w * x)) / 1e6

    kids_age = np.column_stack([c[f"child_age_{j + 1}"] for j in range(MAX_CHILDREN)])
    kids_wage = np.column_stack([c[f"child_wage_{j + 1}"] for j in range(MAX_CHILDREN)])
    kids_pension = np.column_stack(
        [c[f"child_pension_{j + 1}"] for j in range(MAX_CHILDREN)]
    )
    child = kids_age >= 0
    n_children = child.sum(axis=1)
    partner = c["age_b"] >= 0
    unrelated = c["unrelated"] > 0
    own_unit = (kids_age >= ATTACHED_UNTIL) | (
        (kids_age >= OWN_TAX_UNIT_AGE) & (kids_wage > 0.0)
    )
    own_family = kids_age >= OWN_FAMILY_AGE
    apart = partner & (unrelated | (c["unmarried"] > 0))  # two returns in the couple

    # Individuals: reference persons, partners, children
    b = np.flatnonzero(partner)
    row, col = np.nonzero(child)
    ind_hh = np.concatenate([hh, b, row]).astype(np.int32)

    def person(a: np.ndarray, second: np.ndarray, kids: np.ndarray | None = None):
        k = np.zeros(row.size) if kids is None else kids[row, col]
        return np.concatenate([a, second[b], k])

    def numbered(first: int, mask: np.ndarray, default: np.ndarray) -> np.ndarray:
        out = default.copy()
        out[mask] = first + np.arange(int(mask.sum()))
        return out

    ff_b = numbered(n, apart, hh)
    n_ff = n + int(apart.sum())
    kid_unit = own_unit[row, col]
    ff_kid = numbered(n_ff, kid_unit, row)
    n_ff += int(kid_unit.sum())
    fam_b = numbered(n, unrelated & partner, hh)
    n_fam = n + int((unrelated & partner).sum())
    kid_family = own_family[row, col]
    fam_kid = numbered(n_fam, kid_family, row)
    n_fam += int(kid_family.sum())
    ff_hh = np.concatenate([hh, np.flatnonzero(apart), row[kid_unit]])
    fam_hh = np.concatenate([hh, np.flatnonzero(unrelated & partner), row[kid_family]])

    def main_unit(x: np.ndarray, size: int = 0) -> np.ndarray:
        out = np.zeros(size or n_ff, dtype=np.float32)
        out[:n] = x
        return out

    # Amounts, brought to the year's totals
    wage_scale = declared_wages_meur / FILE_DECLARED_WAGES_MEUR
    pension = c["pension_a"] + c["pension_b"] + kids_pension.sum(axis=1)
    pension_scale = pensions_meur / total(pension)
    jobless = c["jobless_a"] + c["jobless_b"]
    jobless_scale = unemployment_benefits_meur / total(jobless)
    wage = wage_scale * person(c["wage_a"], c["wage_b"], kids_wage)
    other = np.minimum(c["rents"] / RENT_YIELD, 0.9 * c["property"])
    main_home = np.maximum(c["property"] - other, 0.0)
    age_weight = LOAN_WEIGHTS[np.searchsorted(LOAN_AGES, c["age_a"], side="right") - 1]
    loan = main_home * age_weight
    loan = loan * (HOME_LOANS_MEUR * growth.land / total(loan))
    main_home = main_home + loan
    # The wealth tax is due on other values than local taxes: its base alone is corrected
    own_base = (1.0 - main_home_abatement) * main_home + other - loan
    # In a later year, brackets are set at the base year's property, which then grows
    richer = growth.land / growth.households
    taxed_base = richer * published_bases(
        own_base / richer, w, wealth_tax_due, wealth_tax_brackets
    )
    floors = [bracket["from_eur"] for bracket in wealth_tax_brackets]
    land = main_home + other
    land = land * (land_meur / total(land))

    young = np.sum(child & (kids_age < 14), axis=1)
    persons = 1 + partner + n_children
    uc = 0.5 + 0.5 * (persons - young) + 0.3 * young

    # Capital income: published totals by income group, shared inside each group in proportion to
    # financial wealth; for the flat tax in the top tenth, to the file's taxed capital income
    income = (
        wage_scale * (c["wage_a"] + c["wage_b"] + kids_wage.sum(axis=1))
        + pension_scale * pension
        + jobless_scale * jobless
        + c["capital_income"]
        + c["rents"]
    )
    p = weighted_rank(income / uc, w)
    groups = {
        name: tuple(growth.capital_income * x for x in amounts)
        for name, amounts in CAPITAL_INCOME_BY_GROUP_MEUR[
            2024 if year <= 2024 else 2025
        ].items()
    }
    share_b = np.where(partner, 0.35, 0.0)
    savings = c["financial_wealth"]
    taxed = np.where(p < CAPITAL_GROUP_BOUNDS[0], savings, c["capital_income"])
    capital = {
        "revenus_capital": _share_out(groups["revenus_capital"], taxed, p, w),
        "revenus_capital_exoneres_ir": _share_out(
            groups["revenus_capital_exoneres_ir"], savings, p, w
        ),
    }
    capital_by_person = {
        k: person((1.0 - share_b) * x, share_b * x).astype(np.float32)
        for k, x in capital.items()
    }

    # Monthly rent (provisional): about 330 € plus 80 a person in social housing, 480 elsewhere
    rent = np.where(c["social_tenant"] > 0, 330.0, 480.0) + 80.0 * persons
    owner = c["owner"] > 0

    single_parent = ~partner & (n_children > 0)
    minors = np.sum(child & (kids_age < OWN_TAX_UNIT_AGE), axis=1)
    attached = np.any(child & ~own_unit, axis=1)
    allowance, support = _child_support(
        single_parent,
        partner & ~unrelated,
        minors,
        c["age_a"],
        c["draw_support"],
        w,
        growth,
    )

    # Each family decides for itself: the file has one number per household, and the others are
    # spread from it (golden ratio)
    order = np.arange(n_fam)
    rank_in_household = np.zeros(n_fam)
    by_household = np.argsort(fam_hh, kind="stable")
    first = np.searchsorted(fam_hh[by_household], fam_hh[by_household], side="left")
    rank_in_household[by_household] = order - first

    def family_draw(name: str) -> np.ndarray:
        return np.mod(c[f"draw_{name}"][fam_hh] + 0.6180339887 * rank_in_household, 1.0)

    # Other families of a household are adults on their own
    dependants = np.any(child & (kids_age < RSA_DEPENDANT_AGE), axis=1)
    main = order < n
    family_type = np.where(
        main, 2 * (partner & ~unrelated)[fam_hh] + dependants[fam_hh], 0
    )
    paid_rsa, paid_ppa = (
        np.array(PAID_RSA)[family_type],
        np.array(PAID_PPA)[family_type],
    )
    role = np.repeat(
        ["personne_de_reference", "conjoint", "enfant"], [n, b.size, row.size]
    )
    works = wage > 0.0
    # Children at home: no information, taken as twelve
    months = person(c["months_a"], c["months_b"], np.full(kids_age.shape, 12.0))
    ind_ff = np.concatenate([hh, ff_b[b], ff_kid]).astype(np.int32)
    ind_pension = pension_scale * person(c["pension_a"], c["pension_b"], kids_pension)
    unit_pensions = np.bincount(ind_ff, weights=ind_pension, minlength=n_ff)
    unit_wages = np.bincount(ind_ff, weights=wage, minlength=n_ff)
    ind_wages_meur = float(np.sum(w[ind_hh] * wage)) / 1e6
    wage_gross_up = ind_wages_meur / (declared_wages_meur * growth.wages)
    benefit = jobless_scale * person(c["jobless_a"], c["jobless_b"])
    ind_age = person(c["age_a"], c["age_b"], kids_age).astype(np.int32)
    couple = partner & ~unrelated
    handicap, severe, invalidity = draw_disability(
        year=year,
        age=ind_age,
        in_couple=person(couple, couple) > 0,
        pay=wage / wage_gross_up,
        pension=ind_pension,
        on_benefit=benefit > 0.0,
        w=w[ind_hh],
        people_growth=growth.working_age,
    )
    # Small taxed interest is left out for these people: a few euros would take them off the full
    # rate, which 60 % of recipients have (DREES). That takes 44 M€ of 65,859 off before
    # weighting; the weights then bring the national total back to its target
    small = handicap & (capital_by_person["revenus_capital"] < AAH_SMALL_INTEREST_EUR)
    capital_by_person["revenus_capital"][small] = 0.0

    student = _students_alone(
        c["age_a"],
        wage[:n] == 0.0,
        ~partner
        & (n_children == 0)
        & ((c["months_a"] < 12.0) | (wage[:n] == 0.0))
        & (wage[:n] < STUDENT_MAX_PAY_EUR)
        & (benefit[:n] == 0.0)
        & ~handicap[:n]
        & (invalidity[:n] == 0.0),
        # Same draw as child support, on purpose: students come from its low end and alimony goes to
        # its high end, so that very few students living alone also receive alimony
        c["draw_support"],
        w,
        growth.young_adults,
    )
    # Students have no right to the RSA, nor to the in-work benefit at this pay (CASF art. L262-4,
    # CSS art. L842-2)
    no_student = np.concatenate([~student, np.ones(n_fam - n, dtype=bool)])

    # What the family could expect from the ASPA, a month: decides whether it claims. Close to the law, not
    # equal: without the allowance on pay, alimony, the AAH and the cap when one partner is under 65
    ind_fam = np.concatenate([hh, fam_b[b], fam_kid])
    parents = np.concatenate([np.ones(n + b.size, dtype=bool), kid_family])
    savings_income = sum(x for x in capital_by_person.values())
    resources = np.bincount(
        ind_fam[parents],
        weights=(ind_pension + wage + benefit + savings_income)[parents],
        minlength=n_fam,
    )
    resources[:n] += c["rents"]
    alone_ceiling, couple_ceiling = aspa_ceilings
    ceiling = np.full(n_fam, alone_ceiling)
    ceiling[:n][couple] = couple_ceiling
    aspa_expected = ceiling - resources / 12.0

    # Pay left out of tax returns and deductions (declared pay is about gross pay / wage_gross_up)
    pay_since_2024 = declared_wages_meur / DECLARED_WAGES_2024_MEUR
    since_2024 = pay_since_2024 * growth.wages
    on_pay = draw_pay_deductions(
        wage / wage_gross_up,
        w[ind_hh],
        since_2024,
        work_expense_allowance,
        growth.earners,
    )
    unit_income = unit_wages / wage_gross_up + unit_pensions
    age_a, comfortable = c["age_a"][ff_hh], unit_income > 15_000.0
    main = np.arange(n_ff) < n
    lone_man = (~partner & (n_children == 0) & (c["woman_a"] == 0))[ff_hh]
    alimony = draw_alimony_paid(
        main & comfortable & lone_man & (age_a >= 28) & (age_a < 60),
        main & comfortable & (age_a >= 45) & (age_a < 68),
        w[ff_hh],
        pay_since_2024 * growth.households * growth.pay,
        growth.households,
    )
    return PopulationArrays(
        year=year,
        n_households=n,
        n_foyers=n_ff,
        n_familles=n_fam,
        n_individus=ind_hh.size,
        prior_weights=w,
        p_mid=p,
        uc=uc,
        foyers_per_hh=np.bincount(ff_hh, minlength=n).astype(np.int32),
        is_owner=owner,
        nb_children=n_children.astype(np.int32),
        has_partner=partner,
        household_type=_household_types(partner, unrelated, n_children, c["age_a"]),
        persons=persons.astype(np.int32),
        is_student=student,
        ind_to_hh=ind_hh,
        ind_to_ff=ind_ff,
        ind_to_fam=np.concatenate([hh, fam_b[b], fam_kid]).astype(np.int32),
        ind_to_men=ind_hh,
        ff_to_hh=ff_hh.astype(np.int32),
        fam_to_hh=fam_hh.astype(np.int32),
        role_ff=np.where(
            np.concatenate([np.ones(n + b.size, dtype=bool), kid_unit]),
            "declarant",
            "personne_a_charge",
        ),
        role_fam=np.where(
            np.concatenate([np.ones(n + b.size, dtype=bool), kid_family]),
            "parent",
            "enfant",
        ),
        role_men=role,
        is_retired=person(c["retired_a"], c["retired_b"], kids_pension) > 0,
        age=ind_age,
        salaire_brut=wage.astype(np.float32),
        pension_retraite=ind_pension.astype(np.float32),
        pension_invalidite=invalidity.astype(np.float32),
        handicap_aah=handicap,
        incapacite_80=severe,
        allocation_chomage_brute=benefit.astype(np.float32),
        # Benefit is paid in the months without work, all year to those who did not work
        mois_chomage=np.where((benefit > 0.0) & works, 12.0 - months, 12.0).astype(
            np.float32
        ),
        mois_travailles=np.where(works, months, 12.0).astype(np.float32),
        cadre=wage >= EXECUTIVE_WAGE_EUR,
        **capital_by_person,
        pensions_alimentaires_percues=person(support, np.zeros(n)).astype(np.float32),
        parent_isole=main_unit(~partner & attached).astype(bool),
        heures_supplementaires=on_pay.overtime.astype(np.float32),
        remunerations_exonerees_ir=on_pay.untaxed.astype(np.float32),
        frais_reels=on_pay.work_expenses.astype(np.float32),
        versements_epargne_retraite=draw_retirement_savings(
            unit_income, w[ff_hh], since_2024, growth.earners
        ).astype(np.float32),
        pensions_alimentaires_versees=alimony.astype(np.float32),
        rapport_rfr_n_2=np.where(
            unit_pensions > 0.0,
            RFR_TWO_YEARS_EARLIER[2024 if year <= 2024 else 2025],
            1.0,
        ).astype(np.float32),
        # Rents in the file are declared income, costs already taken off
        revenus_fonciers_bruts=main_unit(c["rents"]),
        regime_micro_foncier=np.zeros(n_ff, dtype=bool),
        charges_foncieres_reelles=np.zeros(n_ff, dtype=np.float32),
        plus_values_immobilieres=main_unit(
            np.where(other > 100_000.0, CAPITAL_GAINS_ON_OTHER_PROPERTY * other, 0.0)
        ),
        patrimoine_immobilier_rp=main_unit(main_home),
        patrimoine_immobilier_autre=main_unit(other),
        dettes_immobilieres=main_unit(loan),
        ecart_assiette_ifi=main_unit(taxed_base - own_base),
        wealth_tax_bracket=main_unit(np.searchsorted(floors, taxed_base)),
        recours_aspa=family_draw("aspa")
        < np.interp(aspa_expected, ASPA_AMOUNTS_EUR, ASPA_CLAIMED),
        # The other families of a household have no child under 20 here, so no right to the ASF
        recours_asf=np.concatenate([allowance, np.ones(n_fam - n, dtype=bool)]),
        recours_rsa=(family_draw("rsa") < paid_rsa) & no_student,
        recours_prime_activite=(family_draw("ppa") < paid_ppa) & no_student,
        taxe_fonciere_locale=(PROPERTY_TAX_ON_LAND * land).astype(np.float32),
        thrs_locale=np.where(other > 50_000.0, SECOND_HOME_TAX * other, 0.0).astype(
            np.float32
        ),
        valeur_terrain_imposable=land.astype(np.float32),
        loyer=np.where(owner, 0.0, rent).astype(np.float32),
        # The draw of the ASPA serves again: it concerns people over 65, few of whom have a loan
        proprietaire_accedant=_owners_with_loan(owner, c["age_a"], c["draw_aspa"], w),
        zone_apl=c["zone"].astype(np.int32),
    )
