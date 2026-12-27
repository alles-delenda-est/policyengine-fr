"""Household population of France: simulated from census tables, weights set on published totals."""

from .calibration import CalibrationResult, rake_weights
from .census import (
    HOUSEHOLD_TYPES,
    PopulationArrays,
    build_population_arrays,
    load_households,
)
from .consumption import (
    ConsumptionResult,
    evaluate_consumption_and_vat,
    load_bdf_vat_config,
)
from .runner import (
    MicroSimRun,
    SyntheticFrancePopulation,
    audit_calibration,
    load_calibration_targets,
)

__all__ = [
    "CalibrationResult",
    "ConsumptionResult",
    "HOUSEHOLD_TYPES",
    "MicroSimRun",
    "PopulationArrays",
    "SyntheticFrancePopulation",
    "audit_calibration",
    "build_population_arrays",
    "evaluate_consumption_and_vat",
    "load_bdf_vat_config",
    "load_calibration_targets",
    "load_households",
    "rake_weights",
]
