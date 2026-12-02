from policyengine_fr.model_api import *


class aspa(Variable):
    value_type = float
    entity = Famille
    label = "Allocation de solidarité aux personnes âgées (ASPA)"
    unit = EUR
    documentation = (
        "Allocation différentielle mensuelle garantissant un minimum de ressources "
        "aux personnes âgées d'au moins 65 ans (CSS art. L815-1, L815-9, D815-1 "
        "et R815-22). Pour une personne seule, plafond `plafond_seul` ; pour un "
        "couple dont les deux conjoints sont éligibles, plafond `plafond_couple` ; "
        "pour un couple dont un seul conjoint remplit la condition d'âge, "
        "l'allocation est calculée sous `plafond_couple` puis bornée à `plafond_seul`.\n\n"
        "Simplifications (documentées dans `modelled_policies.yaml`) : lissage annuel "
        "(`/ 12`) au lieu de la fenêtre trimestrielle/annuelle de l'art. R815-22 ; "
        "absence de dérogation d'âge pour inaptitude (CSS art. R815-1 renvoyant "
        "aux art. L351-1-5 et L351-8, 2° à 5°) et de "
        "taxation forfaitaire à 3 % de l'épargne non productrice (art. R815-25) ; "
        "l'ARE est retenue nette (alignée sur `openfisca-france` "
        "`base_ressources_minimum_vieillesse`) alors que salaires et pensions sont bruts ; "
        "et récupération sur succession pilotée par `recours_aspa`."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000047451581"

    def formula(famille, period, parameters):
        p = parameters(period).gov.cnav.aspa
        age = famille.members("age", period)
        est_parent = famille.members.has_role(Famille.PARENT)
        nb_parents = famille.nb_persons(Famille.PARENT)
        nb_eligibles = famille.sum(est_parent & (age >= p.age_minimum))

        ressources = famille("aspa_base_ressources", period)
        recours = famille("recours_aspa", period)

        plafond = where(nb_parents >= 2, p.plafond_couple, p.plafond_seul)
        complement = max_(plafond - ressources, 0)
        # CSS art. L815-9 : lorsqu'un seul conjoint est éligible au sein d'un
        # couple, sa propre allocation ne peut dépasser le plafond personne seule.
        complement = where(
            (nb_parents >= 2) & (nb_eligibles == 1),
            min_(complement, p.plafond_seul),
            complement,
        )
        return where(recours & (nb_eligibles >= 1), complement, 0)
