"""Structural guard for the art. 1609 nonies G surtax parameters.

`surtaxe_plus_values_immobilieres` zips the rate scale with the smoothing
coefficients, so both files must keep identical thresholds.
"""

from policyengine_fr import CountryTaxBenefitSystem


def test_surtax_rate_and_smoothing_scales_share_thresholds():
    params = CountryTaxBenefitSystem().parameters
    for instant in ("2024-01-01", "2025-06-01"):
        s = params(instant).gov.dgfip.plus_values_immobilieres.surtaxe
        assert list(s.taux.thresholds) == list(s.coefficient_lissage.thresholds)
        assert list(s.taux.thresholds) == [50_000, 100_000, 150_000, 200_000, 250_000]
