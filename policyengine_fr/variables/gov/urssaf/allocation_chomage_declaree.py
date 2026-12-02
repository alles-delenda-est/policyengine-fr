from policyengine_fr.model_api import *


class allocation_chomage_declaree(Variable):
    value_type = float
    entity = Individu
    label = "Allocation chômage déclarée à l'impôt sur le revenu"
    unit = EUR
    documentation = (
        "Montant imposable à déclarer en traitements et salaires (CGI art. 79 "
        "et 83) : `allocation_chomage_brute - csg_chomage_deductible`. "
        "Dans `salaire_imposable`, la déduction de 10 % applique le plancher "
        "général sans plancher majoré chômeur de longue durée (CGI art. 83, 3°)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006302219"

    def formula(individu, period, parameters):
        alloc = individu("allocation_chomage_brute", period)
        csg_ded = individu("csg_chomage_deductible", period)
        return max_(alloc - csg_ded, 0)
