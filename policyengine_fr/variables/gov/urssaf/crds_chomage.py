from policyengine_fr.model_api import *
from policyengine_fr.variables.gov.urssaf._chomage_csg_utils import (
    compute_are_prelevements,
)


class crds_chomage(Variable):
    value_type = float
    entity = Individu
    label = "CRDS sur l'allocation chômage (ARE)"
    unit = EUR
    documentation = (
        "CRDS de 0,5 % sur l'assiette CSG/CRDS des allocations chômage (ord. "
        "96-50 art. 14), exonérée lorsque la CSG chômage est à taux nul et "
        "réduite en priorité sous l'écrêtement SMIC (CSS art. L136-1-2)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048768781"

    def formula(individu, period, parameters):
        _, _, crds = compute_are_prelevements(individu, period, parameters)
        return crds
