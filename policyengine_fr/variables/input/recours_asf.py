from policyengine_fr.model_api import *


class recours_asf(Variable):
    value_type = bool
    default_value = True
    entity = Famille
    label = "Droit ouvert et demande d'allocation de soutien familial (ASF)"
    documentation = (
        "Réunit deux choses distinctes : la condition légale (un parent se soustrait à ses "
        "obligations d'entretien ou est hors d'état d'y faire face, CSS art. L523-1) et la "
        "demande de l'allocation. Vrai par défaut ; Faux si l'autre parent participe à "
        "l'entretien de l'enfant ou si l'ASF n'est pas demandée. Une pension inférieure à l'ASF "
        "se saisit avec `recours_asf` vrai : la formule verse alors le complément. Dans les simulations de "
        "population, le nombre de familles payées est celui de la Caf (931 000 parents "
        "isolés en juin 2025 ; docs/ASSUMPTIONS.md §4.17)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/id/LEGISCTA000006156165/"
