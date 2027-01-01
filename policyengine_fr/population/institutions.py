"""People the household population does not describe: care homes, homes for disabled adults, and
RSA recipients overseas or without ordinary housing.

Insee's poverty and inequality figures leave them out, and so do ours. But they draw pensions, pay
income tax and CSG and receive benefits: their amounts are added to national totals, and taken off
the targets the household weights are adjusted to.

Students in residences, workers' hostels, prisons, barracks and religious communities are not
described: hardly any pension, income tax or benefit modelled here goes to them, housing benefit
for students aside.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Residents at the end of 2023, women and men, by age (DREES, EHPA 2023 survey, table 1): all
# homes less « résidences autonomie », which are ordinary housing. 602,900 in all.
CARE_HOME_AGES = (62, 67, 72, 77, 82, 87, 92, 97)
CARE_HOME_WOMEN = (6_909, 10_347, 19_108, 33_265, 54_958, 104_381, 125_021, 79_788)
CARE_HOME_MEN = (9_504, 11_967, 17_416, 22_150, 25_317, 36_067, 32_432, 14_282)
# Gross pension a month at the end of 2024, survivor's pension included, of the widowed (DREES, Les
# retraités et les retraites 2026): 78 % of residents have no partner. The survey does not know
# their pensions; the same mean is used for all. Then 2.5 % a year, as pensions per head.
CARE_HOME_PENSION = {2024: 12 * 1_900.0, 2025: 12 * 1_945.0}
PENSION_SPREAD = 0.50  # of the logarithm (assumed)
PENSION_LEVELS = 10

# Adults living in homes for disabled people at the end of 2022 (DREES, ES-Handicap 2022, table 1):
# 30,420 in « maisons d'accueil spécialisées », where the AAH is cut to 30 %, and 126,470 in
# others, some of them by day only: 110,000 are counted here (assumed).
SPECIALISED_HOMES = 30_420.0
OTHER_HOMES = 110_000.0
DISABLED_AGE = 45

# RSA recipients whom household surveys, and this population, do not describe: overseas departments
# (1.28 Md€ in 2025, Caf, less 0.2 for overseas households that the file describes with the rates of
# the whole country) and people of mainland France without ordinary housing (10 % of the amount
# there, DREES, Dossier n° 92, table 1: 1.10 Md€). Counted as people alone without other income,
# as many as give about 2.2 Md€: not a number of families.
RSA_ELSEWHERE = 320_000.0
RSA_AGE = 40
CLAIM_ASPA = 0.50  # average of people living alone (DREES, 2016)


@dataclass(frozen=True)
class Residents:
    """One line per type of person."""

    weight: np.ndarray
    age: np.ndarray
    pension: np.ndarray
    disabled: np.ndarray
    reduced_benefit: np.ndarray  # AAH cut to 30 %
    claims_aspa: np.ndarray
    claims_rsa: np.ndarray


def _pension_levels() -> np.ndarray:
    """Pensions of ten equal groups of people, relative to the mean."""
    n = 200_000
    p = (np.arange(n) + 0.5) / n
    # Normal quantiles without a dependency on SciPy
    grid = np.linspace(-6.0, 6.0, 4_001)
    cdf = np.cumsum(np.exp(-(grid**2) / 2.0))
    z = np.interp(p, cdf / cdf[-1], grid)
    x = np.exp(PENSION_SPREAD * z)
    levels = x.reshape(PENSION_LEVELS, -1).mean(axis=1)
    return levels / levels.mean()


def build_residents(year: int) -> Residents:
    levels = _pension_levels() * CARE_HOME_PENSION[2024 if year <= 2024 else 2025]
    people = np.array(CARE_HOME_WOMEN, dtype=float) + np.array(CARE_HOME_MEN)
    n = people.size * PENSION_LEVELS
    weight = np.repeat(people / PENSION_LEVELS, PENSION_LEVELS)
    age = np.repeat(CARE_HOME_AGES, PENSION_LEVELS)
    pension = np.tile(levels, people.size)
    line = np.arange(2 * n + 3)
    # Each line twice: those who claim the ASPA if entitled, and those who do not
    return Residents(
        weight=np.concatenate(
            [
                CLAIM_ASPA * weight,
                (1.0 - CLAIM_ASPA) * weight,
                [SPECIALISED_HOMES, OTHER_HOMES, RSA_ELSEWHERE],
            ]
        ),
        age=np.concatenate([age, age, [DISABLED_AGE] * 2, [RSA_AGE]]).astype(np.int32),
        pension=np.concatenate([pension, pension, [0.0, 0.0, 0.0]]),
        disabled=np.isin(line, (2 * n, 2 * n + 1)),
        reduced_benefit=line == 2 * n,
        claims_aspa=line < n,
        # Homes feed and house their residents: no RSA on top of what is left of the AAH
        claims_rsa=line == 2 * n + 2,
    )
