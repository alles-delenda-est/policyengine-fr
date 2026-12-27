from policyengine_fr.model_api import *


class recours_rsa(Variable):
    value_type = bool
    default_value = True
    entity = Famille
    label = "Demande et recours effectif au RSA"
    documentation = (
        "Indique si la famille éligible demande et perçoit le revenu de "
        "solidarité active. Vaut True par défaut (droit plein) ; False dans les "
        "simulations de population qui reflètent le non-recours (33 à 37 % des "
        "foyers éligibles fin 2021, DREES, Études et Résultats n° 1370)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038833721"
