from policyengine_fr.model_api import *
from policyengine_fr.variables.gov.urssaf._chomage_csg_utils import (
    compute_are_prelevements,
)


class csg_chomage(Variable):
    value_type = float
    entity = Individu
    label = "CSG sur l'allocation chômage (ARE)"
    unit = EUR
    documentation = (
        "CSG totale sur les allocations chômage (CSS art. L136-2, L136-8 et "
        "L136-1-2) : taux de 0 %, 3,8 % ou 6,2 % évalué sur le RFR de l'année N "
        "(en simplification du RFR N-2 / critère N-2 et N-3 prévu à l'art. "
        "L136-8 III), assis sur 98,25 % de l'ARE brute jusqu'à 4 PASS, avec "
        "écrêtement garantissant le SMIC brut annuel au 1er janvier (comparé "
        "à l'ARE seule, hors cumul de revenus d'activité)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048768785"

    def formula(individu, period, parameters):
        csg_tot, _, _ = compute_are_prelevements(individu, period, parameters)
        return csg_tot
