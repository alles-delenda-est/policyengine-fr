"""Ten household archetypes across the 1,180-slice French population grid.

Generalizes the 7 interactive Studio profiles plus retirees, unemployed, and
dual-foyer cohabiting couples (31.7 M ménages, 42.1 M foyers fiscaux).
Zero undocumented-immigrant micro-agent is synthesized.
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from .grid import (
    PARETO_ALPHA,
    QuantileGrid,
    build_quantile_grid,
    slice_conditional_mean_living_standard,
)


@dataclass(frozen=True)
class ArchetypeSpec:
    """Static definition of a synthetic household archetype."""

    name: str
    prior_share: float
    n_adults: int
    n_children: int
    n_foyers: int
    parent_isole: bool
    is_retiree: bool
    is_unemployed: bool
    is_patrimonial: bool
    uc: float
    age_a1: int
    age_a2: int
    child_ages: tuple[int, ...]
    base_owner_prob: float


ARCHETYPES: tuple[ArchetypeSpec, ...] = (
    ArchetypeSpec(
        name="single_salaried",
        prior_share=0.100,
        n_adults=1,
        n_children=0,
        n_foyers=1,
        parent_isole=False,
        is_retiree=False,
        is_unemployed=False,
        is_patrimonial=False,
        uc=1.0,
        age_a1=33,
        age_a2=0,
        child_ages=(),
        base_owner_prob=0.35,
    ),
    ArchetypeSpec(
        name="single_parent_1child",
        prior_share=0.055,
        n_adults=1,
        n_children=1,
        n_foyers=1,
        parent_isole=True,
        is_retiree=False,
        is_unemployed=False,
        is_patrimonial=False,
        uc=1.3,
        age_a1=34,
        age_a2=0,
        child_ages=(8,),
        base_owner_prob=0.30,
    ),
    ArchetypeSpec(
        name="couple_married_no_child",
        prior_share=0.055,
        n_adults=2,
        n_children=0,
        n_foyers=1,
        parent_isole=False,
        is_retiree=False,
        is_unemployed=False,
        is_patrimonial=False,
        uc=1.5,
        age_a1=39,
        age_a2=37,
        child_ages=(),
        base_owner_prob=0.62,
    ),
    ArchetypeSpec(
        name="couple_married_2children",
        prior_share=0.062,
        n_adults=2,
        n_children=2,
        n_foyers=1,
        parent_isole=False,
        is_retiree=False,
        is_unemployed=False,
        is_patrimonial=False,
        uc=2.1,
        age_a1=41,
        age_a2=39,
        child_ages=(8, 13),
        base_owner_prob=0.68,
    ),
    ArchetypeSpec(
        name="couple_married_3plus",
        prior_share=0.083,
        n_adults=2,
        n_children=3,
        n_foyers=2,  # couple + 2 minor children in foyer 1; adult child (21) in foyer 2
        parent_isole=False,
        is_retiree=False,
        is_unemployed=False,
        is_patrimonial=False,
        uc=2.6,
        age_a1=48,
        age_a2=46,
        child_ages=(10, 15, 21),
        base_owner_prob=0.72,
    ),
    ArchetypeSpec(
        name="couple_cohabiting_dual_foyer",
        prior_share=0.245,
        n_adults=2,
        n_children=1,
        n_foyers=2,  # unmarried cohabiting couple -> 2 foyers inside 1 famille & 1 menage
        parent_isole=False,
        is_retiree=False,
        is_unemployed=False,
        is_patrimonial=False,
        uc=1.8,
        age_a1=36,
        age_a2=34,
        child_ages=(7,),
        base_owner_prob=0.52,
    ),
    ArchetypeSpec(
        name="single_retiree",
        prior_share=0.165,
        n_adults=1,
        n_children=0,
        n_foyers=1,
        parent_isole=False,
        is_retiree=True,
        is_unemployed=False,
        is_patrimonial=False,
        uc=1.0,
        age_a1=73,
        age_a2=0,
        child_ages=(),
        base_owner_prob=0.68,
    ),
    ArchetypeSpec(
        name="couple_retirees",
        prior_share=0.160,
        n_adults=2,
        n_children=0,
        n_foyers=1,
        parent_isole=False,
        is_retiree=True,
        is_unemployed=False,
        is_patrimonial=False,
        uc=1.5,
        age_a1=70,
        age_a2=68,
        child_ages=(),
        base_owner_prob=0.82,
    ),
    ArchetypeSpec(
        name="unemployed_household",
        prior_share=0.055,
        n_adults=1,
        n_children=0,
        n_foyers=1,
        parent_isole=False,
        is_retiree=False,
        is_unemployed=True,
        is_patrimonial=False,
        uc=1.0,
        age_a1=38,
        age_a2=0,
        child_ages=(),
        base_owner_prob=0.30,
    ),
    ArchetypeSpec(
        name="patrimonial_landlord",
        prior_share=0.025,
        n_adults=2,
        n_children=1,
        n_foyers=1,
        parent_isole=False,
        is_retiree=False,
        is_unemployed=False,
        is_patrimonial=True,
        uc=2.0,
        age_a1=54,
        age_a2=52,
        child_ages=(16,),
        base_owner_prob=0.98,
    ),
)


@dataclass(frozen=True)
class SyntheticPopulationArrays:
    """Contiguous NumPy representation of all 11,800 households and ~27,000 persons."""

    year: int
    grid: QuantileGrid
    n_households: int
    n_foyers: int
    n_familles: int
    n_individus: int

    # Household-level metadata & weights
    prior_weights: np.ndarray  # (N_hh,) summing to 31.7M
    slice_idx: np.ndarray  # (N_hh,) int32 in [0, 1180)
    archetype_idx: np.ndarray  # (N_hh,) int32 in [0, 10)
    uc: np.ndarray  # (N_hh,) OECD equivalence units
    foyers_per_hh: np.ndarray  # (N_hh,) int32 (1 or 2)
    is_owner: np.ndarray  # (N_hh,) bool
    nb_children: np.ndarray  # (N_hh,) int32
    has_partner: np.ndarray  # (N_hh,) bool
    p_mid: np.ndarray  # (N_hh,) float64 percentile coordinate

    # Contiguous entity builder mappings
    ind_to_hh: np.ndarray  # (N_ind,) int32
    ind_to_ff: np.ndarray  # (N_ind,) int32
    ind_to_fam: np.ndarray  # (N_ind,) int32
    ind_to_men: np.ndarray  # (N_ind,) int32
    ff_to_hh: np.ndarray  # (N_ff,) int32
    fam_to_hh: np.ndarray  # (N_fam,) int32
    role_ff: np.ndarray  # (N_ind,) unicode
    role_fam: np.ndarray  # (N_ind,) unicode
    role_men: np.ndarray  # (N_ind,) unicode

    # Contiguous model input arrays
    age: np.ndarray  # (N_ind,) int32
    salaire_brut: np.ndarray  # (N_ind,) float32
    pension_retraite: np.ndarray  # (N_ind,) float32
    allocation_chomage_brute: np.ndarray  # (N_ind,) float32
    mois_chomage: np.ndarray  # (N_ind,) float32
    cadre: np.ndarray  # (N_ind,) bool
    revenus_capital: np.ndarray  # (N_ind,) float32, flat-tax base
    revenus_capital_exoneres_ir: np.ndarray  # (N_ind,) float32, social levies only
    parent_isole: np.ndarray  # (N_ff,) bool
    revenus_fonciers_bruts: np.ndarray  # (N_ff,) float32
    regime_micro_foncier: np.ndarray  # (N_ff,) bool
    charges_foncieres_reelles: np.ndarray  # (N_ff,) float32
    plus_values_immobilieres: np.ndarray  # (N_ff,) float32
    patrimoine_immobilier_rp: np.ndarray  # (N_ff,) float32
    patrimoine_immobilier_autre: np.ndarray  # (N_ff,) float32
    recours_aspa: np.ndarray  # (N_fam,) bool
    taxe_fonciere_locale: np.ndarray  # (N_hh,) float32
    thrs_locale: np.ndarray  # (N_hh,) float32
    valeur_terrain_imposable: np.ndarray  # (N_hh,) float32
    loyer: np.ndarray  # (N_hh,) float32 monthly tenant rent excl. charges
    zone_apl: np.ndarray  # (N_hh,) int32 geographic zone (1, 2, or 3)


# Capital income by group of households (bottom 90 %, next 9 %, next 0.9 %, top 0.1 %)
# and by year, M€, before the weights are raked.
_CAPITAL_GROUP_BOUNDS = (0.9, 0.99, 0.999)
CAPITAL_INCOME_BY_GROUP_MEUR: dict[int, dict[str, tuple[float, ...]]] = {
    2025: {
        # Tax outside the scale (DGFiP Statistiques n° 53, Nov. 2026, table 2: 8.43 Md€ in
        # all, 7.57 for the top tenth, 6.03 for the top 1 %, 3.73 for the top 0.1 %) ÷ 12.8 %.
        "revenus_capital": tuple(t / 0.128 for t in (860.0, 1_540.0, 2_300.0, 3_730.0)),
        # Total: CSG on capital 17.59 Md€ ÷ 9.2 % = 191.2 Md€, less about 33.4 (28.7 once recalibrated) of rents and
        # property gains and 65.9 of flat-tax base. Top tenth: half (estimate, plausible
        # range 36-60 %, see docs/ASSUMPTIONS.md §4.10). Split inside the top tenth: assumed.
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
# Shape inside the bottom 90 %, tenth by tenth (only relative values matter).
_TENTH_MIDPOINTS = np.arange(9) / 10 + 0.05
_CAPITAL_PROFILE_BY_TENTH: dict[str, tuple[float, ...]] = {
    # Mean tax outside the scale per tax unit, € (same DGFiP table).
    "revenus_capital": (3, 7, 9, 12, 14, 20, 27, 40, 74),
    # Financial income per consumption unit in 2023, € (Insee Analyses n° 119, 2026).
    "revenus_capital_exoneres_ir": (400, 500, 600, 800, 900, 1200, 1600, 2200, 3700),
}


def build_population_arrays(
    year: int = 2025,
    *,
    menages_total: float = 31_700_000.0,
) -> SyntheticPopulationArrays:
    """Build deterministic NumPy arrays for 10 archetypes × 1,180 slices (11,800 ménages)."""
    grid = build_quantile_grid()
    n_s = grid.n_slices
    n_a = len(ARCHETYPES)
    n_hh = n_s * n_a

    # Nominal indexation factor relative to 2025 base (consistent with Insee CPI +0.94% + real wage drift)
    nominal_idx = 1.0 if year >= 2025 else 0.985

    capital_by_group = CAPITAL_INCOME_BY_GROUP_MEUR[2024 if year <= 2024 else 2025]

    y_uc = (
        slice_conditional_mean_living_standard(grid, alpha=PARETO_ALPHA) * nominal_idx
    )
    p = grid.p_mid

    # Pre-allocate household & entity mappings in archetype-major order (faster vector fills)
    slice_idx = np.tile(np.arange(n_s, dtype=np.int32), n_a)
    arch_idx = np.repeat(np.arange(n_a, dtype=np.int32), n_s)
    p_mid = np.tile(p, n_a)
    uc_hh = np.empty(n_hh, dtype=np.float64)
    foyers_per_hh = np.empty(n_hh, dtype=np.int32)
    is_owner = np.zeros(n_hh, dtype=bool)
    nb_children = np.zeros(n_hh, dtype=np.int32)
    has_partner = np.zeros(n_hh, dtype=bool)
    prior_w = np.empty(n_hh, dtype=np.float64)

    tf_loc = np.zeros(n_hh, dtype=np.float32)
    thrs_loc = np.zeros(n_hh, dtype=np.float32)
    land_hh = np.zeros(n_hh, dtype=np.float32)
    loyer_hh = np.zeros(n_hh, dtype=np.float32)
    # Placeholder MVP pour le zonage géographique (25 % zone 1 / 50 % zone 2 / 25 % zone 3) ;
    # à remplacer par la distribution INSEE/CNAF par taille d'unité urbaine lors d'un recalibrage territorial.
    zone_apl = np.where(
        (slice_idx + arch_idx) % 4 == 0,
        1,
        np.where((slice_idx + arch_idx) % 4 == 3, 3, 2),
    ).astype(np.int32)

    ind_age_chunks: list[np.ndarray] = []
    ind_sal_chunks: list[np.ndarray] = []
    ind_pen_chunks: list[np.ndarray] = []
    ind_are_chunks: list[np.ndarray] = []
    ind_mch_chunks: list[np.ndarray] = []
    ind_cadre_chunks: list[np.ndarray] = []
    ind_cap_chunks: dict[str, list[np.ndarray]] = {
        kind: [] for kind in capital_by_group
    }
    ind_hh_chunks: list[np.ndarray] = []
    ind_ff_chunks: list[np.ndarray] = []
    ind_fam_chunks: list[np.ndarray] = []
    ind_role_ff_chunks: list[np.ndarray] = []
    ind_role_fam_chunks: list[np.ndarray] = []
    ind_role_men_chunks: list[np.ndarray] = []

    ff_hh_chunks: list[np.ndarray] = []
    ff_iso_chunks: list[np.ndarray] = []
    ff_fonc_chunks: list[np.ndarray] = []
    ff_micro_chunks: list[np.ndarray] = []
    ff_chg_chunks: list[np.ndarray] = []
    ff_pv_chunks: list[np.ndarray] = []
    ff_rp_chunks: list[np.ndarray] = []
    ff_autre_chunks: list[np.ndarray] = []

    recours_aspa = np.zeros(n_hh, dtype=bool)
    ff_cursor = 0

    # Quantile-dependent archetype concentration modifiers (smooth Pareto tail allocation):
    # - patrimonial_landlord tilts heavily into P80–P100; retirees & unemployed concentrate below P85.
    top_wealth_tilt = np.where(p >= 0.99, 2.2, 0.35 + 1.45 * (p**2.2))
    retiree_tilt = np.where(p >= 0.99, 0.35, 1.12 - 0.32 * (p**2))
    unemp_tilt = np.where(p >= 0.90, 0.25, 1.30 * np.exp(-1.1 * p))
    single_tilt = np.where(p >= 0.98, 0.65, 1.05 - 0.15 * p)

    # First pass weights matrix (n_a x n_s) normalized per slice so sum across archetypes == slice mass
    tilt_matrix = np.ones((n_a, n_s), dtype=np.float64)
    for a_i, spec in enumerate(ARCHETYPES):
        if spec.is_patrimonial:
            tilt_matrix[a_i] = spec.prior_share * top_wealth_tilt
        elif spec.is_retiree:
            tilt_matrix[a_i] = spec.prior_share * retiree_tilt
        elif spec.is_unemployed:
            tilt_matrix[a_i] = spec.prior_share * unemp_tilt
        elif spec.name == "single_salaried":
            tilt_matrix[a_i] = spec.prior_share * single_tilt
        else:
            tilt_matrix[a_i] = spec.prior_share
    # Preserve archetype population totals approximately while respecting tail skew
    arch_means = np.sum(tilt_matrix * grid.mass[None, :], axis=1)
    for a_i, spec in enumerate(ARCHETYPES):
        if arch_means[a_i] > 0:
            tilt_matrix[a_i] *= spec.prior_share / arch_means[a_i]
    slice_totals = np.sum(tilt_matrix, axis=0)
    tilt_matrix /= slice_totals[None, :]

    for a_i, spec in enumerate(ARCHETYPES):
        s0 = a_i * n_s
        s1 = s0 + n_s
        hh_ids = np.arange(s0, s1, dtype=np.int32)
        prior_w[s0:s1] = menages_total * grid.mass * tilt_matrix[a_i]
        uc_hh[s0:s1] = spec.uc
        foyers_per_hh[s0:s1] = spec.n_foyers
        nb_children[s0:s1] = spec.n_children
        has_partner[s0:s1] = spec.n_adults >= 2

        # Smooth homeownership probability across distribution (used for taxe_fonciere, IFI, land, APL)
        owner_prob = np.clip(spec.base_owner_prob * (0.45 + 0.85 * p), 0.0, 0.99)
        is_owner[s0:s1] = (owner_prob >= 0.50) | (p >= 0.90)

        # Target disposable income proxy scaled smoothly for archetype & percentile:
        # Bottom P0-P16 dips cleanly below 60% poverty (~14.4k/UC) for unemployment, single parents & low pensions.
        arch_disp_factor = 1.0
        if spec.is_unemployed:
            arch_disp_factor = 0.68
        elif spec.name == "single_parent_1child":
            arch_disp_factor = 0.78
        elif spec.name == "single_retiree":
            arch_disp_factor = 0.84
        elif spec.is_patrimonial:
            arch_disp_factor = 1.16

        hh_scale_income = y_uc * spec.uc * arch_disp_factor

        # Tax-gross conversion and decomposition into statutory PE inputs:
        sal_a1 = np.zeros(n_s, dtype=np.float32)
        sal_a2 = np.zeros(n_s, dtype=np.float32)
        sal_adult_child = np.zeros(n_s, dtype=np.float32)
        pen_a1 = np.zeros(n_s, dtype=np.float32)
        pen_a2 = np.zeros(n_s, dtype=np.float32)
        are_a1 = np.zeros(n_s, dtype=np.float32)
        mch_a1 = np.full(n_s, 12.0, dtype=np.float32)

        if spec.is_retiree:
            # Retiree pensions: keep p < 0.74 within 0% / 3.8% / 6.6% RFR tiers
            # so effective CSG rate centers near ~6.03% (25.44 / 422 Md€).
            ret_scale = np.where(
                p < 0.20,
                0.66,
                np.where(p < 0.74, 0.84, 1.46),
            )
            total_pen_gross = np.maximum(hh_scale_income * ret_scale, 5_600.0 * spec.uc)
            if spec.n_adults == 1:
                pen_a1 = total_pen_gross.astype(np.float32)
                recours_aspa[s0:s1] = (slice_idx[s0:s1] % 2 == 0) & (p < 0.16)
            else:
                pen_a1 = (0.64 * total_pen_gross).astype(np.float32)
                pen_a2 = (0.36 * total_pen_gross).astype(np.float32)
                recours_aspa[s0:s1] = (slice_idx[s0:s1] % 3 == 0) & (p < 0.10)
        elif spec.is_unemployed:
            # Explicit partial/full-year unemployment spells (never default 12 blindly!)
            mch_a1 = np.clip(5.5 + 5.0 * (1.0 - p), 5.0, 11.0).astype(np.float32)
            total_are = np.clip(hh_scale_income * 1.15, 6_400.0, 72_000.0 * nominal_idx)
            are_a1 = total_are.astype(np.float32)
            sal_a1 = (hh_scale_income * np.where(p > 0.25, 0.16, 0.04)).astype(
                np.float32
            )
        else:
            # Working households calibrated toward ~1,015 Md€ salaires déclarés & ~20.1M taxpaying foyers:
            # P0-P0.04 captures RSA / min-resource households; P0.04-P0.165 captures working poor post-APL (~15% poverty).
            wage_ratio = np.where(
                p < 0.04,
                0.08,
                np.where(p < 0.165, 0.56, np.where(p < 0.26, 0.95, 1.13)),
            )
            if spec.is_patrimonial:
                wage_ratio = np.where(p >= 0.99, 0.30, 0.62)
            total_sal_gross = hh_scale_income * wage_ratio
            if spec.n_adults == 1:
                sal_a1 = total_sal_gross.astype(np.float32)
            elif spec.n_foyers == 2 and spec.n_children == 3:
                sal_a1 = (0.56 * total_sal_gross).astype(np.float32)
                sal_a2 = (0.36 * total_sal_gross).astype(np.float32)
                sal_adult_child = (0.08 * total_sal_gross).astype(np.float32)
            else:
                sal_a1 = (0.60 * total_sal_gross).astype(np.float32)
                sal_a2 = (0.40 * total_sal_gross).astype(np.float32)

        # Capital income, before scaling to CAPITAL_INCOME_BY_GROUP_MEUR (end of function):
        # published profile by tenth for the bottom 90 %, proportional to income above.
        cap_tilt = 1.75 if spec.is_patrimonial else (1.10 if spec.is_retiree else 1.0)
        share_a2 = 0.35 if spec.n_adults >= 2 else 0.0
        cap_shape = {
            kind: cap_tilt
            * np.where(
                p >= 0.9,
                hh_scale_income,
                spec.uc * np.interp(p, _TENTH_MIDPOINTS, profile),
            )
            for kind, profile in _CAPITAL_PROFILE_BY_TENTH.items()
        }

        # Real estate wealth, land value (4,221 Md€ aggregate), rental income, and IFI (~2.332 Md€):
        land_mult = np.where(p >= 0.999, 5.2, np.where(p >= 0.99, 3.6, 2.3 + 1.5 * p))
        rp_hh = np.where(
            is_owner[s0:s1],
            np.clip(
                105_000.0 * nominal_idx + hh_scale_income * land_mult * 1.25,
                80_000.0,
                2_700_000.0,
            ),
            0.0,
        )
        if spec.is_patrimonial:
            rp_hh = np.maximum(rp_hh, 300_000.0 * nominal_idx * (0.75 + 2.2 * p))
        # P99-P99.9 multiple set so the wealth tax is close to its yield without
        # over-weighting this group (see docs/ASSUMPTIONS.md §4.10).
        autre_hh = np.where(
            (spec.is_patrimonial | (p >= 0.80)),
            hh_scale_income
            * np.where(p >= 0.999, 5.4, np.where(p >= 0.99, 5.04, 1.15))
            * (1.45 if spec.is_patrimonial else 0.78),
            0.0,
        )
        land_vals = np.where(
            is_owner[s0:s1],
            0.55 * rp_hh + 0.58 * autre_hh,
            0.0,
        )
        land_hh[s0:s1] = land_vals.astype(np.float32)

        # Rental gross yield (~3.6%) + real-estate capital gains (~1.2% turnover in upper tail)
        foncier_hh = np.where(autre_hh > 0.0, 0.036 * autre_hh, 0.0)
        pv_hh = np.where(autre_hh > 100_000.0, 0.012 * autre_hh, 0.0)

        # Local property taxes (3% management fee applied by taxe_fonciere / thrs variable)
        tf_loc[s0:s1] = np.where(is_owner[s0:s1], 0.00716 * land_vals, 0.0).astype(
            np.float32
        )
        # Second-home rate set for a yield of about 3.0 Md€
        thrs_loc[s0:s1] = np.where(autre_hh > 50_000.0, 0.00360 * autre_hh, 0.0).astype(
            np.float32
        )
        # Monthly tenant rent (0 for homeowners) for statutory APL calculation
        loyer_hh[s0:s1] = np.where(
            ~is_owner[s0:s1],
            np.clip(280.0 + 160.0 * spec.uc + 260.0 * p, 350.0, 1250.0) * nominal_idx,
            0.0,
        ).astype(np.float32)

        # Build Foyers Fiscaux for this archetype block
        ff1_ids = np.arange(ff_cursor, ff_cursor + n_s, dtype=np.int32)
        ff_hh_chunks.append(hh_ids)
        ff_iso_chunks.append(np.full(n_s, spec.parent_isole, dtype=bool))
        ff_fonc_chunks.append(foncier_hh.astype(np.float32))
        ff_micro_chunks.append(foncier_hh <= 15_000.0)
        ff_chg_chunks.append(
            np.where(foncier_hh > 15_000.0, 0.25 * foncier_hh, 0.0).astype(np.float32)
        )
        ff_pv_chunks.append(pv_hh.astype(np.float32))
        ff_rp_chunks.append(rp_hh.astype(np.float32))
        ff_autre_chunks.append(autre_hh.astype(np.float32))
        ff2_ids = None
        if spec.n_foyers == 2:
            ff2_ids = np.arange(ff_cursor + n_s, ff_cursor + 2 * n_s, dtype=np.int32)
            ff_hh_chunks.append(hh_ids)
            ff_iso_chunks.append(np.zeros(n_s, dtype=bool))
            ff_fonc_chunks.append(np.zeros(n_s, dtype=np.float32))
            ff_micro_chunks.append(np.ones(n_s, dtype=bool))
            ff_chg_chunks.append(np.zeros(n_s, dtype=np.float32))
            ff_pv_chunks.append(np.zeros(n_s, dtype=np.float32))
            ff_rp_chunks.append(np.zeros(n_s, dtype=np.float32))
            ff_autre_chunks.append(np.zeros(n_s, dtype=np.float32))
            ff_cursor += 2 * n_s
        else:
            ff_cursor += n_s

        # Append persons: Adult 1, optional Adult 2, optional Children
        def _append_person(
            age_val: int,
            sal: np.ndarray,
            pen: np.ndarray,
            are: np.ndarray,
            mch: np.ndarray,
            cap_share: float,
            ff_ref: np.ndarray,
            r_ff: str,
            r_fam: str,
            r_men: str,
        ) -> None:
            ind_age_chunks.append(np.full(n_s, age_val, dtype=np.int32))
            ind_sal_chunks.append(sal.astype(np.float32))
            ind_pen_chunks.append(pen.astype(np.float32))
            ind_are_chunks.append(are.astype(np.float32))
            ind_mch_chunks.append(mch.astype(np.float32))
            ind_cadre_chunks.append(
                (sal >= 46_000.0) if not spec.is_retiree else np.zeros(n_s, dtype=bool)
            )
            for kind, shape in cap_shape.items():
                ind_cap_chunks[kind].append(cap_share * shape)
            ind_hh_chunks.append(hh_ids)
            ind_ff_chunks.append(ff_ref)
            ind_fam_chunks.append(hh_ids)
            ind_role_ff_chunks.append(np.full(n_s, r_ff, dtype="<U22"))
            ind_role_fam_chunks.append(np.full(n_s, r_fam, dtype="<U22"))
            ind_role_men_chunks.append(np.full(n_s, r_men, dtype="<U22"))

        _append_person(
            spec.age_a1,
            sal_a1,
            pen_a1,
            are_a1,
            mch_a1,
            1.0 - share_a2,
            ff1_ids,
            "declarant",
            "parent",
            "personne_de_reference",
        )
        if spec.n_adults == 2:
            a2_ff = ff2_ids if spec.name == "couple_cohabiting_dual_foyer" else ff1_ids
            _append_person(
                spec.age_a2,
                sal_a2,
                pen_a2,
                np.zeros(n_s, dtype=np.float32),
                np.full(n_s, 12.0, dtype=np.float32),
                share_a2,
                a2_ff,
                "declarant",
                "parent",
                "conjoint",
            )
        for c_idx, c_age in enumerate(spec.child_ages):
            is_separate_child = (
                spec.n_foyers == 2 and c_idx == len(spec.child_ages) - 1 and c_age >= 18
            )
            c_ff = ff2_ids if is_separate_child else ff1_ids
            c_role_ff = "declarant" if is_separate_child else "personne_a_charge"
            c_sal = (
                sal_adult_child
                if is_separate_child
                else np.zeros(n_s, dtype=np.float32)
            )
            _append_person(
                c_age,
                c_sal,
                np.zeros(n_s, dtype=np.float32),
                np.zeros(n_s, dtype=np.float32),
                np.full(n_s, 12.0, dtype=np.float32),
                0.0,
                c_ff,
                c_role_ff,
                "enfant",
                "enfant",
            )

    ind_to_hh = np.concatenate(ind_hh_chunks)
    group_ind = np.searchsorted(_CAPITAL_GROUP_BOUNDS, p_mid[ind_to_hh], side="right")
    capital = {}
    for kind, amounts_meur in capital_by_group.items():
        shape = np.concatenate(ind_cap_chunks[kind])
        shape_total = np.bincount(
            group_ind, weights=prior_w[ind_to_hh] * shape, minlength=len(amounts_meur)
        )
        scale = np.asarray(amounts_meur) * 1e6 / shape_total
        capital[kind] = (shape * scale[group_ind]).astype(np.float32)
    return SyntheticPopulationArrays(
        year=year,
        grid=grid,
        n_households=n_hh,
        n_foyers=ff_cursor,
        n_familles=n_hh,
        n_individus=int(ind_to_hh.size),
        prior_weights=prior_w,
        slice_idx=slice_idx,
        archetype_idx=arch_idx,
        uc=uc_hh,
        foyers_per_hh=foyers_per_hh,
        is_owner=is_owner,
        nb_children=nb_children,
        has_partner=has_partner,
        p_mid=p_mid,
        ind_to_hh=ind_to_hh,
        ind_to_ff=np.concatenate(ind_ff_chunks),
        ind_to_fam=np.concatenate(ind_fam_chunks),
        ind_to_men=ind_to_hh,
        ff_to_hh=np.concatenate(ff_hh_chunks),
        fam_to_hh=np.arange(n_hh, dtype=np.int32),
        role_ff=np.concatenate(ind_role_ff_chunks),
        role_fam=np.concatenate(ind_role_fam_chunks),
        role_men=np.concatenate(ind_role_men_chunks),
        age=np.concatenate(ind_age_chunks),
        salaire_brut=np.concatenate(ind_sal_chunks),
        pension_retraite=np.concatenate(ind_pen_chunks),
        allocation_chomage_brute=np.concatenate(ind_are_chunks),
        mois_chomage=np.concatenate(ind_mch_chunks),
        cadre=np.concatenate(ind_cadre_chunks),
        revenus_capital=capital["revenus_capital"],
        revenus_capital_exoneres_ir=capital["revenus_capital_exoneres_ir"],
        parent_isole=np.concatenate(ff_iso_chunks),
        revenus_fonciers_bruts=np.concatenate(ff_fonc_chunks),
        regime_micro_foncier=np.concatenate(ff_micro_chunks),
        charges_foncieres_reelles=np.concatenate(ff_chg_chunks),
        plus_values_immobilieres=np.concatenate(ff_pv_chunks),
        patrimoine_immobilier_rp=np.concatenate(ff_rp_chunks),
        patrimoine_immobilier_autre=np.concatenate(ff_autre_chunks),
        recours_aspa=recours_aspa,
        taxe_fonciere_locale=tf_loc,
        thrs_locale=thrs_loc,
        valeur_terrain_imposable=land_hh,
        loyer=loyer_hh,
        zone_apl=zone_apl,
    )
