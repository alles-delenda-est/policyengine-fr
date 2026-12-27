from policyengine_fr.model_api import *


def compute_are_prelevements(individu, period, parameters):
    """Compute statutory CSG (total & deductible) and CRDS on ARE unemployment benefit.

    Applies CSS art. L136-1-2 (98.25% base up to 4 PASS), art. L136-8 III (RFR tiers:
    0% / 3.8% / 6.2%), and the SMIC écrêtement comparing ``alloc`` alone against
    ``(mois_chomage / 12.0) * smic_annuel``.

    Model simplifications (disclosed in ``modelled_policies.yaml``):
    - RFR tiers are evaluated on **year-N** taxable income (``revenu_fiscal_de_reference``
      including the gross ARE being taxed), rather than the statutory N-2 / N-3
      reference (CSS art. L136-8 III).
    - Unlike ``openfisca-france``, which includes ``remuneration_activite_nette`` in the
      combined SMIC floor comparison, this implementation compares ``alloc`` alone to
      the prorated SMIC floor and omits the 3% AGIRC-ARRCO complementary-pension levy on SJR.
    - Reads the 1 January SMIC parameter for the whole ``YEAR`` period (omitting intra-year
      steps such as 1 November 2024, ~0.3% floor understatement in 2024).

    Sequential retention order under SMIC écrêtement matches ``openfisca-france``
    (``remplacement.py``) across ``marge = max(alloc - smic_floor, 0)``:
    1. Non-deductible CSG (``csg_imposable``) is retained first;
    2. Deductible CSG (``csg_deductible``) is retained second;
    3. CRDS (``crds``) is retained third (i.e. reduced first under écrêtement).
    """
    alloc = individu("allocation_chomage_brute", period)
    mois = min_(max_(individu("mois_chomage", period), 0), 12)
    rfr = individu.foyer_fiscal(
        "revenu_fiscal_de_reference", period
    ) * individu.foyer_fiscal("rapport_rfr_n_2", period)
    parts = individu.foyer_fiscal("nombre_parts", period)

    p_urssaf = parameters(period).gov.urssaf
    p_ch = p_urssaf.csg.remplacement.chomage
    seuils = p_urssaf.csg.remplacement.seuils
    pass_annuel = p_urssaf.plafond_securite_sociale
    taux_crds = p_urssaf.crds.remplacement.taux
    p_smic = parameters(period).gov.smic
    smic_annuel = 12 * p_smic.horaire_brut * p_smic.heures_mensuelles

    assiette = (
        alloc
        - min_(alloc, p_ch.plafond_abattement_pass * pass_annuel) * p_ch.abattement
    )
    demi_parts_sup = max_(2 * (parts - 1), 0)
    seuil_exo = (
        seuils.exoneration.base
        + seuils.exoneration.majoration_demi_part * demi_parts_sup
    )
    seuil_reduit = (
        seuils.reduit.base + seuils.reduit.majoration_demi_part * demi_parts_sup
    )

    taux_csg = where(
        rfr <= seuil_exo,
        0,
        where(rfr <= seuil_reduit, p_ch.taux_reduit, p_ch.taux_normal),
    )
    taux_ded = where(
        rfr <= seuil_exo,
        0,
        where(
            rfr <= seuil_reduit,
            min_(p_ch.taux_deductible_reduit, p_ch.taux_reduit),
            min_(p_ch.taux_deductible_normal, p_ch.taux_normal),
        ),
    )

    csg_tot_brut = assiette * taux_csg
    csg_ded_brut = assiette * taux_ded
    csg_non_ded_brut = max_(csg_tot_brut - csg_ded_brut, 0)
    crds_brut = where(taux_csg > 0, assiette * taux_crds, 0)

    # Aligné sur openfisca-france (remplacement.py) : marge consommée dans l'ordre
    # CSG imposable -> CSG déductible -> CRDS (CRDS écrêtée en premier).
    smic_floor = (mois / 12.0) * smic_annuel
    marge = max_(alloc - smic_floor, 0)

    csg_non_ded = min_(csg_non_ded_brut, marge)
    rem = max_(marge - csg_non_ded, 0)

    csg_ded = min_(csg_ded_brut, rem)
    rem2 = max_(rem - csg_ded, 0)

    crds = min_(crds_brut, rem2)
    csg_tot = csg_non_ded + csg_ded

    return csg_tot, csg_ded, crds
