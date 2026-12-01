from policyengine_fr.model_api import *


def compute_are_prelevements(individu, period, parameters):
    """Compute statutory CSG (total & deductible) and CRDS on ARE unemployment benefit.

    Applies CSS art. L136-2 (98.25% base up to 4 PASS), art. L136-8 III (RFR tiers:
    0% / 3.8% / 6.2%), and art. L136-1-2 SMIC écrêtement in statutory priority
    order (CRDS first, then non-deductible CSG, then deductible CSG).
    """
    alloc = individu("allocation_chomage_brute", period)
    rfr = individu.foyer_fiscal("revenu_fiscal_de_reference", period)
    parts = individu.foyer_fiscal("nombre_parts", period)

    p_urssaf = parameters(period).gov.urssaf
    p_ch = p_urssaf.csg.remplacement.chomage
    seuils = p_urssaf.csg.remplacement.seuils
    pass_annuel = p_urssaf.plafond_securite_sociale
    taux_crds = p_urssaf.crds.activite.taux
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
    # Clamp deductible share to total CSG in case a negative reform lowers taux_normal.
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

    # Écrêtement au SMIC brut annuel (CSS art. L136-1-2) : CRDS -> CSG imp. -> CSG ded.
    marge = max_(alloc - smic_annuel, 0)
    excedent = max_(csg_tot_brut + crds_brut - marge, 0)

    cut_crds = min_(excedent, crds_brut)
    crds = crds_brut - cut_crds
    rem = max_(excedent - cut_crds, 0)

    cut_non_ded = min_(rem, csg_non_ded_brut)
    csg_non_ded = csg_non_ded_brut - cut_non_ded
    rem2 = max_(rem - cut_non_ded, 0)

    cut_ded = min_(rem2, csg_ded_brut)
    csg_ded = csg_ded_brut - cut_ded
    csg_tot = csg_non_ded + csg_ded

    return csg_tot, csg_ded, crds
