from policyengine_fr.model_api import *
from policyengine_fr.variables.gov.urssaf._chomage_csg_utils import (
    compute_are_prelevements,
)


class csg_chomage_deductible(Variable):
    value_type = float
    entity = Individu
    label = "CSG déductible sur l'allocation chômage (ARE)"
    unit = EUR
    documentation = (
        "Part de la CSG chômage déductible de l'impôt sur le revenu (3,8 % aux "
        "taux réduit et normal, CGI art. 154 quinquies II), déterminée selon le "
        "RFR de l'année N (simplification du RFR N-2) après application de "
        "l'écrêtement SMIC au 1er janvier sur l'ARE seule (CSS art. L136-1-2)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000042683600"

    def formula(individu, period, parameters):
        _, csg_ded, _ = compute_are_prelevements(individu, period, parameters)
        return csg_ded
