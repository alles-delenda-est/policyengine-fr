from policyengine_fr.model_api import *


class majoration_isolement(Variable):
    value_type = bool
    entity = Famille
    label = "Droit à la majoration pour isolement (RSA et prime d'activité)"
    documentation = (
        "Un parent sans conjoint, avec au moins un enfant à charge, a droit au montant majoré "
        "jusqu'aux trois ans du plus jeune enfant, ou pendant douze mois après la séparation, le "
        "veuvage ou la prise en charge de l'enfant (CASF art. L262-9 et R262-2 ; CSS art. "
        "L842-7 et R842-5). Ces douze mois viennent de l'entrée `isolement_recent`, fausse par défaut. "
        "Femme enceinte isolée non modélisée."
    )
    definition_period = MONTH
    reference = [
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000020526227",
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000031077047",
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000033979182",
        "https://www.service-public.gouv.fr/particuliers/vosdroits/F2882",
    ]

    def formula(famille, period, parameters):
        rsa = parameters(period).gov.cnaf.prestations.rsa
        age = famille.members("age", period)
        enfant = famille.members.has_role(Famille.ENFANT) & (age >= 0)
        a_charge = famille.any(enfant & (age < rsa.age_charge_maximum))
        jeune_enfant = famille.any(
            enfant & (age < rsa.majoration_isolement.age_benjamin)
        )
        isole = famille.nb_persons(Famille.PARENT) == 1
        return isole & a_charge & (jeune_enfant | famille("isolement_recent", period))
