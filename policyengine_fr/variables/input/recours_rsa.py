from policyengine_fr.model_api import *


class recours_rsa(Variable):
    value_type = bool
    default_value = True
    entity = Famille
    label = "Demande et recours effectif au RSA"
    documentation = (
        "Indique si la famille éligible demande et perçoit le revenu de "
        "solidarité active. Vaut True par défaut (droit plein) ; False dans les "
        "simulations de population, pour une partie des familles : leur nombre est calé "
        "sur les familles payées, et non sur le taux de non-recours (33 à 37 % fin 2021, "
        "DREES, Études et Résultats n° 1370 ; docs/ASSUMPTIONS.md §4.16)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038833721"
