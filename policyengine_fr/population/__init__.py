"""Pareto-tail calibrated synthetic France population (1,180 slices x 10 archetypes)."""

from .archetypes import ARCHETYPES, SyntheticPopulationArrays, build_population_arrays
from .benefit_proxies import AplProxyEstimate, estimate_apl_proxy
from .calibration import CalibrationResult, rake_weights
from .consumption import (
    ConsumptionResult,
    evaluate_consumption_and_vat,
    load_bdf_vat_config,
)
from .grid import (
    QuantileGrid,
    build_quantile_grid,
    pchip_interpolate,
    slice_conditional_mean_living_standard,
)
from .runner import (
    MicroSimRun,
    SyntheticFrancePopulation,
    audit_calibration,
    load_calibration_targets,
)

__all__ = [
    "ARCHETYPES",
    "AplProxyEstimate",
    "CalibrationResult",
    "ConsumptionResult",
    "MicroSimRun",
    "QuantileGrid",
    "SyntheticFrancePopulation",
    "SyntheticPopulationArrays",
    "audit_calibration",
    "build_population_arrays",
    "build_quantile_grid",
    "estimate_apl_proxy",
    "evaluate_consumption_and_vat",
    "load_bdf_vat_config",
    "load_calibration_targets",
    "pchip_interpolate",
    "rake_weights",
    "slice_conditional_mean_living_standard",
]
