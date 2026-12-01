from policyengine_fr.model_api import *


class recours_aspa(Variable):
    value_type = bool
    default_value = True
    entity = Famille
    label = "Demande et recours effectif à l'ASPA"
    documentation = (
        "Indique si le foyer âgé éligible recourt effectivement à l'allocation de "
        "solidarité aux personnes âgées (ASPA, soumise à récupération sur "
        "succession au-delà de l'actif net successoral légal, CSS art. L815-13). "
        "Vaut True par défaut (calcul de droit statutaire plein), et peut être "
        "basculé à False dans les simulations de population reflétant le non-recours."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000047451581"
