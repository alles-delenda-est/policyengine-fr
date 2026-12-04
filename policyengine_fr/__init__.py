import os
import warnings

from policyengine_fr.entities import entities
from policyengine_core import periods
from policyengine_core.parameters import ParameterNode
from policyengine_core.simulations import (
    Microsimulation as CoreMicrosimulation,
)
from policyengine_core.simulations import Simulation as CoreSimulation
from policyengine_core.taxbenefitsystems import TaxBenefitSystem

from .constants import COUNTRY_DIR

# Last year for which *every* modelled parameter has been checked and dated.
# Later years only carry the few values already legislated (e.g. 2026 PS on
# capital income, ASPA 2026); everything else silently reuses 2025 rules, which
# is wrong where the law changed (e.g. 2026 employer contributions / RGDU).
LAST_FULLY_PARAMETERISED_YEAR = 2025


class PartiallyParameterisedYearWarning(UserWarning):
    """A simulation asked for a year beyond `LAST_FULLY_PARAMETERISED_YEAR`."""


class UnsupportedYearError(ValueError):
    """Strict mode: a year beyond `LAST_FULLY_PARAMETERISED_YEAR` was requested."""


def _strict_years_from_env() -> bool:
    return os.environ.get("POLICYENGINE_FR_STRICT_YEARS", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _year_of(instant) -> int:
    if isinstance(instant, periods.Period):
        return instant.start.year
    if isinstance(instant, (str, int)):
        return periods.instant(instant).year
    return instant.year


def _check_year(guard: dict, instant) -> None:
    year = _year_of(instant)
    if year <= LAST_FULLY_PARAMETERISED_YEAR:
        return
    message = (
        f"policyengine-fr is only fully parameterised up to "
        f"{LAST_FULLY_PARAMETERISED_YEAR}; {year} results reuse "
        f"{LAST_FULLY_PARAMETERISED_YEAR} rules wherever no {year} value has "
        f"been entered, and may be wrong where the law changed."
    )
    if guard["strict"]:
        raise UnsupportedYearError(message)
    if year not in guard["warned"]:
        # Warn *before* recording, so a warning turned into an error (pytest
        # filterwarnings=error, -W error) does not silence later reads.
        warnings.warn(message, PartiallyParameterisedYearWarning)
        guard["warned"].add(year)


class YearGuardedParameterNode(ParameterNode):
    """Root parameter node whose ``node(period)`` call — how every formula reads
    parameters — checks the requested year first.

    Defined at module level so parameter trees stay picklable. The guard dict
    lives in the instance ``__dict__``, so ``clone()`` (used by reforms) keeps it.
    """

    def __call__(self, instant):
        guard = self.__dict__.get("_pe_fr_year_guard")
        if guard is not None:
            _check_year(guard, instant)
        return super().__call__(instant)


def _install_year_guard(node, guard: dict) -> None:
    if type(node) is ParameterNode:
        node.__class__ = YearGuardedParameterNode
    node._pe_fr_year_guard = guard


class CountryTaxBenefitSystem(TaxBenefitSystem):
    entities = entities
    variables_dir = COUNTRY_DIR / "variables"
    parameters_dir = COUNTRY_DIR / "parameters"
    auto_carry_over_input_variables = True
    basic_inputs = [
        "salaire_brut",
    ]

    def __init__(self, reform=None, strict_years: bool | None = None):
        """`strict_years=True` (or env `POLICYENGINE_FR_STRICT_YEARS=1`) refuses
        years after `LAST_FULLY_PARAMETERISED_YEAR`; the default warns once per
        year and system."""
        self._initial_reform = None
        self._year_guard = {
            "strict": _strict_years_from_env()
            if strict_years is None
            else strict_years,
            "warned": set(),
        }
        super().__init__(entities, reform=reform)
        self._initial_reform = reform

    # Stored under the same ``__dict__["parameters"]`` key core uses, so
    # ``TaxBenefitSystem.clone()`` (which copies ``__dict__`` and writes a fresh
    # ``parameters`` clone) still gives the clone its own tree.
    @property
    def parameters(self):
        return self.__dict__.get("parameters")

    @parameters.setter
    def parameters(self, node) -> None:
        # Re-installed on every assignment (loading, reform modify_parameters).
        if node is not None and "_year_guard" in self.__dict__:
            _install_year_guard(node, self._year_guard)
        self.__dict__["parameters"] = node

    def apply_reform_set(self, reform):
        # ``Simulation(reform=...)`` instantiates ``CountryTaxBenefitSystem(reform=reform)``
        # and then calls ``apply_reform_set(self.reform)`` a second time. Skip the duplicate
        # pass so relative parameter modifiers and ``add_variable`` calls are not re-run.
        if reform is not None and reform is self._initial_reform:
            return
        super().apply_reform_set(reform)


system = CountryTaxBenefitSystem()


class Simulation(CoreSimulation):
    default_tax_benefit_system = CountryTaxBenefitSystem
    default_tax_benefit_system_instance = system
    default_role = "declarant"
    default_calculation_period = 2024
    default_input_period = 2024


class Microsimulation(CoreMicrosimulation):
    default_tax_benefit_system = CountryTaxBenefitSystem
    default_tax_benefit_system_instance = system
    default_calculation_period = 2024
