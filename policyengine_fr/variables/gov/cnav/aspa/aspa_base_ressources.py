from policyengine_fr.model_api import *


class aspa_base_ressources(Variable):
    value_type = float
    entity = Famille
    label = "Base ressources mensuelle de l'ASPA"
    unit = EUR
    documentation = (
        "Ressources mensuelles prises en compte pour le calcul de l'ASPA "
        "(CSS art. R815-22 et D815-2) : pensions de retraite et d'invalidité "
        "nettes de CSG/CRDS/CASA (`pension_retraite_nette / 12`), allocations "
        "chômage nettes (`allocation_chomage_nette / 12`), pensions alimentaires "
        "perçues (`/ 12`), revenus du capital (`revenus_capital / 12`), revenus "
        "fonciers nets (`/ 12`), et revenus d'activité (`salaire_net / 12`) "
        "après abattement forfaitaire de 0,3 SMIC mensuel (personne seule) ou "
        "0,5 SMIC mensuel (couple), correspondant à 0,9 et 1,5 SMIC par trimestre."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000029758529"

    def formula(famille, period, parameters):
        p_aspa = parameters(period).gov.cnav.aspa
        # Convention annuelle au 1er janvier cohérente avec `ppa_bonification`.
        p_smic = parameters(period.this_year.start).gov.smic
        smic_mensuel = p_smic.horaire_brut * p_smic.heures_mensuelles

        individus = famille.members
        nb_parents = famille.nb_persons(Famille.PARENT)
        abattement_smic = where(
            nb_parents >= 2,
            p_aspa.abattement_activite_couple_smic,
            p_aspa.abattement_activite_seul_smic,
        )
        abattement_activite = abattement_smic * smic_mensuel

        salaire_mensuel = famille.sum(individus("salaire_net", period.this_year)) / 12
        salaire_retenu = max_(salaire_mensuel - abattement_activite, 0)

        retraite = (
            famille.sum(individus("pension_retraite_nette", period.this_year)) / 12
        )
        chomage = (
            famille.sum(individus("allocation_chomage_nette", period.this_year)) / 12
        )
        pensions_alim = (
            famille.sum(individus("pensions_alimentaires_percues", period.this_year))
            / 12
        )
        capital = famille.sum(individus("revenus_capital", period.this_year)) / 12

        foncier_foyer = individus.foyer_fiscal(
            "revenus_fonciers_nets", period.this_year
        )
        nb_membres_foyer = max_(individus.foyer_fiscal.nb_persons(), 1)
        foncier = famille.sum(foncier_foyer / nb_membres_foyer) / 12

        return salaire_retenu + retraite + chomage + pensions_alim + capital + foncier
