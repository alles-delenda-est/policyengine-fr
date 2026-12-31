"""Who receives the disability benefit (AAH) and who a disability pension.

Numbers are published; the choice of people follows simple rules (docs/ASSUMPTIONS.md §4.12).
"""

from __future__ import annotations

import numpy as np

from .draws import choose, to_total, weighted_rank

SEED = 20261228

# AAH recipients by age, June 2025 (Caf open data, `aah_s_sexe_age_1_nat`)
AAH_FROM_AGE = (20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70)
AAH_RECIPIENTS = np.array(
    # fmt: off
    [
        84_000,
        98_200,
        104_500,
        118_300,
        138_100,
        152_400,
        201_800,
        235_300,
        147_400,
        47_500,
        40_200,
    ]
    # fmt: on
)
# All schemes, average of two year ends (DREES: 1.353, 1.398 and 1.432 million at the end of 2023,
# 2024 and 2025)
AAH_ALL_SCHEMES = {2024: 1_375_300.0, 2025: 1_414_700.0}
# People in homes for disabled adults are outside the households simulated: 157,000 places taken
# at the end of 2022 (DREES, ES-Handicap), some of them by day only
AAH_IN_INSTITUTIONS = 140_000.0
AAH_IN_COUPLES = 0.22  # Caf, June 2025 (`s_sitfam_d_nat`)
AAH_AT_WORK = 0.17  # end of 2020 (DREES, Le handicap en chiffres 2024, sheet 7.2)
# Incapacity of 80 % or more, end of 2022 (same sheet: 647,700 of 1,294,700), taken as the same
# whatever the home, age and work
AAH_SEVERE = 0.50
AAH_MAX_PAY_EUR = 18_000.0  # assumed, declared pay a year
AAH_MAX_PENSION_EUR = 12_000.0
AAH_SMALL_INTEREST_EUR = 200.0  # taxed interest a year, assumed

# Disability pensions: 915,000 people declared one in 2024 (DGFiP, 2042 form, boxes 1AZ to 1DZ).
# Public schemes and insurers paid 11.9 Md€ in 2024 and 12.4 in 2025 (DREES, social protection
# accounts, E11-12.1.21 and .22). Ages: assumed, around the mean of 53 (DREES, EIR 2020). At work:
# the share of the first category, for people able to work (same source).
INVALIDITY_PEOPLE = 915_000.0
INVALIDITY_MEUR = {2024: 11_943.0, 2025: 12_397.0}
INVALIDITY_FROM_AGE = (30, 40, 45, 50, 55, 60)
INVALIDITY_AGE_SHARE = (0.06, 0.08, 0.14, 0.24, 0.33, 0.15)
INVALIDITY_LAST_AGE = 61
INVALIDITY_AT_WORK = 0.27
INVALIDITY_MAX_PAY_EUR = 30_000.0  # assumed
INVALIDITY_SPREAD = 0.55


def draw_disability(
    *,
    year: int,
    age: np.ndarray,
    in_couple: np.ndarray,
    pay: np.ndarray,
    pension: np.ndarray,
    on_benefit: np.ndarray,
    w: np.ndarray,
    people_growth: float = 1.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For each individual: meets the conditions of the AAH; has an incapacity of 80 % or more; gross
    disability pension (euros a year). ``pay``: declared pay. ``on_benefit``: receives unemployment benefit. ``people_growth``: of the number of recipients since ``year``."""
    year = 2024 if year <= 2024 else 2025
    rng = np.random.default_rng(SEED)
    n = age.size
    works = pay > 0.0

    def pick(pool: np.ndarray, people: float) -> np.ndarray:
        """That many people of the pool, by rank of the draw: a number met whatever the draw."""
        draw = np.ones(n)
        chosen = rng.random(n)
        if pool.any():
            draw[pool] = weighted_rank(chosen[pool], w[pool])
        return choose(draw, pool.astype(float), w, people)

    counts = AAH_RECIPIENTS * (
        people_growth
        * (AAH_ALL_SCHEMES[year] - AAH_IN_INSTITUTIONS)
        / AAH_RECIPIENTS.sum()
    )
    aah = np.zeros(n, dtype=bool)
    band = np.searchsorted(AAH_FROM_AGE, age, side="right") - 1
    may = ~on_benefit & (pension < AAH_MAX_PENSION_EUR)
    for b, people in enumerate(counts):
        for couple, c in ((True, AAH_IN_COUPLES), (False, 1.0 - AAH_IN_COUPLES)):
            for at_work, a in ((True, AAH_AT_WORK), (False, 1.0 - AAH_AT_WORK)):
                pool = may & (band == b) & (in_couple == couple) & (works == at_work)
                pool &= pay < AAH_MAX_PAY_EUR
                aah |= pick(pool, people * c * a)

    invalid = np.zeros(n, dtype=bool)
    band = np.searchsorted(INVALIDITY_FROM_AGE, age, side="right") - 1
    may = ~aah & ~on_benefit & (pension == 0.0) & (age <= INVALIDITY_LAST_AGE)
    for b, share in enumerate(INVALIDITY_AGE_SHARE):
        people = INVALIDITY_PEOPLE * share * people_growth
        for at_work, a in (
            (True, INVALIDITY_AT_WORK),
            (False, 1.0 - INVALIDITY_AT_WORK),
        ):
            pool = may & (band == b) & (works == at_work)
            pool &= pay < INVALIDITY_MAX_PAY_EUR
            invalid |= pick(pool, people * a)
    amount = np.where(invalid, np.exp(INVALIDITY_SPREAD * rng.standard_normal(n)), 0.0)
    # Another generator: the draws above stay the same
    draw = np.ones(n)
    if aah.any():
        draw[aah] = weighted_rank(
            np.random.default_rng(SEED + 1).random(int(aah.sum())), w[aah]
        )
    severe = aah & (draw < AAH_SEVERE)
    return aah, severe, to_total(amount, w, INVALIDITY_MEUR[year] * people_growth)
