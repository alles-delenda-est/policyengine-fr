from policyengine_fr.model_api import *


class recours_prime_activite(Variable):
    value_type = bool
    default_value = True
    entity = Famille
    label = "Demande et recours effectif à la prime d'activité"
    documentation = (
        "Indique si la famille éligible demande et perçoit la prime d'activité. "
        "Vaut True par défaut (droit plein) ; False dans les simulations de "
        "population qui reflètent le non-recours (48 à 52 % des foyers éligibles "
        "fin 2021, DREES, Études et Résultats n° 1379)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038009897"
