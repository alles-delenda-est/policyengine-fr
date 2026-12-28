"""Pay left out of the tax base, and deductions, as tax returns show them.

The amounts and numbers of people come from DGFiP's national file of every box of the 2042 form
(« L'impôt sur le revenu : les déclarations nationales », revenus 2024, data.economie.gouv.fr,
7 April 2026) and from Dares for employee savings. Who claims what is drawn at random, by simple
rules: the file gives totals only. The rules are assumptions (docs/ASSUMPTIONS.md §4.13).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .draws import choose, solve, to_total

SEED = 20261227
DECLARED_WAGES_2024_MEUR = 985_000.0  # the year all the amounts below belong to

# Overtime and days off sold back (1GH to 1JH): people, M€
OVERTIME = (12_846_000.0, 21_831.0)
OVERTIME_CAP_EUR = 7_500.0
OVERTIME_PAY_EUR = (6_000.0, 60_000.0)  # assumed: rare among executives
# Profit-sharing and employer top-ups placed on a savings plan. Dares, June 2026: 27.2 Md€ gross
# in 2024 for 9.0 million people, of which 11.8 net placed and 3.9 gross of top-ups. The number of
# people who place theirs is assumed.
PLACED_SAVINGS = (6_000_000.0, 15_300.0)
PLACED_SAVINGS_PAY_EUR = (12_000.0, np.inf)
# Exempt value-sharing bonus (1AD to 1DD); only below three minimum wages
SHARING_BONUS = (2_192_000.0, 2_286.0)
SHARING_BONUS_PAY_EUR = (8_000.0, 50_000.0)
# Rest of the gap between pay that bears CSG (985 Md€) and pay on tax returns (918.0: wages
# 802.1, company managers 30.7, self-employed profits 85.2), less the items above: 27.6 Md€. Plus
# 4.3 Md€ of allowances for childminders and journalists (1GA to 1JA). The same share for all.
OTHER_UNTAXED_SHARE = (27_583.0 + 4_344.0) / DECLARED_WAGES_2024_MEUR
# Actual work expenses (1AK to 1DK): people, M€
WORK_EXPENSES = (5_865_000.0, 35_308.0)
WORK_EXPENSES_MAX_SHARE = 0.5  # of pay (assumed)
# Retirement savings (6NS to 6NU, 6RS to 6RU): tax units, M€
RETIREMENT_SAVINGS = (1_524_000.0, 8_093.0)
RETIREMENT_SAVINGS_FROM_EUR = 20_000.0
# Alimony paid: for children under 18 or a former spouse (6GU, 6GP), for adult children (6EL, 6EM,
# 6GI, 6GJ)
ALIMONY_MINORS = (1_180_000.0, 4_840.0)
ALIMONY_ADULTS = (846_000.0, 4_244.0)


@dataclass(frozen=True)
class PayDeductions:
    """Euros a year for each individual."""

    overtime: np.ndarray
    untaxed: np.ndarray
    work_expenses: np.ndarray


def _spread(rng: np.random.Generator, n: int, sigma: float) -> np.ndarray:
    return np.exp(sigma * rng.standard_normal(n))


def _between(pay: np.ndarray, bounds: tuple[float, float]) -> np.ndarray:
    return ((pay > bounds[0]) & (pay < bounds[1])).astype(np.float64)


def draw_pay_deductions(
    pay: np.ndarray,
    w: np.ndarray,
    scale: float,
    allowance: tuple[float, float, float],
    people: float = 1.0,
) -> PayDeductions:
    """Deductions on each individual's declared pay (euros). ``scale``: growth of total pay since 2024.
    ``allowance``: rate, floor and cap of the standard deduction for work expenses. ``people``:
    growth of the numbers of people."""
    rng = np.random.default_rng(SEED)
    n = pay.size

    who = choose(
        rng.random(w.size), _between(pay, OVERTIME_PAY_EUR), w, people * OVERTIME[0]
    )
    raw = np.where(who, pay * _spread(rng, n, 0.9), 0.0)

    def overtime_at(k: float) -> np.ndarray:
        return np.minimum(np.minimum(k * raw, OVERTIME_CAP_EUR), 0.5 * pay)

    k = solve(
        lambda x: float(np.sum(w * overtime_at(x))) / 1e6, scale * OVERTIME[1], 1e-6, 10
    )
    overtime = overtime_at(k)

    who = choose(
        rng.random(w.size),
        _between(pay, PLACED_SAVINGS_PAY_EUR),
        w,
        people * PLACED_SAVINGS[0],
    )
    placed = np.where(who, pay * _spread(rng, n, 0.8), 0.0)
    cap = 0.3 * pay
    k = solve(
        lambda x: float(np.sum(w * np.minimum(x * placed, cap))) / 1e6,
        scale * PLACED_SAVINGS[1],
        1e-6,
        10,
    )
    placed = np.minimum(k * placed, cap)
    who = choose(
        rng.random(w.size),
        _between(pay, SHARING_BONUS_PAY_EUR),
        w,
        people * SHARING_BONUS[0],
    )
    bonus = to_total(np.where(who, pay, 0.0), w, scale * SHARING_BONUS[1])
    untaxed = placed + bonus + OTHER_UNTAXED_SHARE * pay

    # People claim their actual expenses when they exceed the standard deduction. Expenses do not
    # depend on pay; their median and spread give the published number of claimants and total.
    taxed = np.maximum(pay - overtime - untaxed, 0.0)
    rate, floor, cap = allowance
    standard = np.clip(rate * taxed, floor, cap)
    noise = rng.standard_normal(n)

    def claims(median: float, sigma: float) -> np.ndarray:
        cost = np.minimum(median * np.exp(sigma * noise), WORK_EXPENSES_MAX_SHARE * pay)
        return np.where((cost > standard) & (pay > floor), cost, 0.0)

    def median_for(sigma: float) -> float:
        return solve(
            lambda m: float(np.sum(w[claims(m, sigma) > 0.0])),
            people * WORK_EXPENSES[0],
            1.0,
            1e5,
        )

    sigma = solve(
        lambda s: float(np.sum(w * claims(median_for(s), s))) / 1e6,
        scale * WORK_EXPENSES[1],
        0.3,
        3.0,
    )
    return PayDeductions(overtime, untaxed, claims(median_for(sigma), sigma))


def draw_retirement_savings(
    income: np.ndarray, w: np.ndarray, scale: float, people: float = 1.0
) -> np.ndarray:
    """Deductible retirement savings of each tax unit (euros), more frequent as income rises."""
    rng = np.random.default_rng(SEED + 1)
    propensity = np.maximum(income - RETIREMENT_SAVINGS_FROM_EUR, 0.0)
    who = choose(rng.random(w.size), propensity, w, people * RETIREMENT_SAVINGS[0])
    amount = np.where(who, income * _spread(rng, income.size, 0.8), 0.0)
    return to_total(np.minimum(amount, 200_000.0), w, scale * RETIREMENT_SAVINGS[1])


def draw_alimony_paid(
    may_have_minors: np.ndarray,
    may_have_adults: np.ndarray,
    w: np.ndarray,
    scale: float,
    people: float = 1.0,
) -> np.ndarray:
    """Alimony paid by each tax unit (euros), among those who may have children elsewhere."""
    rng = np.random.default_rng(SEED + 2)
    out = np.zeros(w.size)
    for eligible, (payers, total) in (
        (may_have_minors, ALIMONY_MINORS),
        (may_have_adults, ALIMONY_ADULTS),
    ):
        who = choose(
            rng.random(w.size), eligible.astype(np.float64), w, people * payers
        )
        amount = np.where(who, _spread(rng, w.size, 0.6), 0.0)
        out += to_total(amount, w, scale * total)
    return out
