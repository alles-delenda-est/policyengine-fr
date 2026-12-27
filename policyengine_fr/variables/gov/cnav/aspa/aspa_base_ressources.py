from policyengine_fr.model_api import *


def compute_aspa_base_ressources(
    famille,
    period,
    parameters,
    *,
    pension_var: str = "pensions_brutes",
):
    """Shared ASPA resource base (CSS art. R815-22 & R815-29) on parents only.

    Counts gross pensions, gross wages (less the 0.3 / 0.5 monthly SMIC abatement
    per R815-29), net unemployment benefits (``allocation_chomage_nette``, matching
    openfisca-france), capital & net rental incomes and received alimony (less paid
    alimony) across ``Famille.PARENT`` members only.
    """
    p_aspa = parameters(period).gov.cnav.aspa
    # Convention annuelle au 1er janvier cohérente avec `ppa_bonification`.
    p_smic = parameters(period.this_year.start).gov.smic
    smic_mensuel = p_smic.horaire_brut * p_smic.heures_mensuelles

    individus = famille.members
    est_parent = individus.has_role(Famille.PARENT)
    nb_parents = famille.nb_persons(Famille.PARENT)
    abattement_smic = where(
        nb_parents >= 2,
        p_aspa.abattement_activite_couple_smic,
        p_aspa.abattement_activite_seul_smic,
    )
    abattement_activite = abattement_smic * smic_mensuel

    salaire_brut_mensuel = (
        famille.sum(where(est_parent, individus("salaire_brut", period.this_year), 0))
        / 12
    )
    salaire_retenu = max_(salaire_brut_mensuel - abattement_activite, 0)

    retraite = (
        famille.sum(where(est_parent, individus(pension_var, period.this_year), 0)) / 12
    )
    chomage = (
        famille.sum(
            where(
                est_parent,
                individus("allocation_chomage_nette", period.this_year),
                0,
            )
        )
        / 12
    )
    pensions_alim = (
        famille.sum(
            where(
                est_parent,
                individus("pensions_alimentaires_percues", period.this_year),
                0,
            )
        )
        / 12
    )
    capital = (
        famille.sum(
            where(
                est_parent,
                individus("revenus_capital", period.this_year)
                + individus("revenus_capital_exoneres_ir", period.this_year),
                0,
            )
        )
        / 12
    )

    # Someone on AAH after retirement age does not also receive the ASPA
    aah = famille.sum(where(est_parent, individus("aah", period), 0))

    foncier_foyer = individus.foyer_fiscal("revenus_fonciers_nets", period.this_year)
    versees_foyer = individus.foyer_fiscal(
        "pensions_alimentaires_versees", period.this_year
    )
    # Divise uniquement par les membres du foyer fiscal ayant le rôle PARENT
    # (et jamais les enfants à charge), pour conserver 100 % des loyers/charges des conjoints.
    nb_parents_foyer = max_(individus.foyer_fiscal.sum(est_parent), 1)
    foncier = famille.sum(where(est_parent, foncier_foyer / nb_parents_foyer, 0)) / 12
    versees = famille.sum(where(est_parent, versees_foyer / nb_parents_foyer, 0)) / 12

    return max_(
        salaire_retenu
        + retraite
        + chomage
        + pensions_alim
        + capital
        + aah
        + foncier
        - versees,
        0,
    )


class aspa_base_ressources(Variable):
    value_type = float
    entity = Famille
    label = "Base ressources mensuelle de l'ASPA"
    unit = EUR
    documentation = (
        "Ressources mensuelles prises en compte pour le calcul de l'ASPA "
        "(CSS art. R815-22 et R815-29) sur les seuls conjoints/parents du foyer "
        "(hors revenus des enfants, lissage annuel `/ 12` en simplification de la "
        "fenêtre trimestrielle/annuelle de l'art. R815-22) : pensions brutes "
        "(`pension_retraite / 12`), salaires bruts (`/ 12`) après abattement "
        "forfaitaire de 0,3 SMIC mensuel (personne seule) ou 0,5 SMIC mensuel "
        "(couple, SMIC du 1er janvier), allocations chômage nettes "
        "(`allocation_chomage_nette / 12`, aligné sur `openfisca-france` "
        "`base_ressources_minimum_vieillesse`), pensions alimentaires perçues, revenus "
        "du capital et revenus fonciers nets, sous déduction des pensions "
        "alimentaires versées et sans taxation forfaitaire à 3 % de l'épargne non "
        "productrice (art. R815-25)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038710018"

    def formula(famille, period, parameters):
        return compute_aspa_base_ressources(famille, period, parameters)
