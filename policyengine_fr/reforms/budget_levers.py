"""Household microsimulation counterparts of `budget_fr_sim_test` fiscal levers.

Bridges `PolicyEngineFR` (household microsimulation) and `budget_fr_sim_test`
(`review/day0` and `day1` macro-budget simulator):

1. ``make_ir_proportional_reform(multiplier)`` — proportional scaling of all IR
   marginal bracket rates (`τ_i × multiplier`).
2. ``make_ir_freeze_brackets_reform()`` — freezes 2025–2034 IR brackets, décote,
   and QF caps at 2024 levels.
3. ``make_csg_delta_reform(delta_rate)`` — uniform shift in activity CSG rate.
4. ``make_csg_all_bases_delta_reform(delta_rate, ...)`` — shifts CSG across all
   modelled bases (wages, replacement pensions & ARE, capital & real estate),
   preserving LFSS 2026 annual step on financial capital (`2026-01-01`).
5. ``make_d_p6_targeted_pension_underindexation_reform(underindexation_rate, ...)``
   — targeted under-indexation on gross retirement pensions above €24,000/year.
6. ``make_pension_indexation_reform(delta_pct)`` — uniform pension indexation /
   under-indexation routed through RFR and pension CSG/CRDS/CASA tiers.
7. ``make_tva_delta_reform(...)`` — shifts statutory TVA rates (20%, 10%, 5.5%, 2.1%).
8. ``make_are_delta_reform(delta_pct)`` — scales unemployment benefit (ARE).
9. Diagnostic capital & wealth reforms (`make_pfu_delta_reform`,
   `make_cehr_delta_reform`, `make_ifi_delta_reform`, `make_broad_wealth_tax_reform`).
"""

from __future__ import annotations

from typing import Literal

from policyengine_core.periods import period as make_period
from policyengine_core.reforms import Reform

from policyengine_fr.model_api import *
from policyengine_fr.variables.gov.cnav.aspa.aspa_base_ressources import (
    compute_aspa_base_ressources,
)
from policyengine_fr.variables.gov.dgfip.ir.revenu_fiscal_de_reference import (
    compute_revenu_fiscal_de_reference,
)
from policyengine_fr.variables.gov.urssaf._chomage_csg_utils import (
    compute_are_prelevements,
)


def make_ir_proportional_reform(multiplier: float) -> type[Reform]:
    """Scale every IR marginal bracket rate by ``multiplier`` (e.g. 1.01 for +1 %)."""
    if multiplier < 0:
        raise ValueError("multiplier must be non-negative")

    def _modify(parameters):
        span = make_period("year:2024:10")
        for bracket in parameters.gov.dgfip.ir.bareme.brackets:
            base_rate = float(bracket.rate("2024-01-01"))
            bracket.rate.update(period=span, value=min(base_rate * multiplier, 1.0))
        return parameters

    class ProportionalIRReform(Reform):
        name = f"Proportional IR bracket reform (×{multiplier:.4f})"

        def apply(self):
            self.modify_parameters(_modify)

    return ProportionalIRReform


def make_ir_freeze_brackets_reform() -> type[Reform]:
    """Freeze 2025–2034 IR brackets, décote, and QF caps at 2024 levels."""

    def _modify(parameters):
        span = make_period("year:2025:10")
        for bracket in parameters.gov.dgfip.ir.bareme.brackets:
            t_2024 = float(bracket.threshold("2024-01-01"))
            bracket.threshold.update(period=span, value=t_2024)
        dec = parameters.gov.dgfip.ir.decote
        dec.seuil_celibataire.update(
            period=span, value=float(dec.seuil_celibataire("2024-01-01"))
        )
        dec.seuil_couple.update(
            period=span, value=float(dec.seuil_couple("2024-01-01"))
        )
        pqf = parameters.gov.dgfip.ir.plafond_quotient_familial
        pqf.general.update(period=span, value=float(pqf.general("2024-01-01")))
        pqf.celib_enf.update(period=span, value=float(pqf.celib_enf("2024-01-01")))
        return parameters

    class FreezeIRBracketsReform(Reform):
        name = "Freeze IR brackets, décote & QF caps at 2024 levels"

        def apply(self):
            self.modify_parameters(_modify)

    return FreezeIRBracketsReform


def make_csg_delta_reform(delta_rate: float) -> type[Reform]:
    """Add ``delta_rate`` (e.g. +0.01 for +1 pp) to activity CSG."""

    def _modify(parameters):
        span = make_period("year:2024:10")
        act = parameters.gov.urssaf.csg.activite
        old_ded = float(act.deductible.taux("2024-01-01"))
        old_imp = float(act.imposable.taux("2024-01-01"))
        old_tot = old_ded + old_imp
        new_tot = max(old_tot + delta_rate, 0.0)
        share_ded = old_ded / old_tot
        act.deductible.taux.update(period=span, value=new_tot * share_ded)
        act.imposable.taux.update(period=span, value=new_tot * (1.0 - share_ded))
        return parameters

    class CSGDeltaReform(Reform):
        name = f"Activity CSG delta reform ({delta_rate:+.4f})"

        def apply(self):
            self.modify_parameters(_modify)

    return CSGDeltaReform


def _split_deductible_delta(
    delta_rate: float,
    old_tot: float,
    old_ded: float,
    mode: Literal["proportional", "all_deductible", "non_deductible"],
) -> tuple[float, float]:
    """Return ``(new_tot, new_ded)`` cleanly clamped to ``[0, new_tot]``."""
    new_tot = max(old_tot + delta_rate, 0.0)
    if new_tot <= 0.0:
        return 0.0, 0.0
    if mode == "proportional":
        share = old_ded / old_tot if old_tot > 0 else 0.0
        new_ded = new_tot * share
    elif mode == "all_deductible":
        new_ded = min(max(old_ded + delta_rate, 0.0), new_tot)
    elif mode == "non_deductible":
        new_ded = min(old_ded, new_tot)
    else:
        raise ValueError(f"Unsupported deductibility_mode: {mode!r}")
    return new_tot, max(0.0, min(new_ded, new_tot))


def make_csg_all_bases_delta_reform(
    delta_rate: float,
    *,
    deductibility_mode: Literal[
        "proportional", "all_deductible", "non_deductible"
    ] = "proportional",
    include_reduced_pension_tier: bool = False,
    include_capital: bool = True,
    include_foncier_pv: bool = True,
    start_year: int = 2024,
    n_years: int = 10,
) -> type[Reform]:
    """Shift CSG across wages, pensions, ARE, and patrimoine/capital bases.

    Updates `patrimoine.taux_global` year-by-year so the statutory LFSS 2026
    `2026-01-01` step (`17.2% -> 18.6%`) is preserved on top of ``delta_rate``.
    """

    def _modify(parameters):
        if abs(delta_rate) < 1e-12:
            return parameters

        # Check pension CSG ordering before mutating so tier comparisons never invert.
        remp = parameters.gov.urssaf.csg.remplacement
        base_red = float(remp.taux.reduit(f"{start_year}-01-01"))
        base_med = float(remp.taux.median(f"{start_year}-01-01"))
        new_red_test = (
            max(base_red + delta_rate, 0.0)
            if include_reduced_pension_tier
            else base_red
        )
        new_med_test = max(base_med + delta_rate, 0.0)
        if not include_reduced_pension_tier and new_med_test <= base_red + 1e-9:
            raise ValueError(
                f"delta_rate={delta_rate:+.4f} would invert pension CSG tiers "
                f"(median {new_med_test:.4f} <= reduced {new_red_test:.4f})"
            )

        for y in range(start_year, start_year + n_years):
            instant = f"{y}-01-01"
            p_yr = make_period(f"year:{y}")

            # 1. Activity wages
            act = parameters.gov.urssaf.csg.activite
            act_ded = float(act.deductible.taux(instant))
            act_imp = float(act.imposable.taux(instant))
            new_act_tot, new_act_ded = _split_deductible_delta(
                delta_rate, act_ded + act_imp, act_ded, deductibility_mode
            )
            act.deductible.taux.update(period=p_yr, value=new_act_ded)
            act.imposable.taux.update(
                period=p_yr, value=max(new_act_tot - new_act_ded, 0.0)
            )

            # 2. Retirement pensions (0% exempt untouched; 3.8% untouched by default)
            if include_reduced_pension_tier:
                old_red = float(remp.taux.reduit(instant))
                old_red_ded = float(remp.taux_deductible.reduit(instant))
                n_red, n_red_ded = _split_deductible_delta(
                    delta_rate, old_red, old_red_ded, deductibility_mode
                )
                remp.taux.reduit.update(period=p_yr, value=n_red)
                remp.taux_deductible.reduit.update(period=p_yr, value=n_red_ded)

            for tier in ("median", "normal"):
                t_node = getattr(remp.taux, tier)
                td_node = getattr(remp.taux_deductible, tier)
                n_tot, n_ded = _split_deductible_delta(
                    delta_rate,
                    float(t_node(instant)),
                    float(td_node(instant)),
                    deductibility_mode,
                )
                t_node.update(period=p_yr, value=n_tot)
                td_node.update(period=p_yr, value=n_ded)

            # 3. Unemployment benefits (ARE)
            ch = remp.chomage
            if include_reduced_pension_tier:
                c_red, c_red_ded = _split_deductible_delta(
                    delta_rate,
                    float(ch.taux_reduit(instant)),
                    float(ch.taux_deductible_reduit(instant)),
                    deductibility_mode,
                )
                ch.taux_reduit.update(period=p_yr, value=c_red)
                ch.taux_deductible_reduit.update(period=p_yr, value=c_red_ded)

            c_norm, c_norm_ded = _split_deductible_delta(
                delta_rate,
                float(ch.taux_normal(instant)),
                float(ch.taux_deductible_normal(instant)),
                deductibility_mode,
            )
            ch.taux_normal.update(period=p_yr, value=c_norm)
            ch.taux_deductible_normal.update(period=p_yr, value=c_norm_ded)

            # 4. Patrimoine & capital (preserving 2026 LFSS step on taux_global)
            pat = parameters.gov.urssaf.patrimoine
            if include_capital:
                old_g = float(pat.taux_global(instant))
                pat.taux_global.update(period=p_yr, value=max(old_g + delta_rate, 0.0))
            if include_foncier_pv:
                old_imm = float(pat.taux_immobilier(instant))
                pat.taux_immobilier.update(
                    period=p_yr, value=max(old_imm + delta_rate, 0.0)
                )
                old_bareme_ded = float(pat.csg_deductible_bareme(instant))
                _, new_bareme_ded = _split_deductible_delta(
                    delta_rate,
                    max(act_ded + act_imp, old_bareme_ded),
                    old_bareme_ded,
                    deductibility_mode,
                )
                pat.csg_deductible_bareme.update(
                    period=p_yr,
                    value=min(new_bareme_ded, max(old_imm + delta_rate, 0.0)),
                )

        return parameters

    class CSGAllBasesDeltaReform(Reform):
        name = f"All-bases CSG delta reform ({delta_rate:+.4f}, {deductibility_mode})"

        def apply(self):
            self.modify_parameters(_modify)

    return CSGAllBasesDeltaReform


def _install_effective_pension_chain(
    reform: Reform,
    make_effective_pension_var,
) -> None:
    """Install ``pension_retraite_effective`` and rewire CSG/CRDS/CASA + RFR cleanly."""
    reform.replace_variable(make_effective_pension_var())

    exempts_foncier_csg = bool(
        getattr(
            reform.variables.get("revenu_fiscal_de_reference"),
            "_lvt_exempts_foncier_csg",
            False,
        )
    )
    chomage_var_name = (
        "allocation_chomage_brute_effective"
        if "allocation_chomage_brute_effective" in reform.variables
        else "allocation_chomage_brute"
    )

    class revenu_fiscal_de_reference_r(Variable):
        value_type = float
        entity = FoyerFiscal
        label = "Revenu fiscal de référence (après réforme pension)"
        unit = EUR
        definition_period = YEAR

        def formula(foyer_fiscal, period, parameters):
            return compute_revenu_fiscal_de_reference(
                foyer_fiscal,
                period,
                parameters,
                pension_var="pension_retraite_effective",
                chomage_var=chomage_var_name,
                deduct_foncier_csg=not exempts_foncier_csg,
            )

    revenu_fiscal_de_reference_r.__name__ = "revenu_fiscal_de_reference"

    class csg_retraite_r(Variable):
        value_type = float
        entity = Individu
        label = "CSG sur les pensions de retraite"
        unit = EUR
        definition_period = YEAR

        def formula(individu, period, parameters):
            p = individu("pension_retraite_effective", period)
            return p * individu.foyer_fiscal("taux_csg_pension", period)

    csg_retraite_r.__name__ = "csg_retraite"

    class csg_retraite_deductible_r(Variable):
        value_type = float
        entity = Individu
        label = "CSG déductible sur les pensions de retraite"
        unit = EUR
        definition_period = YEAR

        def formula(individu, period, parameters):
            p = individu("pension_retraite_effective", period)
            return p * individu.foyer_fiscal("taux_csg_pension_deductible", period)

    csg_retraite_deductible_r.__name__ = "csg_retraite_deductible"

    class crds_retraite_r(Variable):
        value_type = float
        entity = Individu
        label = "CRDS sur les pensions de retraite"
        unit = EUR
        definition_period = YEAR

        def formula(individu, period, parameters):
            p = individu("pension_retraite_effective", period)
            taux_csg = individu.foyer_fiscal("taux_csg_pension", period)
            taux_crds = parameters(period).gov.urssaf.crds.activite.taux
            return where(taux_csg > 0, p * taux_crds, 0)

    crds_retraite_r.__name__ = "crds_retraite"

    class casa_retraite_r(Variable):
        value_type = float
        entity = Individu
        label = "CASA sur les pensions de retraite"
        unit = EUR
        definition_period = YEAR

        def formula(individu, period, parameters):
            p = individu("pension_retraite_effective", period)
            taux_csg = individu.foyer_fiscal("taux_csg_pension", period)
            taux_med = parameters(period).gov.urssaf.csg.remplacement.taux.median
            taux_casa = parameters(period).gov.urssaf.casa.retraite.taux
            return where(taux_csg >= taux_med, p * taux_casa, 0)

    casa_retraite_r.__name__ = "casa_retraite"

    class pension_retraite_declaree_r(Variable):
        value_type = float
        entity = Individu
        label = "Pension de retraite déclarée"
        unit = EUR
        definition_period = YEAR

        def formula(individu, period, parameters):
            p = individu("pension_retraite_effective", period)
            return max_(p - individu("csg_retraite_deductible", period), 0)

    pension_retraite_declaree_r.__name__ = "pension_retraite_declaree"

    class pension_retraite_nette_r(Variable):
        value_type = float
        entity = Individu
        label = "Pension de retraite nette"
        unit = EUR
        definition_period = YEAR

        def formula(individu, period, parameters):
            p = individu("pension_retraite_effective", period)
            return max_(
                p
                - individu("csg_retraite", period)
                - individu("crds_retraite", period)
                - individu("casa_retraite", period),
                0,
            )

    pension_retraite_nette_r.__name__ = "pension_retraite_nette"

    for v in (
        revenu_fiscal_de_reference_r,
        csg_retraite_r,
        csg_retraite_deductible_r,
        crds_retraite_r,
        casa_retraite_r,
        pension_retraite_declaree_r,
        pension_retraite_nette_r,
    ):
        reform.replace_variable(v)

    class aspa_base_ressources_r(Variable):
        value_type = float
        entity = Famille
        label = "Base ressources mensuelle de l'ASPA (après réforme pension)"
        unit = EUR
        definition_period = MONTH

        def formula(famille, period, parameters):
            return compute_aspa_base_ressources(
                famille,
                period,
                parameters,
                pension_var="pension_retraite_effective",
            )

    aspa_base_ressources_r.__name__ = "aspa_base_ressources"
    reform.replace_variable(aspa_base_ressources_r)

    if exempts_foncier_csg:
        setattr(
            reform.variables["revenu_fiscal_de_reference"],
            "_lvt_exempts_foncier_csg",
            True,
        )


def make_d_p6_targeted_pension_underindexation_reform(
    underindexation_rate: float = 0.02,
    *,
    threshold_annual: float = 24_000.0,
) -> type[Reform]:
    """Under-index only the portion of gross pension exceeding ``threshold_annual`` (`day1` D-P6).

    Computes ``brut - max(brut - threshold_annual, 0) * underindexation_rate``
    so pensions at or below ``threshold_annual`` remain untouched and the
    reduction is continuous and strictly monotonic with no cliff or floor kink.
    """
    if not (0.0 <= underindexation_rate < 1.0):
        raise ValueError("underindexation_rate must be in [0, 1)")

    class DP6TargetedPensionReform(Reform):
        name = (
            f"Targeted pension under-indexation D-P6 "
            f"(-{underindexation_rate * 100:.1f}% above {threshold_annual:.0f} EUR/yr)"
        )

        def apply(self):
            def _make_var():
                class pension_retraite_effective(Variable):
                    value_type = float
                    entity = Individu
                    label = "Pension de retraite brute effective après mesure D-P6"
                    unit = EUR
                    definition_period = YEAR

                    def formula(individu, period, parameters):
                        brut = individu("pension_retraite", period)
                        excedent = max_(brut - threshold_annual, 0)
                        return brut - excedent * underindexation_rate

                return pension_retraite_effective

            _install_effective_pension_chain(self, _make_var)

    return DP6TargetedPensionReform


def make_pension_indexation_reform(delta_pct: float) -> type[Reform]:
    """Scale all gross pensions uniformly by ``1 + delta_pct`` (e.g. -0.02 for -2%)."""
    if delta_pct <= -1.0:
        raise ValueError("delta_pct must be strictly greater than -1.0")

    class PensionIndexationReform(Reform):
        name = f"Uniform pension indexation reform ({delta_pct * 100:+.2f}%)"

        def apply(self):
            def _make_var():
                class pension_retraite_effective(Variable):
                    value_type = float
                    entity = Individu
                    label = "Pension de retraite brute effective après indexation"
                    unit = EUR
                    definition_period = YEAR

                    def formula(individu, period, parameters):
                        return max_(
                            individu("pension_retraite", period) * (1.0 + delta_pct), 0
                        )

                return pension_retraite_effective

            _install_effective_pension_chain(self, _make_var)

    return PensionIndexationReform


def make_are_delta_reform(delta_pct: float) -> type[Reform]:
    """Scale gross unemployment benefit ``allocation_chomage_brute`` by ``1 + delta_pct``."""
    if delta_pct <= -1.0:
        raise ValueError("delta_pct must be strictly greater than -1.0")

    class AREDeltaReform(Reform):
        name = f"ARE unemployment benefit reform ({delta_pct * 100:+.2f}%)"

        def apply(self):
            class allocation_chomage_brute_effective(Variable):
                value_type = float
                entity = Individu
                label = "Allocation chômage brute effective après réforme"
                unit = EUR
                definition_period = YEAR

                def formula(individu, period, parameters):
                    return max_(
                        individu("allocation_chomage_brute", period)
                        * (1.0 + delta_pct),
                        0,
                    )

            self.replace_variable(allocation_chomage_brute_effective)

            exempts_foncier_csg = bool(
                getattr(
                    self.variables.get("revenu_fiscal_de_reference"),
                    "_lvt_exempts_foncier_csg",
                    False,
                )
            )
            pension_var_name = (
                "pension_retraite_effective"
                if "pension_retraite_effective" in self.variables
                else "pension_retraite"
            )

            class revenu_fiscal_de_reference_are(Variable):
                value_type = float
                entity = FoyerFiscal
                label = "Revenu fiscal de référence (après réforme ARE)"
                unit = EUR
                definition_period = YEAR

                def formula(foyer_fiscal, period, parameters):
                    return compute_revenu_fiscal_de_reference(
                        foyer_fiscal,
                        period,
                        parameters,
                        pension_var=pension_var_name,
                        chomage_var="allocation_chomage_brute_effective",
                        deduct_foncier_csg=not exempts_foncier_csg,
                    )

            revenu_fiscal_de_reference_are.__name__ = "revenu_fiscal_de_reference"
            self.replace_variable(revenu_fiscal_de_reference_are)
            if exempts_foncier_csg:
                setattr(
                    self.variables["revenu_fiscal_de_reference"],
                    "_lvt_exempts_foncier_csg",
                    True,
                )

            class _TempIndividuWrapper:
                """Helper wrapping individu to swap allocation_chomage_brute."""

                def __init__(self, individu):
                    self._ind = individu
                    self.foyer_fiscal = individu.foyer_fiscal

                def __call__(self, var_name, period):
                    if var_name == "allocation_chomage_brute":
                        return self._ind("allocation_chomage_brute_effective", period)
                    return self._ind(var_name, period)

            class csg_chomage_r(Variable):
                value_type = float
                entity = Individu
                label = "CSG sur l'allocation chômage (ARE)"
                unit = EUR
                definition_period = YEAR

                def formula(individu, period, parameters):
                    csg_tot, _, _ = compute_are_prelevements(
                        _TempIndividuWrapper(individu), period, parameters
                    )
                    return csg_tot

            csg_chomage_r.__name__ = "csg_chomage"

            class csg_chomage_deductible_r(Variable):
                value_type = float
                entity = Individu
                label = "CSG déductible sur l'allocation chômage (ARE)"
                unit = EUR
                definition_period = YEAR

                def formula(individu, period, parameters):
                    _, csg_ded, _ = compute_are_prelevements(
                        _TempIndividuWrapper(individu), period, parameters
                    )
                    return csg_ded

            csg_chomage_deductible_r.__name__ = "csg_chomage_deductible"

            class crds_chomage_r(Variable):
                value_type = float
                entity = Individu
                label = "CRDS sur l'allocation chômage (ARE)"
                unit = EUR
                definition_period = YEAR

                def formula(individu, period, parameters):
                    _, _, crds = compute_are_prelevements(
                        _TempIndividuWrapper(individu), period, parameters
                    )
                    return crds

            crds_chomage_r.__name__ = "crds_chomage"

            class allocation_chomage_declaree_r(Variable):
                value_type = float
                entity = Individu
                label = "Allocation chômage déclarée"
                unit = EUR
                definition_period = YEAR

                def formula(individu, period, parameters):
                    return max_(
                        individu("allocation_chomage_brute_effective", period)
                        - individu("csg_chomage_deductible", period),
                        0,
                    )

            allocation_chomage_declaree_r.__name__ = "allocation_chomage_declaree"

            class allocation_chomage_nette_r(Variable):
                value_type = float
                entity = Individu
                label = "Allocation chômage nette"
                unit = EUR
                definition_period = YEAR

                def formula(individu, period, parameters):
                    return max_(
                        individu("allocation_chomage_brute_effective", period)
                        - individu("csg_chomage", period)
                        - individu("crds_chomage", period),
                        0,
                    )

            allocation_chomage_nette_r.__name__ = "allocation_chomage_nette"

            for v in (
                csg_chomage_r,
                csg_chomage_deductible_r,
                crds_chomage_r,
                allocation_chomage_declaree_r,
                allocation_chomage_nette_r,
            ):
                self.replace_variable(v)

    return AREDeltaReform


def make_tva_delta_reform(
    delta_normal: float = 0.0,
    delta_intermediaire: float = 0.0,
    delta_reduit: float = 0.0,
    delta_super_reduit: float = 0.0,
) -> type[Reform]:
    """Shift statutory VAT rates (`taux_normal`, `taux_intermediaire`, etc.)."""

    def _modify(parameters):
        span = make_period("year:2024:10")
        tva = parameters.gov.dgfip.tva
        updates = (
            ("taux_normal", delta_normal),
            ("taux_intermediaire", delta_intermediaire),
            ("taux_reduit", delta_reduit),
            ("taux_super_reduit", delta_super_reduit),
        )
        for name, delta in updates:
            if abs(delta) > 1e-12:
                node = getattr(tva, name)
                base_val = float(node("2024-01-01"))
                node.update(period=span, value=max(base_val + delta, 0.0))
        return parameters

    class TVADeltaReform(Reform):
        name = (
            f"VAT delta reform (norm={delta_normal:+.4f}, "
            f"int={delta_intermediaire:+.4f}, red={delta_reduit:+.4f})"
        )

        def apply(self):
            self.modify_parameters(_modify)

    return TVADeltaReform


def make_pfu_delta_reform(delta_rate: float) -> type[Reform]:
    """Shift PFU IR rate (CGI art. 200 A, baseline 12.8%) by ``delta_rate``."""

    def _modify(parameters):
        span = make_period("year:2024:10")
        node = parameters.gov.dgfip.pfu.taux_ir
        base_val = float(node("2024-01-01"))
        node.update(period=span, value=min(max(base_val + delta_rate, 0.0), 1.0))
        return parameters

    class PFUDeltaReform(Reform):
        name = f"PFU IR rate delta reform ({delta_rate:+.4f})"

        def apply(self):
            self.modify_parameters(_modify)

    return PFUDeltaReform


def make_cehr_delta_reform(delta_rate: float) -> type[Reform]:
    """Shift non-zero CEHR marginal bracket rates (3%/4%) by ``delta_rate``."""

    def _modify(parameters):
        span = make_period("year:2024:10")
        cehr_p = parameters.gov.dgfip.cehr
        for sched in (cehr_p.bareme_celibataire, cehr_p.bareme_couple):
            for idx, bracket in enumerate(sched.brackets):
                if idx == 0:
                    continue
                base_rate = float(bracket.rate("2024-01-01"))
                bracket.rate.update(
                    period=span, value=min(max(base_rate + delta_rate, 0.0), 1.0)
                )
        return parameters

    class CEHRDeltaReform(Reform):
        name = f"CEHR top-bracket delta reform ({delta_rate:+.4f})"

        def apply(self):
            self.modify_parameters(_modify)

    return CEHRDeltaReform


def make_ifi_delta_reform(multiplier: float) -> type[Reform]:
    """Scale IFI marginal schedule & décote base proportionally by ``multiplier``."""
    if multiplier < 0:
        raise ValueError("multiplier must be non-negative")

    def _modify(parameters):
        span = make_period("year:2024:10")
        ifi_p = parameters.gov.dgfip.ifi
        for bracket in ifi_p.bareme.brackets:
            base_rate = float(bracket.rate("2024-01-01"))
            bracket.rate.update(period=span, value=min(base_rate * multiplier, 1.0))
        ifi_p.decote_base.update(
            period=span, value=float(ifi_p.decote_base("2024-01-01")) * multiplier
        )
        ifi_p.decote_taux.update(
            period=span, value=float(ifi_p.decote_taux("2024-01-01")) * multiplier
        )
        return parameters

    class IFIDeltaReform(Reform):
        name = f"IFI proportional reform (×{multiplier:.4f})"

        def apply(self):
            self.modify_parameters(_modify)

    return IFIDeltaReform


def make_broad_wealth_tax_reform(
    rate: float,
    *,
    threshold_eur: float = 1_300_000.0,
) -> type[Reform]:
    """Diagnostic broad financial + real-estate wealth tax above ``threshold_eur``.

    Adds ``rate * max(net_financial_wealth + net_real_estate - threshold_eur, 0)``
    where financial wealth is capitalised conservatively from ``revenus_capital``
    in diagnostic population runs, replacing `ifi` variable cleanly.
    """
    if not (0.0 <= rate <= 0.20):
        raise ValueError("rate must be in [0, 0.20]")

    class BroadWealthTaxReform(Reform):
        name = f"Diagnostic broad wealth tax ({rate * 100:.2f}% > {threshold_eur:,.0f} EUR)"

        def apply(self):
            class ifi_broad(Variable):
                value_type = float
                entity = FoyerFiscal
                label = (
                    "Impôt diagnostique élargi sur la fortune immobilière et financière"
                )
                unit = EUR
                definition_period = YEAR

                def formula(foyer_fiscal, period, parameters):
                    rp = foyer_fiscal(
                        "patrimoine_immobilier_residence_principale", period
                    )
                    autre = foyer_fiscal("patrimoine_immobilier_autre", period)
                    cap = foyer_fiscal.sum(
                        foyer_fiscal.members("revenus_capital", period)
                    )
                    # Conservative 4% capitalization proxy on declared financial yield.
                    cap_stock_proxy = cap * 25.0
                    p = parameters(period).gov.dgfip.ifi
                    assiette = (
                        rp * (1.0 - p.abattement_residence_principale)
                        + autre
                        + cap_stock_proxy
                    )
                    return max_(assiette - threshold_eur, 0.0) * rate

            ifi_broad.__name__ = "ifi"
            self.replace_variable(ifi_broad)

    return BroadWealthTaxReform


def make_af_deplafonnement_reform() -> type[Reform]:
    """Abolish 2015 income modulation on Allocations Familiales (universal full rate)."""

    def _modify(parameters):
        span = make_period("year:2024:10")
        mod = parameters.gov.cnaf.prestations.af.modulation
        mod.tranche_2.update(period=span, value=1.0)
        mod.tranche_3.update(period=span, value=1.0)
        return parameters

    class AFDeplafonnementReform(Reform):
        name = "Abolish Allocations Familiales income modulation (universal full rate)"

        def apply(self):
            self.modify_parameters(_modify)

    return AFDeplafonnementReform


def make_af_premier_enfant_reform(
    taux_premier_enfant: float = 0.16,
    *,
    bmaf_multiplier: float = 1.0,
) -> type[Reform]:
    """Extend Allocations Familiales to the first child and optionally scale BMAF."""
    if taux_premier_enfant < 0.0:
        raise ValueError("taux_premier_enfant must be non-negative")
    if bmaf_multiplier < 0.0:
        raise ValueError("bmaf_multiplier must be non-negative")

    def _modify(parameters):
        span = make_period("year:2024:10")
        af = parameters.gov.cnaf.prestations.af
        af.nombre_enfants_minimum.update(period=span, value=1)
        if abs(bmaf_multiplier - 1.0) > 1e-12:
            bmaf = parameters.gov.cnaf.bmaf
            for yr in range(2024, 2034):
                base_val = float(bmaf(f"{yr}-04-01"))
                bmaf.update(
                    period=make_period(f"year:{yr}"),
                    value=base_val * bmaf_multiplier,
                )
        return parameters

    class AFPremierEnfantReform(Reform):
        name = f"First-child AF reform (taux1={taux_premier_enfant:.3f}, BMAF x{bmaf_multiplier:.3f})"

        def apply(self):
            self.modify_parameters(_modify)

            class allocations_familiales(Variable):
                value_type = float
                entity = Famille
                label = "Allocations familiales (étendues au 1er enfant)"
                unit = EUR
                definition_period = MONTH

                def formula(famille, period, parameters):
                    af = parameters(period).gov.cnaf.prestations.af
                    bmaf = parameters(period).gov.cnaf.bmaf

                    age = famille.members("age", period)
                    est_enfant = famille.members.has_role(Famille.ENFANT)
                    ouvre_droit = est_enfant & (age >= 0) & (age < af.age_limite)
                    nb_enfants = famille.sum(ouvre_droit)

                    enfants_au_dela_de_deux = max_(nb_enfants - 2, 0)
                    taux_2_plus = (
                        af.taux.enfant_2
                        + af.taux.enfant_supplementaire * enfants_au_dela_de_deux
                    )
                    taux_base = where(nb_enfants == 1, taux_premier_enfant, taux_2_plus)
                    montant_base = bmaf * taux_base

                    enfant_majore = ouvre_droit & (age >= af.majoration_age.age)
                    nb_majores = famille.sum(enfant_majore)
                    nb_majores = where(
                        nb_enfants <= 2, max_(nb_majores - 1, 0), nb_majores
                    )
                    montant_majoration = bmaf * af.majoration_age.taux * nb_majores
                    montant_plein = montant_base + montant_majoration

                    individus = famille.members
                    est_parent = individus.has_role(Famille.PARENT)
                    salaires = famille.sum(
                        where(
                            est_parent,
                            individus("salaire_imposable", period.this_year),
                            0,
                        )
                    )
                    pensions_foyer = individus.foyer_fiscal(
                        "pensions_imposables", period.this_year
                    )
                    parent_declarant = est_parent & individus.has_role(
                        FoyerFiscal.DECLARANT
                    )
                    nb_parents_declarants = max_(
                        individus.foyer_fiscal.sum(parent_declarant), 1
                    )
                    pensions = famille.sum(
                        where(
                            parent_declarant,
                            pensions_foyer / nb_parents_declarants,
                            0,
                        )
                    )
                    ressources = salaires + pensions
                    plafond_1 = (
                        af.plafonds.tranche_1_base
                        + af.plafonds.majoration_par_enfant * nb_enfants
                    )
                    plafond_2 = (
                        af.plafonds.tranche_2_base
                        + af.plafonds.majoration_par_enfant * nb_enfants
                    )
                    coefficient = where(
                        ressources <= plafond_1,
                        af.modulation.tranche_1,
                        where(
                            ressources <= plafond_2,
                            af.modulation.tranche_2,
                            af.modulation.tranche_3,
                        ),
                    )
                    montant_module = montant_plein * coefficient
                    depassement = where(
                        ressources <= plafond_1,
                        0,
                        where(
                            ressources <= plafond_2,
                            ressources - plafond_1,
                            ressources - plafond_2,
                        ),
                    )
                    complement_degressif = where(
                        depassement > 0,
                        max_(montant_module - depassement / 12, 0),
                        0,
                    )
                    eligible = nb_enfants >= af.nombre_enfants_minimum
                    return where(eligible, montant_module + complement_degressif, 0)

            self.replace_variable(allocations_familiales)

    return AFPremierEnfantReform


def make_ir_plafond_qf_reform(
    multiplier: float | None = None,
    *,
    general_eur: float | None = None,
    celib_enf_eur: float | None = None,
    uncap: bool = False,
) -> type[Reform]:
    """Raise or uncap the Quotient Familial ceiling (general and single-parent)."""
    if multiplier is not None and multiplier < 0.0:
        raise ValueError("multiplier must be non-negative")
    if general_eur is not None and general_eur < 0.0:
        raise ValueError("general_eur must be non-negative")
    if celib_enf_eur is not None and celib_enf_eur < 0.0:
        raise ValueError("celib_enf_eur must be non-negative")

    def _modify(parameters):
        pqf = parameters.gov.dgfip.ir.plafond_quotient_familial
        years = range(2024, 2034)
        base_gen = {yr: float(pqf.general(f"{yr}-01-01")) for yr in years}
        base_cel = {yr: float(pqf.celib_enf(f"{yr}-01-01")) for yr in years}

        for yr in years:
            p_yr = make_period(f"year:{yr}")
            if uncap:
                new_gen, new_cel = 1e9, 1e9
            else:
                mult = 1.0 if multiplier is None else multiplier
                new_gen = (
                    general_eur if general_eur is not None else base_gen[yr] * mult
                )
                new_cel = (
                    celib_enf_eur if celib_enf_eur is not None else base_cel[yr] * mult
                )
            pqf.general.update(period=p_yr, value=new_gen)
            pqf.celib_enf.update(period=p_yr, value=new_cel)
        return parameters

    class IRPlafondQFReform(Reform):
        name = (
            "Uncap Quotient Familial" if uncap else "Quotient Familial ceiling reform"
        )

        def apply(self):
            self.modify_parameters(_modify)

    return IRPlafondQFReform


def make_rgdu_slope_reform(
    *,
    seuil_sortie_smic: float | None = None,
    t_min: float | None = None,
    exposant: float | None = None,
    delta_t_max: float = 0.0,
) -> type[Reform]:
    """Reshape the 2026+ RGDU employer-reduction curve over 2026–2035."""
    if seuil_sortie_smic is not None and seuil_sortie_smic <= 1.0:
        raise ValueError("seuil_sortie_smic must be strictly greater than 1.0")
    if t_min is not None and not (0.0 <= t_min <= 1.0):
        raise ValueError("t_min must be in [0.0, 1.0]")
    if exposant is not None and exposant <= 0.0:
        raise ValueError("exposant must be strictly positive")

    def _modify(parameters):
        rg = parameters.gov.urssaf.reduction_generale
        span = make_period("year:2026:10")
        if seuil_sortie_smic is not None:
            rg.seuil_sortie_smic.update(period=span, value=seuil_sortie_smic)
        if t_min is not None:
            rg.t_min.update(period=span, value=t_min)
        if exposant is not None:
            rg.exposant.update(period=span, value=exposant)
        if abs(delta_t_max) > 1e-12:
            base_lt50 = float(rg.t_moins_50("2026-01-01"))
            base_ge50 = float(rg.t_50_et_plus("2026-01-01"))
            rg.t_moins_50.update(
                period=span, value=min(max(base_lt50 + delta_t_max, 0.0), 1.0)
            )
            rg.t_50_et_plus.update(
                period=span, value=min(max(base_ge50 + delta_t_max, 0.0), 1.0)
            )
        return parameters

    class RGDUSlopeReform(Reform):
        name = "2026+ RGDU slope reform"

        def apply(self):
            self.modify_parameters(_modify)

    return RGDUSlopeReform
