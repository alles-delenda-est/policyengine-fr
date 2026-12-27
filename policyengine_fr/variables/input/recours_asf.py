from policyengine_fr.model_api import *


class recours_asf(Variable):
    value_type = bool
    default_value = True
    entity = Famille
    label = "Droit ouvert et demande d'allocation de soutien familial (ASF)"
    documentation = (
        "Vrai si l'autre parent ne participe pas à l'entretien de l'enfant et si l'ASF est "
        "demandée. Vrai par défaut ; Faux, par exemple, en cas de résidence alternée "
        "sans pension, d'accord entre les parents ou de non-recours. Dans les simulations de "
        "population, le nombre de familles payées est celui de la Caf (931 000 parents "
        "isolés en juin 2025 ; docs/ASSUMPTIONS.md §4.17)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/id/LEGISCTA000006173411/"
